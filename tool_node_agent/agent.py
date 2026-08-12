"""Workflow with an MCP tool as a ToolNode (no Agent, no custom class).

McpToolset itself cannot go on a Workflow edge. Resolve individual
BaseTool instances from it with get_tools(), then put those tools on
edges — ADK wraps each as a ToolNode (same as FunctionTool).

node_input to a ToolNode must be a dict of tool kwargs.

Set in .env:
  NEON_API_KEY=...

Try:  adk web  ->  tool_node_agent
"""

import asyncio
import os

from google.adk import Event
from google.adk import Workflow
from google.adk.tools.mcp_tool.mcp_session_manager import (
    StreamableHTTPConnectionParams,
)
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset

neon_api_key = os.getenv("NEON_API_KEY")
if not neon_api_key:
  raise ValueError("Set NEON_API_KEY in your environment or .env file.")

list_projects = McpToolset(
    connection_params=StreamableHTTPConnectionParams(
        url="https://mcp.neon.tech/mcp",
        headers={
            "Authorization": f"Bearer {neon_api_key}",
        },
    ),
    tool_filter=["list_projects"]
)

# Discover tools once at import; pick the ones you want as graph nodes.
# _mcp_tools = {
#     tool.name: tool
#     for tool in lambda tools: await neon_mcp_toolset.get_tools()
# }

# async def get_tool(tool: str):
#   return await neon_mcp_toolset.get_tools(tool)

# list_projects = 


def call_list_projects(node_input: str):
  """ToolNode expects a dict of kwargs matching the tool signature."""
  yield Event(output={})


def present_result(node_input):
  yield Event(message=f"Neon MCP result:\n{node_input}", output=node_input)


root_agent = Workflow(
    name="neon_mcp_workflow",
    edges=[
        ("START", call_list_projects, present_result),
    ],
)
