"""Execute a loadable ADK2 agent as a small, inspectable chat session.

The canvas remains an editor. This service deliberately executes the selected
backend agent rather than pretending that browser-only draft nodes have been
compiled into a Workflow.
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any

from google.adk import Event
from google.adk.apps.app import App
from google.adk.cli.utils.agent_loader import AgentLoader
from google.adk.runners import Runner
from google.genai import types

from .session_store import get_sqlite_session_service


def _json_safe(value: Any) -> Any:
  if value is None or isinstance(value, (str, int, float, bool)):
    return value
  if isinstance(value, dict):
    return {str(key): _json_safe(item) for key, item in value.items()}
  if isinstance(value, (list, tuple, set)):
    return [_json_safe(item) for item in value]
  if hasattr(value, "model_dump"):
    return value.model_dump(mode="json")
  return str(value)


def _event_text(event: Event) -> str | None:
  if not event.content or not event.content.parts:
    return None
  texts = [
      part.text
      for part in event.content.parts
      if getattr(part, "text", None) and not getattr(part, "thought", False)
  ]
  return "\n".join(texts) if texts else None


def _node_name(event: Event) -> str:
  if event.node_info and event.node_info.name:
    return event.node_info.name
  return event.author or "workflow"


def event_record(event: Event) -> dict[str, Any]:
  """Return the useful, public execution fields from one ADK2 event."""
  actions = event.actions
  output = _json_safe(event.output)
  state_delta = _json_safe(actions.state_delta) if actions else {}
  text = _event_text(event)
  route = actions.route if actions else None
  node_name = _node_name(event)
  if text:
    summary = text
  elif isinstance(output, dict):
    retry = output.get("retry")
    if isinstance(retry, dict):
      target = retry.get("target") or "node"
      attempt = retry.get("attempt", "?")
      maximum = retry.get("max_attempts", "?")
      summary = f"Jev local retry for {target} · attempt {attempt}/{maximum}"
      if retry.get("exhausted"):
        summary += " · exhausted; review"
    else:
      summary = str(output.get("reason") or output.get("status") or "Structured output")
  elif output is not None:
    summary = str(output)
  elif event.error_message:
    summary = event.error_message
  else:
    summary = "Node completed"
  return {
      "id": event.id,
      "author": event.author,
      "node": node_name,
      "path": event.node_info.path if event.node_info else "",
      "route": route,
      "text": text,
      "output": output,
      "stateDelta": state_delta,
      "summary": summary,
      "error": event.error_message,
      "timestamp": event.timestamp,
  }


def _decision_from_record(record: dict[str, Any]) -> dict[str, Any] | None:
  state_delta = record.get("stateDelta")
  if record.get("route") is not None and isinstance(state_delta, dict):
    typed = {("department" if key == "department_decision" else key): value for key, value in state_delta.items()
             if isinstance(value, dict) and value.get("type") in {"choice", "binary"}
             and ("probabilities" in value or "probability" in value)}
    if typed:
      return {"node": record["node"], "route": record["route"], "status": "complete", "matchedRule": None,
              "answers": typed, "model": "ADK ClassifierNode", "latencyMs": None, "warnings": [], "retry": None}
  output = record.get("output")
  if not isinstance(output, dict):
    state_delta = record.get("stateDelta")
    if isinstance(state_delta, dict) and "department_decision" in state_delta:
      return {
          "node": record["node"],
          "route": record.get("route"),
          "status": "complete",
          "matchedRule": None,
          "answers": {"department": state_delta["department_decision"]},
          "model": "ClassifierNode",
          "latencyMs": None,
          "warnings": [],
          "retry": None,
      }
    return None
  state_delta = record.get("stateDelta")
  if isinstance(state_delta, dict) and "department_decision" in state_delta:
    return {
        "node": record["node"],
        "route": record.get("route"),
        "status": "complete",
        "matchedRule": None,
        "answers": {"department": state_delta["department_decision"]},
        "model": "ClassifierNode",
        "latencyMs": None,
        "warnings": [],
        "retry": None,
    }
  # The decision-provider chain publishes one auditable control-plane summary
  # from its deterministic policy node. Flatten the two provider audits and
  # the three ClassifierNode answers into the same UI contract used by Jev.
  if "batch_audits" in output and "classifier_nodes" in output:
    answers: dict[str, Any] = {}
    for provider_name, audit in (output.get("batch_audits") or {}).items():
      if isinstance(audit, dict):
        for question_name, answer in (audit.get("answers") or {}).items():
          answers[f"{provider_name}.{question_name}"] = answer
    for node_name, answer in (output.get("classifier_nodes") or {}).items():
      if isinstance(answer, dict):
        answers[f"classifier.{node_name}"] = answer
    return {
        "node": record["node"],
        "route": output.get("route"),
        "status": "complete",
        "matchedRule": None,
        "answers": answers,
        "model": "OpenAI Decisions + Gemini LlmClassifier",
        "latencyMs": None,
        "warnings": [],
        "retry": None,
    }
  is_decision = (
      str(record.get("node", "")).startswith(("decision_", "jev_"))
      or "answers" in output
      or "matched_rule" in output
  )
  if not is_decision:
    return None
  return {
      "node": record["node"],
      "route": record.get("route") or output.get("route"),
      "status": output.get("status"),
      "matchedRule": output.get("matched_rule"),
      "answers": output.get("answers", {}),
      "model": output.get("model"),
      "latencyMs": output.get("latency_ms"),
      "warnings": output.get("warnings", []),
      "retry": output.get("retry"),
  }


def _answer_from_records(records: list[dict[str, Any]]) -> str:
  """Extract only a customer-facing answer from the execution records.

  Tool results and Jev decisions are intentionally structured, but they are
  diagnostics rather than chat text.  Never serialize an arbitrary structured
  event as the answer: doing that leaks RAG passages, reranker judgments, and
  retry metadata into the customer chat bubble.
  """
  def answer_from_value(value: Any) -> str | None:
    if isinstance(value, dict):
      candidate = value.get("answer")
      return str(candidate).strip() if candidate else None
    if isinstance(value, str):
      text = value.strip()
      if not text:
        return None
      # Agent output_schema responses can arrive as JSON text.  Extract the
      # answer field instead of showing the schema wrapper to the customer.
      try:
        import json

        decoded = json.loads(text)
      except (TypeError, ValueError):
        return text
      if isinstance(decoded, dict):
        candidate = decoded.get("answer")
        return str(candidate).strip() if candidate else None
      return text
    return None

  # Prefer the explicit workflow boundary.  This is the only structured event
  # that is allowed to become the public chat answer.
  for record in reversed(records):
    if record.get("node") == "finish":
      answer = answer_from_value(record.get("output"))
      if answer:
        return answer

  # If a specialist emitted normal text before the finish node, accept it as a
  # fallback.  Structured tool, decision, and workflow metadata remain trace
  # data and are never dumped here.
  for record in reversed(records):
    node = str(record.get("node", ""))
    if node.startswith(("decision_", "jev_", "validated_", "retry_")):
      continue
    answer = answer_from_value(record.get("text"))
    if answer:
      return answer

  # Explicit answer fields are safe even when an ADK version omits node_info
  # from the finish event.  Do not accept arbitrary message/tool fields.
  for record in reversed(records):
    answer = answer_from_value(record.get("output"))
    if answer:
      return answer

  return "The workflow completed without a user-facing response. Inspect the execution trace below."


def _performance_summary(
    records: list[dict[str, Any]],
    decisions: list[dict[str, Any]],
    total_ms: float,
) -> dict[str, float | int]:
  """Separate measured Jev and tool-model time from the overall ADK2 turn.

  The remainder includes specialist-model time and ADK2 orchestration. It is
  intentionally labelled as a remainder rather than being attributed to a
  model we did not directly instrument.
  """
  decision_jev_ms = round(sum(float(item.get("latencyMs") or 0) for item in decisions), 2)
  tool_ms = round(sum(
      float(output.get("latency_ms") or 0)
      for record in records
      if isinstance((output := record.get("output")), dict)
  ), 2)
  rerank_jev_ms = round(sum(
      float(output.get("jev_rerank_latency_ms") or 0)
      for record in records
      if isinstance((output := record.get("output")), dict)
  ), 2)
  rerank_calls = sum(
      len(output.get("passage_judgments") or [])
      for record in records
      if isinstance((output := record.get("output")), dict)
  )
  jev_ms = round(decision_jev_ms + rerank_jev_ms, 2)
  tool_simulation_ms = round(max(0, tool_ms - rerank_jev_ms), 2)
  remainder_ms = round(max(0, total_ms - jev_ms - tool_simulation_ms), 2)
  return {
      "totalMs": total_ms,
      "jevMs": jev_ms,
      "jevCalls": len(decisions) + rerank_calls,
      "policyJevCalls": len(decisions),
      "ragRerankCalls": rerank_calls,
      "toolSimulationMs": tool_simulation_ms,
      "otherMs": remainder_ms,
  }


async def run_agent_chat(
    *,
    agents_dir: str,
    agent_name: str,
    user_id: str,
    session_id: str,
    message: str,
    agent_override: Any = None,
) -> dict[str, Any]:
  """Run one conversational turn against a persisted SQLite ADK2 session."""
  loader = AgentLoader(agents_dir)
  available = {
      name for name in loader.list_agents()
      if not name.startswith(".") and name != "custom_web_app"
  }
  if agent_name not in available:
    raise KeyError(f"Unknown backend agent {agent_name!r}.")

  loaded = agent_override if agent_override is not None else loader.load_agent(agent_name)
  from .native_runtime import validate_native_root
  validate_native_root(loaded)
  session_service = get_sqlite_session_service()
  if isinstance(loaded, App):
    runner = Runner(
        app=loaded,
        session_service=session_service,
        auto_create_session=True,
    )
  else:
    runner = Runner(
        # Match ADK's folder-derived app identity so persisted sessions and
        # telemetry are grouped with the chain the builder selected.
        app_name=agent_name,
        agent=loaded,
        session_service=session_service,
        auto_create_session=True,
    )

  records: list[dict[str, Any]] = []
  started = time.perf_counter()
  timeout_seconds = float(os.getenv("AGENT_CHAT_TIMEOUT_SECONDS", "60"))
  run_error: str | None = None
  try:
    async with asyncio.timeout(timeout_seconds):
      async for event in runner.run_async(
          user_id=user_id,
          session_id=session_id,
          new_message=types.Content(
              role="user",
              parts=[types.Part(text=message)],
          ),
      ):
        records.append(event_record(event))
  except TimeoutError as exc:
    run_error = f"Agent run exceeded the {timeout_seconds:g}s research timeout."
  except Exception as exc:
    # Preserve already-emitted Decision events so a builder can see which
    # route was selected before a downstream model or tool failed.
    run_error = str(exc)
  finally:
    await runner.close()

  decisions = [
      decision
      for record in records
      if (decision := _decision_from_record(record)) is not None
  ]
  errors = [record["error"] for record in records if record.get("error")]
  retries = [
      record["output"]["retry"]
      for record in records
      if isinstance(record.get("output"), dict) and isinstance(record["output"].get("retry"), dict)
  ]
  if run_error:
    errors.append(run_error)
  total_ms = round((time.perf_counter() - started) * 1000, 2)
  return {
      "status": "error" if errors else "complete",
      "agentName": agent_name,
      "sessionId": session_id,
      "answer": (
          f"The workflow stopped: {run_error}"
          if run_error
          else _answer_from_records(records)
      ),
      "trace": records,
      # Provider-neutral name for decision-control-plane agents. Keep the
      # legacy key for the existing Jev research views and saved clients.
      "decisions": decisions,
      "jevDecisions": decisions,
      "latencyMs": total_ms,
      **({"performance": _performance_summary(records, decisions, total_ms)} if agent_name != "simple_classifier" else {}),
      "retries": retries,
      "errors": errors,
  }
