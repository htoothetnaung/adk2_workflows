from google.adk.agents.llm_agent import LlmAgent
from google.adk.events import RequestInput, Event
from google.adk import Workflow
from google.adk.workflow import JoinNode
from google.adk.agents import Context
from google.genai.types import UserContent
from pydantic import BaseModel
import asyncio

from google.adk.agents import SequentialAgent

uppercaser = LlmAgent(
    name="uppercaser",
    description="Helpful AI assistant",
    instruction="Make the input uppercase"
)

counter = LlmAgent(
    name="counter",
    description="Helpful AI assistant",
    instruction="Count the input characters"
)

reverser = LlmAgent(
    name="reverser",
    description="Helpful AI assistant",
    instruction="Reverse the input"
)

agent_join = JoinNode(
    name="agent_join",
)


root_agent = Workflow(
    name="root_agent",
    edges=[
        ("START", uppercaser, agent_join),
        ("START", counter, agent_join),
        ("START", reverser, agent_join)
    ]
)