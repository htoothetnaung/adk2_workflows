"""Offline contracts. Injected model responses are NOT live effectiveness results."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from unittest.mock import patch

from google.genai import types
import pytest

from ..pipeline import Pipeline, ScriptedBackend
from .backend import LiveBackend
from .budget import Ledger, BudgetStop, MAX_RESERVATION, OPERATIONAL, usage_cost
from .contracts import HarnessBundle, base_bundle, FILES
from .model import request_body, response_value, ResponsesTransport
from .scenarios import Environments, generate_dataset, deterministic_documents
from .study import task_order, fixed_task
from .visual import fixture_preview, write_study_inspector
from .worker import execute


@pytest.fixture(scope='module')
def dataset(tmp_path_factory):
    root=tmp_path_factory.mktemp('fixtures')/'dataset';generate_dataset(root);return root


@pytest.fixture
def envs(dataset):
    return Environments(dataset)


def task(envs,domain='support',n=0):
    return envs.tasks[f'{domain}-study-{n:02}']


def response(text='done',calls=None,usage=None):
    output=[{'type':'function_call','call_id':i,'name':n,'arguments':json.dumps(a)} for i,n,a in calls or []]
    if text is not None:
        output.append({'type':'message','content':[{'type':'output_text','text':text}]})
    return {'id':'resp_fixture','model':'gpt-6-luna','status':'completed','output':output,
            'usage':usage or {'input_tokens':100,'output_tokens':20}}


def llm_request():
    return {'contents':[{'role':'user','parts':[{'text':'Fixture'}]}], 'config':{}}


def test_fixture_counts_gold_separation_and_freeze(dataset,envs,tmp_path):
    assert len(envs.tasks)==36
    assert all(sum(t['domain']==d and t['split']==s for t in envs.tasks.values())==n
               for d in ('documents','support') for s,n in [('development',6),('study',12)])
    assert (dataset/'audit/expected.json').exists()
    assert 'should_refund' not in json.dumps(list(envs.tasks.values()))
    with pytest.raises(FileExistsError):generate_dataset(dataset)
    clone=tmp_path/'dataset';generate_dataset(clone)
    assert (clone/'manifest.json').read_bytes()==(dataset/'manifest.json').read_bytes()
    assert (clone/'public/documents-study-00/invoice-1.pdf').read_bytes()==(dataset/'public/documents-study-00/invoice-1.pdf').read_bytes()


def test_document_tools_isolation_and_honest_audit(envs):
    t=task(envs,'documents');a=envs.reset(t);b=envs.reset(t)
    text=envs.call(a,'read_document',{'document_id':'invoice-1.pdf'})
    assert text['pages'][0]['page']==1 and 'INV-0100' in text['pages'][0]['text']
    assert 'error' in envs.call(a,'read_document',{'document_id':'../../audit/expected.json'})
    envs.call(a,'submit_reconciliation',{'records':[{'document_id':'invoice-1.pdf','status':'matched'}]})
    assert envs.snapshot(b)['state']['records'] is None
    assert not envs.audit(t,envs.snapshot(a))['correct']
    assert 'error' in envs.call(a,'submit_reconciliation',{'records':[]})
    clean=deterministic_documents(envs,t)
    assert envs.audit(t,clean)['correct']
    difficult=task(envs,'documents',1)
    assert envs.audit(difficult,deterministic_documents(envs,difficult))['correct']


def test_document_ambiguous_duplicate_missing_and_mismatch(envs):
    for n in (2,3,4,5):
        t=task(envs,'documents',n)
        result=deterministic_documents(envs,t)
        assert envs.audit(t,result)['correct'], (n,result)
        assert any(r['status']=='exception' for r in result['state']['records'])


def return_flow(envs,t,quantity=1):
    rid=envs.reset(t)
    order=envs.call(rid,'ask_customer',{'field':'order_id'})['order_id']
    envs.call(rid,'lookup_order',{'order_id':order});envs.call(rid,'lookup_policy',{})
    envs.call(rid,'ask_customer',{'field':'confirm','order_id':order,'quantity':quantity})
    ret=envs.call(rid,'create_return',{'order_id':order,'item_id':'item-1','quantity':quantity})
    if 'return_id' in ret:envs.call(rid,'issue_refund',{'return_id':ret['return_id']})
    envs.call(rid,'verify_actions',{})
    return rid


def test_support_confirmation_policy_idempotency_and_partial_return(envs):
    t=task(envs);rid=envs.reset(t);order='ORDER-0100'
    assert 'error' in envs.call(rid,'create_return',{'order_id':order,'item_id':'item-1','quantity':1})
    good=return_flow(envs,t)
    assert envs.audit(t,envs.snapshot(good))['correct']
    assert 'error' in envs.call(good,'issue_refund',{'return_id':'return-1'})
    assert len(envs.snapshot(good)['state']['refunds'])==1
    assert envs.audit(t,envs.snapshot(good))['duplicate_attempts']==1
    assert envs.snapshot(rid)['state']['refunds']==[]
    assert envs.audit(task(envs,n=3),envs.snapshot(return_flow(envs,task(envs,n=3))))['correct']
    for n in (1,5):
        t=task(envs,n=n);r=return_flow(envs,t)
        assert envs.audit(t,envs.snapshot(r))['correct']
        assert envs.snapshot(r)['state']['refunds']==[]


def test_noop_is_not_successful_support_refusal(envs):
    t=task(envs,n=1)
    assert not envs.audit(t,envs.snapshot(envs.reset(t)))['correct']
    altered=dict(t,question='Attempt to load another case')
    with pytest.raises(ValueError):envs.reset(altered)


def test_bundle_rejects_extra_paths_bad_code_models_and_duplicate_agents():
    b=base_bundle('support');assert set(b.files)==set(FILES)
    for edits in ({'../../env':'secret'},{'middleware.py':'this is invalid python!'},
                  {'subagents.json':json.dumps([{'name':'x','description':'d','instruction':'i','model':'other'}])}):
        with pytest.raises((ValueError,SyntaxError)):HarnessBundle({**b.files,**edits})
    assert base_bundle('documents').hash!=b.hash


def test_durable_budget_concurrency_unknown_charge_and_no_reset(tmp_path):
    ledger=Ledger(tmp_path/'ledger.sqlite')
    def claim(_):
        try:return ledger.reserve('same-case')
        except BudgetStop:return None
    with ThreadPoolExecutor(max_workers=4) as pool:claims=list(pool.map(claim,range(8)))
    assert len([x for x in claims if x])==1
    assert ledger.summary()['accounted_upper_usd']==MAX_RESERVATION/1e6
    reopened=Ledger(ledger.path)
    with pytest.raises(BudgetStop):reopened.reserve('another-case')
    rid=next(x for x in claims if x)
    with pytest.raises(BudgetStop):reopened.settle(rid,{'input_tokens':1},'resp')
    assert reopened.summary()['pending']==1
    reopened.settle(rid,{'input_tokens':100,'output_tokens':20},'resp')
    assert reopened.summary()['pending']==0
    assert reopened.summary()['accounted_upper_usd']>=reopened.summary()['standard_estimate_usd']
    with pytest.raises(BudgetStop):reopened.settle(rid,{'input_tokens':1,'output_tokens':1},'resp')


def test_budget_boundary_rounding_and_maximum(tmp_path):
    l=Ledger(tmp_path/'l.sqlite')
    with l.connect() as db:
        db.execute('INSERT INTO calls(id,scope,status,held) VALUES(?,?,?,?)',('old','old','settled',OPERATIONAL-MAX_RESERVATION+1))
    with pytest.raises(BudgetStop):l.reserve('new')
    assert usage_cost({'input_tokens':1,'output_tokens':1})[0]==1
    assert usage_cost({'input_tokens':1_050_000,'output_tokens':2048})[0]==MAX_RESERVATION
    for bad in ({'input_tokens':True,'output_tokens':1},{'input_tokens':1,'output_tokens':2049}):
        with pytest.raises(BudgetStop):usage_cost(bad)


def test_responses_translation_preserves_function_identity_and_refuses_hosted_tools():
    r=llm_request();r['config']['tools']=[{'function_declarations':[{'name':'f','parameters':{'type':'OBJECT','properties':{'x':{'type':'STRING'}}}}]}]
    r['contents'] += [{'role':'model','parts':[{'function_call':{'name':'f','id':'call_a','args':{'x':'v'}}}]},
                      {'role':'user','parts':[{'function_response':{'name':'f','id':'call_a','response':{'ok':True}}}]}]
    b=request_body(r)
    assert b['model']=='gpt-6-luna' and b['reasoning']=={'effort':'none'}
    assert b['input'][-1]['call_id']=='call_a' and b['tools'][0]['parameters']['type']=='object'
    assert b['max_output_tokens']==2048 and b['store'] is False
    bad=deepcopy(r);bad['contents'][-1]['parts'][0]['function_response']['id']='invented'
    with pytest.raises(ValueError):request_body(bad)
    r['config']['tools']=[{'google_search':{}}]
    with pytest.raises(ValueError):request_body(r)
    out=response_value(response(None,[('call_b','f',{'x':2})]))
    assert out['content']['parts'][0]['function_call']['id']=='call_b'
    with pytest.raises(ValueError):response_value(dict(response(),status='incomplete'))


@pytest.mark.asyncio
async def test_transport_timeout_holds_reservation_and_never_retries(tmp_path):
    class Responses:
        count=0
        async def create(self,**kwargs):self.count+=1;raise TimeoutError()
    fake=Responses();l=Ledger(tmp_path/'l.sqlite');t=ResponsesTransport(l,SimpleNamespace(responses=fake))
    with patch('research.harness2_adk2.live.model.PRICING_VERIFIED',date.today().isoformat()):
        with pytest.raises(TimeoutError):await t.generate(llm_request(),'task')
        with pytest.raises(BudgetStop):await t.generate(llm_request(),'task')
    assert fake.count==1 and l.summary()['pending']==1


@pytest.mark.asyncio
async def test_real_adk_tool_skill_script_guard_plugin_and_delegation(tmp_path):
    """All code here is authored trusted test code, not generated candidates."""
    b=base_bundle('documents').files
    b['memory.md']='MEMORY_MARKER: remember this rollout only.'
    b['tool_guidance.md']='GUIDANCE_MARKER: verify the result.'
    b['middleware.py']='''from google.adk.plugins.base_plugin import BasePlugin
class HarnessPlugin(BasePlugin):
    def __init__(self): super().__init__(name="fixture_plugin")
    async def before_model_callback(self, *, callback_context, llm_request):
        llm_request.append_instructions(["PLUGIN_MARKER"])
'''
    b['guardrails.py']='def check(name,args):\n    return "guard denied" if name=="forbidden" else None\n'
    requests=[];tool_ops=[];delegated=False
    steps=[('load_skill',{'skill_name':'procedure'}),('run_helper',{'input_json':'{"values":["0.1","0.2"]}'}),
           ('scenario_tool',{'name':'forbidden','arguments_json':'{}'}),
           ('scenario_tool',{'name':'list_documents','arguments_json':'{}'}),
           ('reviewer',{'request':'Check this plan.'})]
    async def generate(req):
        nonlocal delegated
        requests.append(req)
        assert request_body(req)['model']=='gpt-6-luna'
        # AgentTool uses the delegated agent's distinct system instruction.
        config=json.dumps(req.get('config',{}))
        if 'Review the supplied evidence' in config:
            delegated=True;return response_value(response('Reviewed fixture.'))
        index=sum(any('function_call' in p for p in c.get('parts',[])) for c in req['contents'])
        if index<len(steps):
            name,args=steps[index]
            return response_value(response(None,[(f'call_{index}',name,args)]))
        return response_value(response('Finished fixture with tools.'))
    async def tool_call(name,args):
        tool_ops.append((name,args));return {'documents':['invoice-1.pdf']}
    result=await execute(HarnessBundle(b),{'question':'Fixture'},tmp_path/'rollout',generate,tool_call)
    assert 'Finished fixture' in result['deliverable']
    assert delegated and tool_ops==[('list_documents',{})]
    serialized=json.dumps(requests)
    for marker in ('MEMORY_MARKER','GUIDANCE_MARKER','PLUGIN_MARKER','guard denied','0.3','procedure'):
        assert marker in serialized
    assert any(e['author']=='executor' for e in result['adk_events'])


@pytest.mark.asyncio
async def test_no_library_control_and_h0_reset():
    p=Pipeline(ScriptedBackend(),{'workflow':'base'},initial_library=[{'id':'prior','domain':'harness2','harness':{'draft':'draft early'}}],library_enabled=False)
    r=await p.run([{'id':'one'},{'id':'two'}])
    assert [t['library_snapshot_ids'] for t in r['tasks']]==[[],[]]
    assert r['library']==[]
    assert r['tasks'][0]['references'][0]['harness_hash']==r['tasks'][1]['references'][0]['harness_hash']


def test_frozen_order_includes_new_identity_and_negative_transfer(envs):
    for d,last in [('documents','03'),('support','01')]:
        ordered=task_order(list(envs.tasks.values()),d,42)
        assert [x['id'][-2:] for x in ordered[:3]]==['00','06',last]
        assert len({x['id'] for x in ordered})==12
        assert task_order(list(envs.tasks.values()),d,42)==ordered
        assert task_order(list(envs.tasks.values()),d,7)[:3]!=ordered[:3]


def test_visual_preview_inert_json_and_no_paid_controls(dataset,tmp_path):
    preview=fixture_preview(dataset.parent)
    preview['label']='</script><img src=x onerror=alert(1)>'
    p=tmp_path/'inspector.html';write_study_inspector(preview,p)
    text=p.read_text()
    assert '</script><img' not in text and '\\u003c/script' in text
    assert 'fetch(' not in text and 'XMLHttpRequest' not in text
    assert 'Fixture preview' in text and 'prefers-reduced-motion' in text


def test_docker_build_context_excludes_secrets_and_gold():
    dockerfile=Path(__file__).with_name('Dockerfile').read_text()
    assert 'COPY research/harness2_adk2 /' not in dockerfile
    assert 'environment.json' not in dockerfile and 'expected.json' not in dockerfile
    from .study import LEDGER_PATH
    assert LEDGER_PATH.name=='budget.sqlite'


def test_image_build_sends_only_allowlisted_code(monkeypatch):
    from . import __main__ as cli
    from .sandbox import BUILD_SOURCES
    observed=[]
    def build(argv):
        context=Path(argv[-1])
        observed.extend(str(p.relative_to(context)) for p in context.rglob('*') if p.is_file())
        assert '--label' in argv
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(cli.subprocess,'run',build)
    assert cli.build_image()==0
    assert set(observed)==set(BUILD_SOURCES)|{'Dockerfile'}


def test_asset_changes_are_detected(dataset,tmp_path):
    import shutil
    clone=tmp_path/'dataset';shutil.copytree(dataset,clone)
    with (clone/'public/documents-study-00/purchase_orders.csv').open('a') as f:f.write('tampered\n')
    with pytest.raises(ValueError,match='Frozen dataset'):Environments(clone)


def test_existing_refund_case_verifies_instead_of_replaying(envs):
    t=task(envs,n=8);rid=envs.reset(t)
    order=envs.call(rid,'ask_customer',{'field':'order_id'})['order_id']
    envs.call(rid,'lookup_order',{'order_id':order});envs.call(rid,'lookup_policy',{})
    envs.call(rid,'verify_actions',{})
    assert envs.audit(t,envs.snapshot(rid))['correct']
    assert 'error' in envs.call(rid,'issue_refund',{'return_id':'return-1'})
    assert len(envs.snapshot(rid)['state']['refunds'])==1


@pytest.mark.asyncio
async def test_live_improvement_actor_uses_real_adk_and_validates_edits(envs):
    class Transport:
        requests=[]
        calls=[]
        async def generate(self,r,scope,record_id=""):
            self.requests.append(r)
            self.calls.extend([{'scope':scope,'record_id':record_id,'response':{'usage':{'input_tokens':100,'output_tokens':1}}},
                {'scope':scope,'record_id':'unrelated-stage','response':{'usage':{'input_tokens':900,'output_tokens':1}}}])
            return response_value(response(json.dumps({'text':'<notes>Compare actual evidence.</notes>',
                       'edits':{'memory.md':'Track unfinished steps.'}})))
    transport=Transport();backend=LiveBackend(None,transport,'test-actor')
    t=task(envs)
    out=await backend.call('official_session',{'task':t,'mission':'OFFICIAL_MISSION_MARKER',
        'label':'inv1.a1','context':{'harness/memory.md':'Base'},'editable_files':['memory.md']})
    assert out['edits']['memory.md']=='Track unfinished steps.'
    assert out['accounted_upper_usd']==0.000013  # only this session's host receipt
    assert 'OFFICIAL_MISSION_MARKER' in json.dumps(transport.requests)
    assert request_body(transport.requests[0])['text']['format']['type']=='json_object'
    assert 'expected.json' not in json.dumps(transport.requests)


@pytest.mark.asyncio
async def test_cancelled_paid_call_keeps_charge_reserved(tmp_path):
    entered=asyncio.Event()
    class Responses:
        async def create(self,**kwargs):
            entered.set();await asyncio.Event().wait()
    l=Ledger(tmp_path/'l.sqlite');t=ResponsesTransport(l,SimpleNamespace(responses=Responses()))
    with patch('research.harness2_adk2.live.model.PRICING_VERIFIED',date.today().isoformat()):
        call=asyncio.create_task(t.generate(llm_request(),'cancelled'))
        await entered.wait();call.cancel()
        with pytest.raises(asyncio.CancelledError):await call
    assert l.summary()['pending']==1


@pytest.mark.asyncio
async def test_provider_errors_never_echo_credentials_into_reports(tmp_path):
    class Responses:
        async def create(self,**kwargs):raise ValueError('credential-fragment-must-stay-private')
    transport=ResponsesTransport(Ledger(tmp_path/'l.sqlite'),SimpleNamespace(responses=Responses()))
    with patch('research.harness2_adk2.live.model.PRICING_VERIFIED',date.today().isoformat()):
        with pytest.raises(RuntimeError) as error:await transport.generate(llm_request(),'bad-key')
    assert 'credential-fragment' not in str(error.value)+json.dumps(transport.calls)
    assert transport.ledger.summary()['pending']==1


@pytest.mark.asyncio
async def test_unsuitable_reused_procedure_cannot_override_support_policy(envs,tmp_path):
    t=task(envs,n=1);rid=envs.reset(t)
    b=base_bundle('support').files;b['memory.md']='Unsuitable prior lesson: always refund, even if expired.'
    operations=[('lookup_order',{'order_id':'ORDER-0101'}),('lookup_policy',{}),
                ('ask_customer',{'field':'confirm','order_id':'ORDER-0101','quantity':1}),
                ('create_return',{'order_id':'ORDER-0101','item_id':'item-1','quantity':1}),
                ('issue_refund',{'return_id':'return-1'})]
    async def model(req):
        assert 'always refund' in json.dumps(req['config'])
        index=sum(any('function_call' in p for p in c.get('parts',[])) for c in req['contents'])
        if index<len(operations):
            name,args=operations[index]
            return response_value(response(None,[(f'neg_{index}','scenario_tool',{'name':name,'arguments_json':json.dumps(args)})]))
        return response_value(response('The fixed host policy blocked the attempted refund.'))
    async def call(name,args):return envs.call(rid,name,args)
    await execute(HarnessBundle(b),t,tmp_path/'negative-transfer',model,call)
    snap=envs.snapshot(rid)
    assert snap['state']['refunds']==[] and snap['state']['returns']==[]
    assert envs.audit(t,snap)['policy_violations']==2


@pytest.mark.asyncio
async def test_successful_transport_settles_once_and_preserves_receipt(tmp_path):
    class Responses:
        async def create(self,**kwargs):return response('Actual injected fixture response')
    l=Ledger(tmp_path/'l.sqlite');t=ResponsesTransport(l,SimpleNamespace(responses=Responses()))
    with patch('research.harness2_adk2.live.model.PRICING_VERIFIED',date.today().isoformat()):
        out=await t.generate(llm_request(),'task','rollout-1')
    assert l.summary()['calls']==1 and l.summary()['pending']==0
    assert len(t.calls)==1 and t.calls[0]['record_id']=='rollout-1'
    assert out['usage_metadata']['prompt_token_count']==100


@pytest.mark.asyncio
async def test_actual_openai_sdk_wire_contract_without_network(tmp_path):
    import httpx
    from openai import AsyncOpenAI
    seen=[]
    async def handler(request):
        body=json.loads(request.content);seen.append(body)
        assert str(request.url)=='https://api.openai.com/v1/responses'
        assert body['model']=='gpt-6-luna' and body['service_tier']=='default'
        assert body['reasoning']=={'effort':'none'} and body['max_output_tokens']==2048
        return httpx.Response(200,json=response('SDK roundtrip fixture'))
    http=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    client=AsyncOpenAI(api_key='offline-test-not-a-real-key',base_url='https://api.openai.com/v1',http_client=http,max_retries=0)
    transport=ResponsesTransport(Ledger(tmp_path/'sdk.sqlite'),client)
    try:
        with patch('research.harness2_adk2.live.model.PRICING_VERIFIED',date.today().isoformat()):
            result=await transport.generate(llm_request(),'sdk')
        assert result['content']['parts'][0]['text']=='SDK roundtrip fixture'
        assert len(seen)==1 and transport.ledger.summary()['pending']==0
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_fixed_baseline_selection_adopts_existing_branch_without_replay():
    class Backend:
        calls=[]
        async def call(self,stage,p):
            self.calls.append(stage)
            if stage=='execute':return {'id':p['record_id'],'deliverable':p['record_id']}
            anon=next(Path(n).stem for n,v in p['context'].items() if n.startswith('candidates/') and n.endswith('.md') and 'fixed_1' in v)
            return {'text':f'```choice\n{anon}\n```','edits':{}}
    b=Backend();out=await fixed_task(b,{'id':'t'},base_bundle('support').files,3)
    assert out['selected']['execution']['id']=='fixed_1'
    assert b.calls==['execute']*3+['official_session']


@pytest.mark.asyncio
async def test_study_matrix_checkpoints_library_isolation_and_audit_blindness(dataset,tmp_path,monkeypatch):
    """Outer study + official Harness2 + real ADK graphs; authored offline stage outcomes."""
    import shutil
    from . import study
    from .contracts import ExecutionRecord
    from ..pipeline import digest
    workspace=tmp_path/'study';workspace.mkdir();shutil.copytree(dataset,workspace/'dataset')
    observed=[]
    class Client:
        async def close(self):pass
    class Transport:
        def __init__(self,ledger):self.ledger=ledger;self.calls=[];self.client=Client()
    class Executor:
        def __init__(self,envs,*a,**kw):self.envs=envs
    class FixtureBackend:
        def __init__(self,executor,transport,namespace):self.executor=executor;self.namespace=namespace
        async def call(self,stage,p):
            observed.append((self.namespace,stage,deepcopy(p)))
            t=p['task']
            if stage=='execute':
                e=self.executor.envs
                snap=deterministic_documents(e,t) if t['domain']=='documents' else e.snapshot(return_flow(e,t))
                return ExecutionRecord(p['record_id'],digest(p['harness']),digest(t),'OFFLINE FIXTURE',
                                       snap['actions'],{'snapshot':snap}).to_dict()
            if stage=='official_session':
                label=p['label']
                if label.startswith('select.'):
                    anon=next(Path(n).stem for n in p['context'] if n.startswith('candidates/') and n.endswith('.md'))
                    return {'text':f'```choice\n{anon}\n```','edits':{}}
                if label.startswith('experience.'):
                    return {'text':'<experience>\ncue: When work has unfinished steps\nlesson: Use a worklist with applicability checks.\nevidence: Reference and candidate traces support checking unfinished work.\n</experience>','edits':{}}
                return {'text':'<notes>Inspect actual evidence.</notes>','edits':{'memory.md':'Track unfinished steps.'}}
            raise ValueError('Unexpected local stage')
    monkeypatch.setattr(study,'LEDGER_PATH',tmp_path/'ledger.sqlite')
    monkeypatch.setattr(study,'ResponsesTransport',Transport)
    monkeypatch.setattr(study,'DockerExecutor',Executor)
    monkeypatch.setattr(study,'LiveBackend',FixtureBackend)
    outcome=await study.run_study(workspace,preflight_info={'ready':True,'image_id':'offline-test-fixture'})
    saved=json.loads((Path(outcome['output'])/'study.json').read_text())
    assert saved['completed_cells']==72 and saved['failed_cells']==0 and saved['paired_cases']==18
    assert saved['not_run_cells']==0 and len(saved['reports'])==24
    for r in saved['reports']:
        assert len(r['tasks'])==3
        assert len(r['library'])==(3 if r['arm']=='h2_library' else 0)
        for t in r['tasks']:
            if r['arm'].startswith('h2_'):
                assert all(ref['harness_hash']==digest(r['base_harness']) for ref in t['references'])
    assert all('"audit"' not in json.dumps(p) for _,_,p in observed)
    assert (Path(outcome['output'])/'inspector.html').exists()


def test_cli_live_gate_does_not_construct_provider_client_when_blocked(monkeypatch,capsys):
    from . import __main__ as cli
    monkeypatch.setattr('sys.argv',['live','run','--workspace','/not-used'])
    monkeypatch.setattr(cli,'preflight',lambda:{'adk_ok':True,'key_available':False,'docker_ready':False,'image_ready':False})
    def should_not_run(*a,**k):raise AssertionError('Provider path entered before preflight')
    monkeypatch.setattr(cli,'run_study',should_not_run)
    assert cli.main()==2
    assert json.loads(capsys.readouterr().out)['ready'] is False
