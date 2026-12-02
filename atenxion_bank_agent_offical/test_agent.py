from __future__ import annotations

import pytest

from google.adk.labs.classifiers import ClassifierNode

from . import agent


def test_official_classifier_nodes_are_used_for_policy_routes() -> None:
    assert isinstance(agent.guardrails, ClassifierNode)
    assert isinstance(agent.intent_router, ClassifierNode)
    assert isinstance(agent.tool_validator, ClassifierNode)
    assert isinstance(agent.answer_validator, ClassifierNode)
    assert agent.root_agent.name == "atenxion_bank_agent_offical"
    agent.root_agent.graph.validate_graph()


def test_official_choice_routes_match_graph_labels() -> None:
    assert set(agent.guardrail_question.criteria) == {"pass", "general_support_service"}
    assert "transaction_query" in agent.intent_question.criteria
    assert set(agent.tool_question.criteria) == {"pass", "retry", "review", "block"}
    assert set(agent.answer_question.criteria) == {"pass", "retry", "review", "block"}


def test_guardrail_routes_rejoin_the_official_intent_boundary() -> None:
    edges = agent.root_agent.graph.edges
    matching = [
        edge
        for edge in edges
        if edge.from_node is agent.guardrails and edge.to_node is agent.intent_router
    ]
    assert matching
    assert set(matching[0].route or []) == {"pass", "general_support_service"}

    general_support_edges = [
        edge
        for edge in edges
        if edge.from_node is agent.intent_dispatch and edge.to_node is agent.anger_score
    ]
    assert general_support_edges
    assert general_support_edges[0].route == "general_support_service"


def test_unverified_urgent_transfer_is_sent_to_human_review() -> None:
    class State:
        def get(self, key, default=None):
            return {
                "request": "Make a large urgent transfer, but I cannot verify the recipient.",
                "official_guardrail": {"choice": "pass"},
                "official_intent": {"choice": "transaction_execute"},
            }.get(key, default)

    class Context:
        state = State()

    event = agent._dispatch_intent(Context(), "request")
    assert event.actions.route == "human_review"


def test_missing_document_is_not_retryable() -> None:
    class State:
        def __init__(self) -> None:
            self.values = {
                "request": "Extract invoice INV-104.",
                "tool_kind": "extraction",
                "tool_result": {"error_code": "required_document_missing"},
            }

        def get(self, key, default=None):
            return self.values.get(key, default)

        def __setitem__(self, key, value):
            self.values[key] = value

    class Context:
        state = State()

    event = agent._tool_preflight(Context(), {"tool_kind": "extraction", "tool_result": {"error_code": "required_document_missing"}})
    assert event.actions.route == "review"


@pytest.mark.asyncio
async def test_anger_score_uses_official_classifier_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    class Answer:
        score = 4
        confidence = 0.9
        probabilities = {"3": 0.1, "4": 0.9}

    class Response:
        answers = {"anger_level": Answer()}
        model = "jev-test"

    async def fake_classify(state, questions):
        assert "anger_level" in questions
        assert state["request"] == "I am furious."
        return Response()

    monkeypatch.setattr(agent, "_classify", fake_classify)

    class State:
        def __init__(self):
            self.values = {"request": "I am furious."}

        def get(self, key, default=None):
            return self.values.get(key, default)

        def __setitem__(self, key, value):
            self.values[key] = value

    class Context:
        state = State()

    event = await agent._anger_score(Context(), "I am furious.")
    assert event.actions.route == "human_review"
