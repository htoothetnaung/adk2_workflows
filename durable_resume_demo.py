"""Prove how ADK 2.0 resume and cancel actually work.

Run from this repo:

    .venv/bin/python durable_resume_demo.py

This is not Temporal. Durability is the session event log. Resume always
replays from START and fast-forwards completed ``node_name@run_id``
executions. You do not jump to a node by passing a run id as input.
"""

from __future__ import annotations

import asyncio
import os
import tempfile
from typing import Any

from google.adk import Event, Workflow
from google.adk.apps import App, ResumabilityConfig
from google.adk.events import RequestInput
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.sessions.sqlite_session_service import SqliteSessionService
from google.adk.workflow import node
from google.adk.workflow.utils._workflow_hitl_utils import (
    create_request_input_response,
)
from google.genai import types

USER = "demo-user"


def _text(event: Event) -> str:
  parts = []
  if event.output is not None:
    parts.append(f"output={event.output!r}")
  if event.actions and event.actions.route is not None:
    parts.append(f"route={event.actions.route!r}")
  if event.long_running_tool_ids:
    parts.append(f"interrupt={list(event.long_running_tool_ids)}")
  if event.error_code:
    parts.append(f"error={event.error_code}:{event.error_message}")
  path = event.node_info.path if event.node_info else ""
  return f"  [{event.author}] {path} {' '.join(parts)}".rstrip()


def _resume_text(value: Any) -> str:
  if isinstance(value, str):
    return value
  if isinstance(value, dict):
    return str(value.get("result") or value.get("text") or value)
  return str(value)


# ---------------------------------------------------------------------------
# Demo 1: HITL pause + resume (RequestInput, not a node run id)
# ---------------------------------------------------------------------------

@node
def fetch_order(node_input: str):
  yield Event(output={"order_id": node_input, "amount": 42})


@node(rerun_on_resume=True)
def human_review(ctx, node_input: dict):
  resume = ctx.resume_inputs.get("approve_order")
  if not resume:
    yield RequestInput(
        interrupt_id="approve_order",
        message=f"Approve charge of {node_input['amount']} for {node_input['order_id']}?",
    )
    return
  decision = _resume_text(resume).strip().lower()
  payload = {**node_input, "decision": decision}
  if decision in {"approve", "yes"}:
    yield Event(route="approved", output=payload)
  else:
    yield Event(route="rejected", output=payload)


@node
def charge(node_input: dict):
  yield Event(output=f"charged {node_input.get('amount')}")


@node
def reject(node_input: dict):
  yield Event(output=f"rejected {node_input.get('order_id')}")


hitl_workflow = Workflow(
    name="hitl_order",
    edges=[
        ("START", fetch_order, human_review),
        (human_review, {"approved": charge, "rejected": reject}),
    ],
)


async def demo_hitl() -> None:
  print("\n=== 1. HITL pause → FunctionResponse resume ===")
  sessions = InMemorySessionService()
  runner = Runner(
      app=App(
          name="hitl_demo",
          root_agent=hitl_workflow,
          resumability_config=ResumabilityConfig(is_resumable=True),
      ),
      session_service=sessions,
      auto_create_session=True,
  )
  session_id = "hitl-session"

  print("-- turn 1: start, expect WAITING at human_review --")
  invocation_id = None
  async for event in runner.run_async(
      user_id=USER,
      session_id=session_id,
      new_message=types.Content(
          role="user", parts=[types.Part(text="ORD-9")]
      ),
  ):
    print(_text(event))
    invocation_id = event.invocation_id

  print(f"paused. invocation_id={invocation_id}")
  print("resume key is interrupt_id='approve_order', NOT a node run_id")

  print("-- turn 2: resume with FunctionResponse(id='approve_order') --")
  async for event in runner.run_async(
      user_id=USER,
      session_id=session_id,
      new_message=types.Content(
          role="user",
          parts=[
              create_request_input_response(
                  "approve_order", {"result": "approve"}
              )
          ],
      ),
  ):
    print(_text(event))
    if event.output == "charged 42":
      print("HITL resume reached charge. OK")


# ---------------------------------------------------------------------------
# Demo 2: crash / cancel mid-run, then replay from session events
# ---------------------------------------------------------------------------

counters = {"prepare": 0, "slow": 0, "done": 0}


@node
def prepare():
  counters["prepare"] += 1
  print(f"    [live] prepare executed, count={counters['prepare']}")
  yield Event(output={"prepared": True, "count": counters["prepare"]})


@node(rerun_on_resume=True)
async def slow_work(node_input: dict):
  counters["slow"] += 1
  print(f"    [live] slow_work started, count={counters['slow']}")
  await asyncio.sleep(0.3)
  print(f"    [live] slow_work finished, count={counters['slow']}")
  yield Event(output={"slow_count": counters["slow"], **node_input})


@node
def done(node_input: dict):
  counters["done"] += 1
  print(f"    [live] done executed, count={counters['done']}")
  yield Event(output={"ok": True, **node_input})


crash_workflow = Workflow(
    name="crash_order",
    edges=[("START", prepare, slow_work, done)],
)


async def _collect_until_prepare(runner: Runner, session_id: str) -> str:
  invocation_id = ""
  async for event in runner.run_async(
      user_id=USER,
      session_id=session_id,
      new_message=types.Content(
          role="user", parts=[types.Part(text="go")]
      ),
  ):
    print(_text(event))
    invocation_id = event.invocation_id
    path = event.node_info.path if event.node_info else ""
    if "prepare@" in path and event.output is not None:
      print("    breaking after prepare completed (simulates outage / user cancel)")
      break
  return invocation_id


async def demo_crash_resume() -> None:
  print("\n=== 2. Outage/cancel after prepare, resume same invocation ===")
  fd, db_path = tempfile.mkstemp(suffix=".db")
  os.close(fd)
  try:
    sessions = SqliteSessionService(db_path)
    app = App(
        name="crash_demo",
        root_agent=crash_workflow,
        resumability_config=ResumabilityConfig(is_resumable=True),
    )
    session_id = "crash-session"
    runner = Runner(app=app, session_service=sessions, auto_create_session=True)

    print("-- process A: run until prepare finishes, then drop the generator --")
    invocation_id = await _collect_until_prepare(runner, session_id)
    print(
        f"process A gone. counters={dict(counters)} invocation_id={invocation_id}"
    )
    print("passing a node run_id as input would start a NEW graph walk, not jump")

    print("-- process B: new Runner, same sqlite session + invocation_id --")
    runner2 = Runner(app=app, session_service=sessions)
    async for event in runner2.run_async(
        user_id=USER,
        session_id=session_id,
        invocation_id=invocation_id,
        new_message=None,
    ):
      print(_text(event))

    print(f"after resume counters={dict(counters)}")
    print(
        "expected: prepare stays 1 (fast-forwarded from events), "
        "slow_work and done increment because they had no completed output"
    )
  finally:
    os.unlink(db_path)


# ---------------------------------------------------------------------------
# Demo 3: in-process cancel of leftover tasks
# ---------------------------------------------------------------------------

@node
async def long_a():
  try:
    print("    [live] long_a started")
    await asyncio.sleep(30)
    yield Event(output="a-done")
  except asyncio.CancelledError:
    print("    [live] long_a received CancelledError")
    raise


@node
async def long_b():
  try:
    print("    [live] long_b started")
    await asyncio.sleep(30)
    yield Event(output="b-done")
  except asyncio.CancelledError:
    print("    [live] long_b received CancelledError")
    raise


cancel_workflow = Workflow(
    name="cancel_fanout",
    edges=[("START", long_a), ("START", long_b)],
)


async def demo_cancel() -> None:
  print("\n=== 3. User cancel = stop consuming events; leftover tasks are cancelled ===")
  sessions = InMemorySessionService()
  runner = Runner(
      app=App(
          name="cancel_demo",
          root_agent=cancel_workflow,
          resumability_config=ResumabilityConfig(is_resumable=True),
      ),
      session_service=sessions,
      auto_create_session=True,
  )
  agen = runner.run_async(
      user_id=USER,
      session_id="cancel-session",
      new_message=types.Content(role="user", parts=[types.Part(text="go")]),
  )

  async def _drain() -> None:
    async for event in agen:
      print(_text(event))

  drain = asyncio.create_task(_drain())
  await asyncio.sleep(0.4)
  print("    caller aclose() → Runner._cleanup_root_task cancels leftover node tasks")
  try:
    await agen.aclose()
  except (asyncio.CancelledError, GeneratorExit):
    pass
  try:
    await drain
  except (asyncio.CancelledError, StopAsyncIteration, GeneratorExit, Exception):
    pass
  await asyncio.sleep(0.2)
  print("cancel demo finished")


async def main() -> None:
  await demo_hitl()
  await demo_crash_resume()
  await demo_cancel()


if __name__ == "__main__":
  asyncio.run(main())
