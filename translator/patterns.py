"""Reusable Workflow patterns: RequestInput + route (human_review family)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from google.adk import Agent, Context, Event
from google.adk.events import RequestInput
from google.adk.workflow import node
from pydantic import BaseModel, create_model


def build_route_schema(route_keys: list[str], name: str = "RouteDecision") -> type[BaseModel]:
    """Build a Pydantic model with a Literal route field over ``route_keys``."""
    if not route_keys:
        raise ValueError("route_keys must be non-empty")
    # Lazy import to keep Literal dynamic
    from typing import Literal

    literal = Literal.__getitem__(tuple(route_keys))  # type: ignore[attr-defined]
    return create_model(name, route=(literal, ...), reason=(str, ""))


def make_classifier_agent(
    *,
    name: str,
    instruction: str,
    route_keys: list[str],
    description: str = "",
    model: str | None = None,
    output_key: str = "decision",
) -> Agent:
    schema = build_route_schema(route_keys, name=f"{name}_decision")
    kwargs: dict[str, Any] = {
        "name": name,
        "description": description or name,
        "instruction": instruction,
        "output_schema": schema,
        "output_key": output_key,
        "mode": "single_turn",
    }
    if model:
        kwargs["model"] = model
    return Agent(**kwargs)


def make_request_input_router(
    *,
    name: str,
    interrupt_id: str,
    message_fn: Callable[[Any], str],
    route_fn: Callable[[Any], str],
):
    """HITL router mirroring ``human_review``: RequestInput then Event(route=...)."""

    @node(name=name, rerun_on_resume=True)
    def _router(node_input: Any, ctx: Context):
        resume = ctx.resume_inputs.get(interrupt_id)
        if not resume:
            yield RequestInput(
                interrupt_id=interrupt_id,
                message=message_fn(node_input),
            )
            return
        route = route_fn(resume)
        if isinstance(resume, str) and route not in {"approve", "reject", "approved", "rejected"}:
            # treat free-text as revise-style feedback when route_fn says so
            yield Event(state={"feedback": resume}, route=route)
        else:
            yield Event(route=route)

    return _router


def make_delegator_router(
    *,
    name: str,
    classifier: Agent,
    clarify_interrupt_id: str | None = None,
    clarify_message: str | None = None,
    input_state_key: str = "user_message",
):
    """Composite delegator: optional RequestInput clarify → classifier → Event(route).

    Same edge family as human_review; decision source is an LLM classifier.
    """

    @node(name=name, rerun_on_resume=True)
    async def _delegator(ctx: Context, node_input: str | None = None):
        message = node_input
        if message is None:
            message = ctx.state.get(input_state_key, "")

        if clarify_interrupt_id and clarify_message:
            resume = ctx.resume_inputs.get(clarify_interrupt_id)
            if resume is None and ctx.state.get(f"{clarify_interrupt_id}_asked"):
                # Should not happen; treat missing resume as empty.
                resume = ""
            if not resume and not ctx.state.get(f"{clarify_interrupt_id}_done"):
                # First pass: only clarify when classifier path opts in via state flag.
                # Callers that always want clarify set state[{"ask_clarify": True}] upstream.
                if ctx.state.get("ask_clarify"):
                    yield Event(state={f"{clarify_interrupt_id}_asked": True})
                    yield RequestInput(
                        interrupt_id=clarify_interrupt_id,
                        message=clarify_message,
                    )
                    return
            if resume:
                message = resume if isinstance(resume, str) else str(resume)
                yield Event(
                    state={
                        input_state_key: message,
                        f"{clarify_interrupt_id}_done": True,
                        "ask_clarify": False,
                    }
                )

        decision = await ctx.run_node(classifier, message)
        route = decision["route"] if isinstance(decision, Mapping) else getattr(decision, "route")
        reason = ""
        if isinstance(decision, Mapping):
            reason = decision.get("reason") or ""
        elif hasattr(decision, "reason"):
            reason = getattr(decision, "reason") or ""
        yield Event(
            route=route,
            state={"delegator_reason": reason, input_state_key: message},
            message=f"Routing to {route}",
        )

    return _delegator


_DONE_REPLIES = frozenset(
    {"done", "exit", "quit", "bye", "end", "thanks", "thank you"}
)


def make_agent_chat_loop(
    *,
    name: str,
    agent: Agent,
    interrupt_id: str | None = None,
    done_replies: frozenset[str] | None = None,
):
    """Wrap a single_turn agent in a RequestInput multi-turn chat loop.

    Until the user replies with a done-word, each resume re-runs the agent
    with the new ``user_message`` and prompts again via RequestInput.
    """
    interrupt = interrupt_id or f"{name}_chat"
    done = done_replies or _DONE_REPLIES

    @node(name=name, rerun_on_resume=True)
    async def agent_chat(ctx: Context):
        resume = None
        if ctx.resume_inputs:
            if interrupt in ctx.resume_inputs:
                resume = ctx.resume_inputs[interrupt]
            else:
                prefix = f"{interrupt}-turn-"
                matches: list[tuple[int, Any]] = []
                for key, value in ctx.resume_inputs.items():
                    if isinstance(key, str) and key.startswith(prefix):
                        try:
                            matches.append((int(key[len(prefix) :]), value))
                        except ValueError:
                            matches.append((-1, value))
                if matches:
                    matches.sort(key=lambda item: item[0], reverse=True)
                    resume = matches[0][1]

        if resume is not None:
            if isinstance(resume, str):
                text = resume
            elif isinstance(resume, Mapping):
                text = str(
                    resume.get("result")
                    or resume.get("text")
                    or resume.get("message")
                    or resume
                )
            else:
                text = str(resume)
            if text.strip().lower() in done:
                yield Event(
                    message="Ending this conversation. Thanks!",
                    output="ended",
                )
                return
            user_message = text
            yield Event(state={"user_message": text})
        else:
            user_message = ctx.state.get("user_message", "")

        turn_key = f"{name}_turn"
        turn = int(ctx.state.get(turn_key, 0) or 0)
        # Unique run_id: ADK dedupes completed ctx.run_node children across
        # rerun_on_resume unless run_id changes (see DynamicNodeScheduler).
        result = await ctx.run_node(
            agent,
            user_message,
            run_id=f"{name}-turn-{turn}",
        )
        if isinstance(result, str):
            reply = result
        elif isinstance(result, Mapping):
            reply = str(
                result.get("output")
                or result.get("message")
                or result.get("text")
                or result
            )
        else:
            reply = "" if result is None else str(result)

        # Unique interrupt_id per turn so adk web shows a fresh RequestInput box.
        turn_interrupt = f"{interrupt}-turn-{turn}"
        yield Event(
            message=reply,
            state={f"{name}_last_reply": reply, turn_key: turn + 1},
        )
        yield RequestInput(
            interrupt_id=turn_interrupt,
            message="Anything else? Reply to continue, or say 'done' to finish.",
        )
        return

    return agent_chat
