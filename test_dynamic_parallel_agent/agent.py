import asyncio
from typing import Any

from google.adk import Context, Workflow
from google.adk.agents import LlmAgent
from google.adk.workflow import BaseNode, node


def make_parallel_supervisor(real_node: BaseNode):
    """Creates a supervisor node that fans a list of inputs out to a worker."""

    @node(name=f"parallel_{real_node.name}", rerun_on_resume=True)
    async def parallel_supervisor(ctx: Context, node_input: list[Any]):
        tasks = []
        for item in node_input:
            tasks.append(
                ctx.run_node(
                    real_node,
                    item,
                    use_sub_branch=True,
                )
            )

        return await asyncio.gather(*tasks)

    return parallel_supervisor


@node(rerun_on_resume=True)
def build_research_tasks(node_input: str):
    return [
        {"topic": node_input, "angle": "market"},
        {"topic": node_input, "angle": "technology"},
        {"topic": node_input, "angle": "risk"},
    ]


research_worker = LlmAgent(
    name="research_worker",
    model="gemini-flash-latest",
    instruction=(
        "Research the {angle} angle for this topic: {topic}. "
        "Return three concise bullet points."
    ),
    output_schema=str,
)

parallel_research = make_parallel_supervisor(research_worker)


@node(rerun_on_resume=True)
def format_parallel_results(node_input: list[str]):
    sections = []
    for index, result in enumerate(node_input, start=1):
        sections.append(f"Result {index}:\n{result}")

    return "\n\n".join(sections)


root_agent = Workflow(
    name="root_agent",
    edges=[
        ("START", build_research_tasks, parallel_research, format_parallel_results),
    ],
)