from __future__ import annotations

from fastapi import FastAPI
from google.adk import Event
from google.adk.events.event_actions import EventActions
from httpx import ASGITransport, AsyncClient
import pytest
from types import SimpleNamespace

from atenxion_bank_agent.agent import finish
from .chat_service import _performance_summary, event_record
from .routes import router


def test_event_record_exposes_named_route_and_structured_output() -> None:
  event = Event(
      author="decision",
      output={"status": "complete", "answers": {"safe": {"value": True}}},
      actions=EventActions(route="pass"),
  )
  record = event_record(event)
  assert record["route"] == "pass"
  assert record["output"]["answers"]["safe"]["value"] is True


def test_decision_provider_summary_is_visible_as_provider_neutral_decision() -> None:
  from .chat_service import _decision_from_record

  decision = _decision_from_record({
      "node": "deterministic_control_policy",
      "output": {
          "route": "request_approval",
          "batch_audits": {
              "openai": {"answers": {"recommended_action": {"choice": "request_approval"}}},
              "gemini": {"answers": {"outcome_achieved": {"probability": 0.08}}},
          },
          "classifier_nodes": {
              "approval_required": {"probability": 0.97},
          },
      },
  })
  assert decision is not None
  assert decision["route"] == "request_approval"
  assert decision["model"] == "OpenAI Decisions + Gemini LlmClassifier"
  assert decision["answers"]["openai.recommended_action"]["choice"] == "request_approval"
  assert decision["answers"]["classifier.approval_required"]["probability"] == 0.97


def test_answer_from_records_does_not_dump_workflow_metadata() -> None:
  from .chat_service import _answer_from_records

  answer = _answer_from_records([
      {
          "node": "finish",
          "output": {
              "status": "complete",
              "request": "Can I talk with a supervisor?",
              "route": "none",
              "jev_decisions": {"jev.decision_intent_router": {"route": "none"}},
          },
      },
      {
          "node": "decision_intent_router",
          "output": {"answers": {"primary_intent": {"value": "none"}}},
      },
  ])

  assert answer == "The workflow completed without a user-facing response. Inspect the execution trace below."


def test_answer_from_records_uses_finish_answer_and_skips_tool_payload() -> None:
  from .chat_service import _answer_from_records

  answer = _answer_from_records([
      {
          "node": "validated_search_bank_policy",
          "output": {
              "status": 200,
              "documents": [{"content": "internal policy passage"}],
              "raw_result": "internal reranker payload",
          },
      },
      {
          "node": "decision_tool_output_validation",
          "output": {"answers": {"contains_evidence": {"value": 0.98}}},
      },
      {
          "node": "finish",
          "output": {
              "status": "complete",
              "route": "products_info",
              "answer": "Eligible duplicate-charge refunds are normally returned within 30 days.",
          },
      },
  ])

  assert answer == "Eligible duplicate-charge refunds are normally returned within 30 days."


def test_answer_from_records_extracts_answer_from_specialist_json_text() -> None:
  from .chat_service import _answer_from_records

  answer = _answer_from_records([
      {
          "node": "products_info",
          "text": '{"answer":"The refund is normally returned within 30 days.","evidence_used":[]}',
      },
      {
          "node": "validated_search_bank_policy",
          "output": {"documents": [{"content": "internal policy passage"}]},
      },
  ])

  assert answer == "The refund is normally returned within 30 days."


def test_finish_snapshots_adk2_state_before_filtering_jev_results() -> None:
  class FakeState:
    def __init__(self) -> None:
      self.values = {
          "request": "My account is locked.",
          "route": "general_support_service",
          "jev.decision_intent_router": {"route": "general_support_service"},
      }

    def get(self, key: str, default=None):
      return self.values.get(key, default)

    def to_dict(self):
      return dict(self.values)

  event = finish(SimpleNamespace(state=FakeState()))
  assert event.output["request"] == "My account is locked."
  assert "jev_decisions" not in event.output


def test_finish_provides_a_short_clarification_for_no_route() -> None:
  class FakeState:
    def get(self, key: str, default=None):
      return {"request": "Can I talk with a supervisor?", "route": "none"}.get(key, default)

    def to_dict(self):
      return {"request": "Can I talk with a supervisor?", "route": "none"}

  event = finish(SimpleNamespace(state=FakeState()))
  assert "route this request safely" in event.output["answer"]


def test_finish_publishes_specialist_answer_for_customer_route() -> None:
  class FakeState:
    def to_dict(self):
      return {
          "request": "What is the refund policy?",
          "route": "products_info",
          "specialist_answer": {
              "answer": "Eligible refunds are normally returned within 30 days.",
              "evidence_used": ["duplicate-charge policy"],
          },
      }

  event = finish(SimpleNamespace(state=FakeState()))
  assert event.output["answer"] == "Eligible refunds are normally returned within 30 days."


def test_performance_summary_separates_measured_jev_and_tool_time() -> None:
  summary = _performance_summary(
      [{"output": {"latency_ms": 320.5}}, {"output": {"status": 200}}],
      [{"latencyMs": 120.0}, {"latencyMs": 80.0}],
      700.0,
  )

  assert summary == {
      "totalMs": 700.0,
      "jevMs": 200.0,
      "jevCalls": 2,
      "policyJevCalls": 2,
      "ragRerankCalls": 0,
      "toolSimulationMs": 320.5,
      "otherMs": 179.5,
  }


@pytest.mark.asyncio
async def test_chat_endpoint_returns_research_execution_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
  async def fake_run_agent_chat(**kwargs):
    return {
        "status": "complete",
        "agentName": kwargs["agent_name"],
        "sessionId": kwargs["session_id"],
        "answer": "Account support selected.",
        "trace": [],
        "jevDecisions": [],
        "latencyMs": 2.0,
        "errors": [],
    }

  monkeypatch.setattr("custom_web_app.routes.run_agent_chat", fake_run_agent_chat)
  app = FastAPI()
  app.include_router(router)
  async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
    response = await client.post(
        "/api/agents/atenxion_bank_agent/chat",
        json={"session_id": "session-1", "message": "My account is locked."},
    )
  assert response.status_code == 200
  assert response.json()["sessionId"] == "session-1"
  assert response.json()["answer"] == "Account support selected."
