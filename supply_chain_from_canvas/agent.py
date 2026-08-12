"""Supply chain agent compiled from canvas JSON via the translator.

Try with: adk web → supply_chain_from_canvas
"""

from pathlib import Path

from translator.compile import compile_canvas

_CANVAS = Path(__file__).resolve().parent.parent / "supply_chain_agent" / "supply_chain_agent.json"

root_agent = compile_canvas(str(_CANVAS), name="supply_chain_from_canvas")
