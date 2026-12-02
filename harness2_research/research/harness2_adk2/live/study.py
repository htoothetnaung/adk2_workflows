"""Balanced, budget-limited study controller. Audit never feeds improvement."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import time
from uuid import uuid4

from ..pipeline import Pipeline, digest, run_fixed
from ..upstream import PROVENANCE
from .backend import LiveBackend
from .budget import Ledger, MAX_RESERVATION
from .contracts import MODEL, base_bundle
from .model import ResponsesTransport, PRICING_VERIFIED, PRICING_SOURCE
from .sandbox import DockerExecutor
from .scenarios import DOMAINS, Environments, deterministic_documents, write_json

ARMS = ('fixed','repeated_fixed','h2_no_library','h2_library')
PHASES = [('one_step','parallel',1),('parallel_k2','parallel',2),('sequential_k2','sequential',2)]
LEDGER_PATH = Path(__file__).resolve().parents[1]/'.pilot'/'budget.sqlite'


def task_order(tasks, domain: str, seed=42):
    tasks = sorted([t for t in tasks if t['domain']==domain and t['split']=='study'],key=lambda t:t['id'])
    # First three test a recurring procedure on new identities, then a case where
    # blanket reuse is inappropriate. This is fixed before any model outcomes.
    head = [0,6,3 if domain=='documents' else 1]
    tail = [i for i in range(len(tasks)) if i not in head]
    if seed!=42:
        random.Random(seed).shuffle(head)
    random.Random(seed).shuffle(tail)
    return [tasks[i] for i in head+tail]


async def fixed_task(backend, task, base, n: int) -> dict:
    return await run_fixed(backend, task, base, n)


async def run_study(workspace: Path, *, cases=3, seed=42, through='sequential_k2',preflight_info=None) -> dict:
    if type(cases) is not int or not 1<=cases<=12 or seed not in (42,7,19) or through not in [p[0] for p in PHASES]:
        raise ValueError('Invalid frozen study configuration')
    if not preflight_info or not preflight_info.get('ready'):
        raise RuntimeError('A successful live preflight is required')
    envs = Environments(workspace/'dataset')
    ledger = Ledger(LEDGER_PATH)
    transport = ResponsesTransport(ledger)
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid4().hex[:8]
    output = workspace/'runs'/run_id
    output.mkdir(parents=True,exist_ok=False)
    executor = DockerExecutor(envs,transport,output/'rollouts',image=preflight_info['image_id'])
    phase_count = [x[0] for x in PHASES].index(through)+1
    orders = {d:task_order(list(envs.tasks.values()),d,seed)[:cases] for d in DOMAINS}
    planned = [{'phase':phase,'mode':mode,'k':k,'domain':domain,'task_id':orders[domain][i]['id'],
                'arm':arm,'status':'not_run'} for phase,mode,k in PHASES[:phase_count]
               for i in range(cases) for domain in DOMAINS for arm in ARMS]
    study = {'schema_version':2,'label':'live model experiment; synthetic business tasks',
             'method':PROVENANCE,'model':MODEL,'adk_version':'2.14.0','run_id':run_id,'seed':seed,'configured_orders':[42,7,19],
             'dataset_hash':digest(json.loads((workspace/'dataset/fingerprint.json').read_text())),
             'preflight':preflight_info,
             'price_record':{'verified':PRICING_VERIFIED,'source':PRICING_SOURCE},
             'comparison_note':'Repeated fixed uses 4k executor runs plus selection. Same $0.50 per-case ceiling; '
                               'actual total compute differs and is reported, not assumed equal.',
             'planned':planned,'reports':[],'smoke':[],'deterministic_documents':[], 'status':'running'}
    from importlib.metadata import version
    import platform
    study['runtime_versions']={n:version(n) for n in ('google-adk','openai','pypdf','reportlab')}
    study['runtime_versions']['python']=platform.python_version()
    for task in orders['documents']:
        snapshot = deterministic_documents(envs,task)
        study['deterministic_documents'].append({'task_id':task['id'],'snapshot':snapshot,'audit':envs.audit(task,snapshot)})
    state: dict[str,dict] = {}
    def save():
        study['budget'] = ledger.summary()
        write_json(output/'study.json',study)
        from .visual import write_study_inspector
        write_study_inspector(study,output/'inspector.html')
    save()
    try:
        for domain in DOMAINS:
            task = next(t for t in envs.tasks.values() if t['domain']==domain and t['split']=='development')
            backend = LiveBackend(executor,transport,run_id+'/smoke/'+domain)
            record = await backend.call('execute',{'task':task,'harness':base_bundle(domain).files,'record_id':'smoke'})
            study['smoke'].append({'domain':domain,'execution':record,'audit':envs.audit(task,record['artifacts']['snapshot'])})
            save()
            if not record['trajectory'] or not any('error' not in a['result'] for a in record['trajectory']):
                raise RuntimeError('Tool smoke check produced no successful host-recorded tool operation')
        for cell in planned:
            key = '/'.join([cell['phase'],cell['domain'],cell['arm']])
            task = envs.tasks[cell['task_id']]
            prior = state.setdefault(key,{'phase':cell['phase'],'mode':cell['mode'],'k':cell['k'],'arm':cell['arm'],
                    'domain':cell['domain'],'base_harness':base_bundle(cell['domain']).files,
                    'tasks':[],'library':[],'adk_events':[],'method':PROVENANCE,'model':MODEL,'adk_version':'2.14.0',
                    'backend':'LiveBackend','label':'live model experiment; synthetic business tasks'})
            backend = LiveBackend(executor,transport,run_id+'/'+key)
            before = ledger.summary()
            started=time.perf_counter()
            try:
                if cell['arm'] in ('fixed','repeated_fixed'):
                    result = await fixed_task(backend,task,prior['base_harness'],1 if cell['arm']=='fixed' else 4*cell['k'])
                else:
                    p = Pipeline(backend,prior['base_harness'],mode=cell['mode'],k=cell['k'],workers=1,
                                 library_enabled=cell['arm']=='h2_library',initial_library=prior['library'])
                    report = await p.run([task],output/key/task['id'])
                    result = report['tasks'][0]
                    prior['method']=report['method']
                    prior.setdefault('method_calls',[]).extend(report['method_calls'])
                    prior['library'],events = report['library'],report['adk_events']
                    prior['adk_events'].extend(events)
                # Audit is attached only after improvement/selection/reflection have finished.
                if result['status']=='completed':
                    result['audit'] = envs.audit(task,result['selected']['execution']['artifacts']['snapshot'])
                cell['status'] = result['status']
            except Exception as error:
                result = {'id':task['id'],'status':'failed','error':type(error).__name__+': '+str(error)[:200]}
                cell['status'] = 'failed'
            after = ledger.summary()
            result['accounted_upper_usd'] = after['accounted_upper_usd']-before['accounted_upper_usd']
            result['estimated_usd'] = after['standard_estimate_usd']-before['standard_estimate_usd']
            result['elapsed_seconds']=round(time.perf_counter()-started,3)
            prior['tasks'].append(result)
            study['reports'] = list(state.values())
            save()
            if after['pending'] or round(after['accounted_upper_usd']*1_000_000)+MAX_RESERVATION > 2_700_000:
                study['status']='budget_stopped';break
        else:
            study['status']='finished' if all(c['status']=='completed' for c in planned) else 'finished_with_failures'
    except Exception as error:
        study['status']='blocked';study['error']=type(error).__name__+': '+str(error)[:200]
    finally:
        write_json(output/'model_calls.json',transport.calls)
        study['completed_cells']=sum(c['status']=='completed' for c in planned)
        study['failed_cells']=sum(c['status']=='failed' for c in planned)
        study['not_run_cells']=sum(c['status']=='not_run' for c in planned)
        study['paired_cases']=sum(all(c['status']=='completed' for c in planned if
            (c['phase'],c['domain'],c['task_id'])==(phase,domain,tid))
            for phase,domain,tid in {(c['phase'],c['domain'],c['task_id']) for c in planned})
        save()
        await transport.client.close()
    return {'output':str(output),'status':study['status'],'completed_cells':study['completed_cells'],
            'failed_cells':study['failed_cells'],'not_run_cells':study['not_run_cells'],'budget':study['budget']}
