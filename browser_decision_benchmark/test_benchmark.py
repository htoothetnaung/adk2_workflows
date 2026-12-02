"""Offline safety and native graph tests. Doubles are test-only, not runtime modes."""
import asyncio
import json
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from google.adk.labs.classifiers import BaseClassifier, ChoiceAnswer, ClassifierResponse
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import Field, ValidationError

from . import api, service, store as store_module
from .browser import BrowserDriver, StaleObservation, permitted_url
from .config import BrowserAction, RunRequest, WorkflowConfig
from .metrics import BudgetExceeded, Ledger, PRICES, api_usage, summarize, token_cost
from .scenarios import CASES, grade
from .store import Store
from .workflow import Runtime, build_workflow


class TestBrowser:
    __test__ = False
    def __init__(self):
        self.visited = [CASES["python_json"].source_url]
        self.actions = []
        self.closed = False
        self.browser_ms = self.startup_ms = 0
    async def start(self, url):
        return await self.observe()
    async def observe(self):
        return {"observation_id": "current", "url": self.visited[0], "visible_text": "JSONDecodeError", "screenshot": "test.png"}
    async def execute(self, proposal):
        self.actions.append(proposal.model_dump())
        return await self.observe()
    async def close(self):
        self.closed = True


class Actor(BaseLlm):
    model: str = "test-only"
    action: str = "finish"
    stale: bool = False
    seen: list[Any] = Field(default_factory=list)
    async def generate_content_async(self, llm_request, stream=False):
        self.seen.append(llm_request)
        payload = BrowserAction(action=self.action, observation_id="old" if self.stale else "current", target_id=None,
            url="https://docs.python.org/3.13/library/json.html", text=None, direction=None,
            fields=[{"name": "exception_class", "value": "JSONDecodeError"}], citations=[CASES["python_json"].source_url])
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=payload.model_dump_json())]))


class Verifier(BaseClassifier):
    model: str = "test-only"
    routes: list[str] = Field(default_factory=lambda: ["incomplete", "complete"])
    seen: list[Any] = Field(default_factory=list)
    async def classify(self, *, input, questions):
        self.seen.append(input)
        route = self.routes[min(len(self.seen) - 1, len(self.routes) - 1)]
        return ClassifierResponse(answers={name: ChoiceAnswer(choice=route, probabilities={label: float(label == route) for label in question.criteria}) for name, question in questions.items()})


class VerifierAgentLlm(BaseLlm):
    model: str = "test-only"
    seen: list[Any] = Field(default_factory=list)
    async def generate_content_async(self, llm_request, stream=False):
        self.seen.append(llm_request)
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text='{"route":"complete"}')]))


async def native_trial(config, actor=None, verifier=None):
    actor, verifier = actor or Actor(), verifier or Verifier()
    rt = Runtime(case=CASES["python_json"], config=config, driver=TestBrowser())
    events = []
    graph = build_workflow(config, rt, actor_override=actor, classifier_override=verifier)
    await service._native_run(graph, events.append, 10)
    return rt, actor, verifier, events


@pytest.mark.asyncio
async def test_native_rejected_claim_repairs_and_routes_answer_without_oracle():
    rt, actor, verifier, events = await native_trial(WorkflowConfig())
    assert rt.status == "complete" and rt.rejections == 1
    assert len(actor.seen) == len(verifier.seen) == 2
    assert "JSONDecodeError" in str(actor.seen[0].contents), "Agent must receive graph input despite include_contents=none"
    assert "expected" not in json.dumps(verifier.seen[0])
    assert verifier.seen[0]["proposed_answer"]["action"] == "finish"
    assert any(e["route"] == "incomplete" for e in events)
    assert any(e["route"] == "complete" for e in events)


@pytest.mark.asyncio
async def test_agent_only_has_no_verifier_and_native_limits_stop_loop():
    rt, actor, verifier, events = await native_trial(WorkflowConfig(variant="agent_only"))
    assert rt.status == "complete" and not verifier.seen
    rt, actor, verifier, events = await native_trial(WorkflowConfig(max_actions=3), Actor(action="navigate"))
    assert rt.status == "action_limit" and len(rt.driver.actions) == 2
    assert not verifier.seen


@pytest.mark.asyncio
async def test_rejection_limit_and_stale_observation_fail_closed():
    rt, _, verifier, _ = await native_trial(WorkflowConfig(), verifier=Verifier(routes=["incomplete"]))
    assert rt.status == "verification_limit" and len(verifier.seen) == 2
    with pytest.raises(Exception, match="current browser observation"):
        await native_trial(WorkflowConfig(), Actor(stale=True))


def test_grader_requires_exact_fields_actual_visit_and_citation():
    case = CASES["python_json"]
    oracle = {"expected": {"exception_class": "JSONDecodeError"}, "required_url": case.source_url}
    fields = [{"name": "exception_class", "value": "json.JSONDecodeError"}]
    assert grade(case, oracle, fields, [case.source_url + "#json.loads"], [case.source_url])["success"]
    assert not grade(case, oracle, fields, [case.source_url], [case.start_url])["success"]
    assert not grade(case, oracle, fields, [], [case.source_url])["success"]


def test_budget_reservation_cache_accounting_and_missing_usage():
    ledger = Ledger(.001)
    call = ledger.begin(role="actor", model="openai/gpt-6-luna", input_upper_bound=1000, max_output=100)
    with pytest.raises(BudgetExceeded):
        ledger.begin(role="actor", model="openai/gpt-6-luna", input_upper_bound=100000, max_output=100)
    ledger.finish(call)
    assert call["estimated_usd"] is None and ledger.accounted > 0 and ledger.reserved == 0
    usage = api_usage({"input_tokens": 1000, "output_tokens": 10, "input_tokens_details": {"cached_tokens": 200, "cache_write_tokens": 100}})
    assert token_cost(usage, PRICES["decisions:gpt-6-luna"]) == pytest.approx((700*.10 + 200*.01 + 100*.125)/1e6)
    assert token_cost(None, PRICES["jev-latest"]) is None
    assert token_cost({"input_tokens": 1, "output_tokens": 0, "cached_tokens": 2}, PRICES["jev-latest"]) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("http_status", [200, 429])
async def test_native_openai_client_preserves_usage_hooks_and_disables_hidden_retries(monkeypatch, http_status):
    from google.adk.integrations.openai import OpenAIDecisionsClassifier
    from google.adk.labs.classifiers import Choice
    from openai import RateLimitError
    from types import SimpleNamespace
    from . import providers
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    seen = []
    def upstream(request):
        seen.append(request)
        if http_status == 429:
            return httpx.Response(429, json={"error": {"message": "test rate limit", "type": "rate_limit_error"}})
        return httpx.Response(200, json={"model": "resolved-decisions-version", "answers": [
            {"name": "route", "type": "choice", "choice": "complete", "probabilities": [
                {"value": "complete", "probability": .9}, {"value": "incomplete", "probability": .1}]}],
            "usage": {"input_tokens": 100, "output_tokens": 0,
                      "input_tokens_details": {"cached_tokens": 10, "cache_write_tokens": 0}}})
    original_client = httpx.AsyncClient
    monkeypatch.setattr(providers, "httpx", SimpleNamespace(AsyncClient=lambda **kwargs:
                        original_client(transport=httpx.MockTransport(upstream), **kwargs)))
    ledger, clients = Ledger(5), []
    adapter = providers.classifier(WorkflowConfig(variant="openai"), ledger, clients)
    assert type(adapter.delegate) is OpenAIDecisionsClassifier
    assert adapter.delegate.client.max_retries == 0
    try:
        if http_status == 429:
            with pytest.raises(RateLimitError):
                await adapter.classify(input="evidence", questions={"route": Choice(
                    instructions="Is the answer complete?", criteria={"complete": "Supported", "incomplete": "Missing"})})
        else:
            await adapter.classify(input="evidence", questions={"route": Choice(
                instructions="Is the answer complete?", criteria={"complete": "Supported", "incomplete": "Missing"})})
    finally:
        for client in clients:
            await client.aclose()
    assert len(seen) == 1 and ledger.calls[0]["http_status"] == http_status
    if http_status == 200:
        assert ledger.calls[0]["resolved_model"] == "resolved-decisions-version"
        assert ledger.calls[0]["usage"]["input_tokens"] == 100
        assert ledger.calls[0]["usage"]["cached_tokens"] == 10
        assert ledger.calls[0]["estimated_usd"] > 0
    else:
        assert ledger.calls[0]["status"] == "error"
        assert ledger.calls[0]["estimated_usd"] is None


@pytest.mark.parametrize("url", ["http://books.toscrape.com", "https://127.0.0.1/", "https://en.wikipedia.org.evil.test", "https://u:p@docs.python.org/", "https://docs.python.org:1234/"])
def test_browser_rejects_nonpublic_targets(url):
    assert not permitted_url(url)


@pytest.mark.asyncio
async def test_driver_rejects_stale_action_before_touching_page(tmp_path):
    driver = BrowserDriver(tmp_path)
    driver.observation = {"observation_id": "new"}
    action = BrowserAction(action="click", observation_id="old", target_id="c0", url=None, text=None, direction=None, fields=[], citations=[])
    with pytest.raises(StaleObservation):
        await driver.execute(action)


def test_summary_excludes_environment_failures_and_keeps_missing_cost_unknown():
    rows = [{"variant": "openai", "evidence_mode": "text", "status": "complete", "grade": {"success": True, "field_accuracy": 1}, "latency_ms": 10, "estimated_usd": None},
            {"variant": "openai", "evidence_mode": "text", "status": "environment_failure", "latency_ms": 0, "estimated_usd": 0}]
    result = summarize(rows)[0]
    assert result["attempts"] == 2 and result["graded_attempts"] == 1
    assert result["success_rate"] == 1 and result["estimated_usd"] is None
    assert result["success_95ci"][0] < 1


@pytest.mark.asyncio
async def test_api_validates_jev_images_and_exports_durable_observations(tmp_path, monkeypatch):
    store = Store(tmp_path)
    monkeypatch.setattr(store_module, "_store", store)
    rid = store.create({})
    store.event(rid, {"type": "observation", "observation": {"visible_text": "actual page evidence"}})
    store.status(rid, "complete", {"summary": []})
    app = FastAPI(); app.include_router(api.router)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 123)), base_url="http://test") as client:
        invalid = await client.post("/api/browser-benchmark/graph", json={"variant": "jev", "evidence_mode": "vision"})
        assert invalid.status_code == 422
        response = await client.get(f"/api/browser-benchmark/runs/{rid}/report.json")
        assert response.status_code == 200 and response.json()["events"][1]["observation"]["visible_text"] == "actual page evidence"
        csv_response = await client.get(f"/api/browser-benchmark/runs/{rid}/report.csv")
        assert csv_response.status_code == 200 and "estimated_usd" in csv_response.text
        bad = await client.get(f"/api/browser-benchmark/artifacts/{rid}/bad/bad.png")
        assert bad.status_code == 404


def test_store_recovers_interrupted_jobs_and_replay_preserves_shared_input(tmp_path):
    store = Store(tmp_path)
    rid = store.create({})
    store.recover()
    assert store.get(rid)["status"] == "interrupted"
    with pytest.raises(ValidationError):
        RunRequest(evidence_mode="vision", variants=["jev"])


@pytest.mark.parametrize("variant", ["agent_only", "llm_verifier", "openai", "gemini", "jev"])
def test_canvas_graph_is_the_selected_native_variant(variant):
    graph = api.graph_for(WorkflowConfig(variant=variant))
    names = [node["id"].split(":")[-1] for node in graph["nodes"]]
    assert ("browser_completion_check" in names) == (variant in {"openai", "gemini", "jev"})
    assert ("llm_completion_verifier" in names) == (variant == "llm_verifier")
    assert any(edge["source"].endswith(":execute_and_observe") and edge["target"].endswith(":browser_action_budget") for edge in graph["edges"])
    if variant == "gemini":
        node = next(node for node in graph["nodes"] if node["id"].endswith(":browser_completion_check"))
        assert node["data"]["classifierConfig"]["model"] == WorkflowConfig().gemini_model


def test_replay_canvas_matches_actual_verifier_only_execution():
    graph = api.graph_for(WorkflowConfig(variant="gemini", execution_scope="replay"))
    names = [node["id"].split(":")[-1] for node in graph["nodes"]]
    assert "captured_public_evidence" in names and "browser_completion_check" in names
    assert "browser_step_agent" not in names and "execute_and_observe" not in names
    assert {"replay_complete", "replay_incomplete", "replay_blocked"}.issubset(names)


@pytest.mark.asyncio
async def test_cancel_during_browser_start_closes_context_and_persists_partial_trial(tmp_path, monkeypatch):
    started = asyncio.Event()
    driver = TestBrowser()
    async def slow_start(url):
        started.set()
        await asyncio.Event().wait()
    driver.start = slow_start
    monkeypatch.setattr(service, "BrowserDriver", lambda *args: driver)
    store = Store(tmp_path)
    rid = store.create({})
    case = CASES["python_json"]
    task = asyncio.create_task(service.run_trial(store, rid, case, "agent_only", RunRequest(), Ledger(1),
        {"expected": {"exception_class": "JSONDecodeError"}, "required_url": case.source_url}))
    await asyncio.wait_for(started.wait(), 3)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert driver.closed
    assert store.get(rid)["trials"][0]["status"] == "cancelled"


@pytest.mark.asyncio
async def test_replay_all_classifiers_receive_identical_capture_without_images(tmp_path, monkeypatch):
    store = Store(tmp_path)
    rid = store.create({})
    verifiers = []
    def factory(*args):
        verifier = Verifier(routes=["incomplete"])
        verifiers.append(verifier)
        return verifier
    monkeypatch.setattr(service, "classifier", factory)
    evidence = {"observation": {"visible_text": "captured original text"}, "proposed_answer": None}
    item = {"evidence": evidence, "gold_route": "incomplete", "case_id": "python_json", "source_run": rid,
            "source_trial": rid, "screenshot": "none.png", "hash": "shared-hash", "provenance": "actual_initial_page_no_answer"}
    for variant in ["openai", "gemini", "jev"]:
        result = await service.replay_trial(store, rid, item, variant, RunRequest(), Ledger(1))
        assert result["grade"]["success"]
    assert all(verifier.seen == [evidence] for verifier in verifiers)


@pytest.mark.asyncio
async def test_tiny_budget_stops_before_endpoint_call_and_closes_browser(tmp_path, monkeypatch):
    driver = TestBrowser()
    monkeypatch.setattr(service, "BrowserDriver", lambda *args: driver)
    store = Store(tmp_path); rid = store.create({})
    case = CASES["python_json"]
    result = await service.run_trial(store, rid, case, "agent_only", RunRequest(), Ledger(.0000001),
        {"expected": {"exception_class": "JSONDecodeError"}, "required_url": case.source_url})
    assert result["status"] == "budget_exhausted" and result["calls"] == []
    assert driver.closed


@pytest.mark.asyncio
async def test_openai_litellm_usage_hook_preserves_cache_details_without_changing_adk_response(monkeypatch):
    from google.adk.models.lite_llm import LiteLLMClient
    from google.adk.models.llm_request import LlmRequest
    from litellm import ModelResponse
    from .providers import actor_model
    sent = []
    async def transport(self, *args, **kwargs):
        sent.append(kwargs)
        return ModelResponse(model="gpt-6-luna", choices=[{"message": {"role": "assistant", "content": "done"}, "finish_reason": "stop", "index": 0}],
            usage={"prompt_tokens": 1000, "completion_tokens": 5, "total_tokens": 1005,
                   "prompt_tokens_details": {"cached_tokens": 100, "cache_write_tokens": 200}})
    monkeypatch.setattr(LiteLLMClient, "acompletion", transport)
    ledger = Ledger(1)
    llm = actor_model(ledger)
    request = LlmRequest(model="openai/gpt-6-luna", contents=[types.Content(role="user", parts=[types.Part(text="public evidence")])], config=types.GenerateContentConfig(max_output_tokens=10))
    responses = [response async for response in llm.generate_content_async(request)]
    assert responses[-1].content.parts[0].text == "done"
    assert sent[0]["reasoning_effort"] == "none" and sent[0]["num_retries"] == 0
    assert ledger.calls[0]["usage"]["cache_write_tokens"] == 200
    assert ledger.calls[0]["usage"]["cached_tokens"] == 100
    assert ledger.calls[0]["resolved_model"] == "gpt-6-luna"


@pytest.mark.asyncio
async def test_actor_auth_failure_stops_repeated_schedule_before_other_trials(tmp_path, monkeypatch):
    store = Store(tmp_path)
    monkeypatch.setattr(store_module, "_store", store)
    request = RunRequest(mode="benchmark", case_ids=list(CASES), variants=["agent_only", "openai"], repetitions=3)
    rid = store.create(request.model_dump())
    count = 0
    async def oracle(case):
        return {}
    async def fail_trial(store, rid, case, variant, request, ledger, oracle):
        nonlocal count
        count += 1
        record = {"id": str(count), "case_id": case.id, "variant": variant, "status": "provider_failure", "evidence_mode": "text",
                  "latency_ms": 1, "estimated_usd": None,
                  "calls": [{"role": "actor", "error_type": "AuthenticationError", "estimated_usd": None}]}
        store.trial(rid, record)
        return record
    monkeypatch.setattr(service, "source_oracle", oracle)
    monkeypatch.setattr(service, "run_trial", fail_trial)
    await service.execute_run(rid, request)
    assert count == 1 and store.get(rid)["status"] == "failed"


@pytest.mark.asyncio
async def test_ordinary_verifier_agent_gets_completion_evidence_and_native_schema_route():
    config = WorkflowConfig(variant="llm_verifier")
    verifier = VerifierAgentLlm()
    rt = Runtime(case=CASES["python_json"], config=config, driver=TestBrowser())
    workflow = build_workflow(config, rt, actor_override=Actor(), verifier_override=verifier)
    events = []
    await service._native_run(workflow, events.append, 10)
    assert rt.status == "complete"
    assert "JSONDecodeError" in str(verifier.seen[0].contents)
    assert "proposed_answer" in str(verifier.seen[0].contents)
    assert any(e["node"] == "route_llm_judgment" and e["route"] == "complete" for e in events)


@pytest.mark.asyncio
async def test_unavailable_sources_do_not_schedule_models_or_fake_accuracy(tmp_path, monkeypatch):
    from .scenarios import SourceUnavailable
    store = Store(tmp_path)
    monkeypatch.setattr(store_module, "_store", store)
    request = RunRequest(variants=["agent_only", "openai"])
    rid = store.create(request.model_dump())
    async def unavailable(case):
        raise SourceUnavailable("Source changed / unavailable")
    async def must_not_run(*args):
        pytest.fail("No inference may be scheduled against an unavailable source")
    monkeypatch.setattr(service, "source_oracle", unavailable)
    monkeypatch.setattr(service, "run_trial", must_not_run)
    await service.execute_run(rid, request)
    result = store.get(rid)
    assert all(row["status"] == "environment_failure" for row in result["trials"])
    assert all(row["success_rate"] is None for row in result["report"]["summary"])


@pytest.mark.asyncio
async def test_sse_reconnect_skips_already_delivered_events(tmp_path, monkeypatch):
    store = Store(tmp_path)
    monkeypatch.setattr(store_module, "_store", store)
    rid = store.create({})
    seq = store.event(rid, {"type": "marker", "message": "already delivered"})
    store.status(rid, "interrupted")
    app = FastAPI(); app.include_router(api.router)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 123)), base_url="http://test") as client:
        result = await client.get(f"/api/browser-benchmark/runs/{rid}/events", headers={"Last-Event-ID": str(seq)})
    assert "already delivered" not in result.text
    assert "interrupted" in result.text and "event: done" in result.text
