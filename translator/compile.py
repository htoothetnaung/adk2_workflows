"""Public compile entrypoints."""

from __future__ import annotations

from typing import Any

from google.adk import Workflow

from translator.canvas import canvas_to_structure, load_canvas_file
from translator.ir import AgentNode, Structure
from translator.lower import lower_structure
from translator.normalize import normalize_structure


def compile_structure(
    structure: Structure | list[Any],
    *,
    name: str = "root_agent",
) -> Workflow:
    """Compile nested agents[] IR (or list of dicts) into an ADK 2 Workflow."""
    parsed: Structure = []
    for item in structure:
        if isinstance(item, AgentNode):
            parsed.append(item)
        elif isinstance(item, dict):
            parsed.append(AgentNode.model_validate(item))
        elif isinstance(item, list):
            parsed.append(
                [
                    AgentNode.model_validate(x) if isinstance(x, dict) else x
                    for x in item
                ]
            )
        else:
            parsed.append(item)
    return lower_structure(normalize_structure(parsed), name=name)


def compile_canvas(canvas: dict[str, Any] | str, *, name: str = "root_agent") -> Workflow:
    """Compile Atenxion freeflow canvas JSON (dict or file path) to a Workflow."""
    if isinstance(canvas, str):
        structure = load_canvas_file(canvas)
    else:
        structure = canvas_to_structure(canvas)
    return compile_structure(structure, name=name)
