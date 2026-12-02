"""Offline wiring checks for the notebook; no real endpoints or saved outputs.

Test responses exist only in this file's HTTP transport, never in the notebook.
The notebook graphs still use ADK's official OpenAIDecisionsClassifier.
"""
import ast
import json
from pathlib import Path

import httpx
from openai import AsyncOpenAI
import pytest


NOTEBOOK = Path(__file__).with_name("decision_api_minimal_adk_2_14.ipynb")


@pytest.fixture(scope="module")
def library():
    notebook = json.loads(NOTEBOOK.read_text())
    assert notebook["nbformat"] == 4
    namespace = {"__name__": "notebook_definitions"}
    for cell in notebook["cells"]:
        if cell["cell_type"] != "code":
            continue
        assert cell["outputs"] == [] and cell["execution_count"] is None
        source = "".join(cell["source"])
        compile(source, str(NOTEBOOK), "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        # Do not execute the explicit, user-controlled live call cell in tests.
        if source.startswith("# Deliberately empty defaults"):
            continue
        exec(compile(source, str(NOTEBOOK), "exec"), namespace)
    return namespace


@pytest.mark.parametrize("provider", ["openai", "gemini", "jev"])
def test_official_providers_build_native_graphs_without_inference(library, provider):
    classifier = library["make_classifier"](provider)
    assert type(classifier).__module__.startswith("google.adk.")
    library["build_policy_gate"](classifier).graph.validate_graph()
    library["build_audit_workflow"](classifier).graph.validate_graph()
    answering = library["FunctionNode"](name="existing_answer_agent", func=lambda: None)
    library["build_faq_workflow"](classifier, answering).graph.validate_graph()


def test_factory_rejects_unknown_provider(library):
    with pytest.raises(ValueError, match="no provider fallback"):
        library["make_classifier"]("unknown")


def provider_response(body, *, probability=.95, audit_attention=False, refusal=False):
    answers = []
    for question in body["questions"]:
        name = question["name"]
        if refusal:
            answers.append({"type": "refusal", "name": name})
        elif question["type"] == "predicate":
            answers.append({"type": "predicate", "name": name, "probability": probability})
        else:
            choice = "violated" if audit_attention and name == "policy_fidelity" else "followed"
            answers.append({
                "type": "choice", "name": name, "choice": choice,
                "probabilities": [
                    {"value": item["value"], "probability": float(item["value"] == choice)}
                    for item in question["choices"]
                ],
            })
    return {"model": "test-transport-only", "answers": answers}


@pytest.mark.asyncio
@pytest.mark.parametrize("probability,action", [(.95, "explain_process"), (.05, "request_evidence_or_review")])
async def test_native_binary_routes_and_saves_answer(library, probability, action):
    calls = []
    evidence = {"request": "test only", "transaction_observation": "test only", "applicable_policy": "test only"}

    def transport(request):
        assert str(request.url) == "https://api.openai.com/v1/decisions"
        body = json.loads(request.content)
        calls.append(body)
        assert json.loads(body["input"]) == evidence
        return httpx.Response(200, json=provider_response(body, probability=probability))

    async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as http:
        async with AsyncOpenAI(api_key="test-only", http_client=http, max_retries=0) as client:
            classifier = library["OpenAIDecisionsClassifier"](client=client)
            result = await library["run_with_evidence"](library["build_policy_gate"](classifier), evidence)
    assert len(calls) == 1
    assert result["state"]["decision"]["probability"] == probability
    assert result["state"]["decision_result"]["action"] == action


@pytest.mark.asyncio
@pytest.mark.parametrize("scope_match,probability,expected_calls,generated", [
    (True, .95, 1, False), (True, .05, 1, True), (False, .95, 0, True),
])
async def test_faq_reuse_generation_and_eligibility_boundary(library, scope_match, probability, expected_calls, generated):
    calls, generation_inputs = [], []
    evidence = {
        "request": "test request", "scope": "tenant-a", "cache_scope": "tenant-a" if scope_match else "tenant-b",
        "approved": True, "expires_at": "2100-01-01T00:00:00+00:00",
        "approved_answer": "test approved answer", "current_reference": "test current reference",
    }

    def transport(request):
        body = json.loads(request.content)
        calls.append(body)
        assert json.loads(body["input"]) == {"request": evidence["request"], "approved_answer": evidence["approved_answer"]}
        return httpx.Response(200, json=provider_response(body, probability=probability))

    def capture(node_input):
        generation_inputs.append(node_input)
        return library["Event"](output={"generation_input_received": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as http:
        async with AsyncOpenAI(api_key="test-only", http_client=http, max_retries=0) as client:
            classifier = library["OpenAIDecisionsClassifier"](client=client)
            answering = library["FunctionNode"](name="capture_generation_input", func=capture, parameter_binding="state")
            result = await library["run_with_evidence"](library["build_faq_workflow"](classifier, answering), evidence)
    assert len(calls) == expected_calls
    assert bool(generation_inputs) == generated
    if generated:
        assert generation_inputs == [{"request": evidence["request"], "current_reference": evidence["current_reference"]}]
    else:
        assert evidence["approved_answer"] in result["outputs"]


@pytest.mark.asyncio
@pytest.mark.parametrize("attention", [False, True])
async def test_three_audit_questions_share_one_request_and_compose(library, attention):
    calls = []

    def transport(request):
        body = json.loads(request.content)
        calls.append(body)
        assert len(body["questions"]) == 3
        return httpx.Response(200, json=provider_response(body, audit_attention=attention))

    async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as http:
        async with AsyncOpenAI(api_key="test-only", http_client=http, max_retries=0) as client:
            classifier = library["OpenAIDecisionsClassifier"](client=client)
            result = await library["run_with_evidence"](library["build_audit_workflow"](classifier), {"trace": []})
    assert len(calls) == 1
    assert set(result["state"]["trace_judgments"]) == set(library["AUDIT_QUESTIONS"])
    reports = [output for output in result["outputs"] if isinstance(output, dict) and "attention_required" in output]
    assert reports[-1]["attention_required"] == (["policy_fidelity"] if attention else [])


@pytest.mark.asyncio
async def test_required_refusal_cannot_become_a_passing_audit(library):
    def transport(request):
        return httpx.Response(200, json=provider_response(json.loads(request.content), refusal=True))

    async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as http:
        async with AsyncOpenAI(api_key="test-only", http_client=http, max_retries=0) as client:
            classifier = library["OpenAIDecisionsClassifier"](client=client)
            with pytest.raises(RuntimeError, match="ADK node failed"):
                await library["run_with_evidence"](library["build_audit_workflow"](classifier), {"trace": []})
