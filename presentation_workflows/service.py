"""Run the actual native Workflow. Fixed evidence, real provider calls, no fallback."""

import asyncio
import logging
import time
import uuid

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from classifier_builder.core import make_classifier
from decision_innovation_lab.classifier import ObservedClassifier
from image_decision_demo.media import safe_event_record

from .workflows import build_workflow

log = logging.getLogger(__name__)


async def run_problem(config, *, classifier=None, agent_model=None):
    # 1. Build the provider and selected graph. The observer records inputs,
    # questions, answers and timings; it does not choose the graph's route.
    delegate = classifier if classifier is not None else make_classifier(config.classifier_config())
    observed = ObservedClassifier(
        model=delegate.model, delegate=delegate, timeout_seconds=min(60, config.timeout_seconds)
    )
    workflow = build_workflow(config, observed, agent_model=agent_model)
    # 2. A fresh in-memory session holds evidence, answer_key values and replies.
    # These presentation runs are not reading Atenxion's saved production sessions.
    sessions = InMemorySessionService()
    sid, app_name = str(uuid.uuid4()), f"problem_{config.pattern}"
    runner = Runner(
        app_name=app_name, agent=workflow, session_service=sessions, auto_create_session=True
    )
    started, trace, error, failed_node, timed_out, location_rejected = (
        time.perf_counter(),
        [],
        None,
        None,
        False,
        False,
    )
    try:
        # 3. ADK Runner executes the real nodes/edges. This fixed start message
        # triggers the case; the first FunctionNode supplies the selected fixture.
        async with asyncio.timeout(config.timeout_seconds):
            async for event in runner.run_async(
                user_id="presentation-reviewer",
                session_id=sid,
                new_message=types.Content(
                    role="user",
                    parts=[types.Part(text="Run the selected synthetic presentation case.")],
                ),
            ):
                record = safe_event_record(event)
                if event.error_message:
                    # Provider errors may contain raw request bodies or secrets.
                    location_rejected = "location is not supported" in event.error_message.lower()
                    record.update(
                        summary="Provider or ADK node execution failed",
                        error="Node execution failed",
                        text=None,
                        output=None,
                    )
                    record.pop("stateDelta", None)
                    failed_node = event.author
                trace.append(record)
                if event.error_message:
                    raise RuntimeError("ADK node failed")
    except Exception as exc:
        log.warning("Presentation workflow %s failed (%s)", config.pattern, type(exc).__name__)
        timed_out = isinstance(exc, TimeoutError)
        # Google returns this specific location restriction before inference;
        # expose only the sanitized diagnosis, never the raw provider body.
        location_rejected = "location is not supported" in str(exc).lower()
        error = (
            "Workflow timed out; no fallback was used."
            if timed_out
            else "Workflow failed. No provider fallback or guessed success was used."
        )
    finally:
        await runner.close()
    # 4. Inspect final or partial state after execution, including completed
    # decisions if a later answering Agent failed. Never manufacture a result.
    session = await sessions.get_session(
        app_name=app_name, user_id="presentation-reviewer", session_id=sid
    )
    state = session.state if session else {}
    result = state.get("presentation_result")
    location_rejected = location_rejected or any(
        call.get("errorCode") == "unsupported_location" for call in observed.calls
    )
    classifier_failed = any(call["status"] != "complete" for call in observed.calls)
    worker_started = state.get("presentation_agent_steps_started", 0) > 0
    failure_stage = (
        ("classifier" if classifier_failed else "agent_worker" if worker_started else "workflow")
        if error
        else None
    )
    if error and not timed_out:
        if failure_stage == "classifier":
            error = (
                "Gemini rejected the request because this API use is not available from the current location. Select OpenAI Decisions or Jev, or use Gemini from a supported location. No fallback was used."
                if location_rejected
                else "The selected decision provider failed before returning a valid answer. Check its credential, model access and quota. No fallback was used."
            )
        elif failure_stage == "agent_worker":
            error = f"The decision completed, then Agent worker '{config.worker_model}' failed at {failed_node or 'its graph step'}. Check the worker model credential, access and quota. The classifier result is retained; no fallback was used."
        else:
            error = f"An ADK workflow step failed at {failed_node or 'an unknown step'}. Inspect the partial trace. No fallback was used."
    if result is None and error is None:
        error = "The workflow ended without a result. Success was not inferred."
    # 5. Package measured calls, typed answers and node events for the UI trace.
    # These counts describe execution; they are not an accuracy or cost benchmark.
    metrics = {
        "classifier_calls_attempted": len(observed.calls),
        "classifier_calls_completed": sum(call["status"] == "complete" for call in observed.calls),
        "typed_questions_completed": sum(len(call["answers"]) for call in observed.calls),
        "classifier_elapsed_ms": round(sum(call["latencyMs"] for call in observed.calls), 2),
        "generative_agent_steps_started": state.get("presentation_agent_steps_started", 0),
        "work": (result or {}).get("work", state.get("presentation_work", {})),
    }
    return {
        "status": "error" if error else "complete",
        "agentName": app_name,
        "sessionId": sid,
        "answer": error or result["answer"],
        "trace": trace,
        "decisions": [
            {
                "node": f"classifier_call_{index + 1}",
                "status": call["status"],
                "model": observed.model,
                "answers": call["answers"],
                "latencyMs": call["latencyMs"],
            }
            for index, call in enumerate(observed.calls)
        ],
        "jevDecisions": [],
        "errors": [error] if error else [],
        "latencyMs": round((time.perf_counter() - started) * 1000, 2),
        "failureStage": failure_stage,
        "problemResult": {"result": result, "metrics": metrics, "calls": observed.calls},
    }
