"""Offline ADK/runtime/config contracts; no test double is exposed as a provider."""
import json
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from google.adk.integrations.typesafe import TypesafeClassifier
from google.adk.labs.classifiers import BaseClassifier, Binary, BinaryAnswer, Choice, ChoiceAnswer, ClassifierResponse, LlmClassifier
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import ValidationError

from . import api
from .core import ClassifierConfig, GeminiSettings, build_chain, config_from_serialized, make_classifier


class RecordingClassifier(BaseClassifier):
    model: str = "test-only"
    label: str = "accept"
    probability: float = .8
    seen: Any = None
    calls: int = 0
    async def classify(self, *, input, questions):
        self.calls += 1
        self.seen = input
        question = questions["route"]
        answer = BinaryAnswer(probability=self.probability) if isinstance(question, Binary) else ChoiceAnswer(
            choice=self.label, probabilities={label: float(label == self.label) for label in question.criteria})
        return ClassifierResponse(model_version="test-only", answers={"route": answer})


async def run(config, classifier, state=None):
    workflow = build_chain(config, classifier=classifier, node_only=True, test_input={"claim": "source backed"})
    sessions = InMemorySessionService()
    await sessions.create_session(app_name="simple_classifier", user_id="test", session_id="test", state=state or {})
    runner = Runner(app_name="simple_classifier", agent=workflow, session_service=sessions)
    records = []
    try:
        async for event in runner.run_async(user_id="test", session_id="test", new_message=types.Content(role="user", parts=[types.Part(text="test")])):
            records.append(event)
        session = await sessions.get_session(app_name="simple_classifier", user_id="test", session_id="test")
        return records, session.state
    finally:
        await runner.close()


@pytest.mark.parametrize("provider,model", [("jev", "jev-latest"), ("gemini", "gemini-3.5-flash"), ("openai", "gpt-6-luna")])
def test_graph_and_provider_factory(provider, model):
    config = ClassifierConfig(provider=provider, model=model)
    graph = build_chain(config)
    graph.graph.validate_graph()
    assert graph.name == "simple_classifier"
    adapter = make_classifier(config)
    assert adapter.model == model
    if provider == "jev":
        assert isinstance(adapter, TypesafeClassifier)
        assert adapter.max_attempts == 3
    elif provider == "gemini":
        assert isinstance(adapter, LlmClassifier)
        assert adapter.generate_content_config.temperature == 0
    else:
        from google.adk.integrations.openai import OpenAIDecisionsClassifier
        assert type(adapter) is OpenAIDecisionsClassifier


@pytest.mark.parametrize("changes", [
    {"provider": "openai", "model": "gpt-4o-mini"},
    {"provider": "openai", "model": "gpt-6-luna", "gemini": {"temperature": 1}},
    {"provider": "gemini", "model": "gemini-3.5-flash", "jev_max_attempts": 2},
    {"threshold": .8}, {"timeout_seconds": 0}, {"timeout_seconds": 121},
    {"api_key": "must-not-be-accepted"}, {"base_url": "http://localhost/private"},
    {"input_source": "state", "input_path": "__class__.__mro__[0]"},
    {"input_source": "state", "input_path": None},
    {"input_source": "node_input", "input_path": "ignored.mapping"},
    {"answer_key": "user:shared_state"},
    {"name": "prepare_classifier_input"}, {"name": "specialist_accept"}, {"answer_key": "selected_route"},
    {"question": {"type": "choice", "instructions": "choose", "criteria": {"bad-route": "bad", "valid": "good"}}},
])
def test_unsupported_config_rejected(changes):
    with pytest.raises(ValidationError):
        ClassifierConfig(**changes)


def test_gemini_settings_are_really_forwarded():
    adapter = make_classifier(ClassifierConfig(provider="gemini", model="gemini-3.5-flash",
        gemini=GeminiSettings(temperature=.3, top_p=.85, max_output_tokens=1024)))
    assert adapter.generate_content_config.max_output_tokens == 1024
    assert adapter.generate_content_config.top_p == .85


def test_full_chain_connects_start_directly_to_native_classifier():
    workflow = build_chain(ClassifierConfig())
    assert next(edge for edge in workflow.graph.edges if edge.from_node.name == "__START__").to_node.name == "intent_classifier"
    assert not any(node.name in {"prepare_classifier_input", "supply_classifier_test_fixture"} for node in workflow.graph.nodes)


@pytest.mark.asyncio
async def test_choice_answer_key_and_original_input_pass_through():
    config = ClassifierConfig(answer_key="quality_answer", question=Choice(instructions="Verify", criteria={"accept": "supported", "review": "uncertain"}))
    classifier = RecordingClassifier()
    events, state = await run(config, classifier)
    native = next(event for event in events if event.node_info and event.node_info.name == config.name)
    assert native.output == {"claim": "source backed"}
    assert native.actions.route == "accept"
    assert state["quality_answer"]["choice"] == "accept"
    assert classifier.calls == 1


@pytest.mark.parametrize("probability,expected", [(.79, False), (.8, True), (.99, True)])
@pytest.mark.asyncio
async def test_binary_threshold_and_bool_routes(probability, expected):
    config = ClassifierConfig(question=Binary(instructions="Is evidence sufficient?"), threshold=.8)
    events, state = await run(config, RecordingClassifier(probability=probability))
    assert state["selected_route"] is expected


@pytest.mark.asyncio
async def test_custom_state_mapping_is_rejected_not_silently_ignored():
    with pytest.raises(ValidationError):
        ClassifierConfig(input_source="state", input_path="tool_result.document", question=Binary(instructions="Ready?"))
    with pytest.raises(ValidationError):
        ClassifierConfig(input_path="tool_result.document")


@pytest.mark.asyncio
async def test_null_answer_key_is_supported():
    config = ClassifierConfig(answer_key=None, question=Binary(instructions="Ready?"))
    events, state = await run(config, RecordingClassifier())
    assert "department_decision" not in state
    assert next(event.output for event in reversed(events) if isinstance(event.output, dict) and event.output.get("native_classifier"))["answers"] == {}


@pytest.mark.asyncio
async def test_session_state_is_not_implicitly_classifier_input():
    classifier = RecordingClassifier()
    await run(ClassifierConfig(question=Binary(instructions="Ready?")), classifier, {"private_unrelated_state": "not classifier evidence"})
    assert classifier.seen == {"claim": "source backed"}
    assert "private_unrelated_state" not in classifier.seen


@pytest.fixture
def app():
    app = FastAPI()
    app.include_router(api.router)
    return app


@pytest.mark.asyncio
async def test_compile_preserves_every_setting_and_exposes_no_secret(app, monkeypatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "do-not-return-this")
    config = ClassifierConfig(provider="gemini", model="gemini-3.5-flash", question=Binary(instructions="Handoff ready?"),
        threshold=.85, gemini=GeminiSettings(temperature=.2), answer_key="handoff_ready")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)), base_url="http://localhost") as client:
        response = await client.post("/api/classifiers/graph", json=config.model_dump(mode="json"))
        assert response.status_code == 200, response.text
        node = next(node for node in response.json()["nodes"] if node["data"]["nodeType"] == "classifier")
        assert node["data"]["classifierConfig"] == config.model_dump(mode="json")
        assert {edge["label"] for edge in response.json()["edges"] if edge["source"] == node["id"]} == {"true", "false"}
        assert "do-not-return-this" not in response.text
        response = await client.get("/api/classifiers/providers")
        assert "do-not-return-this" not in response.text
        assert (await client.get("/api/classifiers/providers", headers={"Origin": "https://evil.example"})).status_code == 403


@pytest.mark.asyncio
async def test_missing_credentials_are_explicit(app, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)), base_url="http://localhost") as client:
        response = await client.post("/api/classifiers/test", json={"config": ClassifierConfig(provider="openai", model="gpt-6-luna").model_dump(mode="json"), "input": "test"})
        assert response.status_code == 503
        assert "No fallback" in response.json()["detail"]


@pytest.mark.asyncio
async def test_node_api_executes_saved_model_and_settings(app, monkeypatch):
    from . import core
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-only")
    fake = RecordingClassifier(label="transaction_query")
    monkeypatch.setattr(core, "make_classifier", lambda config: fake)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)), base_url="http://localhost") as client:
        response = await client.post("/api/classifiers/test", json={"config": ClassifierConfig().model_dump(mode="json"), "input": "Find duplicate charge"})
        assert response.status_code == 200, response.text
        assert response.json()["route"] == "transaction_query"
        assert fake.seen == "Find duplicate charge"
        assert fake.calls == 1


@pytest.mark.asyncio
async def test_chat_receives_actual_applied_config(monkeypatch):
    from custom_web_app import routes
    monkeypatch.setenv("GOOGLE_API_KEY", "test-only")
    seen = {}
    async def run_chat(**kwargs):
        seen.update(kwargs)
        return {"status": "complete", "answer": "test"}
    monkeypatch.setattr(routes, "run_agent_chat", run_chat)
    app = FastAPI()
    app.include_router(routes.router)
    config = ClassifierConfig(provider="gemini", model="gemini-3.5-flash")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)), base_url="http://localhost") as client:
        response = await client.post("/api/agents/simple_classifier/chat", json={"message": "Check my charges", "classifier_config": config.model_dump(mode="json")})
        assert response.status_code == 200
        from google.adk.cli.utils.graph_serialization import serialize_agent
        native = next(node for node in serialize_agent(seen["agent_override"])["graph"]["nodes"] if node.get("name") == config.name)
        assert native["classifier"]["model"] == "gemini-3.5-flash"
        response = await client.post("/api/agents/simple_router_baseline/chat", json={"message": "test", "classifier_config": config.model_dump(mode="json")})
        assert response.status_code == 422
