from google.adk import Context, Event, Workflow
from google.adk.agents import LlmAgent
from google.adk.workflow import node
from pydantic import BaseModel, Field

MAX_REVIEW_ITERATIONS = 3


class ReviewResult(BaseModel):
    findings: str = Field(
        description=(
            "Code review findings. Return an empty string if the code is correct "
            "and no fixes are needed."
        )
    )


@node(rerun_on_resume=True)
def process_input(node_input: str):
    return Event(state={"user_request": node_input})

coder_agent = LlmAgent(
    name="generator_agent",
    model="gemini-flash-latest",
    instruction="Write python code for user request. Put 4 bugs in the code. Don't include any comments in the code.",
    output_schema=str,
    output_key="code",
)

code_reviewer_agent = LlmAgent(
    name="code_reviewer_agent",
    model="gemini-flash-latest",
    instruction=(
        "Review the Python code for bugs, syntax errors, runtime errors, and "
        "logic issues. Return concise findings. If the code is correct, return "
        "an empty string for findings.\n\nCode:\n{code}"
    ),
    output_schema=ReviewResult,
    output_key="review",
)


fixer_agent = LlmAgent(
    name="fixer_agent",
    model="gemini-flash-latest",
    instruction="""Refactor current code {code} only one bug at a time.
        Based on code review findings: {findings}""",
    output_schema=str,
)

@node(rerun_on_resume=True) # workflow node
async def code_workflow(ctx: Context, user_request: str):
    code = await ctx.run_node(coder_agent, user_request)
    review_result = await ctx.run_node(code_reviewer_agent, {"code": code})
    findings = review_result["findings"]
    review_iteration = 0

    while findings and review_iteration < MAX_REVIEW_ITERATIONS:
        review_iteration += 1
        yield Event(
            state={
                "code": code,
                "findings": findings,
                "review_iteration": review_iteration,
            }
        )
        code = await ctx.run_node(fixer_agent, {"code": code, "findings": findings})

        review_result = await ctx.run_node(code_reviewer_agent, {"code": code})
        findings = review_result["findings"]

    # return code
    yield Event(output=code)

root_agent = Workflow(
    name="root_agent",
    edges=[
        ("START", process_input, code_workflow),
    ],
)