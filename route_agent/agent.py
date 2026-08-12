from typing import Literal

from google.adk import Agent
from google.adk import Event
from google.adk import Workflow
from pydantic import BaseModel



class InputCategory(BaseModel):
  category: Literal["question", "statement", "other"]



def process_input(node_input: str):
  return Event(state={"input": node_input})


classify_input = Agent(
    name="classify_input",
    instruction=(
        "Based on this input, decide which category it belongs to: {input}. If given chat history, also take that into account."
    ),
    output_schema=InputCategory,
    output_key="category",
)


def route_on_category(category: InputCategory):
  """Yields an Event with a specific route based on the classification."""
  yield Event(route=category.category)


answer_question = Agent(
    name="answer_question",
    instruction="""Answer the question: {input}""",
    include_contents="default",
)


comment_on_statement = Agent(
    name="comment_on_statement",
    instruction="""Comment on the statement: {input}""",
    include_contents="default",
)


def handle_other():
  yield Event(
      message="Sorry I can only anwer questions or comment on statements."
  )


root_agent = Workflow(
    name="root_agent",
    edges=[
        ("START", process_input, classify_input, route_on_category),
        (
            route_on_category,
            {
                "question": answer_question,
                "statement": comment_on_statement,
                "other": handle_other,
            },
        ),
    ],
)