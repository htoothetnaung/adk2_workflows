import json
from pathlib import Path
from research.harness2_adk2.incident.agent import web_agent

bundle = Path(__file__).with_name('selected.json')
if not bundle.exists():
    raise RuntimeError('No selected bundle exported. Run export-web first.')
root_agent = web_agent(json.loads(bundle.read_text()))
