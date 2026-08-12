"""Name / placeholder normalization for ADK 2 Workflow nodes."""

from __future__ import annotations

import re
from typing import Any

from translator.ir import AgentNode, Structure, StructureItem

_PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z_][\w.]*)\s*\}\}")
_NON_ID = re.compile(r"[^A-Za-z0-9_-]+")


def sanitize_id(name: str) -> str:
    """Map display names to ADK-safe ids: ^[A-Za-z][A-Za-z0-9_-]*$."""
    cleaned = _NON_ID.sub("_", name.strip()).strip("_")
    if not cleaned:
        cleaned = "agent"
    if cleaned[0].isdigit():
        cleaned = f"a_{cleaned}"
    return cleaned.lower()


def rewrite_placeholder(expr: str) -> str:
    """Rewrite Atenxion ``{{ Output.x }}`` style placeholders to dotted paths."""

    def _sub(match: re.Match[str]) -> str:
        path = match.group(1)
        parts = path.split(".")
        if parts and parts[0] in {"Output", "output"} and len(parts) > 1:
            parts = parts[1:]
        if parts and parts[0] == "state" and len(parts) > 1:
            parts = parts[1:]
        return ".".join(parts) if parts else path

    return _PLACEHOLDER_RE.sub(_sub, expr)


def normalize_node(node: AgentNode) -> AgentNode:
    data = node.model_dump()
    original = node.extras.get("original_name", node.name)
    data["name"] = sanitize_id(node.name)
    data["extras"] = {**node.extras, "original_name": original}
    if node.default_agent:
        data["default_agent"] = sanitize_id(node.default_agent)
    if node.approval_agent:
        data["approval_agent"] = sanitize_id(node.approval_agent)
    if node.rejection_agent:
        data["rejection_agent"] = sanitize_id(node.rejection_agent)
    if node.conditions:
        data["conditions"] = [
            [rewrite_placeholder(cond), sanitize_id(target)]
            for cond, target in node.conditions
        ]
    if node.sub_agents:
        data["sub_agents"] = normalize_structure(node.sub_agents)
    return AgentNode.model_validate(data)


def normalize_structure(structure: Structure | list[Any]) -> Structure:
    out: Structure = []
    for item in structure:
        if isinstance(item, AgentNode):
            out.append(normalize_node(item))
        elif isinstance(item, dict):
            out.append(normalize_node(AgentNode.model_validate(item)))
        elif isinstance(item, list):
            out.append(normalize_structure(item))
        else:
            raise TypeError(f"Unsupported IR item: {type(item)!r}")
    return out
