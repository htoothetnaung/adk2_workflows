"""ADK 1.x -> 2.x migration sample.

A "market research report" pipeline that shows how the three deprecated
workflow agents map onto nested ``Workflow`` nodes, and how data flows
through session ``state`` instead of shared chat history.

------------------------------------------------------------------------
ADK 1.x (deprecated) -- workflow agents nested as sub_agents:

    root = SequentialAgent(sub_agents=[
        intake,
        ParallelAgent(sub_agents=[market, tech, risk]),   # parallel
        SequentialAgent(sub_agents=[outline, draft]),     # sequential
        LoopAgent(sub_agents=[editor, gate], max_iterations=2),  # loop
    ])

ADK 2.x (this file) -- the hierarchy inverts: Workflow is the container,
agents are nodes, and a "sub workflow" is just a nested Workflow used as
a node. Data is passed via output_key -> {placeholder}, NOT chat history.
------------------------------------------------------------------------
"""

from typing import Literal

from google.adk import Agent, Context, Event, Workflow
from google.adk.workflow import JoinNode, node
from pydantic import BaseModel

# Emulates LoopAgent(max_iterations=...). The 2.x loop is a cyclic edge,
# so we count iterations ourselves in state.
MAX_REFINE_ITERATIONS = 2


# ---------------------------------------------------------------------------
# Entry node: extract the topic from the user's request into state.
# single_turn (the default for a graph node): reads node_input, no history.
# ---------------------------------------------------------------------------
intake = Agent(
    name="intake",
    description="Extracts the research topic from the user's request.",
    instruction=(
        "Extract the core research topic from the user's request and restate"
        " it as a concise topic line."
    ),
    output_key="topic",
)


# ---------------------------------------------------------------------------
# PARALLEL stage (replaces ParallelAgent).
# Fan-out = a tuple of nodes; JoinNode waits for ALL of them (fan-in).
# Each worker writes to its own state key so they don't clobber each other.
# ---------------------------------------------------------------------------
market_research = Agent(
    name="market_research",
    description="Researches the market angle.",
    instruction="Analyze the MARKET landscape for: {topic}. Be concise.",
    output_key="market_findings",
)

tech_research = Agent(
    name="tech_research",
    description="Researches the technology angle.",
    instruction="Analyze the TECHNOLOGY landscape for: {topic}. Be concise.",
    output_key="tech_findings",
)

risk_research = Agent(
    name="risk_research",
    description="Researches the risk angle.",
    instruction="Analyze the key RISKS for: {topic}. Be concise.",
    output_key="risk_findings",
)

gather_research = JoinNode(name="gather_research")

research_output = Agent(
    name="research_output",
    description="Outputs the research findings.",
    instruction="Output the research findings for: {topic}. Be concise."
    "Market: {market_findings}\n"
    "Tech: {tech_findings}\n"
    "Risk: {risk_findings}",
    output_key="research_findings",
)

market_research = Agent(...)

tech_research = Agent(...)

risk_research = Agent(...)

gather_research = JoinNode(name="gather_research")

parallel_research = Workflow(
    name="parallel_research",
    max_concurrency=3,
    edges=[
        ("START", market_research, gather_research),
        ("START", tech_research, gather_research),
        ("START", risk_research, gather_research),
        (gather_research, research_output),
    ],
)


# ---------------------------------------------------------------------------
# SEQUENTIAL stage (replaces SequentialAgent).
# A chain is just nodes listed in order. Each reads upstream results from
# state via {placeholder} and writes its own output_key.
# ---------------------------------------------------------------------------
# outline_writer = Agent(
#     name="outline_writer",
#     description="Builds a report outline from the research.",
#     instruction=(
#         "Create a tight outline for a report on {topic} using these findings:\n"
#         "- Market: {market_findings}\n"
#         "- Tech: {tech_findings}\n"
#         "- Risk: {risk_findings}"
#     ),
#     output_key="outline",
# )

# draft_writer = Agent(
#     name="draft_writer",
#     description="Writes the first draft from the outline.",
#     instruction="Write a first draft of the report from this outline:\n{outline}",
#     output_key="draft",S
# )

outline_writer = Agent(...)

draft_writer = Agent(...)

@node()
async def sequential_writing(input: str, ctx: Context):
    outline = await ctx.run_node(outline_writer, input)
    draft = await ctx.run_node(draft_writer, outline)
    yield Event(state={"outline": outline, "draft": draft})

writing_pipeline = Workflow(
    name="writing_pipeline",
    edges=[
        ("START", sequential_writing),
    ],
)




# ---------------------------------------------------------------------------
# LOOP stage (replaces LoopAgent).
# A loop is a back-edge: editor -> quality_gate -> {revise: editor, done: ...}.
# quality_gate decides whether to iterate again, counting in state.
# ---------------------------------------------------------------------------
editor = Agent(
    name="editor",
    description="Revises the draft, optionally using reviewer feedback.",
    instruction=(
        "Improve this report draft. If feedback is present, address it.\n\n"
        "Draft:\n{draft}\n\nFeedback (if any): {refine_feedback?}"
    ),
    output_key="draft",
)


@node
def quality_gate(draft: str, ctx: Context):
    """Routes back to the editor until MAX_REFINE_ITERATIONS is reached."""
    iteration = ctx.state.get("refine_iteration", 0) + 1
    if iteration >= MAX_REFINE_ITERATIONS:
        yield Event(state={"refine_iteration": iteration}, route="done")
    else:
        yield Event(
            state={
                "refine_iteration": iteration,
                "refine_feedback": "Tighten the argument and add a clear conclusion.",
            },
            route="revise",
        )


def finalize(draft: str):
    """Terminal node: emit the polished draft as the workflow output."""
    yield Event(output=draft, message=draft)


refine_loop = Workflow(
    name="refine_loop",
    edges=[
        ("START", editor, quality_gate),
        (quality_gate, {"revise": editor, "done": finalize}),
    ],
)


# ---------------------------------------------------------------------------
# Top-level workflow: nested Workflows used as nodes, chained in sequence.
# This is the 2.x replacement for the nested 1.x workflow-agent tree.
# ---------------------------------------------------------------------------
root_agent = Workflow(
    name="market_research_report",
    edges=[
        ("START", intake, parallel_research, writing_pipeline, refine_loop),
    ],
)
