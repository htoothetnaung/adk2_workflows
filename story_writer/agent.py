from google.adk import Agent, Workflow, Context
from pydantic import BaseModel
from google.adk.apps import App
from google.adk.runners import Runner

write_outline = Agent(
    name="outline_writer",
    instruction="Write a story outline from user request",
    include_contents="default"
)

write_body = Agent(
    name="body_writer",
    instruction="Write a story body from user request {{state}}",
)

root_agent = Workflow(
    name="story_writer",
    edges=[
        ("START", write_outline, write_body)
    ]
)

app = App(root_agent=root_agent)

runner = Runner(app=app)

