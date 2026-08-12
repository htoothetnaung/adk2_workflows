"""Runnable spike: RequestInput clarify + classifier → Event(route) → chat loops.

Downstream specialists keep talking via RequestInput until the user says done.
Try with: adk web → translator_spike_delegator
"""

from __future__ import annotations

from typing import Any, Literal

from google.adk import Agent, Context, Event, Workflow
from google.adk.events import RequestInput
from google.adk.workflow import node
from pydantic import BaseModel, Field

_DONE_REPLIES = frozenset({"done", "exit", "quit", "bye", "end", "thanks", "thank you"})


class RouteDecision(BaseModel):
    route: Literal["billing", "technical", "general"]
    reason: str = Field(default="", description="Why this route was chosen")
    needs_clarify: bool = Field(
        default=False,
        description="True if the user message is too vague to route confidently",
    )


def store_input(node_input: str):
    yield Event(state={"user_message": node_input})


classifier = Agent(
    name="intent_classifier",
    # mode="task",
    description="Classifies support intents",
    instruction=(
        "Classify the user message into billing, technical, or general.\n"
        "If the message is too vague to classify, set needs_clarify=true.\n"
        "User message: {user_message}"
    ),
    output_schema=RouteDecision,
    output_key="decision",
)


@node(rerun_on_resume=True)
async def intent_router(ctx: Context):
    """Composite delegator: optional RequestInput, then route downstream."""
    resume = ctx.resume_inputs.get("intent_clarify")
    message = resume if resume else ctx.state.get("user_message", "")

    if resume:
        yield Event(
            state={"user_message": message if isinstance(message, str) else str(message)}
        )

    decision = await ctx.run_node(classifier, ctx.state.get("user_message", message))
    if isinstance(decision, dict):
        route = decision["route"]
        needs_clarify = decision.get("needs_clarify", False)
        reason = decision.get("reason", "")
    else:
        route = decision.route
        needs_clarify = decision.needs_clarify
        reason = decision.reason

    if needs_clarify and not resume:
        yield RequestInput(
            interrupt_id="intent_clarify",
            message=(
                "I want to route you correctly. Are you asking about billing, "
                "a technical issue, or something general?"
            ),
        )
        return

    yield Event(
        route=route,
        state={"delegator_reason": reason},
        message=f"Routing to {route}",
    )


def _format_agent_reply(result: Any) -> str:
    if result is None:
        return ""
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        for key in ("output", "message", "text", "response"):
            if key in result and result[key]:
                return str(result[key])
        return str(result)
    return str(result)


def make_agent_chat_loop(*, name: str, agent: Agent, interrupt_id: str | None = None):
    """Wrap a single_turn agent in a RequestInput conversation loop.

    Flow per visit / resume:
      1. If resume is a done-word → emit output and finish the node (end invocation).
      2. Else treat resume as the next user_message (first visit uses existing state).
      3. Run the agent with a **new run_id each turn** (ADK caches completed
         ``ctx.run_node`` children across ``rerun_on_resume`` by default),
         show its reply, then RequestInput for the next turn.
    """
    interrupt = interrupt_id or f"{name}_chat"
    turn_key = f"{name}_turn"

    @node(name=name, rerun_on_resume=True)
    async def agent_chat(ctx: Context):
        resume = _latest_resume(ctx.resume_inputs, interrupt)
        if resume is not None:
            text = _resume_text(resume)
            if text.strip().lower() in _DONE_REPLIES:
                yield Event(
                    message="Ending this conversation. Thanks!",
                    output="ended",
                )
                return
            user_message = text
            yield Event(state={"user_message": text})
        else:
            user_message = ctx.state.get("user_message", "")

        turn = int(ctx.state.get(turn_key, 0) or 0)
        # Unique run_id so resume does not fast-forward the prior agent completion.
        result = await ctx.run_node(
            agent,
            user_message,
            run_id=f"{name}-turn-{turn}",
        )
        reply = _format_agent_reply(result)
        # Unique interrupt_id per turn: adk web keys the RequestInput box by
        # function-call id; reusing the same id after a response hides the box.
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


def _latest_resume(resume_inputs: Any, interrupt: str) -> Any | None:
    """Pick the newest resume for this chat loop (supports per-turn interrupt ids)."""
    if not resume_inputs:
        return None
    if interrupt in resume_inputs:
        return resume_inputs[interrupt]
    matches: list[tuple[int, Any]] = []
    prefix = f"{interrupt}-turn-"
    for key, value in resume_inputs.items():
        if not isinstance(key, str) or not key.startswith(prefix):
            continue
        try:
            matches.append((int(key[len(prefix) :]), value))
        except ValueError:
            matches.append((-1, value))
    if not matches:
        return None
    matches.sort(key=lambda item: item[0], reverse=True)
    return matches[0][1]


def _resume_text(resume: Any) -> str:
    if isinstance(resume, str):
        return resume
    if isinstance(resume, dict):
        for key in ("result", "text", "message", "response"):
            if key in resume and resume[key] is not None:
                return str(resume[key])
    return str(resume)


billing_agent = Agent(
    name="billing_agent",
    mode="single_turn",
    include_contents="default",
    instruction=(
        "You are a billing specialist. Answer helpfully and concisely.\n"
        "Latest user message: {user_message}"
    ),
)

technical_agent = Agent(
    name="technical_agent",
    # mode="single_turn",
    include_contents="default",
    instruction=(
        "You are a technical support specialist. Answer helpfully and concisely.\n"
        "Latest user message: {user_message}"
    ),
)

general_agent = Agent(
    name="general_agent",
    mode="single_turn",
    include_contents="default",
    instruction=(
        "You are a general support assistant. Answer helpfully and concisely.\n"
        "Latest user message: {user_message}"
    ),
)

billing_chat = make_agent_chat_loop(name="billing_chat", agent=billing_agent)
technical_chat = make_agent_chat_loop(name="technical_chat", agent=technical_agent)
general_chat = make_agent_chat_loop(name="general_chat", agent=general_agent)


root_agent = Workflow(
    name="translator_spike_delegator",
    edges=[
        ("START", store_input, intent_router),
        (
            intent_router,
            {
                "billing": billing_chat,
                "technical": technical_chat,
                "general": general_chat,
            },
        ),
    ],
)
