"""History-aware agents inside a Workflow (ADK 2.4).

Why mode='chat' after START looked "stuck"
-----------------------------------------
When ADK builds a Workflow graph node from an LlmAgent with mode='chat'
(or 'task'), it sets wait_for_output=True. The node only advances to the
next edge when it yields Event(output=...) or Event(route=...).

But the chat path in run_llm_agent_as_node does NOT call
process_llm_agent_output, so a normal model reply never sets event.output.
Result: intake_chat replies, enters WAITING, and on the next user message
it runs again — forever. Router never starts.

Official docs also say chat returns control only via manual transfer, and
chat-mode agents cannot sit after non-START nodes. In practice, chat as a
Workflow graph node that should hand off to router/downstream is not a
supported happy path in 2.4.0.

What works for conversation history in a Workflow
-------------------------------------------------
1. Mid-graph history (recommended):
     mode='single_turn' + include_contents='default'
   One shot per visit, but the model can read prior session turns.

2. Multi-turn clarification before routing:
     function node + RequestInput (HITL), then single_turn agents.

3. True chat coordinator (not a Workflow graph):
     root Agent(mode='chat') with task/single_turn sub_agents.

Try with:  adk web  ->  history_aware_workflow_agent
"""

from typing import Literal

from google.adk import Agent
from google.adk import Context
from google.adk import Event
from google.adk import Workflow
from google.adk.events import RequestInput
from google.adk.workflow import node
from google.adk.tools.google_search_tool import google_search
from google.genai.types import GenerateContentConfig, ToolConfig
from pydantic import BaseModel


class RouteDecision(BaseModel):
  route: Literal["summarize", "research"]


def store_input(node_input: str):
  """Keep the latest user text in state for later nodes / templates."""
  yield Event(state={"user_message": node_input})


# ---------------------------------------------------------------------------
# Pattern 1: history-aware single_turn (advances the graph every turn).
# include_contents='default' overrides the Workflow auto 'none'.
# ---------------------------------------------------------------------------
history_aware_router = Agent(
    wait_for_output=True,
    name="history_aware_router",
    mode="single_turn",
    include_contents="default",
    description="Routes using the full conversation so far.",
    instruction=(
        "Read the conversation history and the latest user message.\n"
        "Choose a route:\n"
        "- summarize: user wants a recap / advice from the conversation\n"
        "- research: user wants a focused fact-finding task\n\n"
        "Latest user message:\n{user_message}"
    ),
    output_schema=RouteDecision,
    output_key="decision",
)


@node
def pick_route(decision: RouteDecision):
  yield Event(route=decision.route)


history_aware_summarizer = Agent(
    name="history_aware_summarizer",
    mode="single_turn",
    include_contents="default",
    description="Summarizes the conversation using prior turns.",
    instruction=(
        "Summarize the conversation so far in 2-3 bullet points.\n"
        "Use prior session turns, not only the latest message.\n"
        "End with one suggested next step."
    ),
    output_key="summary",
)


# ---------------------------------------------------------------------------
# Pattern 2: multi-turn clarification via RequestInput, then continue.
# This is the supported HITL path inside a Workflow (not mode='chat').
# ---------------------------------------------------------------------------
@node(rerun_on_resume=True)
def clarify_topic(user_message: str, ctx: Context):
  resume = ctx.resume_inputs.get("clarify_topic")
  if not resume:
    yield RequestInput(
        interrupt_id="clarify_topic",
        message=(
            "I can research that. What exactly should I focus on?\n"
            f"(Original request: {user_message})"
        ),
    )
    return

  yield Event(state={"research_topic": resume}, route="ready")


class ResearchOutput(BaseModel):
  findings: str
  confidence: Literal["low", "medium", "high"]


# Task agents cannot be static Workflow edge targets; dispatch via ctx.run_node.
researcher = Agent(
    name="researcher",
    mode="task",
    description="Researches a topic and returns structured findings.",
    instruction=(
        "Research the topic. Ask clarifying questions if needed, then call"
        " finish_task with findings and confidence."
    ),
    tools=[google_search],
    output_schema=ResearchOutput,
    generate_content_config=GenerateContentConfig(
      tool_config=ToolConfig(include_server_side_tool_invocations=True)
    )
)


@node(rerun_on_resume=True)
async def run_research(research_topic: str, ctx: Context):
  result = await ctx.run_node(researcher, research_topic)
  yield Event(
      state={"research": result},
      message=f"Research complete: {result}",
      route="done",
  )


def finalize(ctx: Context):
  summary = ctx.state.get("summary")
  research = ctx.state.get("research")
  if summary:
    yield Event(message=f"Summary:\n{summary}", output=summary)
  elif research:
    yield Event(message=f"Research:\n{research}", output=research)
  else:
    yield Event(message="Done.")


root_agent = Workflow(
    name="history_aware_workflow",
    edges=[
        ("START", store_input, history_aware_router, pick_route),
        (
            pick_route,
            {
                "summarize": history_aware_summarizer,
                "research": clarify_topic,
            },
        ),
        (history_aware_summarizer, finalize),
        (clarify_topic, {"ready": run_research}),
        (run_research, {"done": finalize}),
    ],
)
