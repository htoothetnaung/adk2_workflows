"""Free integration check: official method + actual ADK tools, authored replies.

Only trusted base code is executed on the host; the authored session edits memory
text only. This is not a Docker or provider test and not an effectiveness study.
"""
from __future__ import annotations
import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path

from google.genai import types
from google.adk.models.llm_response import LlmResponse

from .common import digest
from .pipeline import Pipeline
from .upstream import PROVENANCE
from .live.backend import LiveBackend
from .live.contracts import HarnessBundle, ExecutionRecord, base_bundle
from .live.scenarios import Environments, generate_dataset, deterministic_documents, write_json
from .live.worker import execute
from .live.visual import write_study_inspector


class AuthoredChannel:
    """Authored file-session responses, carried through the actual ADK Agent/Runner."""
    model = 'authored offline replies; no paid model'

    async def generate(self,request,scope,record_id=""):
        reflection=record_id.startswith('experience.')
        if record_id.startswith('select.'):
            context=json.loads(request['contents'][0]['parts'][0]['text'])['context']
            anon=next(Path(n).stem for n in sorted(context) if n.startswith('candidates/') and n.endswith('.md'))
            value={'text':f'<why>Authored selection among existing outputs.</why>\n```choice\n{anon}\n```','edits':{}}
        else:
            text=('<experience>\ncue: When a task has multiple unfinished operations\n'
                  'lesson: Keep an explicit worklist and verify the last action.\n'
                  'evidence: Authored smoke trajectories contain completion and verification actions.\n'
                  'confidence: authored integration fixture only\n</experience>') if reflection else (
                  '<notes>Authored smoke fixture: preserve the base procedure and track unfinished work.</notes>')
            value={'text':text,'edits':{} if reflection else {'memory.md':'Keep an explicit worklist and verify the final operation.'}}
        return LlmResponse(content=types.Content(role='model',parts=[types.Part(text=json.dumps(value))]),turn_complete=True).model_dump(mode='json',exclude_none=True)


class TrustedWorker:
    def __init__(self,environments,root):
        self.environments,self.root=environments,root

    async def execute(self,task,bundle,record_id,scope):
        # Never execute candidate/generated code on the host. This fixture accepts only
        # unchanged trusted base executable files and authored markdown memory guidance.
        trusted=base_bundle(task['domain']).files
        if any(value!=trusted[name] for name,value in bundle.files.items() if name!='memory.md'):
            raise ValueError('Offline smoke refuses modified executable/runtime components')
        envs=self.environments
        if task['domain']=='documents':
            # Fixed parser uses public source files, never auditor outcomes.
            snap=deterministic_documents(envs,task)
            plan=[(a['tool'],a['args']) for a in snap['actions']]
            plan.append(('verify_submission',{}))
        else:
            # Authored eligible-case behavior. The customer simulator/tool policy remains real.
            order=task['question'].split('order ')[-1].rstrip('.')
            plan=[('lookup_order',{'order_id':order}),('lookup_policy',{}),
                ('ask_customer',{'field':'confirm','order_id':order,'quantity':1}),
                ('create_return',{'order_id':order,'item_id':'item-1','quantity':1}),
                ('issue_refund',{'return_id':'return-1'}),('verify_actions',{})]
        rid=envs.reset(task)
        async def model(request):
            index=sum(any('function_call' in p for p in c.get('parts',[])) for c in request['contents'])
            if index<len(plan):
                name,args=plan[index]
                part=types.Part(function_call=types.FunctionCall(id=f'smoke_{index}',name='scenario_tool',
                    args={'name':name,'arguments_json':json.dumps(args)}))
            else:
                part=types.Part(text='Authored offline smoke deliverable: actions completed and verified; inspect host receipts.')
            return LlmResponse(content=types.Content(role='model',parts=[part]),turn_complete=True).model_dump(mode='json',exclude_none=True)
        async def tool(name,args):return envs.call(rid,name,args)
        dest=self.root/record_id
        result=await execute(bundle,task,dest,model,tool)
        snap=envs.snapshot(rid)
        return ExecutionRecord(record_id,bundle.hash,digest(task),result['deliverable'],snap['actions'],
                               {'snapshot':snap,'adk_events':result['adk_events']}).to_dict()


async def run(output,*,mode="parallel",k=1):
    output.mkdir(parents=True,exist_ok=False)
    generate_dataset(output/'dataset')
    envs=Environments(output/'dataset')
    study={'schema_version':2,'label':'OFFLINE integration fixture · official Harness² + ADK · authored replies · no model results',
           'method':PROVENANCE,'model':'authored offline replies; no paid model','adk_version':'2.8.0',
           'status':'finished','reports':[],'planned':[],'budget':{'accounted_upper_usd':0,'standard_estimate_usd':0},
           'created_at':datetime.now(timezone.utc).isoformat()}
    for domain in ('documents','support'):
        task=envs.tasks[domain+'-development-00']
        backend=LiveBackend(TrustedWorker(envs,output/'worker'),AuthoredChannel(),'offline/'+domain)
        report=await Pipeline(backend,base_bundle(domain).files,workers=1,mode=mode,k=k).run([task],output/domain)
        t=report['tasks'][0]
        if t['status']!='completed':raise RuntimeError(t['error'])
        t['audit']=envs.audit(task,t['selected']['execution']['artifacts']['snapshot'])
        if not t['audit']['correct']:raise RuntimeError('Offline authored tool plan failed its independent audit')
        study['reports'].append({'domain':domain,'arm':'h2_library','phase':'one_step' if k==1 else mode+'_k'+str(k),'mode':mode,'k':k,
              'method':report['method'],'method_calls':report['method_calls'],
              'base_harness':report['base_harness'],'library':report['library'],'tasks':report['tasks']})
        study['planned'].append({'domain':domain,'task_id':task['id'],'arm':'h2_library','status':'completed'})
    write_json(output/'study.json',study)
    write_study_inspector(study,output/'inspector.html')
    return study


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--mode',choices=['parallel','sequential'],default='parallel')
    parser.add_argument('--k',type=int,choices=range(1,6),default=1)
    args=parser.parse_args()
    study=asyncio.run(run(args.output_dir,mode=args.mode,k=args.k))
    print(json.dumps({'label':study['label'],'domains':[r['domain'] for r in study['reports']],
        'inspector':str((args.output_dir/'inspector.html').resolve()),'api_spend_usd':0},indent=2))


if __name__=='__main__':main()
