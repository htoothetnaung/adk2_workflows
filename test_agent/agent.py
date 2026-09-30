from google.adk.agents.llm_agent import LlmAgent
from google.adk.events import RequestInput, Event
from google.adk import Workflow, Agent
from google.adk.workflow import JoinNode
from google.adk.agents import Context
from google.genai.types import UserContent
from pydantic import BaseModel
import asyncio
from google.adk.tools.mcp_tool.mcp_session_manager import (
    StreamableHTTPConnectionParams,
)
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset
import os

# from google.adk.agents import SequentialAgent

# uppercaser = LlmAgent(
#     name="uppercaser",
#     description="Helpful AI assistant",
#     instruction="Make the input uppercase"
# )

# counter = LlmAgent(
#     name="counter",
#     description="Helpful AI assistant",
#     instruction="Count the input characters"
# )

# reverser = LlmAgent(
#     name="reverser",
#     description="Helpful AI assistant",
#     instruction="Reverse the input"
# )

# agent_join = JoinNode(
#     name="agent_join",
# )


# root_agent = Workflow(
#     name="root_agent",
#     edges=[
#         ("START", uppercaser, agent_join),
#         ("START", counter, agent_join),
#         ("START", reverser, agent_join)
#     ]
# )

neon_api_key = os.getenv("NEON_API_KEY")
if not neon_api_key:
  raise ValueError("Set NEON_API_KEY in your environment or .env file.")

neon_mcp_toolset = McpToolset(
    connection_params=StreamableHTTPConnectionParams(
        url="https://mcp.neon.tech/mcp",
        headers={
            "Authorization": f"Bearer {neon_api_key}",
        },
    ),
)

root_agent = Agent(
    name="root_agent",
    tools=[neon_mcp_toolset],
    description="A helpful AI assistant that can list projects",
    instruction="List the projects",
)