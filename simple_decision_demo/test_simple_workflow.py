from __future__ import annotations

from google.adk import Agent
from google.adk.labs.classifiers import ClassifierNode

from simple_decision_demo.core import (
    ROUTES,
    build_baseline_workflow,
    build_classifier_workflow,
)
from custom_web_app.chat_service import _decision_from_record


def test_each_live_provider_uses_one_classifier_node_and_same_routes() -> None:
    for provider in ("jev", "gemini", "openai"):
        workflow = build_classifier_workflow(provider)  # type: ignore[arg-type]
        workflow.graph.validate_graph()
        classifiers = [node for node in workflow.graph.nodes if isinstance(node, ClassifierNode)]
        assert len(classifiers) == 1
        assert classifiers[0].name == f"classifier_{provider}"
        assert classifiers[0].answer_key == "department_decision"
        specialist_names = {
            node.name
            for node in workflow.graph.nodes
            if isinstance(node, Agent)
        }
        assert specialist_names == {
            "transaction_query_agent",
            "transaction_executor_agent",
            "products_info_agent",
            "general_support_agent",
        }
        routes = {edge.route for edge in workflow.graph.edges if edge.route is not None}
        assert routes == set(ROUTES)


def test_baseline_has_no_classifier_node() -> None:
    router = build_baseline_workflow()
    assert isinstance(router, Agent)
    assert router.name == "intent_router_agent"
    assert not isinstance(router, ClassifierNode)
    assert [agent.name for agent in router.sub_agents] == [
        "transaction_query_agent",
        "transaction_executor_agent",
        "products_info_agent",
        "general_support_agent",
    ]
    assert all(not isinstance(agent, ClassifierNode) for agent in router.sub_agents)


def test_explorer_surfaces_classifier_answer_saved_by_answer_key() -> None:
    decision = _decision_from_record({
        "node": "classifier_jev",
        "route": "products_info",
        "output": None,
        "stateDelta": {
            "department_decision": {
                "type": "choice",
                "choice": "products_info",
                "probabilities": {"products_info": 0.88, "general_support": 0.12},
            },
        },
    })
    assert decision is not None
    assert decision["route"] == "products_info"
    assert decision["answers"]["department"]["choice"] == "products_info"
