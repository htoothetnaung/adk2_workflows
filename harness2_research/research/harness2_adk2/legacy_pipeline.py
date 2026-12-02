# HISTORICAL CUSTOM IMPLEMENTATION. Not used by active CLI or live study.
"""Bounded Harness² protocol pilot. Default outcomes are scripted, not measurements."""
from __future__ import annotations

import asyncio
import hashlib
import json
from importlib.metadata import version
from copy import deepcopy
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

from google.adk import Workflow
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.workflow import JoinNode, node
from google.genai import types


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def harness(value: Any) -> dict[str, str]:
    if not isinstance(value, dict) or not value:
        raise ValueError('Expected a nonempty text-component harness')
    if any(not isinstance(k, str) or not isinstance(v, str) for k, v in value.items()):
        raise ValueError('Harness component names and contents must be text')
    if len(json.dumps(value)) > 100_000:
        raise ValueError('Harness exceeds the pilot size limit')
    return deepcopy(value)


class Backend(Protocol):
    """Inject separately isolated stage agents; payloads contain no hidden scores."""
    async def call(self, stage: str, payload: dict) -> dict: ...


class AdkGraph:
    """Execute a bounded fan-out / join phase using actual ADK nodes and Runner."""
    def __init__(self, workers: int):
        if type(workers) is not int or not 1 <= workers <= 16:
            raise ValueError('workers must be an integer from 1 to 16')
        self.workers = workers
        self.events: list[dict] = []

    async def batch(self, jobs: list[tuple[str, Any]]) -> list[dict]:
        if not jobs:
            raise ValueError('A graph phase needs at least one job')
        join = JoinNode(name='phase_join')
        edges = []
        cancelled = False
        for name, operation in jobs:
            def wrap(operation):
                async def invoke(ctx, node_input):
                    nonlocal cancelled
                    try:
                        result = await operation()
                    except asyncio.CancelledError:
                        cancelled = True
                        raise
                    if not isinstance(result, dict):
                        raise ValueError('A stage must return an object')
                    return result
                return invoke
            stage_node = node(wrap(operation), name=name, rerun_on_resume=False)
            edges.extend([('START', stage_node), (stage_node, join)])
        graph = Workflow(name='harness2_phase', edges=edges, max_concurrency=self.workers)
        sessions = InMemorySessionService()
        sid = uuid4().hex
        await sessions.create_session(app_name='h2_research', user_id='research', session_id=sid)
        runner = Runner(app_name='h2_research', agent=graph, session_service=sessions)
        final = None
        try:
            async for event in runner.run_async(
                user_id='research', session_id=sid,
                new_message=types.Content(role='user', parts=[types.Part(text='Run research phase')]),
            ):
                self.events.append({'author': event.author, 'has_output': event.output is not None})
                if event.output is not None:
                    final = event.output
        finally:
            await runner.close()
        if cancelled:
            raise asyncio.CancelledError()
        names = [name for name, _ in jobs]
        if not isinstance(final, dict) or set(final) != set(names):
            raise RuntimeError('ADK phase did not produce every joined branch')
        return [final[name] for name in names]


class Pipeline:
    def __init__(self, backend: Backend, base: dict, *, mode='parallel', k=1, workers=4,
                 library_enabled=True, initial_library=None):
        if mode not in ('parallel', 'sequential'):
            raise ValueError('Unknown recursion mode')
        if type(k) is not int or not 1 <= k <= 5:
            raise ValueError('k must be an integer from 1 to 5')
        self.backend, self.base = backend, harness(base)
        self.library_enabled = library_enabled
        self.mode, self.k = mode, k
        self.graph = AdkGraph(workers)
        self.library: list[dict] = deepcopy(initial_library or []) if library_enabled else []
        self.results: list[dict] = []
        self._started = False

    async def run(self, tasks: list[dict], output: Path | None = None) -> dict:
        if self._started:
            raise ValueError('Create a new pipeline for each stream')
        self._started = True
        ids = [t['id'] for t in tasks]
        if len(ids) != len(set(ids)):
            raise ValueError('Task IDs must be unique')
        # A run directory is immutable evidence: never overwrite a previous run.
        if output is not None:
            output.mkdir(parents=True, exist_ok=False)
        for task in deepcopy(tasks):
            if len(json.dumps(task)) > 2_000_000:
                raise ValueError('Task/source corpus exceeds the pilot context limit')
            snapshot = deepcopy(self.library)
            domain = task.get('domain', 'harness2')
            relevant = [entry for entry in snapshot if entry['domain'] == domain] if self.library_enabled else []
            ctx = {'task': task, 'library': relevant, 'base': deepcopy(self.base)}
            trace: list[dict] = []

            async def call(stage, **payload):
                # Each actor receives an isolated JSON payload, never shared mutable state.
                if stage == 'select':
                    request = deepcopy({'task': task, **payload})
                elif stage == 'execute':
                    request = deepcopy({'task': task, **payload})
                else:
                    request = deepcopy({**ctx, **payload})
                response = await self.backend.call(stage, request)
                if not isinstance(response, dict):
                    raise ValueError(f'{stage} returned a non-object')
                trace.append({'stage': stage, 'request': request, 'response': deepcopy(response)})
                return deepcopy(response)

            async def execute(h, record_id):
                h = harness(h)
                reply = await call('execute', harness=h, record_id=record_id)
                if not isinstance(reply.get('deliverable'), str) or not isinstance(reply.get('trajectory'), list):
                    raise ValueError('Execution requires deliverable and trajectory')
                return {**reply, 'id': record_id, 'harness_hash': digest(h),
                        'task_hash': digest(task), 'sources_hash': digest(task.get('sources', []))}

            try:
                refs = await self.graph.batch([
                    (f'reference_{i}', lambda i=i: execute(self.base, f'reference_{i}'))
                    for i in range(self.k)
                ])
                evidence = deepcopy(refs)
                current = deepcopy(self.base)
                steps, finals = [], []
                rounds = 1 if self.mode == 'parallel' else self.k
                width = self.k if self.mode == 'parallel' else 1
                for step in range(rounds):
                    parent = deepcopy(current)
                    prior = deepcopy(evidence)
                    async def propose(scope, index):
                        reply = await call('propose', scope=scope, index=index,
                                           current=parent, evidence=prior)
                        candidate = harness(reply.get('harness'))
                        return {'id': f'{step}_{scope}_{index}', 'scope': scope,
                                'parent_hash': digest(parent), 'harness': candidate,
                                'changes': {key: value for key, value in candidate.items() if parent.get(key) != value},
                                'removed_components': sorted(set(parent) - set(candidate)),
                                'rationale': reply.get('rationale', ''),
                                'expected_observation': reply.get('expected_observation', '')}
                    candidates = await self.graph.batch([
                        (f'proposal_{scope}_{i}', lambda scope=scope, i=i: propose(scope, i))
                        for scope in ('INV', 'DOM') for i in range(width)
                    ])
                    probes = await self.graph.batch([
                        (f'probe_{i}', lambda c=c: execute(c['harness'], 'probe_' + c['id']))
                        for i, c in enumerate(candidates)
                    ])
                    pool = [{'candidate': c, 'execution': e} for c, e in zip(candidates, probes)]
                    available = prior + probes
                    async def compose(index):
                        reply = await call('compose', index=index, current=parent,
                                           candidates=pool, evidence=available)
                        successor = harness(reply.get('harness'))
                        cited = reply.get('evidence_ids', [])
                        allowed = {e['id'] for e in available}
                        if not isinstance(cited, list) or any(x not in allowed for x in cited):
                            raise ValueError('Composer cited unknown evidence')
                        if digest(successor) != digest(parent) and not cited:
                            raise ValueError('A changed harness needs supporting evidence')
                        return {'id': f'final_{step}_{index}', 'harness': successor,
                                'evidence_ids': cited, 'rationale': reply.get('rationale', '')}
                    composed = await self.graph.batch([
                        (f'compose_{i}', lambda i=i: compose(i)) for i in range(width)
                    ])
                    successors = await self.graph.batch([
                        (f'successor_{i}', lambda c=c: execute(c['harness'], 'run_' + c['id']))
                        for i, c in enumerate(composed)
                    ])
                    step_finals = [{**c, 'execution': e} for c, e in zip(composed, successors)]
                    finals.extend(step_finals)
                    steps.append({'parent_hash': digest(parent), 'prior_evidence_ids': [e['id'] for e in prior],
                                  'candidates': pool, 'compositions': step_finals})
                    evidence.extend(probes + successors)
                    current = deepcopy(composed[0]['harness'])
                if self.k > 1:
                    # Anonymous IDs only: neither harness, stage index nor trace is shown.
                    options = {f'output_{i}': f for i, f in enumerate(finals)}
                    selection = await call('select', outputs=[
                        {'id': key, 'deliverable': value['execution']['deliverable']}
                        for key, value in options.items()
                    ])
                    if selection.get('selected_id') not in options:
                        raise ValueError('Selector must choose an existing output')
                    selected = options[selection['selected_id']]
                else:
                    selected = finals[0]
                result = {'id': task['id'], 'status': 'delivered', 'mode': self.mode, 'k': self.k,
                          'base_hash': digest(self.base), 'library_snapshot_ids': [e['id'] for e in relevant],
                          'references': refs, 'steps': steps, 'selected': deepcopy(selected),
                          'deliverable': selected['execution']['deliverable']}
                # Capture delivery before reflection; no library update can precede delivery.
                trace.append({'stage': 'deliver', 'selected_id': selected['id']})
                reflection = await call('reflect', adopted=selected, record=result, evidence=evidence)
                if type(reflection.get('add_entry')) is not bool:
                    raise ValueError('Reflection add_entry must be a boolean')
                if reflection['add_entry'] and self.library_enabled:
                    cited = reflection.get('evidence_ids', [])
                    allowed = {e['id'] for e in evidence}
                    lessons = reflection.get('lessons')
                    if (not isinstance(cited, list) or not cited or any(x not in allowed for x in cited)
                            or not isinstance(lessons, list) or not lessons
                            or any(not isinstance(x, str) or not x.strip() for x in lessons)):
                        raise ValueError('Library entry needs supported lessons and valid evidence')
                    self.library.append({'id': f'entry_{task["id"]}', 'domain': domain,
                                         'source_task': task['id'], 'harness': selected['harness'],
                                         'lessons': lessons, 'applicability': reflection.get('applicability', ''),
                                         'evidence_ids': cited})
                result['reflection'] = reflection
                result['status'] = 'completed'
            except asyncio.CancelledError:
                raise
            except Exception as error:
                result = {'id': task['id'], 'status': 'failed', 'error': str(error),
                          'delivered_before_failure': any(e['stage'] == 'deliver' for e in trace),
                          'library_snapshot_ids': [e['id'] for e in relevant]}
            result['trace'] = trace
            result['library_after_ids'] = [e['id'] for e in self.library]
            self.results.append(result)
            if output is not None:
                temporary = output / 'run.json.tmp'
                temporary.write_text(json.dumps(self.report(), indent=2) + '\n')
                temporary.replace(output / 'run.json')
        return self.report()

    def report(self):
        return {'mode': self.mode, 'k': self.k, 'workers': self.graph.workers,
                'adk_version': version('google-adk'),
                'model': getattr(self.backend, 'model', None),
                'base_harness': deepcopy(self.base),
                'tasks': deepcopy(self.results),
                'library': deepcopy(self.library), 'adk_events': deepcopy(self.graph.events),
                'backend': type(self.backend).__name__}


class ScriptedBackend:
    """Authored scenarios: useful edits, a harmful shortcut, ambiguous evidence."""
    async def call(self, stage, p):
        scenario = p['task'].get('scenario', 'helpful')
        if stage == 'execute':
            h = p['harness']
            observed = [] if scenario == 'ambiguous' else [
                k for k, v in h.items() if k in ('draft', 'sources') and v != 'skip dissent'
            ]
            return {'deliverable': 'Scripted report' if 'draft' in observed else 'Scripted incomplete notes',
                    'trajectory': [{'observed_components': observed}], 'observed': observed,
                    'label': 'teaching fixture; not a measured outcome'}
        if stage == 'propose':
            h = deepcopy(p['current'])
            if p['scope'] == 'INV':
                transferable = next((e for e in p['library'] if 'draft' in e['harness']), None)
                h['draft'] = transferable['harness']['draft'] if transferable else 'draft early'
            else:
                h['sources'] = 'skip dissent' if scenario == 'harmful' else 'claim-to-source matrix'
            return {'harness': h, 'rationale': 'Scripted proposal based on the current scenario'}
        if stage == 'compose':
            h, cited = deepcopy(p['current']), []
            for item in p['candidates']:
                c, e = item['candidate'], item['execution']
                key = 'draft' if c['scope'] == 'INV' else 'sources'
                if key in e['observed']:
                    h[key] = c['harness'][key]
                    cited.append(e['id'])
            return {'harness': h, 'evidence_ids': cited, 'rationale': 'Retain observed compatible edits only'}
        if stage == 'select':
            return {'selected_id': p['outputs'][0]['id']}
        if stage == 'reflect':
            adopted = p['adopted']
            changed = digest(adopted['harness']) != digest(p['base'])
            return {'add_entry': changed and scenario != 'ambiguous',
                    'lessons': ['Drafting early supported report completion in this scripted case.'],
                    'evidence_ids': adopted['evidence_ids']}
        raise ValueError('Unknown stage: ' + stage)
