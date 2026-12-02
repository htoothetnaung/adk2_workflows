"""Ephemeral image workflow execution through ADK Runner, with real providers."""

import asyncio
import time
import uuid
from typing import Any

from google.adk.labs.classifiers import BaseClassifier
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import Field

from classifier_builder.core import require_credentials

from .config import VerificationConfig
from .media import (
    ImageUpload,
    content_with_images,
    image_parts,
    safe_event_record,
    safe_value,
)
from .workflow import build_workflow, make_image_classifier


def safe_provider_error(error: Exception) -> str:
    """Return a useful provider failure without exposing a raw response body."""
    message = str(error).lower()
    if "location is not supported" in message:
        return "Google rejected this request: user location is not supported for API use. Use a supported deployment/account; no provider fallback was attempted."
    if isinstance(error, TimeoutError) or "timed out" in message:
        return "The image workflow timed out. Check provider latency and configured timeouts. No guessed route or provider fallback was used."
    return "Image workflow provider failed. Check the selected classifier and worker credentials, model access, quota and timeout. No OCR substitute, guessed route or provider fallback was used."


class ObservedImageClassifier(BaseClassifier):
    """Record this workflow's real classifier call for the canvas result."""

    delegate: BaseClassifier = Field(exclude=True, repr=False)
    timeout_seconds: float = 60
    calls: list[dict[str, Any]] = Field(default_factory=list, exclude=True)

    async def classify(self, *, input, questions):
        started = time.perf_counter()
        call = {
            "input": safe_value(input),
            "question_names": list(questions),
            "questions": {
                key: question.model_dump(mode="json") for key, question in questions.items()
            },
            "answers": {},
            "status": "error",
        }
        self.calls.append(call)
        try:
            async with asyncio.timeout(self.timeout_seconds):
                response = await self.delegate.classify(input=input, questions=questions)
            call.update(
                status="complete",
                answers={
                    key: answer.model_dump(mode="json") for key, answer in response.answers.items()
                },
            )
            return response
        except Exception as exc:
            if "location is not supported" in str(exc).lower():
                call["errorCode"] = "unsupported_location"
            raise
        finally:
            call["latencyMs"] = round((time.perf_counter() - started) * 1000, 2)


async def run_verification(
    config: VerificationConfig,
    uploads: list[ImageUpload],
    message: str,
    *,
    classifier=None,
    agent_model=None,
):
    if not uploads:
        raise ValueError("Attach an invoice image or select a synthetic invoice fixture first")
    parts = image_parts(uploads)
    if classifier is None:
        require_credentials(config.classifier_config())
    delegate = classifier if classifier is not None else make_image_classifier(config)
    observed = ObservedImageClassifier(
        model=delegate.model, delegate=delegate, timeout_seconds=min(60, config.timeout_seconds)
    )
    workflow = build_workflow(
        config, content_with_images(message, parts), classifier=observed, agent_model=agent_model
    )
    sessions = InMemorySessionService()
    runner = Runner(
        app_name=workflow.name, agent=workflow, session_service=sessions, auto_create_session=True
    )
    sid, trace, result, error = str(uuid.uuid4()), [], None, None
    started = time.perf_counter()
    try:
        async with asyncio.timeout(config.timeout_seconds):
            async for event in runner.run_async(
                user_id="image-field-reviewer",
                session_id=sid,
                new_message=types.Content(
                    role="user",
                    parts=[
                        types.Part(text="Verify the invoice fields against the original image.")
                    ],
                ),
            ):
                if event.error_message:
                    record = safe_event_record(
                        event.model_copy(
                            update={"error_message": safe_provider_error(event.error_message)}
                        )
                    )
                    trace.append(record)
                    raise RuntimeError(event.error_message)
                trace.append(safe_event_record(event))
        session = await sessions.get_session(
            app_name=workflow.name, user_id="image-field-reviewer", session_id=sid
        )
        result = session.state.get("image_field_result") if session else None
        if result is None:
            raise RuntimeError("ADK workflow ended before producing its field verification result")
    except Exception as exc:
        error = safe_provider_error(exc)
    finally:
        await runner.close()
    return {
        "status": "error" if error else "complete",
        "agentName": workflow.name,
        "sessionId": sid,
        "answer": error or result["answer"],
        "trace": trace,
        "jevDecisions": [],
        "decisions": [
            {
                "node": "batch_verify_three_image_fields",
                "route": result["route"] if result else None,
                "model": observed.model,
                "answers": call["answers"],
                "latencyMs": call["latencyMs"],
                "status": call["status"],
            }
            for call in observed.calls
        ],
        "fieldVerificationResult": {"result": result, "calls": observed.calls},
        "latencyMs": round((time.perf_counter() - started) * 1000, 2),
        "errors": [error] if error else [],
        "notice": "Image data and candidate fields stay in this ephemeral run; no bank action is performed.",
    }
