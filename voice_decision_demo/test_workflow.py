"""Offline contract tests, never selectable as demo providers."""
import pytest
import httpx
from fastapi import FastAPI
from google.adk.labs.classifiers import BaseClassifier, BinaryAnswer, ChoiceAnswer, ClassifierResponse
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from .api import live_config, router
from .workflow import Snapshot, build_workflow, evaluate, gate


class TestClassifier(BaseClassifier):
    __test__ = False
    model: str = "offline-test-only"
    choice: str = "empathy"
    calls: int = 0

    async def classify(self, *, input, questions):
        self.calls += 1
        answers = {}
        for key, question in questions.items():
            if question.type == "binary":
                answers[key] = BinaryAnswer(probability=0.8)
            else:
                label = self.choice if key in {"route", "behaviour"} else "warm"
                answers[key] = ChoiceAnswer(choice=label, probabilities={value: float(value == label) for value in question.criteria})
        return ClassifierResponse(model_version=self.model, answers=answers)


@pytest.mark.parametrize("field,value", [("pending", False), ("user_speaking", True),
    ("assistant_speaking", True), ("already_acknowledged", True), ("elapsed_ms", 100)])
@pytest.mark.asyncio
async def test_gate_skips_model_in_real_adk_graph(field, value):
    classifier = TestClassifier()
    snapshot = Snapshot(transcript="I'm frustrated", **{field: value})
    assert gate(snapshot)
    result = await evaluate(snapshot, "node", "jev", classifier=classifier)
    assert result["model_calls"] == 0
    assert result["behaviour"] == "quiet"
    assert classifier.calls == 0
    assert any(step["node"] == "skip_paid_inference" for step in result["trace"])


@pytest.mark.parametrize("mode", ["node", "batch"])
@pytest.mark.parametrize("behaviour", ["quiet", "progress", "empathy", "clarify"])
@pytest.mark.asyncio
async def test_one_call_routes_and_persists_answers(mode, behaviour):
    classifier = TestClassifier(choice=behaviour)
    result = await evaluate(Snapshot(transcript="I'm frustrated. Not that one, the other one.", revision=9), mode, "openai", classifier=classifier)
    assert result["behaviour"] == behaviour
    assert classifier.calls == result["model_calls"] == 1
    assert result["revision"] == 9
    assert result["answers"]["behaviour"]["choice"] == behaviour
    assert any(step["node"] == f"guide_live_{behaviour}" for step in result["trace"])
    if mode == "node":
        step = next(step for step in result["trace"] if step["node"] == "classifier_voice_behaviour")
        assert step["route"] == behaviour
        assert step["state_delta"]["voice_behaviour"]["choice"] == behaviour
        assert len(result["answers"]) == 1
    else:
        assert len(result["answers"]) == 3
        if behaviour != "quiet":
            assert "superseded" in result["guidance"]


@pytest.mark.parametrize("mode", ["node", "batch", "agent"])
def test_graph_validation(mode):
    build_workflow(Snapshot(transcript="policy?"), mode, "jev", classifier=TestClassifier()).graph.validate_graph()


@pytest.mark.asyncio
async def test_invalid_provider_label_fails_closed():
    with pytest.raises(Exception):
        await evaluate(Snapshot(transcript="policy?"), "node", "jev", classifier=TestClassifier(choice="refund_now"))


@pytest.fixture
def app():
    app = FastAPI()
    app.include_router(router)
    return app


@pytest.mark.asyncio
async def test_missing_key_is_json_not_internal_server_error(app, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)), base_url="http://localhost") as client:
        response = await client.post("/api/voice-demo/evaluate", json={"provider": "openai", "snapshot": {"transcript": "policy?"}})
        assert response.status_code == 503
        assert "No fallback" in response.json()["detail"]
        response = await client.post("/api/voice-demo/live/session", json={"sdp": "v=0\r\nexample"})
        assert response.status_code == 503
        assert "OPENAI_API_KEY" in response.json()["detail"]


@pytest.mark.asyncio
async def test_gate_runs_even_without_provider_key(app, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)), base_url="http://localhost") as client:
        response = await client.post("/api/voice-demo/evaluate", json={"snapshot": {"transcript": "policy?", "user_speaking": True}})
        assert response.status_code == 200
        assert response.json()["model_calls"] == 0


@pytest.mark.asyncio
async def test_foreign_origins_blocked_and_no_secret_exposed(app, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "secret-should-never-leave-server")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)), base_url="http://localhost") as client:
        response = await client.get("/api/voice-demo/config")
        assert response.json()["credentials_present"]["openai"] is True
        assert "secret-should" not in response.text
        assert (await client.get("/api/voice-demo/config", headers={"Origin": "https://evil.example"})).status_code == 403
        response = await client.post("/api/voice-demo/lookup", json={"revision": 2, "delay_ms": 0})
        assert response.json()["synthetic_fixture"] is True
        assert response.json()["revision"] == 2


def test_live_uses_client_delegation_not_realtime_or_native_decision_triggers():
    for baseline in (True, False):
        config = live_config(baseline)
        assert config["delegation"] == {"type": "client"}
        assert "triggers" not in config  # ADK decisions are deliberately app-owned in this demo.
    assert live_config(True)["instructions"] != live_config(False)["instructions"]


class TestAgentModel(BaseLlm):
    __test__ = False
    model: str = "offline-agent-test"
    async def generate_content_async(self, llm_request, stream=False):
        assert "frustrating" in str(llm_request.contents)
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text='{"behaviour":"empathy"}')]))


@pytest.mark.asyncio
async def test_baseline_executes_actual_adk_agent_then_function_route():
    result = await evaluate(Snapshot(transcript="This is frustrating"), "agent", "gemini", baseline_model=TestAgentModel())
    nodes = [step["node"] for step in result["trace"]]
    assert result["behaviour"] == "empathy"
    assert "voice_behaviour_agent" in nodes
    assert "validate_agent_label_and_route" in nodes
    assert "classifier_voice_behaviour" not in nodes


@pytest.mark.asyncio
async def test_provider_failure_is_safe_json(app, monkeypatch):
    from . import api
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-secret")
    async def fail(*args, **kwargs):
        raise RuntimeError("private upstream detail test-only-secret")
    monkeypatch.setattr(api, "evaluate", fail)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)), base_url="http://localhost") as client:
        response = await client.post("/api/voice-demo/evaluate", json={"snapshot": {"transcript": "policy?"}})
        assert response.status_code == 502
        assert "No speech guidance" in response.json()["detail"]
        assert "test-only-secret" not in response.text


@pytest.mark.parametrize("upstream_status", [201, 403, 500])
@pytest.mark.asyncio
async def test_live_http_contract_and_non_json_errors(app, monkeypatch, upstream_status):
    from . import api
    import json
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-secret")
    def upstream(request):
        assert str(request.url) == "https://api.openai.com/v1/live/sessions"
        assert request.headers["Authorization"] == "Bearer test-only-secret"
        payload = json.loads(request.content)
        assert payload["transport"] == {"type": "webrtc", "sdp": "v=0\r\nexample"}
        assert payload["session"]["delegation"] == {"type": "client"}
        if upstream_status != 201:
            return httpx.Response(upstream_status, text="Internal Server Error")
        return httpx.Response(201, json={"session": {"id": "live_test", "private_field": "not-returned"},
                                         "transport": {"sdp": "answer"}})
    original_client = httpx.AsyncClient
    async with original_client(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)), base_url="http://localhost") as client:
        monkeypatch.setattr(api.httpx, "AsyncClient", lambda **kwargs: original_client(transport=httpx.MockTransport(upstream)))
        response = await client.post("/api/voice-demo/live/session", json={"sdp": "v=0\r\nexample"})
        if upstream_status == 201:
            assert response.status_code == 200
            assert response.json() == {"session": {"id": "live_test"}, "transport": {"type": "webrtc", "sdp": "answer"}}
        else:
            assert response.status_code == 502
            assert "OpenAI Live rejected" in response.json()["detail"]
        assert "test-only-secret" not in response.text
