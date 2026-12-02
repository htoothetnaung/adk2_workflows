"""Keep audience labels honest and the comparison's specialist work identical."""
import json
import httpx
import pytest
from fastapi import FastAPI
from google.adk.cli.utils.graph_serialization import serialize_agent

from classifier_builder.core import ClassifierConfig, build_chain
from image_decision_demo.workflow import build_image_chain, default_config
from simple_decision_demo.core import ROUTES, build_baseline_workflow, _agent_model
from .graph import agent_to_react_flow
from .routes import router
from .showcase import adk_pin, alignment_status, present_graph, story_for


def test_alignment_uses_manifest_and_runtime_without_claiming_production_integration(tmp_path):
    assert adk_pin(tmp_path / "missing.toml") is None
    manifest = tmp_path / "pyproject.toml"
    manifest.write_text('[project]\ndependencies = ["google-adk[mcp]==2.8.0"]\n')
    assert adk_pin(manifest) == "2.8.0"
    status = alignment_status()
    assert status["research_pin"] == status["research_runtime"] == "2.14.0"
    assert status["production_integrated"] is False


def test_agent_baseline_and_classifier_use_same_specialists(monkeypatch):
    monkeypatch.setenv("ATENXION_ROUTER_MODEL", "gemini-2.5-flash")
    baseline = build_baseline_workflow()
    graph = serialize_agent(build_chain(ClassifierConfig()))["graph"]
    for route in ROUTES:
        original = next(agent for agent in baseline.sub_agents if agent.name == f"{route}_agent")
        candidate = next(node for node in graph["nodes"] if node.get("name") == f"specialist_{route}")
        assert candidate["instruction"] == original.instruction
        assert candidate["description"] == original.description
        assert candidate["model"] == original.model.model == "openai/gpt-6-luna"
        assert "no banking tools" in original.instruction


@pytest.mark.parametrize("name,builder", [("simple_router_baseline", build_baseline_workflow),
    ("simple_classifier", lambda: build_chain(ClassifierConfig())),
    ("image_intake", lambda: build_image_chain(default_config()))])
def test_labels_do_not_change_node_ids_routes_or_executable_details(name, builder):
    graph = agent_to_react_flow(serialize_agent(builder()), name)
    assert any(node["data"].get("displayLabel") for node in graph["nodes"])
    assert all(node["data"]["label"] != "Check invoice readability" for node in graph["nodes"])
    before = json.loads(json.dumps(graph))
    for node in before["nodes"]:
        node["data"].pop("displayLabel", None)
    after = present_graph(before, name)
    assert [node["id"] for node in after["nodes"]] == [node["id"] for node in graph["nodes"]]
    assert after["edges"] == graph["edges"]
    assert [node["data"]["details"] for node in after["nodes"]] == [node["data"]["details"] for node in graph["nodes"]]


def test_stories_disclose_fixture_and_production_boundaries():
    assert "not a connection" in story_for("recipe_evidence_audit_jev")["boundary"]
    assert "Jev images are disabled" in story_for("image_intake")["boundary"]
    assert story_for("arbitrary-workflow") is None


def test_worker_model_is_pinned_even_when_legacy_env_override_is_set(monkeypatch):
    monkeypatch.setenv("ATENXION_ROUTER_MODEL", "openai/gpt-4.1-mini")
    assert _agent_model().model == "openai/gpt-6-luna"


@pytest.mark.asyncio
async def test_catalog_endpoint_exposes_versions_and_short_workflow_explanations():
    app = FastAPI()
    app.include_router(router)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/showcase")
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["stories"]) == 3
    assert len(payload["recipe_stories"]) == 4
    assert payload["alignment"]["production_integrated"] is False
    assert "api_key" not in response.text.lower()
