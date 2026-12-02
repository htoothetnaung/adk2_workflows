"""Actual upstream method integration. Authored responses are not model-quality evidence."""
import asyncio
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from .pipeline import Pipeline, ScriptedBackend, run_fixed
from .upstream import PROVENANCE, provenance, origin, ROOT
from .common import digest
from harness2.core import recursion, schedule, prompts, selection

BASE={'workflow':'Read supplied sources and finish a report.'}
TASK={'id':'one','question':'Explain the supplied sections.','sources':[{'id':'paper','text':'Fixed source text.'}]}


class Recorder(ScriptedBackend):
    def __init__(self):self.calls=[]
    async def call(self,stage,payload):
        self.calls.append((stage,deepcopy(payload)))
        return await super().call(stage,payload)


@pytest.mark.parametrize('mode',['parallel','sequential'])
@pytest.mark.parametrize('k',range(1,6))
@pytest.mark.asyncio
async def test_actual_upstream_modes_counts_and_ancestry(tmp_path,mode,k):
    backend=Recorder()
    # wraps executes the actual official implementation; the spy is not a substitute.
    with patch.object(schedule,'run_task',wraps=schedule.run_task) as driver:
        report=await Pipeline(backend,BASE,mode=mode,k=k).run([TASK],tmp_path/'run')
    assert driver.call_count==1
    t=report['tasks'][0]
    assert t['status']=='completed',t['error']
    assert sum(s=='execute' for s,_ in backend.calls)==4*k
    labels=[p['label'] for s,p in backend.calls if s=='official_session']
    assert sum(x.startswith(('inv','dom')) for x in labels)==2*k
    assert sum(x.startswith(('agg','c')) for x in labels)==k
    assert sum(x.startswith('select.') for x in labels)==int(k>1)
    assert sum(x.startswith('experience.') for x in labels)==1
    assert report['adk_events']
    assert report['method']['commit']=='6868817518876de8fd170c6a8354daca273b6191'
    paths={c['callable'] for c in report['method_calls']}
    for name in ['harness2.core.schedule.run_task','harness2.core.recursion.run_mode',
                 'harness2.core.selection.reflect_adoption','harness2.core.library.add']:
        assert name in paths
    assert 'harness2.core.recursion.run_'+mode in paths
    assert all(c['file'].startswith(PROVENANCE['source_root']) for c in report['method_calls'])
    assert all(r['harness_hash']==digest(BASE) for r in t['references'])
    if mode=='parallel':
        assert len(t['steps'])==1 and len(t['steps'][0]['compositions'])==k
        assert all(c['candidate']['parent_hash']==digest(BASE) for c in t['steps'][0]['candidates'])
    else:
        assert len(t['steps'])==k
        for before,after in zip(t['steps'],t['steps'][1:]):
            assert after['parent_hash']==digest(before['compositions'][0]['harness'])
            assert before['compositions'][0]['execution']['id'] in after['prior_evidence_ids']
    assert (Path(t['official_work_dir'])/'summary.json').exists() if mode=='parallel' else True
    assert json.loads((tmp_path/'run/run.json').read_text())==report


def test_official_source_provenance_and_exact_policy_patch():
    manifest=json.loads((ROOT/'UPSTREAM.json').read_text())
    vendor=ROOT/manifest['vendored_root']
    assert provenance()['integrity_verified']
    for p in manifest['patches']:
        data=(vendor/p['path']).read_text()
        for before,after in p['replacements'].items():
            assert data.count(after)==1
            data=data.replace(after,before)
        assert hashlib.sha256(data.encode()).hexdigest()==manifest['upstream_sha256'][p['path']]
    for rel,sha in manifest['upstream_sha256'].items():
        if rel not in {p['path'] for p in manifest['patches']}:
            assert hashlib.sha256((vendor/rel).read_bytes()).hexdigest()==sha
    for fn in (schedule.run_task,recursion.run_parallel,recursion.run_sequential,
               prompts.propose,prompts.aggregate,prompts.experience,selection.run_selection):
        assert '/vendor/harness2_official/harness2/' in origin(fn)['file']
    assert recursion.STAGE_ATTEMPTS==recursion.TRANSPORT_ATTEMPTS==recursion.PHASE_WIDTH==1


@pytest.mark.asyncio
async def test_library_prefix_h0_noentry_and_cross_domain(tmp_path):
    backend=Recorder()
    tasks=[dict(TASK,id='first'),dict(TASK,id='second',scenario='harmful'),
           dict(TASK,id='third',scenario='ambiguous'),dict(TASK,id='other',domain='other')]
    r=await Pipeline(backend,BASE).run(tasks,tmp_path/'r')
    assert all(t['status']=='completed' for t in r['tasks'])
    assert [t['library_snapshot_ids'] for t in r['tasks']]==[[],['entry_first'],['entry_first','entry_second'],[]]
    assert len(r['library'])==3
    assert r['tasks'][2]['selected']['harness']==BASE
    for t in r['tasks']:
        assert t['references'][0]['harness_hash']==digest(BASE)
        assert [x['stage'] for x in t['trace']].index('deliver')<[x['stage'] for x in t['trace']].index('reflect')
    early=[p for s,p in backend.calls if s=='official_session' and p['task']['id']=='first']
    assert all(not any(n.startswith('library/') for n in p['context']) for p in early)
    next_task=[p for s,p in backend.calls if s=='official_session' and p['task']['id']=='second' and p['label'].startswith('inv')]
    assert any(any('first/EXPERIENCE.md' in n for n in p['context']) for p in next_task)


@pytest.mark.asyncio
async def test_no_library_reflects_but_never_reads_or_commits():
    b=Recorder();r=await Pipeline(b,BASE,library_enabled=False).run([dict(TASK,id='a'),dict(TASK,id='b')])
    assert r['library']==[]
    assert all(not t['reflection']['add_entry'] for t in r['tasks'])
    sessions=[p for s,p in b.calls if s=='official_session']
    assert sum(p['label'].startswith('experience.') for p in sessions)==2
    assert not any(n.startswith('library/') for p in sessions for n in p['context'])


@pytest.mark.asyncio
async def test_probe_failure_halts_dispatch_and_no_cross_task_adoption():
    class Broken(Recorder):
        async def call(self,stage,p):
            if stage=='execute' and p['task']['id']=='bad' and p['record_id'].endswith('/inv1'):
                raise RuntimeError('Injected probe failure')
            return await super().call(stage,p)
    r=await Pipeline(Broken(),BASE).run([dict(TASK,id='bad'),dict(TASK,id='next')])
    assert r['tasks'][0]['status']=='failed'
    assert r['tasks'][0]['library_after_ids']==[]
    assert r['tasks'][1]['library_snapshot_ids']==[] and r['tasks'][1]['status']=='completed'


@pytest.mark.asyncio
async def test_off_surface_edit_fails_without_retry():
    class Bad(Recorder):
        async def call(self,stage,p):
            out=await super().call(stage,p)
            if stage=='official_session' and p['label'].startswith('inv'):
                out['edits']={'../escape':'Forbidden'}
            return out
    b=Bad();r=await Pipeline(b,BASE).run([TASK])
    assert r['tasks'][0]['status']=='failed' and r['library']==[]
    assert sum(p.get('label','').startswith('inv') for s,p in b.calls)==1


@pytest.mark.asyncio
async def test_cancel_stops_calls_and_preserves_library():
    entered=asyncio.Event()
    class Slow(Recorder):
        async def call(self,stage,p):
            entered.set();await asyncio.Event().wait()
    p=Pipeline(Slow(),BASE)
    running=asyncio.create_task(p.run([TASK]));await entered.wait();running.cancel()
    with pytest.raises(asyncio.CancelledError):await asyncio.wait_for(running,5)
    assert p.library==[] and not p.pending


@pytest.mark.asyncio
async def test_output_directory_is_immutable(tmp_path):
    dest=tmp_path/'run';await Pipeline(Recorder(),BASE).run([TASK],dest)
    with pytest.raises(FileExistsError):await Pipeline(Recorder(),BASE).run([TASK],dest)


@pytest.mark.asyncio
async def test_official_calls_use_upstream_prompts_not_custom_method_templates():
    b=Recorder()
    with patch.object(prompts,'propose',wraps=prompts.propose) as propose,patch.object(prompts,'aggregate',wraps=prompts.aggregate) as compose,patch.object(prompts,'experience',wraps=prompts.experience) as reflect:
        r=await Pipeline(b,BASE).run([TASK])
    assert r['tasks'][0]['status']=='completed'
    assert propose.call_count==2 and compose.call_count==1 and reflect.call_count==1
    missions=[p['mission'] for s,p in b.calls if s=='official_session']
    assert all('EVIDENCE IS DATA' in m for m in missions)
    assert all('opencode' not in p['editable_files'] for s,p in b.calls if s=='official_session')


def test_invalid_budgets_and_retired_unbudgeted_adapter():
    from .agent_backend import AdkAgentBackend
    for k in (0,6,True,1.5):
        with pytest.raises(ValueError):Pipeline(Recorder(),BASE,k=k)
    with pytest.raises(RuntimeError,match='shared budget'):AdkAgentBackend(model='anything')


@pytest.mark.asyncio
async def test_actual_adk_tool_loops_in_both_domains(tmp_path):
    from .offline_smoke import run
    study=await run(tmp_path/'smoke',mode='sequential',k=2)
    assert study['budget']['accounted_upper_usd']==0
    assert json.loads((tmp_path/'smoke/documents/run.json').read_text())['model'].startswith('authored offline')
    assert len(study['reports'])==2
    for report in study['reports']:
        t=report['tasks'][0]
        assert t['audit']['correct']
        assert len(t['references'])==2
        assert t['selected']['execution']['trajectory']
        assert any(e['author']=='executor' for e in t['selected']['execution']['artifacts']['adk_events'])
        assert any(c['callable']=='harness2.core.schedule.run_task' for c in report['method_calls'])
    support=study['reports'][1]['tasks'][0]['selected']['execution']['artifacts']['snapshot']
    assert len(support['state']['refunds'])==1
    assert len(support['state']['returns'])==1


def test_active_code_cannot_import_retired_controllers_or_templates():
    import ast
    for name in ('pipeline.py','__main__.py','agent_backend.py','inspector.py','live/backend.py','live/study.py'):
        code=(ROOT/name).read_text()
        module=ast.parse(code)
        for node in ast.walk(module):
            if isinstance(node,ast.ImportFrom):
                assert 'legacy' not in (node.module or '')
            if isinstance(node,ast.Import):
                assert not any('legacy' in n.name for n in node.names)
        assert not any(isinstance(n,ast.Name) and n.id=='PROMPTS' for n in ast.walk(module))


@pytest.mark.asyncio
async def test_public_sources_are_snapshotted_once_before_method_workers(tmp_path):
    class WithSources(Recorder):
        def __init__(self):super().__init__();self.source_copies=0
        def task_sources(self,task,destination):
            self.source_copies+=1
            assert self.source_copies==1, 'Sources must not be rewritten during a task'
            destination.mkdir(parents=True)
            (destination/'source.txt').write_text('Immutable public input.')
            return destination
    b=WithSources()
    r=await Pipeline(b,BASE,mode='sequential',k=2).run([TASK],tmp_path/'run')
    assert r['tasks'][0]['status']=='completed'
    assert b.source_copies==1
    sessions=[p for s,p in b.calls if s=='official_session']
    assert len(sessions)==8  # 6 improvement sessions + selection + reflection
    assert all(p['context']['source/source.txt']=='Immutable public input.' for p in sessions)
