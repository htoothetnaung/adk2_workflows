from __future__ import annotations

from .agent import seed_request


class FakeState:
    def __init__(self, values):
        self.values = dict(values)

    def get(self, key, default=None):
        return self.values.get(key, default)


class FakeContext:
    def __init__(self, values):
        self.state = FakeState(values)


def test_new_chat_turn_clears_previous_transient_outputs() -> None:
    ctx = FakeContext({
        "tool_result": {"old": True},
        "specialist_answer": {"answer": "old response"},
        "last_action_node": "validated_lookup_transaction",
        "last_agent_node": "transaction_query",
        "retry_attempts": {"validated_lookup_transaction": 1},
    })

    event = seed_request(ctx, "Does Atenxion Bank require verification before processing a duplicate-charge refund?")

    state_delta = event.actions.state_delta
    assert state_delta["request"].startswith("Does Atenxion Bank require")
    assert state_delta["tool_result"] is None
    assert state_delta["specialist_answer"] is None
    assert state_delta["last_action_node"] is None
    assert state_delta["last_agent_node"] is None
    assert state_delta["retry_attempts"] == {}
    assert state_delta["demo_retry"] == {"tool": False, "agent": False}
