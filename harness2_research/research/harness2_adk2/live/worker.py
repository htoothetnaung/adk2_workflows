"""Credential-free ADK executor. CLI invocation is only supported in Docker."""
from __future__ import annotations

import asyncio
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from google.adk import Agent
from google.adk.apps.app import App
from google.adk.agents.run_config import RunConfig
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.skills import load_skill_from_dir
from google.adk.tools.function_tool import FunctionTool
from google.adk.tools.skill_toolset import SkillToolset
from google.genai import types

from .contracts import HarnessBundle
from .model import LunaLlm


def module_at(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def execute(bundle: HarnessBundle, task: dict, root: Path, model_call, tool_call) -> dict:
    """Tests may call this with authored trusted fixtures; live CLI uses Docker."""
    root.mkdir(parents=True, exist_ok=True)
    for name, text in bundle.files.items():
        path = root/name; path.parent.mkdir(parents=True,exist_ok=True); path.write_text(text)
    guards = module_at(root/'guardrails.py','rollout_guards')
    plugin = module_at(root/'middleware.py','rollout_middleware').HarnessPlugin()
    if not callable(getattr(guards,'check',None)):
        raise ValueError('guardrails.py must export check(name,args)')

    async def scenario_tool(name: str, arguments_json: str) -> dict:
        """Call a fixed scenario operation. Pass arguments_json as a JSON object string."""
        args = json.loads(arguments_json)
        blocked = guards.check(name,args)
        if blocked:
            return {'error':str(blocked)}
        return await tool_call(name,args)

    async def run_helper(input_json: str) -> dict:
        """Run the bundle's Python helper on JSON input; useful for decimal calculations."""
        json.loads(input_json)
        process = await asyncio.create_subprocess_exec(sys.executable,'-I',str(root/'scripts/helper.py'),
                      stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
        try:
            out,err = await asyncio.wait_for(process.communicate(input_json.encode()),5)
        except BaseException:
            if process.returncode is None:
                process.kill()
            await process.wait()
            raise
        if process.returncode:
            return {'error':'Script failed','stderr':err.decode(errors='replace')[:1000]}
        return {'output':out.decode(errors='replace')[:4000]}

    async def before_tool(tool, args, tool_context):
        # This callback is procedural, not a replacement for host policy.
        blocked = guards.check(tool.name,args)
        return {'error':str(blocked)} if blocked else None

    llm = LunaLlm(model_call)
    helpers = [Agent(name=d['name'], model=llm, mode='single_turn', description=d['description'],
                     instruction=d['instruction'], tools=[]) for d in json.loads(bundle.files['subagents.json'])]
    skill = load_skill_from_dir(root/'skills/procedure')
    agent = Agent(name='executor',model=llm,mode='chat',
                  instruction='\n\n'.join(bundle.files[x] for x in ('system_prompt.md','memory.md','tool_guidance.md')),
                  tools=[FunctionTool(scenario_tool),FunctionTool(run_helper),SkillToolset(skills=[skill])],sub_agents=helpers,
                  before_tool_callback=before_tool)
    sessions = InMemorySessionService()
    sid = uuid4().hex
    await sessions.create_session(app_name='h2_live',user_id='synthetic',session_id=sid)
    runner = Runner(app=App(name='h2_live',root_agent=agent,plugins=[plugin]),session_service=sessions)
    texts, events = [], []
    try:
        async with asyncio.timeout(120):
            async for event in runner.run_async(user_id='synthetic',session_id=sid,
                new_message=types.Content(role='user',parts=[types.Part(text=json.dumps(task))]),
                run_config=RunConfig(max_llm_calls=12)):
                events.append(event.model_dump(mode='json',exclude_none=True))
                if event.is_final_response() and event.content:
                    texts.extend(p.text for p in event.content.parts or [] if p.text and not p.thought)
    finally:
        await runner.close()
    return {'deliverable':'\n'.join(texts),'adk_events':events,'bundle_hash':bundle.hash}


async def main():
    # stdin/stdout form a host-controlled RPC channel; no network or API key.
    real_out = sys.stdout
    sys.stdout = sys.stderr
    initial = json.loads(sys.stdin.readline())
    async def rpc(kind, **payload):
        real_out.write(json.dumps({'kind':kind,**payload})+'\n');real_out.flush()
        response = json.loads(await asyncio.to_thread(sys.stdin.readline))
        if not response.get('ok'):
            raise RuntimeError(response.get('error','Host rejected request'))
        return response['result']
    result = await execute(HarnessBundle(initial['bundle']),initial['task'],Path('/tmp/rollout'),
                           lambda request:rpc('model',request=request),
                           lambda name,args:rpc('tool',name=name,args=args))
    real_out.write(json.dumps({'kind':'final','result':result})+'\n');real_out.flush()


if __name__ == '__main__':
    asyncio.run(main())
