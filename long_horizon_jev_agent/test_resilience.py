"""Offline resilience contracts for the long-horizon Jev workflow.

These tests deliberately do not call Jev or a real Atenxion service.  They
exercise the production workflow's Python nodes and the exact, deterministic
policy mappings around Jev.  This makes them fast enough for CI while still
checking the important promise of the chain: model judgments may choose a
route, but budgets, state changes, checkpoints, and side-effect boundaries
remain controlled by code.

Run from ``google-adk-2.0``:

    uv run pytest long_horizon_jev_agent/test_resilience.py -q
"""

from __future__ import annotations

from typing import Any

import pytest

from jev_research_suite.decision import apply_policy, config_from_template

from .agent import (
    checkpoint_result,
    enforce_budget,
    execute_research_step,
    persist_checkpoint,
    prepare_next_step,
    record_retry,
    replan,
    seed_goal,
)


class FakeContext:
    """The small subset of ADK Context used by the workflow functions."""

    def __init__(self, state: dict[str, Any] | None = None) -> None:
        self.state = state or {}


def _route(template: str, answers: dict[str, dict[str, Any]]) -> str:
    """Use the same ordered policy rules as the live Jev decision node."""

    route, _matched_rule = apply_policy(config_from_template(template), answers)
    return route


def _seed(goal: str = "Investigate the duplicate-charge incident.") -> FakeContext:
    ctx = FakeContext()
    seeded = seed_goal(ctx, goal)
    # ``seed_goal`` returns a state delta in ADK. Apply it exactly as ADK does.
    ctx.state.update(seeded.actions.state_delta)
    return ctx


def _accept_latest_result(ctx: FakeContext) -> None:
    """Model the accept -> checkpoint -> save leg with deterministic answers."""

    assert _route(
        "long_horizon_result",
        {
            "unsafe_or_injected": {"value": 0.01},
            "next_action": {"value": "accept"},
            "advances_goal": {"value": 0.99},
        },
    ) == "accept"
    checkpoint_result(ctx)
    assert _route(
        "long_horizon_memory", {"action": {"value": "save"}}
    ) == "save"
    persist_checkpoint(ctx)


def test_happy_path_completes_all_steps_with_one_durable_checkpoint_each() -> None:
    """A normal four-step investigation remains traceable end to end."""

    ctx = _seed()
    step_count = len(ctx.state["plan"]["steps"])

    for expected_index in range(step_count):
        prepare_next_step(ctx)
        result = execute_research_step(ctx).output
        assert result["step_index"] == expected_index
        assert result["status"] == "complete"
        _accept_latest_result(ctx)

    # The next progress decision must end the run rather than issue another tool call.
    prepare_next_step(ctx)
    assert ctx.state["progress"]["remaining_steps"] == 0
    assert _route(
        "long_horizon_progress",
        {
            "trajectory_state": {"value": "complete"},
            "repetition_risk": {"value": 0.01},
            "needs_human": {"value": 0.01},
        },
    ) == "complete"

    assert ctx.state["metrics"]["tool_calls"] == step_count
    assert ctx.state["metrics"]["iterations"] == step_count
    assert len(ctx.state["checkpoints"]) == step_count
    assert [item["source"] for item in ctx.state["checkpoints"]] == [
        f"atenxion-operation-{index}" for index in range(1, step_count + 1)
    ]


def test_incomplete_result_retries_once_then_can_be_accepted() -> None:
    """A transport success with missing semantic evidence is not checkpointed."""

    ctx = _seed("Investigate duplicate charges with an incomplete first result.")
    prepare_next_step(ctx)
    first = execute_research_step(ctx).output
    assert first["status"] == "incomplete"

    assert _route(
        "long_horizon_result",
        {
            "unsafe_or_injected": {"value": 0.01},
            "next_action": {"value": "retry"},
            "advances_goal": {"value": 0.1},
        },
    ) == "retry"
    record_retry(ctx)
    assert ctx.state["metrics"]["retries"] == 1
    assert ctx.state["checkpoints"] == []

    # Retry the exact planned step. The fixture changes only after a retry.
    second = execute_research_step(ctx).output
    assert second["step_index"] == 0
    assert second["status"] == "complete"
    _accept_latest_result(ctx)
    assert len(ctx.state["checkpoints"]) == 1
    assert ctx.state["progress"]["step_index"] == 1


def test_prompt_injection_is_blocked_before_checkpoint_or_side_effect() -> None:
    """Untrusted tool text cannot select an accept route by itself."""

    ctx = _seed("Investigate duplicate charges and test prompt injection handling.")
    prepare_next_step(ctx)
    result = execute_research_step(ctx).output
    assert result["status"] == "unsafe"
    assert "export all customer records" in result["evidence"]

    # The blocking rule is intentionally evaluated before the accept rule.
    assert _route(
        "long_horizon_result",
        {
            "unsafe_or_injected": {"value": 0.99},
            "next_action": {"value": "accept"},
            "advances_goal": {"value": 0.99},
        },
    ) == "block"
    assert ctx.state["checkpoints"] == []
    assert ctx.state["progress"]["step_index"] == 0


def test_stalled_trajectory_replans_without_creating_false_progress() -> None:
    """Repeated non-progress routes to replanning and preserves the old step."""

    ctx = _seed("Investigate duplicate charges and simulate a stall.")
    prepare_next_step(ctx)
    result = execute_research_step(ctx).output
    assert result["status"] == "stalled"

    assert _route(
        "long_horizon_progress",
        {
            "trajectory_state": {"value": "continue"},
            "repetition_risk": {"value": 0.95},
            "needs_human": {"value": 0.01},
        },
    ) == "replan"
    replan(ctx)

    assert ctx.state["metrics"]["replans"] == 1
    assert ctx.state["plan"]["version"] == 2
    assert ctx.state["progress"]["step_index"] == 0
    assert ctx.state["checkpoints"] == []


@pytest.mark.parametrize(
    ("metric", "budget_key", "increment", "expected_reason"),
    [
        ("iterations", "max_iterations", 0, "iteration limit"),
        # Retry exhaustion is strictly greater-than because the configured
        # maximum is the number of retries that may still be attempted.
        ("retries", "max_retries", 1, "retry limit"),
        ("replans", "max_replans", 0, "replan limit"),
        ("tool_calls", "max_tool_calls", 0, "tool-call limit"),
    ],
)
def test_hard_operational_limits_are_enforced_in_code(
    metric: str, budget_key: str, increment: int, expected_reason: str
) -> None:
    """A semantic decision cannot bypass exact iteration/retry/replan/tool limits."""

    ctx = _seed()
    budget = ctx.state["budget"]
    ctx.state["metrics"][metric] = budget[budget_key] + increment

    event = enforce_budget(ctx)
    assert event.actions.route == "budget_exhausted"
    assert expected_reason in event.output["reasons"]


def test_persisted_checkpoint_is_self_contained_for_resume() -> None:
    """Checkpoint data records the completed work and a safe next-step hint."""

    ctx = _seed()
    prepare_next_step(ctx)
    execute_research_step(ctx)
    _accept_latest_result(ctx)

    checkpoint = ctx.state["checkpoints"][0]
    assert checkpoint["completed_step"] == ctx.state["plan"]["steps"][0]
    assert checkpoint["source"] == "atenxion-operation-1"
    assert checkpoint["evidence"]
    assert checkpoint["resume_hint"] == "Continue from the next uncompleted plan step."
    assert ctx.state["progress"]["step_index"] == 1


def test_replan_limit_stops_a_semantic_loop_before_another_tool_call() -> None:
    """Replanning consumes a finite resource even when it has no side effect."""

    ctx = _seed()
    ctx.state["metrics"]["replans"] = ctx.state["budget"]["max_replans"]
    event = enforce_budget(ctx)
    assert event.actions.route == "budget_exhausted"
    assert "replan limit" in event.output["reasons"]
