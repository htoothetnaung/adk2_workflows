"""Offline tests execute the real ADK graph; no demo mock mode is exposed."""

import json
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from google.adk.labs.classifiers import (
    BaseClassifier,
    Binary,
    BinaryAnswer,
    Choice,
    ChoiceAnswer,
    ClassifierResponse,
    Score,
    ScoreAnswer,
)
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import Field

from custom_web_app.routes import router as shared_router

from . import service
from .api import graph_for, router
from .catalog import (
    CAPABILITY_QUESTIONS,
    CASES,
    CUSTOMER_TONE_QUESTION,
    MOCK_POLICY_DOCUMENT,
    POLICY_DOCUMENT_PATH,
    REGRESSION_QUESTIONS,
)
from .config import ProblemConfig, default_config
from .service import run_problem


class TestClassifier(BaseClassifier):
    __test__ = False
    model: str = "test-only"
    probabilities: list[float] = Field(default_factory=lambda: [0.95])
    scores: list[float] = Field(default_factory=lambda: [0.0])
    selected: str = "ready"
    choices: dict[str, str] = Field(default_factory=dict)
    inputs: list[Any] = Field(default_factory=list)
    question_batches: list[list[str]] = Field(default_factory=list)

    async def classify(self, *, input, questions):
        self.inputs.append(input)
        self.question_batches.append(list(questions))
        answers = {}
        for key, question in questions.items():
            if isinstance(question, Binary):
                answers[key] = BinaryAnswer(
                    probability=self.probabilities[
                        min(len(self.inputs) - 1, len(self.probabilities) - 1)
                    ]
                )
            elif isinstance(question, Choice):
                selected = self.choices.get(key, self.selected)
                answers[key] = ChoiceAnswer(
                    choice=selected,
                    probabilities={label: float(label == selected) for label in question.criteria},
                )
            else:
                assert isinstance(question, Score)
                score = self.scores[min(len(self.inputs) - 1, len(self.scores) - 1)]
                chosen_level = min(len(question.criteria) - 1, max(0, int(score + 0.5)))
                answers[key] = ScoreAnswer(
                    score=score,
                    probabilities={
                        index: float(index == chosen_level)
                        for index in range(len(question.criteria))
                    },
                )
        return ClassifierResponse(answers=answers)


class TestWorker(BaseLlm):
    __test__ = False
    model: str = "gemini-test-only"
    seen: list[str] = Field(default_factory=list)

    async def generate_content_async(self, llm_request, stream=False):
        self.seen.append(
            json.dumps([part.model_dump(mode="json") for part in llm_request.contents])
        )
        yield LlmResponse(
            content=types.Content(
                role="model", parts=[types.Part(text="Test-only worker response.")]
            )
        )


@pytest.mark.parametrize(
    "pattern", [pattern for pattern in CASES if pattern != "customer_tone_score"]
)
@pytest.mark.parametrize("provider", ["openai", "gemini", "jev"])
def test_native_serialized_graph_for_every_provider(pattern, provider):
    config = default_config(pattern).model_copy(update={"provider": provider})
    graph = graph_for(config)
    assert graph["agentName"] == f"problem_{pattern}"
    assert graph["problemConfig"] == config.model_dump(mode="json")
    assert len(graph["edges"]) >= 4
    gates = [n for n in graph["nodes"] if n["data"].get("nodeType") == "classifier"]
    assert len(gates) == (
        0
        if pattern in {"regression", "customer_tone_score", "capability_dispatch"}
        else 2
        if pattern == "evidence"
        else 1
    )
    assert all(gate["data"]["classifierConfig"]["provider"] == provider for gate in gates)
    calls = [
        node["data"]["classifierCall"]
        for node in graph["nodes"]
        if node["data"].get("classifierCall")
    ]
    expected_questions = {
        "regression": REGRESSION_QUESTIONS,
        "capability_dispatch": CAPABILITY_QUESTIONS,
    }.get(pattern)
    assert len(calls) == (1 if expected_questions is not None else 0)
    if expected_questions is not None:
        assert calls[0]["method"] == "BaseClassifier.classify()"
        assert [item["name"] for item in calls[0]["questions"]] == [
            item["name"] for item in expected_questions
        ]
        assert all(item["type"] == "Choice" for item in calls[0]["questions"])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "probability,branch",
    [(0.95, "explain_evidence_based_next_steps"), (0.05, "request_missing_investigation")],
)
async def test_opinionated_native_binary_routes(probability, branch):
    result = await run_problem(
        default_config(),
        classifier=TestClassifier(probabilities=[probability]),
        agent_model=TestWorker(),
    )
    assert result["status"] == "complete", result
    assert branch in json.dumps(result["trace"])
    assert result["problemResult"]["metrics"]["generative_agent_steps_started"] == 1
    call = result["problemResult"]["calls"][0]
    assert "I was charged twice. What happens next?" in call["input"]
    question = call["questions"][call["question_names"][0]]["instructions"]
    assert "full policy document" in question
    assert "matching posted/settled entries by merchant, amount, and currency" in question
    assert "Do not infer missing policy text" in question
    assert POLICY_DOCUMENT_PATH.name == "policy.txt"
    assert len(MOCK_POLICY_DOCUMENT) >= 8_000
    assert "30 calendar days" in call["input"]
    assert "deliberately included as unrelated context" in call["input"]
    assert result["problemResult"]["metrics"]["work"]["policy_document_characters"] == len(
        MOCK_POLICY_DOCUMENT
    )
    assert result["problemResult"]["metrics"]["work"]["classifier_state_characters"] == len(
        call["input"]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("case_id", "probability", "expected_branch", "policy_supplied"),
    [
        ("ready", 0.95, "explain_evidence_based_next_steps", True),
        ("pending", 0.05, "request_missing_investigation", True),
        ("wrong_scope", 0.05, "request_missing_investigation", True),
        ("missing", 0.05, "request_missing_investigation", False),
    ],
)
async def test_opinionated_policy_scenario_matrix(
    case_id, probability, expected_branch, policy_supplied
):
    """Exercise pass/fail routes and confirm each gets its actual evidence.

    TestClassifier supplies the answer so this is a graph/evidence regression
    test, not a claim that any live provider judged the policy correctly.
    """
    classifier, worker = TestClassifier(probabilities=[probability]), TestWorker()
    result = await run_problem(
        ProblemConfig(pattern="opinionated", case_id=case_id),
        classifier=classifier,
        agent_model=worker,
    )

    assert result["status"] == "complete", result
    assert expected_branch in json.dumps(result["trace"])
    assert len(classifier.inputs) == 1
    # ClassifierNode gives its internal single routed question the ID `route`;
    # `investigation_standard` is the separate session-state answer_key.
    assert classifier.question_batches == [["route"]]
    actual_input = result["problemResult"]["calls"][0]["input"]
    evidence = CASES["opinionated"][case_id]
    if isinstance(actual_input, str):
        actual_input = json.loads(actual_input)

    # The exact user/evidence/policy state is the classifier input. The
    # expected judgment is UI/reference metadata and must not leak into it.
    assert actual_input["request"] == evidence["request"]
    assert actual_input["transaction_observation"] == evidence["transaction_observation"]
    assert "expected_judgment" not in json.dumps(actual_input)
    if policy_supplied:
        assert actual_input["applicable_policy"] == MOCK_POLICY_DOCUMENT
        worker_content = json.loads(worker.seen[0])
        worker_input = next(part["text"] for part in worker_content[0]["parts"] if "text" in part)
        assert json.loads(worker_input)["applicable_policy"] == MOCK_POLICY_DOCUMENT
        assert result["problemResult"]["metrics"]["work"]["policy_document_characters"] == len(
            MOCK_POLICY_DOCUMENT
        )
    else:
        assert actual_input["applicable_policy"] is None
        assert MOCK_POLICY_DOCUMENT not in json.dumps(actual_input)
        assert result["problemResult"]["metrics"]["work"]["policy_document_characters"] == 0


def test_opinionated_policy_fixture_is_loaded_for_long_context_cases():
    assert POLICY_DOCUMENT_PATH.is_file()
    assert CASES["opinionated"]["ready"]["applicable_policy"] == MOCK_POLICY_DOCUMENT
    assert CASES["opinionated"]["pending"]["applicable_policy"] == MOCK_POLICY_DOCUMENT
    assert CASES["opinionated"]["wrong_scope"]["applicable_policy"] == MOCK_POLICY_DOCUMENT
    assert CASES["opinionated"]["missing"]["applicable_policy"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "case,probability,calls,workers",
    [("reuse", 0.95, 1, 0), ("partial", 0.05, 1, 1), ("wrong_scope", 0.95, 0, 1)],
)
async def test_reuse_skips_generation_or_ineligible_cache(case, probability, calls, workers):
    classifier, worker = TestClassifier(probabilities=[probability]), TestWorker()
    result = await run_problem(
        ProblemConfig(pattern="efficiency", case_id=case), classifier=classifier, agent_model=worker
    )
    assert result["status"] == "complete", result
    assert len(classifier.inputs) == calls
    assert len(worker.seen) == workers
    if case == "reuse":
        assert result["answer"] == CASES["efficiency"]["reuse"]["approved_answer"]
    assert "WRONG-TENANT-CACHE" not in json.dumps(classifier.inputs) + json.dumps(worker.seen)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "choice,branch",
    [
        ("ready", "explain_investigation_plan"),
        ("clarify", "ask_one_targeted_clarification"),
        ("review", "describe_conflict_for_review"),
    ],
)
async def test_choice_selects_exactly_one_readiness_agent(choice, branch):
    result = await run_problem(
        default_config("uncertainty"),
        classifier=TestClassifier(selected=choice),
        agent_model=TestWorker(),
    )
    assert result["status"] == "complete", result
    assert branch in json.dumps(result["trace"])
    assert result["problemResult"]["metrics"]["generative_agent_steps_started"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "case,probabilities,opened,branch",
    [
        ("early", [0.95], 1, "answer_from_observed_evidence"),
        ("later", [0.05, 0.95], 2, "answer_from_observed_evidence"),
        ("missing", [0.05, 0.05], 2, "request_missing_document_evidence"),
    ],
)
async def test_native_bounded_retrieval_and_named_state_binding(
    case, probabilities, opened, branch
):
    classifier, worker = TestClassifier(probabilities=probabilities), TestWorker()
    result = await run_problem(
        ProblemConfig(pattern="evidence", case_id=case), classifier=classifier, agent_model=worker
    )
    assert result["status"] == "complete", result
    assert result["problemResult"]["metrics"]["work"]["batches_opened"] == opened
    assert len(classifier.inputs) == opened
    assert branch in json.dumps(result["trace"])
    if opened == 1:
        assert "review times vary" not in json.dumps(classifier.inputs) + json.dumps(worker.seen)
    else:
        assert "30 days" in classifier.inputs[1]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "choice,workers", [("supported", 0), ("contradicted", 1), ("unverified", 1)]
)
async def test_verification_never_silently_delivers_a_failed_claim(choice, workers):
    worker = TestWorker()
    classifier = TestClassifier(selected=choice)
    result = await run_problem(
        ProblemConfig(pattern="verification", case_id=choice),
        classifier=classifier,
        agent_model=worker,
    )
    assert result["status"] == "complete", result
    assert len(worker.seen) == workers
    # The reviewer view reports the same evidence the native ClassifierNode
    # received, while the expected judgment remains catalog/UI-only.
    call = result["problemResult"]["calls"][0]
    actual_input = call["input"]
    if isinstance(actual_input, str):
        actual_input = json.loads(actual_input)
    assert actual_input["proposed_reply"] == CASES["verification"][choice]["proposed_reply"]
    assert actual_input["tool_result"] == CASES["verification"][choice]["tool_result"]
    question_name = call["question_names"][0]
    assert call["questions"][question_name]["instructions"]
    assert call["answers"][question_name]["choice"] == choice
    assert "expected_judgment" not in json.dumps(actual_input)
    if choice == "supported":
        assert result["answer"] == CASES["verification"][choice]["proposed_reply"]
    else:
        assert result["problemResult"]["result"]["action"] != "deliver_verified_reply"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "choice,workers", [("followed", 0), ("violated", 1), ("insufficient_evidence", 1)]
)
async def test_batched_questions_use_one_call_and_native_policy_edge(choice, workers):
    classifier, worker = TestClassifier(selected=choice), TestWorker()
    result = await run_problem(
        default_config("regression"), classifier=classifier, agent_model=worker
    )
    assert result["status"] == "complete", result
    metrics = result["problemResult"]["metrics"]
    assert metrics["classifier_calls_completed"] == 1
    assert metrics["typed_questions_completed"] == 3
    assert len(classifier.question_batches[0]) == 3
    call = result["problemResult"]["calls"][0]
    assert call["question_names"] == [item["name"] for item in REGRESSION_QUESTIONS]
    for item in REGRESSION_QUESTIONS:
        actual = call["questions"][item["name"]]
        assert actual["instructions"] == item["instructions"]
        assert actual["criteria"] == item["criteria"]
    assert "download_statement" in call["input"]
    assert len(worker.seen) == workers
    assert len(metrics["work"]["attention_required"]) == (3 if workers else 0)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("case", "score", "route"),
    [
        ("calm", 0.1, "calm"),
        ("concerned", 1.2, "concerned"),
        ("frustrated", 2.1, "frustrated"),
        ("highly_frustrated", 2.8, "highly_frustrated"),
    ],
)
async def test_customer_tone_score_uses_functionnode_classify_and_native_edges(case, score, route):
    classifier, worker = TestClassifier(scores=[score]), TestWorker()
    result = await run_problem(
        ProblemConfig(pattern="customer_tone_score", case_id=case),
        classifier=classifier,
        agent_model=worker,
    )
    assert result["status"] == "complete", result
    report = result["problemResult"]["result"]
    call = result["problemResult"]["calls"][0]
    assert call["question_names"] == ["frustration_signal"]
    question = call["questions"]["frustration_signal"]
    assert question["type"] == "score"
    assert call["answers"]["frustration_signal"]["score"] == score
    assert report["work"]["customer_tone"] == route
    assert report["work"]["score"] == score
    assert route in json.dumps(result["trace"])
    assert result["problemResult"]["metrics"]["classifier_calls_completed"] == 1
    assert result["problemResult"]["metrics"]["generative_agent_steps_started"] == 1
    assert "internal emotion" in report["work"]["interpretation"]


def test_customer_tone_graph_marks_score_function_and_exposes_exact_rubric():
    graph = graph_for(ProblemConfig(pattern="customer_tone_score", case_id="calm"))
    calls = [
        node["data"]["classifierCall"]
        for node in graph["nodes"]
        if node["data"].get("classifierCall")
    ]
    assert len(calls) == 1
    call = calls[0]
    assert call["method"] == "BaseClassifier.classify()"
    assert call["questions"] == [CUSTOMER_TONE_QUESTION]
    assert call["outputStateKeys"] == ["customer_tone_assessment", "presentation_work"]


@pytest.mark.parametrize(
    ("case", "choices", "action", "tool_calls"),
    [
        (
            "transaction_status",
            {
                "operation_scope": "read_only",
                "capability": "transaction_lookup",
                "transaction_ref": "TX-1042",
                "policy_topic": "none",
                "product_code": "none",
                "view": "status",
            },
            "read_only_capability_executed",
            1,
        ),
        (
            "policy_steps",
            {
                "operation_scope": "read_only",
                "capability": "policy_lookup",
                "transaction_ref": "none",
                "policy_topic": "duplicate_charge",
                "product_code": "none",
                "view": "steps",
            },
            "read_only_capability_executed",
            1,
        ),
        (
            "product_detail",
            {
                "operation_scope": "read_only",
                "capability": "product_lookup",
                "transaction_ref": "none",
                "policy_topic": "none",
                "product_code": "flexi_deposit",
                "view": "eligibility",
            },
            "read_only_capability_executed",
            1,
        ),
        (
            "missing_argument",
            {
                "operation_scope": "read_only",
                "capability": "transaction_lookup",
                "transaction_ref": "none",
                "policy_topic": "none",
                "product_code": "none",
                "view": "status",
            },
            "clarification_required",
            0,
        ),
        (
            "unsupported_write",
            {
                "operation_scope": "write_or_side_effect",
                "capability": "transaction_lookup",
                "transaction_ref": "TX-1042",
                "policy_topic": "none",
                "product_code": "none",
                "view": "status",
            },
            "unsupported_or_write_request_rejected",
            0,
        ),
        (
            "unsupported_question",
            {
                "operation_scope": "unsupported_or_ambiguous",
                "capability": "no_safe_match",
                "transaction_ref": "none",
                "policy_topic": "none",
                "product_code": "none",
                "view": "none",
            },
            "unsupported_or_write_request_rejected",
            0,
        ),
    ],
)
@pytest.mark.asyncio
async def test_capability_dispatch_batches_typed_arguments_then_validates_before_native_route(
    case, choices, action, tool_calls
):
    classifier, worker = TestClassifier(choices=choices), TestWorker()
    config = ProblemConfig(pattern="capability_dispatch", case_id=case)
    result = await run_problem(config, classifier=classifier, agent_model=worker)
    assert result["status"] == "complete", result
    report = result["problemResult"]["result"]
    call = result["problemResult"]["calls"][0]
    assert report["action"] == action
    assert result["problemResult"]["metrics"]["classifier_calls_completed"] == 1
    assert result["problemResult"]["metrics"]["typed_questions_completed"] == 6
    assert call["question_names"] == [item["name"] for item in CAPABILITY_QUESTIONS]
    assert all(call["questions"][item["name"]]["type"] == "choice" for item in CAPABILITY_QUESTIONS)
    assert report["work"]["tool_calls"] == tool_calls
    assert worker.seen == []
    assert "expected_judgment" not in json.dumps(call["input"])
    assert "synthetic_evidence" in json.dumps(report)
    if case == "transaction_status":
        assert report["selected_capability"] == "transaction_lookup"
        assert report["tool_result"]["reference"] == "TX-1042"
        assert "TX-1042" in report["answer"]
    if case == "unsupported_write":
        assert "cannot issue refunds" in report["answer"]


@pytest.mark.asyncio
async def test_capability_dispatch_rejects_cross_tool_argument_before_execution():
    classifier = TestClassifier(
        choices={
            "operation_scope": "read_only",
            "capability": "policy_lookup",
            "transaction_ref": "none",
            "policy_topic": "dispute_window",
            "product_code": "none",
            "view": "fees",
        }
    )
    result = await run_problem(
        ProblemConfig(pattern="capability_dispatch", case_id="policy_steps"), classifier=classifier
    )
    assert result["status"] == "complete", result
    report = result["problemResult"]["result"]
    assert report["action"] == "clarification_required"
    assert report["validation"]["valid"] is False
    assert report["work"]["tool_calls"] == 0


def test_capability_dispatch_defaults_to_jev_and_compiles_as_native_function_graph():
    config = default_config("capability_dispatch")
    assert config.provider == "jev"
    assert config.classifier_config().model == "jev-latest"
    graph = graph_for(config)
    assert graph["agentName"] == "problem_capability_dispatch"
    assert graph["problemConfig"]["provider"] == "jev"
    assert any(
        "classify capability and typed arguments" in node["data"].get("displayLabel", "")
        for node in graph["nodes"]
    )
    assert any(
        "validate capability and argument schema" in node["data"].get("displayLabel", "")
        for node in graph["nodes"]
    )
    assert any(edge.get("label") == "transaction_lookup" for edge in graph["edges"])
    assert any(edge.get("label") == "clarify" for edge in graph["edges"])


def test_customer_tone_score_is_pinned_to_gpt6_luna():
    config = ProblemConfig(pattern="customer_tone_score", case_id="calm")
    assert config.provider == "openai"
    assert config.classifier_config().model == "gpt-6-luna"
    with pytest.raises(ValueError, match="pinned to OpenAI Decisions"):
        ProblemConfig(pattern="customer_tone_score", case_id="calm", provider="jev")
    with pytest.raises(ValueError, match="pinned to OpenAI Decisions"):
        ProblemConfig(pattern="customer_tone_score", case_id="calm", provider="gemini")


@pytest.mark.asyncio
async def test_provider_failure_preserves_partial_trace_without_fallback_or_secret():
    class Broken(TestClassifier):
        async def classify(self, **kwargs):
            raise RuntimeError("SECRET_PROVIDER_BODY")

    worker = TestWorker()
    result = await run_problem(default_config(), classifier=Broken(), agent_model=worker)
    assert result["status"] == "error"
    assert result["problemResult"]["result"] is None
    assert result["trace"]
    assert result["problemResult"]["metrics"]["classifier_calls_completed"] == 0
    assert not worker.seen
    assert "SECRET_PROVIDER_BODY" not in json.dumps(result)
    assert result["failureStage"] == "classifier"


@pytest.mark.asyncio
async def test_worker_failure_is_identified_after_a_successful_decision():
    class BrokenWorker(TestWorker):
        async def generate_content_async(self, llm_request, stream=False):
            raise RuntimeError("SECRET_WORKER_BODY")
            yield  # pragma: no cover

    result = await run_problem(
        default_config(),
        classifier=TestClassifier(probabilities=[0.95]),
        agent_model=BrokenWorker(),
    )
    assert result["status"] == "error"
    assert result["failureStage"] == "agent_worker"
    assert result["problemResult"]["metrics"]["classifier_calls_completed"] == 1
    assert "decision completed" in result["answer"]
    assert "SECRET_WORKER_BODY" not in json.dumps(result)


@pytest.mark.asyncio
async def test_gemini_location_restriction_gets_a_safe_actionable_message():
    class UnsupportedLocation(TestClassifier):
        async def classify(self, **kwargs):
            raise RuntimeError(
                "400 FAILED_PRECONDITION: User location is not supported for the API use."
            )

    result = await run_problem(
        default_config(), classifier=UnsupportedLocation(), agent_model=TestWorker()
    )
    assert result["failureStage"] == "classifier"
    assert "current location" in result["answer"]
    assert "supported location" in result["answer"]
    assert "FAILED_PRECONDITION" not in json.dumps(result)


@pytest.mark.asyncio
async def test_catalog_compile_and_chat_dispatch_use_same_configuration(monkeypatch):
    app = FastAPI()
    app.include_router(router)
    app.include_router(shared_router)
    seen = []

    async def recorded_run(config):
        seen.append(config)
        return {"status": "complete", "pattern": config.pattern, "case": config.case_id}

    monkeypatch.setattr(service, "run_problem", recorded_run)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
    ) as client:
        catalog = await client.get("/api/problems/catalog")
        assert catalog.status_code == 200
        assert len(catalog.json()["patterns"]) == 8
        assert (
            catalog.json()["patterns"]["regression"]["decision_questions"] == REGRESSION_QUESTIONS
        )
        assert (
            catalog.json()["patterns"]["capability_dispatch"]["decision_questions"]
            == CAPABILITY_QUESTIONS
        )
        opinionated_cases = {
            case["id"]: case for case in catalog.json()["patterns"]["opinionated"]["cases"]
        }
        assert {"ready", "pending", "wrong_scope", "missing"} <= set(opinionated_cases)
        assert opinionated_cases["ready"]["evidence"]["applicable_policy"] == MOCK_POLICY_DOCUMENT
        assert len(opinionated_cases["ready"]["evidence"]["applicable_policy"]) >= 8_000
        assert "expected_judgment" not in json.dumps(opinionated_cases["ready"]["evidence"])
        verification_case = next(
            case
            for case in catalog.json()["patterns"]["verification"]["cases"]
            if case["id"] == "unverified"
        )
        assert "started" in json.dumps(verification_case["evidence"])
        assert "unverified" in verification_case["expected_judgment"]
        assert "expected_judgment" not in json.dumps(verification_case["evidence"])
        for pattern in CASES:
            config = default_config(pattern).model_dump(mode="json")
            compiled = await client.post("/api/problems/graph", json=config)
            loaded = await client.get(f"/api/agents/problem_{pattern}/graph")
            assert compiled.status_code == loaded.status_code == 200
            assert compiled.json()["problemConfig"] == loaded.json()["problemConfig"] == config
            result = await client.post(
                f"/api/agents/problem_{pattern}/chat",
                json={"message": "start", "problem_config": config},
            )
            assert result.status_code == 200
            assert result.json()["pattern"] == pattern
        assert len(seen) == len(CASES)
        mismatch = await client.post(
            "/api/agents/problem_evidence/chat",
            json={"message": "start", "problem_config": default_config().model_dump(mode="json")},
        )
        assert mismatch.status_code == 422
        foreign = await client.post(
            "/api/agents/image_intake/chat",
            json={"message": "start", "problem_config": default_config().model_dump(mode="json")},
        )
        assert foreign.status_code == 422


@pytest.mark.asyncio
async def test_problem_catalog_is_local_only():
    app = FastAPI()
    app.include_router(router)
    transport = httpx.ASGITransport(app=app, client=("203.0.113.20", 9000))
    async with httpx.AsyncClient(transport=transport, base_url="http://research") as client:
        assert (await client.get("/api/problems/catalog")).status_code == 403
