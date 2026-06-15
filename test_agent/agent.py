from google.adk.agents.llm_agent import LlmAgent
from google.adk.events import RequestInput, Event
from google.adk import Workflow
from google.adk.agents import Context
from google.genai.types import UserContent
from pydantic import BaseModel
import asyncio

from google.adk.agents import SequentialAgent

hr_agent = LlmAgent(
    name="hr_agent",
    description="HR agent that manages the HR workflow of the project",

)

root_agent = LlmAgent(
    name="manager_agent",
    description="Manager agent that manages the workflow of the project",

)