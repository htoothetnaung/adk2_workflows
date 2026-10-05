from typing import Literal

from google.adk import Agent, Event, Workflow
from pydantic import BaseModel, Field


class Review(BaseModel):
    decision: Literal["revise", "done"] = Field(
        description="revise sends the story back. done finishes."
    )
    feedback: str = Field(description="What to change. Empty when done.")


write_story = Agent(
    name="story_drafter",
    instruction=(
        "Write a very short story from the user request. "
        "If feedback is present, revise the story with it: {feedback?}"
    ),
    output_key="draft",
    # include_contents="default",
)

review_story = Agent(
    name="story_reviewer",
    instruction=(
        "Review this story. Choose done unless it clearly needs one more pass.\n\n{draft}"
    ),
    output_schema=Review,
    output_key="review",
)


def route_review(node_input: Review):
    return Event(route=node_input.decision, state={"feedback": node_input.feedback})


root_agent = Workflow(
    name="loop_story",
    edges=[
        ("START", write_story, review_story, route_review),
        (route_review, {"revise": write_story}),
    ],
)
