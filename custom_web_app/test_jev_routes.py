from __future__ import annotations

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest

from jev_research_suite.decision import config_from_template

from .routes import router


@pytest.fixture
def app() -> FastAPI:
    app = FastAPI()
    app.include_router(router)
    return app


@pytest.mark.asyncio
async def test_decision_templates_endpoint_returns_editable_presets(
    app: FastAPI,
) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/jev/decision/templates")
    assert response.status_code == 200
    templates = response.json()["templates"]
    assert "rag_evidence" in templates
    assert templates["rag_evidence"]["questions"]
    assert templates["rag_evidence"]["policy_rules"]


@pytest.mark.asyncio
async def test_decision_run_endpoint_fails_closed_without_credentials(
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    config = config_from_template("custom")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/jev/decision/run",
            json={"config": config.model_dump(mode="json"), "state": {}},
        )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "review"
    assert payload["route"] == "review"
    assert "TYPESAFE_API_KEY" in payload["error"]


@pytest.mark.asyncio
async def test_decision_run_endpoint_rejects_invalid_policy_reference(
    app: FastAPI,
) -> None:
    config = config_from_template("custom").model_dump(mode="json")
    config["policy_rules"][0]["predicates"][0]["question_id"] = "missing"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/jev/decision/run",
            json={"config": config, "state": {}},
        )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_agent_graph_endpoint_exposes_complete_decision_configuration(
    app: FastAPI,
) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/agents/atenxion_bank_agent/graph")
    assert response.status_code == 200
    nodes = response.json()["nodes"]
    decisions = [node for node in nodes if node["data"]["nodeType"] == "decision"]
    assert decisions
    for node in decisions:
        assert node["data"]["questions"]
        assert node["data"]["stateMappings"]
        assert node["data"]["policyRules"]
        assert node["data"]["failureRoute"] == "review"

    actions = {
        node["data"]["label"]: node["data"]["details"]
        for node in nodes
        if node["data"]["nodeType"] == "function"
    }
    rag = actions["validated_search_bank_policy"]
    extraction = actions["validated_extract_document_fields"]
    assert rag["output_key"] == "validated_search_bank_policy"
    assert extraction["output_key"] == "validated_extract_document_fields"
    assert rag["simulation_mode"] == "jev_reranker"
    assert "supplied local policy corpus" in rag["system_prompt"]
    assert "source_text" in extraction["system_prompt"]


@pytest.mark.asyncio
async def test_decision_provider_chain_is_loadable_by_shared_explorer(
    app: FastAPI,
) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        agents = (await client.get("/api/agents")).json()["agents"]
        assert "decision_provider_chain" in agents

        response = await client.get("/api/agents/decision_provider_chain/graph")
    assert response.status_code == 200
    nodes = response.json()["nodes"]
    classifiers = {
        node["data"]["label"]: node["data"]["nodeType"]
        for node in nodes
        if node["data"]["label"] in {
            "openai_approval_adjudicator",
            "gemini_outcome_verifier",
            "openai_recovery_selector",
        }
    }
    assert classifiers == {
        "openai_approval_adjudicator": "classifier",
        "gemini_outcome_verifier": "classifier",
        "openai_recovery_selector": "classifier",
    }


@pytest.mark.asyncio
async def test_long_horizon_graph_loads_its_three_jev_templates(
    app: FastAPI,
) -> None:
    """Guard against a stale or incomplete template catalog breaking the canvas."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/agents/long_horizon_jev_agent/graph")
    assert response.status_code == 200
    decisions = [
        node["data"] for node in response.json()["nodes"]
        if node["data"]["nodeType"] == "decision"
    ]
    assert {decision["templateId"] for decision in decisions} == {
        "long_horizon_progress",
        "long_horizon_result",
        "long_horizon_memory",
    }
