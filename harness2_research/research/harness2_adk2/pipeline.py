"""ADK and evidence adapters around the pinned official Harness2 task driver.

Method scheduling, prompts, selection, reflection and library decisions are upstream.
The legacy controller is retained separately for historical records/tests only.
"""
from __future__ import annotations

import asyncio
from copy import deepcopy
from importlib.metadata import version
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
from uuid import uuid4

from google.adk import Workflow
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.workflow import JoinNode, node
from google.genai import types

from .common import digest
from .upstream import PROVENANCE, provenance
from harness2.core import schedule, selection, tree
from harness2.core.library import Library
from harness2.core.proposer import Proposer, ProposerError, Reply
from harness2.core.spec import BenchSpec, BenchPrompts, ChannelSpec
from .surface_text import register

register()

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


class AdkSurface:
    name = 'adk'

    def __init__(self, base):
        self.base = base
        self.business = 'system_prompt.md' in base

    def surface(self):
        on = tuple(k for k in self.base if not k.startswith(('skills/', 'scripts/')))
        if not self.business:
            on = tuple(dict.fromkeys((*on, 'draft', 'sources')))
        return tree.SurfaceSpec(name='adk' if self.business else 'adk_teaching', always_on=on, always_on_max=64000,
            always_on_cap_reason='Isolated research bundle cap', skill_dir='skills',
            skill_name_rule='must_match', trigger_hint='Mention {name} in tool guidance.',
            autotrigger_file='tool_guidance.md' if self.business else 'workflow',
            trigger_line='Use skill {name} when {desc}.', subagent_requires_mode=False,
            plugin_dir=None, hooks_file=None)

    def clean(self, files):
        return files if self.business else {k:v for k,v in files.items() if v}


class AdkBenchmarkAdapter:
    """Official BenchmarkAdapter: scenario execution and evidence formatting only."""
    def __init__(self, owner, tasks, root, loop):
        self.owner, self.root, self.loop = owner, root, loop
        self.by_id = {t['id']:t for t in tasks}
        self.substrate = AdkSurface(owner.base)
        # Upstream channel values describe CLI transport; our Proposer subclass supplies
        # ADK instead. The opencode token is never used to launch a CLI or choose a model.
        channel = ChannelSpec('opencode', 'openai/gpt-6-luna', effort='none')
        self.spec = BenchSpec(name='atenxion', runs_root=root/'official',
            install_mode='workspace_config', prompts=BenchPrompts(
                work='complete the supplied task with its fixed policy and available tools',
                inv_levers='planning, completeness, verification and tool-use procedures',
                dom_levers='domain-specific interpretation and matching or return procedures',
                selection_checks='Use the supplied facts and policy; never invent actions.'),
            channels={'proposer':channel,'selector':channel}, allow_subagents=True,
            leak_globs=('expected.json','audit/**'), state_deliverable=False)
        self.records = {}
        self.run_harnesses = {}
        provider = getattr(owner.backend, 'task_sources', None)
        # Freeze public input once, before upstream's worker threads read it.
        self.sources = {t['id']: provider(t, root/'source'/t['id']) if provider else None for t in tasks}
        self.failed = False
        self.cancelled = threading.Event()
        self.trace = []
        self.base_dir = root/'base'
        tree.write_tree(self.substrate.surface(), owner.base, self.base_dir, stubs=False)

    def tasks(self, split='all'):
        return list(self.by_id)

    def domain_of(self, task_id):
        return self.by_id[task_id].get('domain','harness2')

    def task_prompt(self, task_id):
        # Only public task inputs. Hidden audit outcomes never enter the method.
        return json.dumps(self.by_id[task_id], ensure_ascii=False)

    def task_files(self, task_id):
        return self.sources[task_id]

    def base_harness(self):
        return self.base_dir

    def validate_tree(self, files):
        if self.substrate.business:
            from .live.contracts import HarnessBundle
            HarnessBundle(files)
        elif set(files)-set(self.substrate.surface().always_on):
            raise ValueError('Unexpected teaching harness path')

    def dispatch(self, stage, payload):
        if self.cancelled.is_set() or self.failed:
            raise ProposerError('Task halted; no further model dispatch', attempts=0)
        future = asyncio.run_coroutine_threadsafe(self.owner.dispatch(stage,payload),self.loop)
        self.owner.pending.add(future)
        try:
            return future.result()
        finally:
            self.owner.pending.discard(future)

    def execute(self, task_id, harness_dir, run_id, *, timeout=None):
        if run_id in self.records:
            return self.root/'executions'/run_id
        h = self.substrate.clean(tree.read_tree(self.substrate.surface(), harness_dir or self.base_dir))
        payload={'task':self.by_id[task_id], 'harness':h, 'record_id':run_id}
        try:
            record=self.dispatch('execute',payload)
        except BaseException:
            self.failed=True
            raise
        record={**record,'id':run_id,'harness_hash':digest(h),
                'task_hash':digest(payload['task']),'sources_hash':digest(payload['task'].get('sources',[]))}
        self.records[run_id]=record
        self.run_harnesses[run_id]=h
        dest=self.root/'executions'/run_id
        dest.mkdir(parents=True,exist_ok=False)
        (dest/'execution.json').write_text(json.dumps(record,indent=2))
        (dest/'actions.json').write_text(json.dumps(record.get('trajectory',[]),indent=2))
        return dest

    def read_record(self, directory):
        return json.loads((Path(directory)/'execution.json').read_text())

    def delivered(self, run_dir):
        return bool(self.read_record(run_dir).get('deliverable','').strip())

    def trajectory(self, run_dir, *, obs_trunc):
        # Host records are authoritative. No synthetic success labels or audit injected.
        record=self.read_record(run_dir)
        return '[ACTION]/[OBSERVATION]\n'+json.dumps(record.get('trajectory',[]),ensure_ascii=False)

    def deliverable_text(self, run_dir):
        return self.read_record(run_dir).get('deliverable','')

    def deliverable_files(self, run_dir):
        return {'answer.txt':self.deliverable_text(run_dir)}

    def deliverable_assets(self, run_dir):
        return [Path(run_dir)/'actions.json']

    def deliverable_assets_note(self, names):
        return 'Host-recorded tool actions for candidate {anon}: actions.json; inspect these receipts.'

    def deliverable_assets_line(self, shown):
        return 'context/candidates/<id>/actions.json: authoritative tool arguments and results.\n' 

    def score(self, *args):
        raise RuntimeError('Hidden audit runs outside the online method')


class AdkProposer(Proposer):
    """File-session/ADK transport adapter, leaving official missions unchanged."""
    def __init__(self, adapter):
        super().__init__(adapter.spec.channels['proposer'],attempts=1)
        self.adapter=adapter

    def call(self, mission, context_dir, label, **kwargs):
        if self.adapter.failed or self.adapter.cancelled.is_set():
            raise ProposerError('Task halted before improvement call')
        context_dir=Path(context_dir)
        contents={}
        for path in sorted(context_dir.rglob('*')):
            if path.is_symlink():
                raise ProposerError('Symlink in improvement evidence')
            if not path.is_file():
                continue
            name=path.relative_to(context_dir).as_posix()
            if path.suffix.lower()=='.pdf':
                from pypdf import PdfReader
                contents[name]='\n'.join(f'Page {i+1}: {p.extract_text()}' for i,p in enumerate(PdfReader(path).pages))
            else:
                contents[name]=path.read_text()
        if len(json.dumps(contents).encode())>1_500_000:
            raise ProposerError('Evidence exceeds adapter context envelope; no silent truncation')
        editable=sorted(self.adapter.substrate.surface().always_on)
        if self.adapter.substrate.business:
            from .live.contracts import FILES
            editable=list(FILES)
        task=self.adapter.by_id[self.adapter.current_task]
        if task.get('domain') == 'incident':
            editable = ['system_prompt.md', 'skills/procedure/SKILL.md']
        payload={'task':task,'mission':mission,'label':label,'context':contents,'editable_files':editable}
        try:
            reply=self.adapter.dispatch('official_session',payload)
            edits=reply.get('edits',{})
            if not isinstance(reply.get('text'),str) or not isinstance(edits,dict):
                raise ValueError('Invalid file-session reply')
            if kwargs.get('harvest') is None and edits:
                raise ValueError('Selection/reflection cannot edit the execution harness')
            if any(k not in editable or not isinstance(v,str) for k,v in edits.items()):
                raise ValueError('Session edited outside fixed ADK surface')
            for name,body in edits.items():
                target=context_dir/'harness'/name
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_text(body)
            result=Reply(label=label,text=reply['text'],ok=True,attempts=1,
                         cost_usd=float(reply.get('accounted_upper_usd',0.0)),
                         workspace=context_dir/'harness' if kwargs.get('harvest') else None,
                         channel='adk-direct-openai')
            self._calls.append(result)
            self.adapter.trace.append({'stage':'official_session','label':label,
                'mission_sha256':digest(mission),'context_files':list(contents),'response':reply})
            return result
        except Exception as exc:
            self.adapter.failed=True
            raise ProposerError('ADK file-session failed: '+type(exc).__name__,attempts=1) from exc


class ControlledLibrary(Library):
    """Experimental arm and failure gate; storage/format remain upstream."""
    def __init__(self, *args, adapter, enabled, **kwargs):
        super().__init__(*args,**kwargs)
        self.adapter,self.enabled=adapter,enabled

    def context_dir(self):
        return super().context_dir() if self.enabled else None

    def add(self,*args,**kwargs):
        if not self.enabled or self.adapter.failed or self.adapter.cancelled.is_set():
            return None
        return super().add(*args,**kwargs)


class Pipeline:
    """Compatibility facade; the actual task loop is core.schedule.run_task."""
    def __init__(self,backend,base,*,mode='parallel',k=1,workers=4,library_enabled=True,initial_library=None):
        if mode not in ('parallel','sequential') or type(k) is not int or not 1<=k<=5:
            raise ValueError('Expected parallel/sequential and k=1..5')
        if not isinstance(base,dict) or not base or any(not isinstance(v,str) for v in base.values()):
            raise ValueError('Expected nonempty text harness')
        self.backend,self.base,self.mode,self.k=backend,deepcopy(base),mode,k
        self.graph=AdkGraph(workers)
        self.library_enabled=library_enabled
        self.library=deepcopy(initial_library or []) if library_enabled else []
        self.pending=set()
        self.started=False

    async def dispatch(self,stage,payload):
        return (await self.graph.batch([('adk_'+stage,lambda:self.backend.call(stage,payload))]))[0]

    async def run(self,tasks,output=None):
        if self.started:
            raise ValueError('Create a new pipeline for each stream')
        self.started=True
        provenance()  # fail before execution if pinned source changed
        if len({t['id'] for t in tasks})!=len(tasks) or any(not re.fullmatch(r'[A-Za-z0-9_-]+',t['id']) for t in tasks):
            raise ValueError('Task IDs must be distinct safe names')
        if output is not None:
            root=Path(output);root.mkdir(parents=True,exist_ok=False)
        else:
            root=Path(tempfile.mkdtemp(prefix='h2-official-'))
        adapter=AdkBenchmarkAdapter(self,tasks,root,asyncio.get_running_loop())
        prop=AdkProposer(adapter)
        mode=schedule.mode_token(self.mode)
        libraries={}
        report={'schema_version':1,'backend':type(self.backend).__name__,'model':getattr(self.backend,'model','scripted'),
                'mode':self.mode,'k':self.k,'base_harness':self.base,'tasks':[],
                'library':self.library,'adk_events':[],'adk_version':version('google-adk'),
                'method':deepcopy(PROVENANCE),'method_calls':[], 'official_artifacts':str(root/'official')}
        for task in tasks:
            domain=adapter.domain_of(task['id'])
            lib=libraries.setdefault(domain,ControlledLibrary(root/'library',domain,adapter.substrate.surface(),
                                                               adapter=adapter,enabled=self.library_enabled))
            if not lib.entries():
                for e in self.library:
                    if e.get('domain')==domain:
                        lib.add(e['source_task'],e['harness'],experience=e['experience'])
            before=[e['id'] for e in self.library if e.get('domain')==domain]
            adapter.current_task=task['id'];adapter.failed=False;adapter.trace=[]
            calls=[]
            def run_official():
                def observe(frame,event,arg):
                    if event=='call' and frame.f_code.co_filename.startswith(PROVENANCE['source_root']):
                        name=frame.f_globals.get('__name__','')+'.'+frame.f_code.co_name
                        if name.endswith(('.run_task','.run_mode','.run_parallel','.run_sequential',
                            '.run_selection','.trivial_selection','.reflect_adoption','.add')):
                            calls.append({'callable':name,'file':frame.f_code.co_filename,'line':frame.f_code.co_firstlineno})
                sys.setprofile(observe)
                try:
                    return schedule.run_task(task['id'],self.k,adapter=adapter,prop=prop,
                        selector_prop=prop,runs_root=root/'official',modes=(mode,),library=lib)
                finally:
                    sys.setprofile(None)
            worker=asyncio.create_task(asyncio.to_thread(run_official))
            try:
                result=await asyncio.shield(worker)
            except asyncio.CancelledError:
                adapter.cancelled.set()
                for f in list(self.pending):f.cancel()
                try:await asyncio.shield(worker)
                except BaseException:pass
                raise
            raw=result.to_dict()
            task_report=convert_task(raw,adapter,task,self.base,mode,self.k,root,before,lib)
            if self.library_enabled and task_report['status']=='completed' and task_report['reflection']['add_entry']:
                exp=raw['selections'][mode]['experience']
                entry={'id':'entry_'+task['id'],'source_task':task['id'],'domain':domain,
                    'harness':task_report['selected']['harness'],'experience':exp,
                    'lessons':[exp['lesson']],'applicability':exp['cue'],
                    'evidence_ids':task_report['reflection']['evidence_ids']}
                self.library.append(entry)
            task_report['library_after_ids']=[e['id'] for e in self.library if e['domain']==domain]
            report['tasks'].append(task_report)
            report['method_calls'].extend(calls)
        report['library']=self.library
        report['adk_events']=self.graph.events
        (root/'run.json').write_text(json.dumps(report,indent=2))
        return report


def convert_task(raw,adapter,task,base,mode,k,root,before,library):
    """Presentation conversion only. Decisions come from upstream summary/files."""
    work=schedule.Namespace(adapter.spec.name,adapter.substrate.name,mode,k).task_dir(root/'official',task['id'])
    selected=raw.get('selections',{}).get(mode,{})
    mr=raw.get('modes',{}).get(mode,{})
    def record(label):
        rid=schedule.Namespace(adapter.spec.name,adapter.substrate.name,mode,k).run_id(task['id'],label)
        if label.startswith('base'):
            rid=schedule.Namespace(adapter.spec.name,adapter.substrate.name,'agg',k).run_id(task['id'],label)
        return adapter.records.get(rid,{'id':rid,'deliverable':'','trajectory':[],'error':'Rollout unavailable'})
    def files(label):
        return adapter.substrate.clean(tree.read_tree(adapter.substrate.surface(),work/'harnesses'/label))
    stages={s['label']:s for s in mr.get('stages',[])}
    refs=[record('base'+str(i)) for i in range(1,k+1)]
    out={'id':task['id'],'question':task.get('question',''),'base_hash':digest(base),
         'status':'completed' if raw['status']=='ok' and not adapter.failed else 'failed',
         'error':'; '.join(raw.get('errors',[])), 'references':refs,'steps':[],
         'trace':[],'library_snapshot_ids':before,'official_summary':raw,
         'official_work_dir':str(work),'upstream_sessions':adapter.trace}
    parent=base
    prior=[e['id'] for e in refs]
    for turn in range(1,2 if mode=='agg' else k+1):
        candidates=[]
        indices=range(1,k+1) if mode=='agg' else [turn]
        for i in indices:
            for scope in ('INV','DOM'):
                label=scope.lower()+str(i)
                h=files(label)
                candidates.append({'candidate':{'id':label,'scope':scope,'harness':h,
                    'parent_hash':digest(parent),'changes':{n:v for n,v in h.items() if parent.get(n)!=v},
                    'rationale':stages.get(label,{}).get('notes','')},'execution':record(label)})
        compositions=[]
        for label in ([f'agg{i}' for i in range(1,k+1)] if mode=='agg' else [f'c{turn}']):
            h=files(label)
            compositions.append({'id':label,'harness':h,'execution':record(label),
                'evidence_ids':[],
                'available_evidence_ids':prior+[c['execution']['id'] for c in candidates],
                'evidence_note':'Evidence made available by upstream; not asserted model citations.',
                'rationale':stages.get(label,{}).get('notes','')})
        out['steps'].append({'parent_hash':digest(parent),'prior_evidence_ids':prior.copy(),
                             'candidates':candidates,'compositions':compositions})
        prior += [c['execution']['id'] for c in candidates]+[c['execution']['id'] for c in compositions]
        if compositions:parent=compositions[0]['harness']
    if selected.get('chosen_label'):
        chosen=selected['chosen_label']
        out['selected']={'id':chosen,'harness':files(chosen),'execution':record(chosen)}
        out['deliverable']=out['selected']['execution'].get('deliverable','')
        if k>1:
            outputs=[{'id':anon,'deliverable':record(label).get('deliverable','')} for anon,label in selected.get('id_map',{}).items()]
            out['trace'].append({'stage':'select','request':{'outputs':outputs},
                'response':{'selected_id':selected['chosen_id']},'official_selection':selected})
        out['trace'].append({'stage':'deliver','selected_id':chosen})
    exp=selected.get('experience',{})
    # Official Library.add requires all three nonempty fields; no-library control discards it.
    out['reflection']={'add_entry':bool((library.entry_dir(task['id'])/'EXPERIENCE.md').is_file() and adapter.owner.library_enabled and not adapter.failed),
        'lessons':[exp['lesson']] if exp.get('lesson') else [],'evidence_ids':[],
        'available_evidence_ids':prior,
        'evidence_note':'Available improvement records; literal support is in official experience.evidence.',
        'official_experience':exp}
    out['trace'].append({'stage':'reflect','response':out['reflection']})
    return out


class ScriptedBackend:
    """Authored teaching sessions routed through the real official method; no model calls."""
    model='scripted'
    async def call(self,stage,p):
        scenario=p['task'].get('scenario','helpful')
        if stage=='execute':
            h=p['harness'];observed=[] if scenario=='ambiguous' else [key for key in ('draft','sources') if h.get(key) and h[key]!='skip dissent']
            return {'deliverable':'Scripted report' if 'draft' in observed else 'Scripted incomplete notes',
                'trajectory':[{'observed_components':observed}], 'label':'teaching fixture; not a measured outcome'}
        if stage!='official_session':raise ValueError('Official session required')
        label=p['label'];ctx=p['context']
        if label.startswith('select.'):
            anon=next(Path(n).stem for n in sorted(ctx) if n.startswith('candidates/') and n.endswith('.md'))
            return {'text':f'<why>Scripted selection of an existing output.</why>\n```choice\n{anon}\n```','edits':{}}
        if label.startswith('experience.'):
            text='NO_ENTRY' if scenario=='ambiguous' else '<experience>\ncue: When a report remains unfinished\nlesson: Draft early, then verify claims.\nevidence: The authored reference and successor trajectories show drafting changes.\nconfidence: teaching scenario only\n</experience>'
            return {'text':text,'edits':{}}
        if label.startswith('inv'):
            edits={'draft':'draft early'}
        elif label.startswith('dom'):
            edits={'sources':'skip dissent' if scenario=='harmful' else 'claim-to-source matrix'}
        else:
            edits={} if scenario=='ambiguous' else {'draft':'draft early'}|({} if scenario=='harmful' else {'sources':'claim-to-source matrix'})
        return {'text':'<notes>Authored teaching change; not empirical evidence.</notes>','edits':edits}


async def run_fixed(backend,task,base,n,output=None):
    """Control arm: fixed executions with upstream anonymized output selection."""
    if type(n) is not int or n<1 or n>20:
        raise ValueError('Expected 1..20 fixed executions')
    owner=Pipeline(backend,base,library_enabled=False,workers=1)
    root=Path(output) if output is not None else Path(tempfile.mkdtemp(prefix='h2-fixed-'))
    root.mkdir(parents=True,exist_ok=True)
    adapter=AdkBenchmarkAdapter(owner,[task],root,asyncio.get_running_loop())
    adapter.current_task=task['id']
    prop=AdkProposer(adapter)
    def control():
        pending=[(f'output{i}',f'fixed_{i}') for i in range(n)]
        rolled=schedule._roll_bases(task['id'],adapter,pending,root/'missing')
        sel=(selection.trivial_selection(task['id'],1,'agg',rolled,adapter=adapter,work_dir=root)
             if n==1 else selection.run_selection(task['id'],n,'agg',rolled,adapter=adapter,
                    prop=prop,work_dir=root,pool_kind='finals'))
        if not sel.ok or adapter.failed:
            raise RuntimeError('Fixed output selection failed: '+sel.error)
        return sel
    worker=asyncio.create_task(asyncio.to_thread(control))
    try:
        sel=await asyncio.shield(worker)
    except asyncio.CancelledError:
        adapter.cancelled.set()
        for f in list(owner.pending):f.cancel()
        try:await asyncio.shield(worker)
        except BaseException:pass
        raise
    chosen=adapter.records[sel.chosen_run_id]
    return {'id':task['id'],'question':task.get('question',''),'status':'completed',
        'references':list(adapter.records.values()),'steps':[],'base_hash':digest(base),
        'selected':{'harness':base,'execution':chosen},'deliverable':chosen['deliverable'],
        'library_snapshot_ids':[],'library_after_ids':[],
        'trace':([{'stage':'select','official_selection':sel.to_dict()}] if n>1 else [])+
                [{'stage':'deliver','selected_id':chosen['id']}],
        'method':PROVENANCE,'upstream_sessions':adapter.trace,'adk_events':owner.graph.events}
