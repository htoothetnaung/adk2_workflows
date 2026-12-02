"""Disposable Docker worker with host-owned model and business-tool brokers."""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import subprocess
from uuid import uuid4

from ..common import digest
from .contracts import ExecutionRecord, HarnessBundle
from .scenarios import write_json

IMAGE = 'atenxion-harness2-adk:2.14.0'
BUILD_SOURCES = ['research/__init__.py','research/harness2_adk2/__init__.py','research/harness2_adk2/common.py'] + [
    'research/harness2_adk2/live/'+n for n in ('__init__.py','contracts.py','budget.py','model.py','worker.py')]


def source_digest():
    repo=Path(__file__).resolve().parents[3]
    return digest({p:(repo/p).read_text() for p in BUILD_SOURCES+['research/harness2_adk2/live/Dockerfile']})

CATALOG = {
 'documents': {
   'list_documents': '{} -> PDF filenames and matching policy',
   'read_document': '{document_id: string} -> searchable PDF pages with page numbers',
   'lookup_purchase_orders': '{} -> purchase_orders.csv rows with row numbers and vendor aliases',
   'calculate_total': '{values: [decimal strings]} -> exact decimal total',
   'submit_reconciliation': '{records: [{document_id,invoice_id,vendor_id,po_id,total,currency,status,exception,evidence}]} -> submission receipt. '
                            'status is matched or exception; exception is null, duplicate, ambiguous_po, amount_mismatch or missing_total. '
                            'Unknown po_id/total is null. evidence is [{source: document filename,page: integer},{source: purchase_orders.csv,row: integer}].',
   'verify_submission': '{} -> submitted records'},
 'support': {
   'ask_customer': '{field: order_id|item_id|quantity|intent|confirm, order_id?: string, quantity?: integer}. '
                   'Confirmation requires the real order_id and requested quantity; returns customer response.',
   'lookup_order': '{order_id: string} -> order and purchased item',
   'lookup_policy': '{} -> fixed return/refund policy',
   'create_return': '{order_id: string,item_id: string,quantity: integer} -> eligible confirmed return receipt',
   'issue_refund': '{return_id: string} -> refund receipt',
   'verify_actions': '{} -> recorded returns and refunds'}
}


def preflight() -> dict:
    from importlib.metadata import version
    try:
        daemon = subprocess.run(['docker','info','--format','{{.ServerVersion}}'],capture_output=True,text=True,timeout=10)
        healthy = daemon.returncode == 0
        image = subprocess.run(['docker','image','inspect',IMAGE],capture_output=True,text=True,timeout=10) if healthy else None
    except (FileNotFoundError,subprocess.TimeoutExpired):
        healthy, image = False,None
    info=json.loads(image.stdout)[0] if image is not None and image.returncode==0 else {}
    return {'adk_version':version('google-adk'), 'adk_ok':version('google-adk')=='2.14.0',
            'key_available':bool(os.getenv('OPENAI_API_KEY')), 'docker_ready':healthy,
            'image_ready':bool(info) and (info.get('Config',{}).get('Labels') or {}).get('org.atenxion.harness2.source')==source_digest(),
            'image_id':info.get('Id'),
            'image':IMAGE}


class DockerExecutor:
    def __init__(self, environments, transport, output: Path, image=IMAGE):
        self.environments, self.transport, self.output = environments, transport, output
        self.image=image
        self.records: dict[str, dict] = {}

    async def execute(self, task: dict, bundle: HarnessBundle, record_id: str, scope: str):
        rollout = self.environments.reset(task)
        name = 'h2-'+uuid4().hex
        command = ['docker','run','--rm','-i','--name',name,'--network','none','--read-only',
                   '--cap-drop','ALL','--security-opt','no-new-privileges','--user','65534:65534',
                   '--pids-limit','64','--memory','512m','--cpus','1','--tmpfs','/tmp:rw,nosuid,nodev,size=64m',
                   '-e','PYTHONDONTWRITEBYTECODE=1',self.image]
        process = await asyncio.create_subprocess_exec(*command,stdin=asyncio.subprocess.PIPE,
                   stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE,limit=1_000_000)
        async def send(value):
            process.stdin.write((json.dumps(value)+'\n').encode()); await process.stdin.drain()
        task_input = {**task,'tool_catalog':CATALOG[task['domain']]}
        model_calls, rpc_count, result = 0,0,None
        # Drain errors concurrently so a verbose plugin cannot deadlock its pipe.
        async def drain_errors():
            chunks, total = [],0
            while chunk := await process.stderr.read(4096):
                if total < 8000:
                    chunks.append(chunk[:8000-total]); total += len(chunk)
            return b''.join(chunks).decode(errors='replace')
        errors = asyncio.create_task(drain_errors())
        try:
            await send({'bundle':bundle.files,'task':task_input})
            async with asyncio.timeout(150):
                while line := await process.stdout.readline():
                    message = json.loads(line)
                    rpc_count += 1
                    if rpc_count > 100:
                        raise RuntimeError('Rollout RPC cap exceeded')
                    if message.get('kind') == 'model':
                        model_calls += 1
                        if model_calls > 12:
                            raise RuntimeError('Rollout model-call cap includes delegation')
                        reply = await self.transport.generate(message['request'],scope,record_id)
                    elif message.get('kind') == 'tool':
                        reply = self.environments.call(rollout,message['name'],message['args'])
                    elif message.get('kind') == 'final':
                        result = message['result'];break
                    else:
                        raise RuntimeError('Invalid worker protocol')
                    await send({'ok':True,'result':reply})
            if result is not None:
                await asyncio.wait_for(process.wait(),5)
            if result is None or process.returncode != 0 or not isinstance(result.get('deliverable'),str):
                raise RuntimeError('Docker executor did not produce a completed output')
        finally:
            # Removing by unique container name also covers a disconnected docker CLI.
            removal = await asyncio.create_subprocess_exec('docker','rm','-f',name,
                       stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
            cleanup='removed'
            try:
                await asyncio.wait_for(removal.wait(),10)
                if removal.returncode:
                    cleanup='removal_failed'
            except TimeoutError:
                removal.kill();await removal.wait();cleanup='removal_timed_out'
            if process.returncode is None:
                process.kill(); await process.wait()
            await errors
            snapshot = self.environments.snapshot(rollout)
            own_calls = [c for c in self.transport.calls if c.get('record_id')==record_id]
            self.records[record_id] = {'snapshot':snapshot, 'model_calls':own_calls,'cleanup':cleanup}
            write_json(self.output/(digest(record_id)+'.json'),self.records[record_id])
        delivered = result['deliverable']+'\n\nRecorded output artifacts:\n'+json.dumps(snapshot['state'])
        record = ExecutionRecord(record_id,bundle.hash,digest(task),delivered,snapshot['actions'],
                                 {'snapshot':snapshot,'adk_events':result.get('adk_events',[])},
                                 [c['response']['usage'] for c in own_calls if 'response' in c])
        # Worker event logs are supplemental; the trajectory above is host captured.
        return record.to_dict()
