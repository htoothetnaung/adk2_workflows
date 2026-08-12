"""Smoke tests for the translator (run: python -m translator.tests.smoke)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from google.adk import Workflow

from translator.canvas import canvas_to_structure
from translator.compile import compile_canvas, compile_structure
from translator.ir import AgentNode
from translator.normalize import normalize_structure, rewrite_placeholder, sanitize_id


def test_sanitize_and_placeholders():
    assert sanitize_id("Content Analyzing Agent") == "content_analyzing_agent"
    assert "route" in rewrite_placeholder('{{ output.route }} == "market_pulse"')
    assert rewrite_placeholder('{{ Output.assist_type }} == "Product"').startswith(
        "assist_type"
    )


def test_compile_minimal_delegator():
    structure = [
        AgentNode(
            name="Intent Router",
            model_type="delegator",
            instruction="Route to trip or pre_trip.",
            sub_agents=[
                AgentNode(name="trip_planning", instruction="Plan a trip."),
                AgentNode(name="pre_trip", instruction="Pre-trip tips."),
            ],
        )
    ]
    wf = compile_structure(structure, name="delegator_root")
    assert isinstance(wf, Workflow)
    assert wf.name == "delegator_root"


def test_supply_chain_canvas():
    path = REPO / "supply_chain_agent" / "supply_chain_agent.json"
    canvas = json.loads(path.read_text())
    structure = normalize_structure(canvas_to_structure(canvas))
    assert structure, "expected non-empty structure from supply chain canvas"
    assert any(
        isinstance(x, AgentNode) and x.model_type in {"default", "ifelse"}
        for x in structure
    )
    wf = compile_canvas(canvas, name="supply_chain_root")
    assert isinstance(wf, Workflow)
    assert wf.name == "supply_chain_root"
    # Analyzer + ifelse fusion should produce a routed workflow
    assert wf.edges


def main():
    test_sanitize_and_placeholders()
    print("ok: sanitize/placeholders")
    test_compile_minimal_delegator()
    print("ok: delegator compile")
    test_supply_chain_canvas()
    print("ok: supply_chain canvas compile")
    print("all smoke tests passed")


if __name__ == "__main__":
    main()
