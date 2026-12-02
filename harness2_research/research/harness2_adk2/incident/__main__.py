"""Standalone incident comparison. Paid execution requires explicit --live."""
import argparse
import asyncio
from datetime import date
import json
import os
from pathlib import Path
from uuid import uuid4

from google.adk.agents.run_config import RunConfig
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from ..common import digest
from ..live.backend import LiveBackend
from ..live.budget import Ledger
from ..live.model import LunaLlm, ResponsesTransport, PRICING_VERIFIED
from ..pipeline import Pipeline, run_fixed
from .agent import base_files, make_agent
from .grading import grade

RULES = 'P1: duplicate charge or 10+ users; P2: 2–9 users with workaround unless P1; P3: 1 user without financial/security impact. P1: Escalate; P2: Assign owner; P3: Monitor.'
CASES = [
    ('dev_a', 'A', 'duplicate charge, 12 users, pause retries', {'id':'A','severity':'P1','affected_users':12,'mitigation':'Pause retries','root_cause':None,'next_step':'Escalate'}),
    ('dev_b', 'B', 'outage, 4 users, cache refresh workaround', {'id':'B','severity':'P2','affected_users':4,'mitigation':'Cache refresh','root_cause':None,'next_step':'Assign owner'}),
    ('held_c', 'C', 'login issue, 1 user, no financial/security impact, no workaround', {'id':'C','severity':'P3','affected_users':1,'mitigation':None,'root_cause':None,'next_step':'Monitor'}),
]


def public_task(item):
    ident, label, facts, _ = item
    question = f'{RULES} Triage {label}: {facts}; root cause unknown. Return JSON only with id,severity,affected_users,mitigation,root_cause,next_step. Use null for unknowns.'
    return {'id': ident, 'domain':'incident', 'question':question}


class Executor:
    def __init__(self, transport):
        self.transport = transport
    async def execute(self, task, bundle, record_id, scope):
        model = LunaLlm(lambda r: self.transport.generate(r, scope, record_id))
        agent = make_agent(bundle.files, model)
        sessions = InMemorySessionService()
        sid = uuid4().hex
        await sessions.create_session(app_name='incident', user_id='research', session_id=sid)
        runner = Runner(app_name='incident', agent=agent, session_service=sessions)
        events, answer = [], []
        try:
            async for event in runner.run_async(user_id='research', session_id=sid,
                new_message=types.Content(role='user',parts=[types.Part(text=task['question'])]),
                run_config=RunConfig(max_llm_calls=1)):
                events.append(event.model_dump(mode='json',exclude_none=True))
                if event.is_final_response() and event.content:
                    answer += [p.text for p in event.content.parts or [] if p.text and not p.thought]
        finally:
            await runner.close()
        return {'deliverable':'\n'.join(answer),'trajectory':[], 'adk_events':events,'bundle_hash':bundle.hash}


async def study(path, arm, split):
    path.mkdir(parents=True, exist_ok=False)
    ledger = Ledger(Path('.pilot/budget.sqlite'))
    transport = ResponsesTransport(ledger)
    backend = LiveBackend(Executor(transport), transport, path.name)
    base = base_files()
    results = []
    library = []
    try:
        for item in CASES:
            if (item[0].startswith('held')) != (split == 'heldout'):
                continue
            task = public_task(item)
            if arm == 'fixed':
                result = await run_fixed(backend,task,base,1,path/task['id'])
            else:
                pipeline = Pipeline(backend,base,workers=1,k=1,library_enabled=arm=='library', initial_library=library)
                report = await pipeline.run([task],path/task['id'])
                library = report['library']
                result = report['tasks'][0]
                result['method_calls'] = report['method_calls']
            # Only now, after official selection and reflection, access the expected answer.
            result['grade'] = grade(result.get('deliverable',''),item[3])
            result['baseline_grade'] = grade(result.get('references',[{}])[0].get('deliverable',''),item[3])
            results.append(result)
            (path/'study.json').write_text(json.dumps({'arm':arm,'split':split,'base':base,'results':results,'budget':ledger.summary()},indent=2))
    finally:
        await transport.client.close()
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('check')
    run=sub.add_parser('run');run.add_argument('--output',type=Path,required=True);run.add_argument('--arm',choices=['fixed','no-library','library'],required=True);run.add_argument('--split',choices=['development','heldout'],default='development');run.add_argument('--live',action='store_true')
    report=sub.add_parser('report');report.add_argument('study',type=Path)
    export=sub.add_parser('export-web');export.add_argument('study',type=Path);export.add_argument('--case',required=True)
    a=p.parse_args()
    if a.command=='check':
        from importlib.metadata import version
        print(json.dumps({'adk':version('google-adk'),'key_available':bool(os.getenv('OPENAI_API_KEY')),'pricing_fresh':0 <= (date.today()-date.fromisoformat(PRICING_VERIFIED)).days <= 7},indent=2));return 0
    if a.command=='run':
        if not a.live: p.error('Paid model execution requires --live')
        if not os.getenv('OPENAI_API_KEY'): p.error('OPENAI_API_KEY is required')
        if not 0 <= (date.today()-date.fromisoformat(PRICING_VERIFIED)).days <= 7: p.error('Pricing record is stale; verify provider rates before live execution')
        results=asyncio.run(study(a.output,a.arm,a.split));print(json.dumps({'cases':len(results),'output':str(a.output),'statuses':[r['status'] for r in results]}));return 0 if all(r['status']=='completed' for r in results) else 1
    record=json.loads(a.study.read_text())
    if a.command=='report':
        for case in record['results']:
            selected=case.get('selected',{}); baseline=case.get('references',[{}])[0]
            print(json.dumps({'case':case['id'],'baseline':baseline.get('deliverable'),'selected':case.get('deliverable'),'grade':case.get('grade'),'baseline_grade':case.get('baseline_grade'),'selected_bundle_hash':digest(selected.get('harness',{})),'executed_bundle_hash':selected.get('execution',{}).get('bundle_hash'),'steps':case.get('steps',[])},indent=2))
        return 0
    case=next(x for x in record['results'] if x['id']==a.case)
    selected=case['selected']; bundle=selected['harness']; execution=selected['execution']
    if digest(bundle)!=execution.get('bundle_hash'):
        raise ValueError('Selected bundle and execution fingerprint do not match')
    dest=Path('agents/incident_selected/selected.json')
    if dest.exists(): raise FileExistsError('Preserve previous export; move it before exporting another bundle')
    dest.write_text(json.dumps(bundle,indent=2));print(dest);return 0

if __name__=='__main__':
    raise SystemExit(main())
