"""Single ADK2 entrypoint for the Jev research suite.

Try messages such as ``rag: duplicate charge refund policy`` or
``extract: verify invoice total`` in ``adk web jev_research_suite``.
"""

from __future__ import annotations

import json

from google.adk import Context, Event, Workflow
from google.adk.workflow import FunctionNode

from .evaluations import evaluate, evaluate_rag
from .fixtures import scenario_state


def seed(ctx: Context, node_input: str = "") -> Event:
    raw = node_input or "rag: What is the refund policy for a duplicate charge?"
    prefix, _, request = raw.partition(":")
    scenario = prefix.strip().lower() if prefix.strip().lower() in {"rag", "extract", "extraction", "tool", "selector", "memory", "browser"} else "rag"
    scenario = "extraction" if scenario == "extract" else scenario
    ctx.state["scenario"] = scenario
    ctx.state["request"] = request.strip() or raw
    ctx.state["input"] = raw
    return Event(state={"scenario": scenario, "request": ctx.state["request"]})


async def evaluate_node(ctx: Context) -> Event:
    scenario = str(ctx.state.get("scenario", "rag"))
    request = str(ctx.state.get("request", ""))
    state = scenario_state(scenario, request)
    result = await evaluate_rag(state) if scenario == "rag" else await evaluate(scenario, state)
    ctx.state["jev.result"] = result
    return Event(output=result, route=str(result.get("route", "review")))


def finish(ctx: Context) -> Event:
    result = ctx.state.get("jev.result", {})
    return Event(output={"status": "complete", **result})


seed_node = FunctionNode(func=seed, name="seed_scenario")
evaluation_node = FunctionNode(func=evaluate_node, name="jev_evaluation_set")
finish_node = FunctionNode(func=finish, name="finish")

root_agent = Workflow(
    name="jev_research_suite",
    edges=[( "START", seed_node, evaluation_node, finish_node)],
)
