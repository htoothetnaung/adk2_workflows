from typing import Any, Literal

from google.adk import Agent, Context, Event, Workflow
from google.adk.agents import LlmAgent
from google.adk.events import RequestInput
from google.adk.workflow import node
from pydantic import BaseModel, Field


PLAN_REVIEW_INTERRUPT_ID = "trip_plan_review"


class PlanDecision(BaseModel):
    decision: Literal["confirm", "revise", "reject"]
    feedback: str | None = Field(
        default=None,
        description="What should change in the plan when decision is revise.",
    )


def process_trip_request(node_input: str):
    """Stores the initial travel request so revisions do not rely on node_input."""
    yield Event(state={"trip_request": node_input, "feedback": ""})


trip_planner = LlmAgent(
    name="trip_planner",
    description="Drafts and iterates on a trip plan with the user.",
    output_key="trip_plan",
    instruction="""
        You are a trip planner agent. Draft a trip plan based on the
        user's request: "{trip_request}"

        If there is a previous plan, revise it rather than starting over:
        "{trip_plan?}"

        If there is any feedback from the user to revise the plan, please incorporate it: "{feedback?}"

        Always present the full updated plan.
    """,
)


@node(rerun_on_resume=True)
def review_plan(trip_plan: str, ctx: Context):
    review_input = ctx.resume_inputs.get(PLAN_REVIEW_INTERRUPT_ID)
    if not review_input:
        yield RequestInput(
            interrupt_id=PLAN_REVIEW_INTERRUPT_ID,
            message=(
                "Please review the following trip plan. Confirm it, reject it,"
                f" or request revisions with feedback.\n\n---\n{trip_plan}\n---"
            ),
            response_schema=PlanDecision,
        )
        return

    decision, feedback = _parse_plan_review(review_input)
    if decision == "confirm":
        yield Event(route="confirm")
    elif decision == "reject":
        yield Event(route="reject")
    else:
        yield Event(state={"feedback": feedback or ""}, route="revise")


def _parse_plan_review(review_input: Any) -> tuple[str, str | None]:
    """Normalizes structured resume input from RequestInput."""
    if isinstance(review_input, PlanDecision):
        return review_input.decision, review_input.feedback
    if isinstance(review_input, dict):
        return review_input.get("decision", "revise"), review_input.get("feedback")
    if isinstance(review_input, str):
        return review_input, None
    return "revise", str(review_input)


booking_agent = Agent(
    name="booking_agent",
    description="Books the confirmed trip plan.",
    instruction=(
        "Book the following confirmed trip plan and summarize the"
        " bookings you made:\n{trip_plan}"
    ),
)

rejection_agent = Agent(
    name="rejection_agent",
    description="Handles a rejected trip plan.",
    instruction=(
        "The user rejected this trip plan:\n{trip_plan}\n"
        "Acknowledge the rejection and ask what they would like to change."
    ),
)

root_agent = Workflow(
    name="trip_planning_workflow",
    edges=[
        (
            "START",
            process_trip_request,
            trip_planner,
            review_plan,
        ),
        (
            review_plan,
            {
                "confirm": booking_agent,
                "reject": rejection_agent,
                "revise": trip_planner,
            },
        )
    ],
)