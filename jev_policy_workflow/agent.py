"""ADK2 workflow showing Jev as an action adapter and bounded router loop."""

from __future__ import annotations

from google.adk import Context, Event, Workflow
from google.adk.workflow import Edge, FunctionNode

from .policy import JevPolicyAction, MAX_RETRIES


def seed_request(ctx: Context, node_input: str = "") -> Event:
    """Put the user request into state so every downstream node can inspect it."""

    request = node_input or "What is the refund policy for a duplicate charge?"
    return Event(
        state={
            "request": request,
            "attempt": 0,
            "tool_name": "bank_policy_search",
        }
    )


def bank_policy_tool(ctx: Context) -> Event:
    """A deterministic tool fixture; replace this body with an Atenxion tool call."""

    attempt = int(ctx.state.get("attempt", 0))
    if attempt == 0:
        result = {
            "answer": "Duplicate charges may be reviewed for a refund.",
            "reference_id": None,
            "status": 200,
        }
    else:
        result = {
            "answer": "Duplicate charges may be reviewed for a refund within 30 days.",
            "reference_id": "BANK-POLICY-104",
            "status": 200,
        }
    ctx.state["tool_result"] = result
    return Event(output=result)


def record_terminal(ctx: Context) -> Event:
    """Expose a stable final object for ADK web and programmatic callers."""

    action = str(ctx.state.get("jev.action", "review"))
    if action == "pass":
        status = "accepted"
    elif action == "block":
        status = "blocked"
    elif action == "review":
        status = "human_review"
    else:
        status = "stopped"
    return Event(
        output={
            "status": status,
            "request": ctx.state.get("request", ""),
            "attempts": int(ctx.state.get("attempt", 0)) + 1,
            "tool_result": ctx.state.get("tool_result", {}),
            "jev": ctx.state.get("jev.decision", {}),
        }
    )


def increment_retry(ctx: Context) -> Event:
    """Increase the retry counter before entering the tool again."""

    ctx.state["attempt"] = int(ctx.state.get("attempt", 0)) + 1
    return Event(output={"retrying": True, "attempt": ctx.state["attempt"]})


_jev_action = JevPolicyAction(max_retries=MAX_RETRIES)

seed_node = FunctionNode(func=seed_request, name="seed_request")
tool_node = FunctionNode(func=bank_policy_tool, name="bank_policy_tool")
jev_node = FunctionNode(func=_jev_action.run, name="jev_policy_action")
retry_node = FunctionNode(func=increment_retry, name="bounded_retry")
terminal_node = FunctionNode(func=record_terminal, name="finish")


root_agent = Workflow(
    name="jev_policy_workflow",
    edges=[
        ("START", seed_node, tool_node, jev_node),
        Edge(from_node=jev_node, to_node=retry_node, route="retry"),
        Edge(from_node=retry_node, to_node=tool_node),
        Edge(
            from_node=jev_node,
            to_node=terminal_node,
            route=["pass", "review", "block"],
        ),
    ],
)
