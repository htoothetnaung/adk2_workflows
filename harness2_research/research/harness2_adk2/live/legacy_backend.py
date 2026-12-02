# HISTORICAL CUSTOM IMPLEMENTATION. Not used by active CLI or live study.
"""Fixed improvement actors, real evidence, and branch-preserving adoption."""
from __future__ import annotations

import json
from uuid import uuid4

from google.adk import Agent
from google.adk.agents.run_config import RunConfig
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import BaseModel

from .contracts import HarnessBundle, MODEL
from .model import LunaLlm
from .sandbox import CATALOG

class ActorOutput(BaseModel):
    result: dict


PROMPTS = {
 'propose': 'Propose edits to the execution harness, not a task answer. INV targets general planning, '
            'tool use or verification; DOM targets reusable domain procedures under the fixed policy. '
            'Read matched execution evidence. Return result with edits (mapping existing file path to full '
            'replacement text), rationale, and expected_observation. An empty edits object is valid. '
            'Preserve all eight files and their interfaces. Do not store case IDs, amounts or customer facts as reusable lessons.',
 'compose': 'Use reference and candidate harness diffs, actual host tool traces and artifacts to compose a successor. '
            'Merge supported edits, resolve conflicts, select one candidate, or preserve current. '
            'Return result with edits (existing paths to replacement text), rationale and evidence_ids. '
            'Changed files require concrete cited execution IDs. Do not claim that observed behavior proves correctness.',
 'select': 'Select an existing anonymized final output using the task, policy and ordinary supplied sources. '
           'Return result.selected_id exactly from available output IDs. Do not synthesize a new output. '
           'There are no correctness labels or originating harnesses.',
 'reflect': 'Reflect after delivery on the adopted harness and full improvement process. Return result with '
            'add_entry (boolean), lessons (list), applicability (string), evidence_ids (list). '
            'Record supported reusable procedures, limitations and adverse effects. Use add_entry=false '
            'when evidence is insufficient. Selection is not proof of correctness or transfer. '
            'Never retain task-specific business facts as reusable experience.'
}


class LiveBackend:
    model = MODEL
    def __init__(self, executor, transport, namespace: str):
        self.executor,self.transport,self.namespace = executor,transport,namespace

    def scope(self, task):
        return self.namespace+'/'+task['id']

    async def call(self, stage: str, payload: dict) -> dict:
        task = payload['task']
        scope = self.scope(task)
        if stage == 'execute':
            # Namespace IDs prevent later tasks/arms from overwriting earlier receipts.
            record_id = scope+'/'+payload['record_id']
            value = await self.executor.execute(task,HarnessBundle(payload['harness']),record_id,scope)
            # Controller-local IDs remain compatible; authoritative IDs are also saved.
            value['authoritative_id'] = record_id
            value['id'] = payload['record_id']
            return value
        if stage not in PROMPTS:
            raise ValueError('Unknown stage')
        def observation_view(v):
            # Full debug events remain in saved artifacts; improvement uses the
            # authoritative tool trace, output and state rather than SDK internals.
            if isinstance(v,dict):
                return {k:observation_view(x) for k,x in v.items() if k not in ('adk_events','usage')}
            return [observation_view(x) for x in v] if isinstance(v,list) else v
        request = observation_view(payload)
        request['tool_catalog'] = CATALOG[task['domain']]
        if stage == 'select':
            request = {'task':task,'outputs':payload['outputs']}
        llm = LunaLlm(lambda r:self.transport.generate(r,scope))
        agent = Agent(name='h2_'+stage,model=llm, mode='chat',instruction=PROMPTS[stage]+ '\nReturn a JSON object containing result.',
                      output_schema=ActorOutput,tools=[])
        sessions = InMemorySessionService(); sid=uuid4().hex
        await sessions.create_session(app_name='h2_improve',user_id='synthetic',session_id=sid)
        runner = Runner(app_name='h2_improve',agent=agent,session_service=sessions)
        text, output = [],None
        try:
            async for event in runner.run_async(user_id='synthetic',session_id=sid,
                new_message=types.Content(role='user',parts=[types.Part(text=json.dumps(request))]),
                run_config=RunConfig(max_llm_calls=1)):
                if event.output is not None:
                    output = event.output
                if event.is_final_response() and event.content:
                    text.extend(p.text for p in event.content.parts or [] if p.text and not p.thought)
        finally:
            await runner.close()
        if output is not None:
            value = output.model_dump() if isinstance(output,BaseModel) else output
        else:
            value = json.loads(''.join(text))
        result = value['result']
        if stage in ('propose','compose'):
            edits = result.get('edits')
            parent = payload['current']
            if not isinstance(edits,dict) or set(edits)-set(parent):
                raise ValueError('Actor must edit existing bundle files only')
            result['harness'] = HarnessBundle({**parent,**edits}).files
        return result
