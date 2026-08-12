"""Typed nested-agents IR used between canvas extraction and Workflow lowering."""

from __future__ import annotations

from typing import Any, Literal, Union

from pydantic import BaseModel, Field


ModelType = Literal[
    "default",
    "delegator",
    "ifelse",
    "humanapproval",
    "loop",
    "remote_agent",
]


class AgentNode(BaseModel):
    """Leaf or control agent in the nested agents[] IR."""

    name: str
    model_type: ModelType = "default"
    description: str = ""
    instruction: str = ""
    model: str | None = None
    output_key: str | None = None
    output_schema: dict[str, Any] | None = None
    temperature: float | None = None
    # ifelse
    conditions: list[list[str]] | None = None
    default_agent: str | None = None
    # humanapproval
    approval_message: str | None = None
    approval_agent: str | None = None
    rejection_agent: str | None = None
    # nesting: flat = route/parallel candidates; [[...]] = sequential under delegator
    sub_agents: list[Any] = Field(default_factory=list)
    # raw canvas extras (tools, original_name, etc.) — bind later
    extras: dict[str, Any] = Field(default_factory=dict)


StructureItem = Union[AgentNode, list["StructureItem"]]
Structure = list[StructureItem]

# Alias kept for callers that think of ifelse as its own type.
IfElseNode = AgentNode
