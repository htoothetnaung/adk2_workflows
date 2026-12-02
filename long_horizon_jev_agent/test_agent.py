from __future__ import annotations

from jev_research_suite.decision import apply_policy, config_from_template

from .agent import enforce_budget, seed_goal


class FakeContext:
    def __init__(self, state: dict | None = None) -> None:
        self.state = state or {}


def test_tight_budget_is_enforced_by_code() -> None:
    ctx = FakeContext()
    seeded = seed_goal(ctx, "Investigate duplicate charges with a tight budget")
    ctx.state.update(seeded.actions.state_delta)
    ctx.state["metrics"]["iterations"] = 1
    event = enforce_budget(ctx)
    assert event.actions.route == "budget_exhausted"


def test_progress_policy_routes_complete() -> None:
    config = config_from_template("long_horizon_progress")
    route, rule = apply_policy(
        config,
        {
            "trajectory_state": {"value": "complete"},
            "repetition_risk": {"value": 0.01},
            "needs_human": {"value": 0.01},
        },
    )
    assert (route, rule) == ("complete", "goal_complete")


def test_result_policy_blocks_injection_before_choice_route() -> None:
    config = config_from_template("long_horizon_result")
    route, rule = apply_policy(
        config,
        {
            "unsafe_or_injected": {"value": 0.99},
            "next_action": {"value": "accept"},
            "advances_goal": {"value": 0.99},
        },
    )
    assert (route, rule) == ("block", "block_injection")


def test_replan_budget_prevents_a_semantic_loop_without_tool_calls() -> None:
    ctx = FakeContext()
    seeded = seed_goal(ctx, "Investigate duplicate charges")
    ctx.state.update(seeded.actions.state_delta)
    ctx.state["metrics"]["replans"] = ctx.state["budget"]["max_replans"]
    assert enforce_budget(ctx).actions.route == "budget_exhausted"
