"""Safety checks for the isolated, authenticated standup draft workflow."""
import asyncio
import pytest
from pydantic import ValidationError
from google.adk.labs.classifiers import BaseClassifier, ChoiceAnswer, ClassifierResponse
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from .config import WorkflowConfig
from .standup import (PENDING, StandupBrowser, StandupBrowserError, StandupDraftRequest, StandupRunResult,
                      StandupBrowserAction, StandupRuntime, build_standup_workflow, confirm_standup_save,
                      permitted_standup_url, start_standup_draft, standup_graph)


@pytest.mark.parametrize("url,allowed", [
    ("https://board.brillar.ai/projects/cml7jczhw0001f1zlcmpt1z7k/standup", True),
    ("https://board.brillar.ai/projects/other/standup", False),
    ("https://board.brillar.ai/projects/cml7jczhw0001f1zlcmpt1z7k/backlog", False),
    ("https://evil.test/projects/cml7jczhw0001f1zlcmpt1z7k/standup", False),
    ("http://board.brillar.ai/projects/cml7jczhw0001f1zlcmpt1z7k/standup", False),
    ("https://user:pass@board.brillar.ai/projects/cml7jczhw0001f1zlcmpt1z7k/standup", False),
])
def test_standup_target_scope(url, allowed):
    assert permitted_standup_url(url) is allowed


def test_request_requires_tasks_but_leaves_optional_fields_blank_when_omitted():
    with pytest.raises(ValidationError):
        StandupDraftRequest(tasks=[], provider_consent=True)
    request = StandupDraftRequest(tasks=[" task one ", "task two"], notes="  ", blockers=None, provider_consent=True)
    assert request.tasks == ["task one", "task two"]
    assert request.notes is None and request.blockers is None
    explicit = StandupDraftRequest(tasks=["task"], notes=" progress ", blockers="None", provider_consent=True)
    assert explicit.notes == "progress" and explicit.blockers == "None"


def test_actor_schema_has_only_closed_objects_for_openai_structured_output():
    from google.adk.models.lite_llm import _to_litellm_response_format

    schema = _to_litellm_response_format(StandupBrowserAction, "openai/gpt-6-luna")["json_schema"]["schema"]

    def check(value):
        if isinstance(value, dict):
            if value.get("type") == "object":
                assert value.get("additionalProperties") is False
                assert set(value.get("required", [])) == set(value.get("properties", {}))
            for nested in value.values():
                check(nested)
        elif isinstance(value, list):
            for nested in value:
                check(nested)

    check(schema)


def test_native_standup_graph_has_classifier_gate_and_no_save_node():
    config = WorkflowConfig(variant="jev")
    graph = standup_graph(config)
    names = [node["data"].get("displayLabel", "") for node in graph["nodes"]]
    edges = graph["edges"]
    assert "standup draft review" in names
    assert "await human review" in names
    assert "stop without submission" in names
    assert not any("save" in name.lower() for name in names)
    assert any(edge["source"].endswith(":standup_draft_review") and "ready_for_review" in str(edge) for edge in edges)


@pytest.mark.asyncio
async def test_provider_consent_and_credentials_required_before_browser(monkeypatch):
    request = StandupDraftRequest(tasks=["task"], notes="progress", blockers="None", provider_consent=False)
    monkeypatch.setenv("BRILLAR_BOARD_EMAIL", "someone@example.test")
    monkeypatch.setenv("BRILLAR_BOARD_PASSWORD", "not-a-real-secret")
    with pytest.raises(ValueError, match="Confirm that the standup task"):
        await start_standup_draft(request)

    request = request.model_copy(update={"provider_consent": True})
    monkeypatch.delenv("BRILLAR_BOARD_EMAIL")
    monkeypatch.delenv("BRILLAR_BOARD_PASSWORD")
    with pytest.raises(ValueError, match="Set BRILLAR_BOARD_EMAIL"):
        await start_standup_draft(request)


@pytest.mark.asyncio
async def test_save_confirmation_refuses_unverified_draft(monkeypatch):
    class Driver:
        saved = False
        async def save_standup(self):
            self.saved = True
        async def close(self):
            pass
    driver = Driver()
    sid = "test-session"
    PENDING[sid] = type("Pending", (), {"driver": driver, "result": StandupRunResult(
        session_id=sid, status="blocked", message="not ready"), "expires_at": 9999999999, "cleanup_task": None})()
    try:
        with pytest.raises(ValueError, match="did not pass"):
            await confirm_standup_save(sid)
        assert not driver.saved
    finally:
        PENDING.pop(sid, None)


def test_build_all_supported_classifier_graph_variants():
    for provider in ("openai", "gemini", "jev"):
        graph = standup_graph(WorkflowConfig(variant=provider))
        assert graph["browserConfig"]["variant"] == provider
    with pytest.raises(ValueError, match="support OpenAI Decisions"):
        build_standup_workflow(WorkflowConfig(variant="agent_only"), None)


class DraftActor(BaseLlm):
    model: str = "test-only"
    async def generate_content_async(self, llm_request, stream=False):
        action = StandupBrowserAction(action="finish", observation_id="obs-1", fields=[
            {"name": "tasks", "value": "Prepare demo"}, {"name": "notes", "value": "Built workflow"},
            {"name": "blockers", "value": "None"}], citations=[])
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=action.model_dump_json())]))


class DraftVerifier(BaseClassifier):
    model: str = "test-only"
    async def classify(self, *, input, questions):
        question = next(iter(questions.values()))
        route = "ready_for_review"
        return ClassifierResponse(answers={"route": ChoiceAnswer(
            choice=route, probabilities={label: float(label == route) for label in question.criteria})})


class DraftDriver:
    actions = []
    async def start(self):
        return {"observation_id": "obs-1", "url": "https://board.brillar.ai/projects/cml7jczhw0001f1zlcmpt1z7k/standup",
                "title": "Standup", "visible_text": "Notes Blockers existing linked research A-47", "controls": []}
    async def execute(self, proposal):
        raise AssertionError("The test Agent should finish without needing a browser mutation")
    async def close(self):
        pass
    async def screenshot_data_url(self):
        return "data:image/png;base64,dGVzdA=="


@pytest.mark.asyncio
async def test_standup_workflow_runs_native_adk_classifier_gate_without_save():
    from .service import _native_run
    request = StandupDraftRequest(tasks=["Prepare demo"], notes="Built workflow", blockers="None", provider_consent=True)
    events = []
    runtime = StandupRuntime(request=request, driver=DraftDriver(), emit=events.append)
    graph = build_standup_workflow(WorkflowConfig(variant="jev"), runtime,
        actor_override=DraftActor(), classifier_override=DraftVerifier())
    await _native_run(graph, events.append, timeout=10)
    assert runtime.status == "ready_for_review"
    assert runtime.route == "ready_for_review"
    assert runtime.answer_key["choice"] == "ready_for_review"
    assert not any(event.get("node") == "save_standup" for event in events)


@pytest.mark.asyncio
async def test_native_graph_passes_typed_action_input_to_browser_executor():
    from .service import _native_run

    class EditingActor(BaseLlm):
        model: str = "test-only"
        calls: int = 0

        async def generate_content_async(self, llm_request, stream=False):
            self.calls += 1
            proposal = (StandupBrowserAction(action="type", observation_id="obs-1", target_id="c0", text="Prepare demo")
                        if self.calls == 1 else StandupBrowserAction(action="finish", observation_id="obs-2"))
            yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=proposal.model_dump_json())]))

    class EditingDriver(DraftDriver):
        edited = False

        async def execute(self, proposal):
            assert isinstance(proposal, StandupBrowserAction)
            assert proposal.action == "type" and proposal.text == "Prepare demo"
            self.edited = True
            observation = await self.start()
            return {**observation, "observation_id": "obs-2"}

    driver, actor = EditingDriver(), EditingActor()
    events = []
    runtime = StandupRuntime(request=StandupDraftRequest(tasks=["Prepare demo"]), driver=driver, emit=events.append)
    workflow = build_standup_workflow(WorkflowConfig(variant="jev"), runtime,
        actor_override=actor, classifier_override=DraftVerifier())
    await _native_run(workflow, events.append, timeout=10)
    assert driver.edited and actor.calls == 2 and runtime.status == "ready_for_review"


@pytest.mark.asyncio
@pytest.mark.parametrize("stale", [False, True])
async def test_rejected_action_feedback_reaches_agent_without_failing_graph(stale):
    from .service import _native_run

    class RecoveringActor(BaseLlm):
        model: str = "test-only"
        calls: int = 0
        saw_tool_feedback: bool = False

        async def generate_content_async(self, llm_request, stream=False):
            self.calls += 1
            self.saw_tool_feedback |= any("last_tool_error" in (part.text or "")
                for content in llm_request.contents for part in content.parts or [])
            proposal = (StandupBrowserAction(action="type", observation_id="old" if stale else "obs-1", target_id="missing", text="Prepare demo")
                if self.calls == 1 else StandupBrowserAction(action="blocked", observation_id="obs-1", text="Task control unavailable."))
            yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=proposal.model_dump_json())]))

    class RejectingDriver(DraftDriver):
        async def execute(self, proposal):
            raise ValueError("The proposed control was not in the latest page observation.")

        async def observe(self):
            return await self.start()

    actor, events = RecoveringActor(), []
    runtime = StandupRuntime(request=StandupDraftRequest(tasks=["Prepare demo"]), driver=RejectingDriver(), emit=events.append)
    workflow = build_standup_workflow(WorkflowConfig(variant="jev"), runtime,
        actor_override=actor, classifier_override=DraftVerifier())
    await _native_run(workflow, events.append, timeout=10)
    assert actor.saw_tool_feedback and actor.calls == 2
    assert runtime.status == "blocked" and runtime.actions == 2


@pytest.mark.asyncio
async def test_rejected_claims_feed_back_native_answer_and_stop_after_two():
    from .service import _native_run

    class RepeatingActor(DraftActor):
        saw_review_feedback: bool = False

        async def generate_content_async(self, llm_request, stream=False):
            self.saw_review_feedback |= any(
                "review_feedback" in (part.text or "")
                for content in llm_request.contents for part in content.parts or []
            )
            async for response in super().generate_content_async(llm_request, stream):
                yield response

    class RejectingVerifier(BaseClassifier):
        model: str = "test-only"
        calls: int = 0

        async def classify(self, *, input, questions):
            self.calls += 1
            question = next(iter(questions.values()))
            return ClassifierResponse(answers={"route": ChoiceAnswer(
                choice="needs_changes", probabilities={key: float(key == "needs_changes") for key in question.criteria})})

    actor, verifier = RepeatingActor(), RejectingVerifier()
    events = []
    runtime = StandupRuntime(request=StandupDraftRequest(tasks=["Prepare demo"]), driver=DraftDriver(), emit=events.append)
    workflow = build_standup_workflow(WorkflowConfig(variant="jev"), runtime,
        actor_override=actor, classifier_override=verifier)
    await _native_run(workflow, events.append, timeout=10)
    assert verifier.calls == 2 and runtime.review_rejections == 2
    assert runtime.status == "review_limit" and runtime.route == "needs_changes"
    assert runtime.answer_key["choice"] == "needs_changes" and actor.saw_review_feedback


@pytest.mark.asyncio
async def test_standup_api_reports_only_credential_presence_and_compiles_selected_graph(monkeypatch):
    import httpx
    from fastapi import FastAPI
    from .api import router
    monkeypatch.setenv("BRILLAR_BOARD_EMAIL", "private@example.test")
    monkeypatch.setenv("BRILLAR_BOARD_PASSWORD", "private-value")
    monkeypatch.setenv("OPENAI_API_KEY", "openai-private-value")
    app = FastAPI(); app.include_router(router)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 123)), base_url="http://test") as client:
        status = await client.get("/api/browser-benchmark/standup-draft/status")
        graph = await client.post("/api/browser-benchmark/standup-draft/graph", json={"variant": "openai"})
    assert status.status_code == 200 and status.json()["credentials_ready"]
    assert "private-value" not in status.text and "openai-private-value" not in status.text
    assert graph.status_code == 200
    assert graph.json()["browserConfig"]["variant"] == "openai"


@pytest.mark.asyncio
async def test_sign_in_waits_for_delayed_client_redirect():
    """A successful login taking longer than 300 ms must not be rejected."""
    playwright = pytest.importorskip("playwright.async_api")
    async with playwright.async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        try:
            page = await browser.new_page()

            async def board(route):
                if route.request.url.endswith("/login"):
                    await route.fulfill(content_type="text/html", body="""
                        <form onsubmit="event.preventDefault()">
                          <input type="email"><input type="password">
                          <button>Sign in</button>
                        </form>
                        <script async src="/login-client.js"></script>
                    """)
                elif route.request.url.endswith("/login-client.js"):
                    await asyncio.sleep(0.8)
                    await route.fulfill(content_type="application/javascript", body="""
                        document.querySelector('form').addEventListener('submit', () => {
                          setTimeout(() => location.href='/my-projects', 800);
                        });
                    """)
                else:
                    await route.fulfill(content_type="text/html", body="<main>Projects</main>")

            await page.route("https://board.brillar.ai/**", board)
            await page.goto("https://board.brillar.ai/login", wait_until="domcontentloaded")
            driver = StandupBrowser(lambda event: None)
            driver.page = page
            await driver._login_if_needed("person@example.test", "test-only")
            assert page.url == "https://board.brillar.ai/my-projects"
        finally:
            await browser.close()


@pytest.mark.asyncio
async def test_agent_can_add_unsaved_task_row_but_cannot_click_save():
    playwright = pytest.importorskip("playwright.async_api")
    async with playwright.async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.route("https://board.brillar.ai/**", lambda route: route.fulfill(
                content_type="text/html", body="""
                  <button type="button" onclick="setTimeout(() => {const field=document.createElement('textarea');field.placeholder='What will you work on today?';document.querySelector('main').append(field)}, 600)">+ Add task</button>
                  <button type="button">Save standup</button><main></main>
                """))
            await page.goto("https://board.brillar.ai/projects/cml7jczhw0001f1zlcmpt1z7k/standup")
            driver = StandupBrowser(lambda event: None)
            driver.page = page
            observation = await driver.observe()
            add = next(item for item in observation["controls"] if item["name"] == "+ Add task")
            observation = await driver.execute(StandupBrowserAction(
                action="click", observation_id=observation["observation_id"], target_id=add["id"]))
            assert await page.locator("textarea").count() == 1
            save = next(item for item in observation["controls"] if item["name"] == "Save standup")
            with pytest.raises(ValueError, match="Save/submit"):
                await driver.execute(StandupBrowserAction(
                    action="click", observation_id=observation["observation_id"], target_id=save["id"]))
            assert not driver.save_armed and driver._writes == 0
        finally:
            await browser.close()


@pytest.mark.asyncio
async def test_expected_browser_failure_has_actionable_api_message(monkeypatch):
    import httpx
    from fastapi import FastAPI
    from . import api

    async def fail(request):
        raise StandupBrowserError("Board sign-in: the email/password form did not become ready.")

    monkeypatch.setattr(api, "start_standup_draft", fail)
    app = FastAPI()
    app.include_router(api.router)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 123)), base_url="http://test") as client:
        response = await client.post("/api/browser-benchmark/standup-draft", json={
            "tasks": ["Prepare demo"], "provider_consent": True,
        })
    assert response.status_code == 502
    assert response.json()["detail"] == "Board sign-in: the email/password form did not become ready. Nothing was submitted."


@pytest.mark.asyncio
async def test_native_adk_preserves_safe_browser_error_and_closes_context(monkeypatch):
    from . import standup

    class UnavailableBoard:
        closed = False

        async def start(self):
            raise StandupBrowserError("Project navigation: the standup page is unavailable.")

        async def close(self):
            self.closed = True

    driver = UnavailableBoard()
    monkeypatch.setenv("BRILLAR_BOARD_EMAIL", "person@example.test")
    monkeypatch.setenv("BRILLAR_BOARD_PASSWORD", "test-only")
    monkeypatch.setattr(standup, "StandupBrowser", lambda emit: driver)
    monkeypatch.setattr(standup, "actor_model", lambda ledger: DraftActor())
    monkeypatch.setattr(standup, "classifier", lambda config: DraftVerifier())
    with pytest.raises(StandupBrowserError, match="Project navigation"):
        await start_standup_draft(StandupDraftRequest(tasks=["Prepare demo"], provider_consent=True))
    assert driver.closed
