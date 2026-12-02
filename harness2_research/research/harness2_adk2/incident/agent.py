"""Shared ADK agent factory for incident executions and native ADK Web."""
from google.adk import Agent
from ..live.model import LunaLlm, ResponsesTransport
from ..live.budget import Ledger
from ..live.contracts import base_bundle
from pathlib import Path


def base_files():
    files = dict(base_bundle('support').files)
    files['system_prompt.md'] = 'Summarize support incidents briefly. Do not assign severity or recommend next steps.'
    files['skills/procedure/SKILL.md'] = '---\nname: procedure\ndescription: Incident triage guidance.\n---\n'
    files['tool_guidance.md'] = 'Use skill procedure when Incident triage guidance.'
    return files


def make_agent(files, llm):
    # Skill content is supplied as instruction text; no skill-loading call is claimed.
    instruction = files['system_prompt.md'] + '\n\n' + files['skills/procedure/SKILL.md']
    return Agent(name='incident_research', model=llm, instruction=instruction, tools=[])


def web_agent(files):
    ledger = Ledger(Path('.pilot/budget.sqlite'))
    transport = ResponsesTransport(ledger)
    return make_agent(files, LunaLlm(lambda request: transport.generate(request, 'adk-web', 'manual')))
