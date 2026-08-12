from google.adk import Context
from google.adk import Event, Workflow
from google.adk.agents import LlmAgent, Agent
from google.adk.workflow import node
from pydantic import BaseModel, Field
from typing import Literal
from datetime import datetime

class Feedback(BaseModel):
  grade: Literal["tech-related", "unrelated"] = Field(
      description=(
          "Decide if the headline is related to technology or software"
          " engineering."
      ),
  )
  feedback: str = Field(
      description=(
          "If the headline is unrelated to technology, provide feedback on how"
          " to make it more tech-focused."
      ),
  )

@node(rerun_on_resume=True)
def process_input(node_input: str):
  """Puts user input in the state."""
  current_datetime = str(datetime.now())
  return Event(state={"topic": node_input, "current_datetime": current_datetime})


research_topic = LlmAgent(
    name="research_topic",
    instruction="""
    Research the topic "{topic}".
    The current time is {current_datetime}.
    Generate 3 research points about the topic.
    """,
    output_key="research",
)

generate_headline = Agent(
    name="generate_headline",
    instruction="""
    Generate a summary headline from the research {research?}
    If feedback is provided, take it into account.
    The feedback: {feedback?}
    The current time is {current_datetime}.
    """,
    sub_agents=[
        research_topic,
    ]
)


evaluate_headline = Agent(
    name="evaluate_headline",
    instruction="""
    Grade whether the headline is related to technology or software engineering.
    """,
    output_schema=Feedback,
    output_key="feedback",
)


def route_headline(node_input: Feedback):
  return Event(route=node_input.grade)


root_agent = Workflow(
    name="root_agent",
    edges=[
        (
            "START",
            process_input,
            generate_headline,
            evaluate_headline,
            route_headline,
        ),
        (route_headline, {"unrelated": generate_headline}),
    ],
)