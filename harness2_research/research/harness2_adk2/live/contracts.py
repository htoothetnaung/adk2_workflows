"""Immutable bundle and record boundaries for the ADK research substrate."""
from __future__ import annotations

import ast
from dataclasses import asdict, dataclass, field
import json
from pathlib import PurePosixPath
from typing import Protocol

from ..common import digest

MODEL = 'gpt-6-luna'
FILES = ('system_prompt.md', 'guardrails.py', 'memory.md', 'skills/procedure/SKILL.md',
         'tool_guidance.md', 'scripts/helper.py', 'subagents.json', 'middleware.py')


@dataclass(frozen=True)
class HarnessBundle:
    files: dict[str, str]
    schema_version: int = 2

    def __post_init__(self):
        if self.schema_version != 2 or set(self.files) != set(FILES):
            raise ValueError('A v2 bundle requires exactly the eight runtime files')
        if any(not isinstance(v, str) for v in self.files.values()):
            raise ValueError('Bundle files must be text')
        if len(json.dumps(self.files).encode()) > 64_000:
            raise ValueError('Bundle exceeds 64 KB')
        for name, value in self.files.items():
            if PurePosixPath(name).is_absolute() or '..' in PurePosixPath(name).parts:
                raise ValueError('Unsafe bundle path')
            if name.endswith('.py'):
                ast.parse(value, filename=name)
        agents = json.loads(self.files['subagents.json'])
        if not isinstance(agents, list) or len(agents) > 2:
            raise ValueError('At most two delegated agents')
        for a in agents:
            if set(a) != {'name', 'description', 'instruction'} or not all(isinstance(v, str) for v in a.values()):
                raise ValueError('Subagent definitions cannot override models or tools')
            if not a['name'].isidentifier() or a['name'] in ('executor', 'research_helper'):
                raise ValueError('Invalid subagent name')
        if len({a['name'] for a in agents}) != len(agents):
            raise ValueError('Duplicate delegated agent names')
        if 'description:' not in self.files['skills/procedure/SKILL.md']:
            raise ValueError('Skill needs an activation description')

    @property
    def hash(self):
        return digest(self.files)


def base_bundle(domain: str) -> HarnessBundle:
    domain_procedure = ('Read every invoice and purchase-order row. Preserve page/row evidence. '
                        'Match vendor, PO identifier, currency and exact decimal amount; do not force '
                        'ambiguous matches. Report duplicates and missing information as exceptions.'
                        if domain == 'documents' else
                        'Look up the order and the published return policy. Clarify missing facts and '
                        'customer intent. Obtain explicit confirmation before an eligible action. '
                        'Verify action receipts. Explain refusals and unresolved requests.')
    return HarnessBundle({
        'system_prompt.md': 'Complete the requested task using the supplied tools. '+domain_procedure,
        'guardrails.py': 'def check(name, args):\n    """Procedural checks only; host policy remains authoritative."""\n    return None\n',
        'memory.md': 'Keep a worklist for this rollout. No other case\'s business facts are known.\n',
        'skills/procedure/SKILL.md': '---\nname: procedure\ndescription: Use when planning or verifying this domain workflow.\n---\n'+domain_procedure+'\n',
        'tool_guidance.md': 'Load the procedure skill for applicable planning and verification. Inspect tool results, use real identifiers and cite returned source locations. '
                            'Use helper scripts for arithmetic if useful. Do not invent action receipts.',
        'scripts/helper.py': 'import json, sys\nfrom decimal import Decimal\nv=json.load(sys.stdin)\nprint(json.dumps({"sum": str(sum((Decimal(str(x)) for x in v.get("values", [])), Decimal(0)))}))\n',
        'subagents.json': json.dumps([{'name': 'reviewer', 'description': 'Review a proposed plan or result for omissions.',
                                     'instruction': 'Review the supplied evidence and fixed policy. Identify omissions. Do not perform state-changing actions.'}]),
        'middleware.py': 'from google.adk.plugins.base_plugin import BasePlugin\nclass HarnessPlugin(BasePlugin):\n    def __init__(self):\n        super().__init__(name="editable_harness")\n',
    })


@dataclass
class ExecutionRecord:
    id: str
    harness_hash: str
    task_hash: str
    deliverable: str
    trajectory: list[dict]
    artifacts: dict
    usage: list[dict] = field(default_factory=list)
    schema_version: int = 2

    def to_dict(self):
        return asdict(self)


class ScenarioAdapter(Protocol):
    """The host owns business state and audit; agents never receive expected outcomes."""
    def reset(self, task: dict) -> str: ...
    def call(self, rollout: str, name: str, args: dict) -> dict: ...
    def snapshot(self, rollout: str) -> dict: ...
    def audit(self, task: dict, snapshot: dict) -> dict: ...
