"""ADK BaseLlm -> direct Responses API; ADK retains the agent/tool loop."""
from __future__ import annotations

import asyncio
from datetime import date
import json
from typing import Any

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.models._capabilities import LlmCapabilities
from google.genai import types
from pydantic import PrivateAttr

from .budget import BudgetStop, Ledger, MAX_OUTPUT
from .contracts import MODEL

PRICING_VERIFIED = '2026-12-02'
PRICING_SOURCE = 'https://developers.openai.com/api/docs/models/gpt-6-luna'


def _text(value) -> str:
    if isinstance(value, str):
        return value
    if hasattr(value, 'parts'):
        return '\n'.join(p.text for p in value.parts or [] if p.text)
    if isinstance(value, dict):
        return '\n'.join(p.get('text','') for p in value.get('parts', []))
    return ''


def request_body(request) -> dict:
    """Only text and declared function tools; reject rather than drop other input."""
    data = request if isinstance(request, dict) else request.model_dump(mode='json', exclude_none=True)
    config = data.get('config', {})
    items, pending = [], []
    for ci, content in enumerate(data.get('contents', [])):
        role = 'assistant' if content.get('role') == 'model' else 'user'
        for pi, part in enumerate(content.get('parts', [])):
            if part.get('thought'):
                continue
            if 'text' in part:
                items.append({'role': role, 'content': part['text']})
            elif 'function_call' in part:
                f = part['function_call']
                call_id = f.get('id') or f'call_{ci}_{pi}'
                pending.append((f['name'], call_id))
                items.append({'type': 'function_call', 'call_id': call_id, 'name': f['name'],
                              'arguments': json.dumps(f.get('args', {}))})
            elif 'function_response' in part:
                f = part['function_response']
                match = next(((n,i) for n,i in pending if (i == f.get('id') if f.get('id') else n == f['name'])), None)
                if match is None:
                    raise ValueError('Unmatched tool response')
                pending.remove(match)
                items.append({'type': 'function_call_output', 'call_id': match[1], 'output': json.dumps(f['response'])})
            else:
                raise ValueError('This bounded pilot supports text and function parts only')
    tools = []
    # An inline ADK delegate may see its parent's still-open tool invocation.
    # It is context, not a function call made by this Responses conversation.
    for name,call_id in pending:
        for index,item in enumerate(items):
            if item.get('type')=='function_call' and item['call_id']==call_id:
                items[index]={'role':'assistant','content':'Pending parent/delegated action: '+name+' '+item['arguments']}
    for tool in config.get('tools', []):
        if set(tool) - {'function_declarations'}:
            raise ValueError('Hosted tools are forbidden')
        for f in tool.get('function_declarations', []):
            parameters = f.get('parameters_json_schema', f.get('parameters', {'type':'object','properties':{}}))
            # google.genai Schema serializes type values in uppercase.
            def normalize(v):
                if isinstance(v, dict):
                    return {k: v2.lower() if k == 'type' and isinstance(v2,str) else normalize(v2) for k,v2 in v.items()}
                return [normalize(x) for x in v] if isinstance(v,list) else v
            tools.append({'type':'function','name':f['name'], 'description':f.get('description',''),
                          'parameters':normalize(parameters), 'strict':False})
    body = {'model': MODEL, 'input': items, 'instructions': _text(config.get('system_instruction','')),
            'reasoning': {'effort':'none'}, 'max_output_tokens': MAX_OUTPUT,
            'store':False, 'service_tier':'default', 'parallel_tool_calls':False}
    if tools:
        body['tools'] = tools
    if config.get('response_schema') is not None or config.get('response_json_schema') is not None:
        body['text'] = {'format': {'type':'json_object'}}
    if len(json.dumps(body).encode()) > 2_000_000:
        raise ValueError('Request exceeds the pilot evidence/context envelope; no silent truncation')
    return body


def response_value(raw: dict) -> dict:
    if raw.get('status') != 'completed':
        raise ValueError('Provider response incomplete; do not execute partial tool calls')
    parts = []
    for item in raw.get('output', []):
        if item['type'] == 'function_call':
            args = json.loads(item['arguments'])
            if not isinstance(args,dict):
                raise ValueError('Tool arguments must be an object')
            parts.append(types.Part(function_call=types.FunctionCall(id=item['call_id'], name=item['name'], args=args)))
        elif item['type'] == 'message':
            for c in item.get('content', []):
                if c['type'] == 'output_text':
                    parts.append(types.Part(text=c['text']))
                elif c['type'] == 'refusal':
                    raise ValueError('Model refused the request')
    u = raw['usage']
    return LlmResponse(content=types.Content(role='model', parts=parts),
                       model_version=raw.get('model',MODEL),
                       usage_metadata=types.GenerateContentResponseUsageMetadata(
                           prompt_token_count=u['input_tokens'], candidates_token_count=u['output_tokens'],
                           total_token_count=u['input_tokens']+u['output_tokens'])).model_dump(mode='json',exclude_none=True)


class ResponsesTransport:
    def __init__(self, ledger: Ledger, client=None):
        if client is None:
            from openai import AsyncOpenAI
            client = AsyncOpenAI(base_url='https://api.openai.com/v1', max_retries=0, timeout=60)
        self.client, self.ledger = client, ledger
        self.lock = asyncio.Lock()
        self.calls: list[dict] = []

    async def generate(self, request: dict, scope: str, record_id='') -> dict:
        # A stale price assumption cannot authorize new charges.
        if not 0 <= (date.today()-date.fromisoformat(PRICING_VERIFIED)).days <= 7:
            raise BudgetStop('Verify official Luna pricing and update the research pricing record before running')
        body = request_body(request)
        async with self.lock:
            rid = self.ledger.reserve(scope)
            try:
                response = await self.client.responses.create(**body)
                raw = response if isinstance(response,dict) else response.model_dump(mode='json')
                if raw.get('model') != MODEL and not str(raw.get('model','')).startswith(MODEL+'-'):
                    raise BudgetStop('Unexpected provider model; reservation held and execution stopped')
                self.ledger.settle(rid, raw['usage'], raw['id'])
                self.calls.append({'reservation':rid,'scope':scope,'record_id':record_id,'request':body,'response':raw})
                return response_value(raw)
            except BaseException as e:
                # No release on a timeout/cancellation: the provider may have billed it.
                if self.calls and self.calls[-1].get('reservation')==rid:
                    self.calls[-1]['error_type']=type(e).__name__
                else:
                    self.calls.append({'reservation':rid,'scope':scope,'record_id':record_id,'error_type':type(e).__name__})
                if isinstance(e,(asyncio.CancelledError,BudgetStop,TimeoutError)):
                    raise
                # Provider error bodies can echo a credential fragment. Preserve
                # the error class and reservation, never its message in run files.
                raise RuntimeError('Model/response contract failed: '+type(e).__name__+
                                   '; inspect provider billing before retrying') from None


class LunaLlm(BaseLlm):
    model: str = MODEL
    _generate: Any = PrivateAttr()

    def __init__(self, generate):
        super().__init__(model=MODEL)
        self._generate = generate

    @property
    def capabilities(self):
        return LlmCapabilities(output_schema_and_tools=True)

    async def generate_content_async(self, llm_request, stream=False):
        # ADK retains Pydantic schema *classes* in GenerateContentConfig. Convert
        # them before crossing the credential-free worker's JSON boundary.
        wire=llm_request.model_dump(mode='json',exclude_none=True,
            exclude={'config':{'response_schema','response_json_schema'}})
        for key in ('response_schema','response_json_schema'):
            schema=getattr(llm_request.config,key,None)
            if schema is not None:
                if isinstance(schema,type) and hasattr(schema,'model_json_schema'):
                    schema=schema.model_json_schema()
                elif hasattr(schema,'model_dump'):
                    schema=schema.model_dump(mode='json',exclude_none=True)
                wire.setdefault('config',{})[key]=schema
        value = await self._generate(wire)
        yield LlmResponse.model_validate(value)
