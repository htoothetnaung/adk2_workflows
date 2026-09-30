"""Run, interrupt, and resume the demo workflow against SQLite sessions."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from dataclasses import field
from typing import Any
from typing import AsyncIterator

from google.adk import Event
from google.adk.runners import Runner
from google.genai import types

from resume_demo_agent.agent import NODE_SLEEP_SECONDS
from resume_demo_agent.agent import PIPELINE_NODES
from resume_demo_agent.agent import PROCESS_FAIL_AT_LIVE_COUNT
from resume_demo_agent.agent import PROCESS_FAIL_MESSAGE
from resume_demo_agent.agent import app as resume_app
from resume_demo_agent.agent import reset_live
from resume_demo_agent.agent import snapshot_live
from resume_demo_agent.agent import snapshot_live_log

from .graph import agent_to_react_flow
from .graph import load_agent_graph
from .session_store import PROJECT_ROOT
from .session_store import get_sqlite_session_service
from .session_store import session_db_path
from .session_store import sqlite_session_uri

from google.adk.cli.utils.graph_serialization import serialize_agent

USER_DEFAULT = "explorer-user"
APP_NAME = resume_app.name

STATUS_COLORS = {
    "skipped": "#64748b",
    "completed": "#22c55e",
    "resume": "#f59e0b",
    "interrupted": "#f97316",
    "failed": "#f43f5e",
    "running": "#818cf8",
    "pending": "#94a3b8",
    "waiting": "#06b6d4",
}

_last_overlay_by_session: dict[str, dict[str, Any]] = {}
_active_runs: dict[str, "_ActiveRun"] = {}
_workflow_graph_cache: dict[str, Any] | None = None


@dataclass
class _ActiveRun:
  session_id: str
  user_id: str
  is_resume: bool
  live_before: dict[str, int]
  live_log_before: list[str]
  stop_event: asyncio.Event = field(default_factory=asyncio.Event)
  events: list[Event] = field(default_factory=list)
  invocation_id: str | None = None
  interrupted: bool = False
  failed: bool = False
  agen: Any = None


def session_info(*, include_graph: bool = True) -> dict[str, Any]:
  db_path = session_db_path()
  idle_nodes = _idle_node_states()
  info: dict[str, Any] = {
      "service": "SqliteSessionService",
      "dbPath": str(db_path),
      "uri": sqlite_session_uri(db_path),
      "appName": APP_NAME,
      "pipelineNodes": list(PIPELINE_NODES),
      "nodeSleepSeconds": dict(NODE_SLEEP_SECONDS),
      "processFailAtLiveCount": PROCESS_FAIL_AT_LIVE_COUNT,
      "processFailMessage": PROCESS_FAIL_MESSAGE,
      "resumable": True,
      "nodes": idle_nodes,
  }
  if include_graph:
    info["graph"] = _overlay_graph(_workflow_graph(), idle_nodes)
  return info


def _idle_node_states() -> list[dict[str, Any]]:
  return [
      {
          "name": name,
          "status": "pending",
          "liveCount": 0,
          "liveDelta": 0,
          "rerunOnResume": True,
          "sleepSeconds": NODE_SLEEP_SECONDS[name],
          "color": STATUS_COLORS["pending"],
          "detail": _idle_detail(name),
          "lastMessage": None,
      }
      for name in PIPELINE_NODES
  ]


def _idle_detail(name: str) -> str:
  sleep = NODE_SLEEP_SECONDS[name]
  if name == "process":
    return (
        f"{name} has not run yet. After a {sleep:g}s pause it raises "
        f"{PROCESS_FAIL_MESSAGE!r} on live run {PROCESS_FAIL_AT_LIVE_COUNT}."
    )
  return f"{name} has not run yet. It sleeps {sleep:g}s when executed."


def _event_node_name(event: Event) -> str | None:
  if event.node_info and event.node_info.path:
    name = event.node_info.name
    if name and name not in {"__START__", "START", "__END__", "END"}:
      return name
  return None


def _event_text(event: Event) -> str | None:
  content = event.content
  if not content or not content.parts:
    return None
  texts = [
      part.text
      for part in content.parts
      if getattr(part, "text", None)
  ]
  return "\n".join(texts) if texts else None


def _to_jsonable(value: Any) -> Any:
  if value is None or isinstance(value, (str, int, float, bool)):
    return value
  if isinstance(value, dict):
    return {str(key): _to_jsonable(item) for key, item in value.items()}
  if isinstance(value, (list, tuple)):
    return [_to_jsonable(item) for item in value]
  if hasattr(value, "model_dump"):
    return value.model_dump(mode="json")
  return str(value)


def _event_summary(event: Event) -> str:
  text = _event_text(event)
  if text:
    return text
  if event.output is not None:
    return f"output {event.output!r}"
  if event.error_code:
    return f"error {event.error_code}: {event.error_message}"
  path = event.node_info.path if event.node_info else ""
  return path or event.author or "event"


def _serialize_event(event: Event) -> dict[str, Any]:
  path = event.node_info.path if event.node_info else ""
  actions = event.actions
  return {
      "id": event.id,
      "author": event.author,
      "invocationId": event.invocation_id,
      "nodeName": _event_node_name(event),
      "path": path,
      "message": _event_text(event),
      "summary": _event_summary(event),
      "output": _to_jsonable(event.output),
      "route": actions.route if actions else None,
      "endOfAgent": bool(actions and actions.end_of_agent),
      "agentState": _to_jsonable(actions.agent_state if actions else None),
      "longRunningToolIds": list(event.long_running_tool_ids or []),
      "errorCode": event.error_code,
      "errorMessage": event.error_message,
      "timestamp": event.timestamp,
  }


def _count_delta(
    before: dict[str, int], after: dict[str, int]
) -> dict[str, int]:
  return {
      name: int(after.get(name, 0)) - int(before.get(name, 0))
      for name in PIPELINE_NODES
  }


def _node_progress(events: list[Event]) -> dict[str, str]:
  progress: dict[str, str] = {}
  for event in events:
    name = _event_node_name(event)
    if name not in PIPELINE_NODES:
      continue
    if event.error_code:
      progress[name] = "failed"
    elif event.output is not None:
      progress[name] = "completed"
    elif progress.get(name) not in {"completed", "failed"}:
      progress[name] = "started"
  return progress


def _last_messages(events: list[Event]) -> dict[str, str]:
  messages: dict[str, str] = {}
  for event in events:
    name = _event_node_name(event)
    if name not in PIPELINE_NODES:
      continue
    text = _event_text(event)
    if event.error_code:
      messages[name] = f"{event.error_code}: {event.error_message}"
    elif text:
      messages[name] = text
    elif event.output is not None:
      messages[name] = "completed with output"
  return messages


def _classify_nodes(
    *,
    is_resume: bool,
    live_after: dict[str, int],
    live_delta: dict[str, int],
    interrupted: bool,
    events: list[Event],
) -> list[dict[str, Any]]:
  progress = _node_progress(events)
  messages = _last_messages(events)
  first_live = next(
      (name for name in PIPELINE_NODES if live_delta.get(name, 0) > 0),
      None,
  )
  furthest_started = -1
  for index, name in enumerate(PIPELINE_NODES):
    if name in progress or live_delta.get(name, 0) > 0:
      furthest_started = index

  nodes: list[dict[str, Any]] = []
  for index, name in enumerate(PIPELINE_NODES):
    delta = live_delta.get(name, 0)
    total = live_after.get(name, 0)
    prog = progress.get(name)
    skipped = is_resume and delta == 0 and (
        prog == "completed"
        or (total > 0 and furthest_started > index and prog != "failed")
    )
    active = prog == "started" or (delta > 0 and prog not in {"completed", "failed"})

    if skipped:
      status = "skipped"
    elif prog == "failed":
      status = "failed"
    elif prog == "completed":
      status = "resume" if is_resume and name == first_live else "completed"
    elif active:
      if interrupted:
        status = "interrupted"
      elif is_resume and name == first_live:
        status = "resume"
      else:
        status = "running"
    else:
      status = "pending"

    nodes.append({
        "name": name,
        "status": status,
        "liveCount": total,
        "liveDelta": delta,
        "rerunOnResume": True,
        "sleepSeconds": NODE_SLEEP_SECONDS[name],
        "color": STATUS_COLORS.get(status, STATUS_COLORS["pending"]),
        "detail": _status_detail(status, name, is_resume),
        "lastMessage": messages.get(name),
    })
  return nodes


def _status_detail(status: str, name: str, is_resume: bool) -> str:
  sleep = NODE_SLEEP_SECONDS[name]
  if status == "skipped":
    return (
        f"{name} already completed in this invocation. ADK replayed "
        f"node_name@run_id from the SQLite event log and did not re-execute it."
    )
  if status == "resume":
    return (
        f"Resume point. Prior nodes were fast-forwarded; {name} had no "
        f"completed output so the function ran again (sleep {sleep:g}s)."
    )
  if status == "failed":
    return (
        f"{name} raised before producing output. ADK wrote an Event with "
        f"error_code and error_message. Resume retries this node "
        f"(rerun_on_resume=True)."
    )
  if status == "interrupted":
    return (
        f"{name} was stopped before it produced output. Resume will re-run it."
    )
  if status == "running":
    return f"{name} is executing now (sleep {sleep:g}s)."
  if status == "completed":
    if is_resume:
      return f"{name} executed on this resume turn."
    return f"{name} executed and wrote a completed output event."
  return f"{name} has not run yet. It sleeps {sleep:g}s when executed."


def _overlay_graph(
    graph: dict[str, Any], node_states: list[dict[str, Any]]
) -> dict[str, Any]:
  by_name = {item["name"]: item for item in node_states}
  nodes = []
  for raw in graph.get("nodes") or []:
    node = dict(raw)
    data = dict(node.get("data") or {})
    label = str(data.get("label") or "")
    node_type = str(data.get("nodeType") or "")
    state = by_name.get(label)
    if state:
      data["runtimeStatus"] = state["status"]
      data["liveCount"] = state["liveCount"]
      data["liveDelta"] = state["liveDelta"]
      data["runtimeDetail"] = state["detail"]
      data["lastMessage"] = state.get("lastMessage")
      data["sleepSeconds"] = state.get("sleepSeconds")
      data["color"] = state["color"]
    elif node_type == "start":
      data["runtimeStatus"] = "completed"
      data["color"] = STATUS_COLORS["completed"]
    node["data"] = data
    if state:
      node["className"] = f"resume-node resume-node--{state['status']}"
    nodes.append(node)

  edges = []
  for raw in graph.get("edges") or []:
    edge = dict(raw)
    source_name = str(edge.get("source") or "").rsplit(":", 1)[-1]
    target_name = str(edge.get("target") or "").rsplit(":", 1)[-1]
    source_state = by_name.get(source_name)
    target_state = by_name.get(target_name)
    if target_state and target_state["status"] in {
        "running",
        "resume",
        "interrupted",
        "failed",
    }:
      edge["animated"] = True
      edge["style"] = {
          "stroke": target_state["color"],
          "strokeWidth": 3,
      }
      if target_state["status"] == "resume":
        edge["label"] = "resume"
    elif source_state and source_state["status"] in {"completed", "skipped"}:
      edge["animated"] = target_state is not None and target_state["status"] in {
          "resume",
          "interrupted",
          "completed",
          "running",
      }
    if target_state and target_state["status"] == "skipped":
      edge["style"] = {
          "stroke": STATUS_COLORS["skipped"],
          "strokeDasharray": "6 4",
      }
      edge["label"] = "skip"
    edges.append(edge)

  overlaid = dict(graph)
  overlaid["nodes"] = nodes
  overlaid["edges"] = edges
  return overlaid


def _workflow_graph() -> dict[str, Any]:
  global _workflow_graph_cache
  if _workflow_graph_cache is not None:
    return _workflow_graph_cache
  try:
    graph = load_agent_graph(str(PROJECT_ROOT), APP_NAME)
  except Exception:
    serialized = serialize_agent(resume_app.root_agent)
    graph = agent_to_react_flow(serialized, APP_NAME)
  _workflow_graph_cache = graph
  return graph


def _build_payload(
    *,
    session_id: str,
    user_id: str,
    invocation_id: str | None,
    phase: str,
    is_resume: bool,
    interrupted: bool,
    running: bool,
    events: list[Event],
    live_before: dict[str, int],
    live_after: dict[str, int],
    live_log_before: list[str],
    live_log_after: list[str],
) -> dict[str, Any]:
  live_delta = _count_delta(live_before, live_after)
  serialized_events = [_serialize_event(event) for event in events]
  node_states = _classify_nodes(
      is_resume=is_resume,
      live_after=live_after,
      live_delta=live_delta,
      interrupted=interrupted,
      events=events,
  )
  for item in serialized_events:
    name = item["nodeName"]
    state = next((row for row in node_states if row["name"] == name), None)
    if state:
      item["runtimeStatus"] = state["status"]
    elif item["output"] is not None and is_resume and name in PIPELINE_NODES:
      item["runtimeStatus"] = "skipped"

  skipped = [row["name"] for row in node_states if row["status"] == "skipped"]
  resume_node = next(
      (row["name"] for row in node_states if row["status"] == "resume"),
      None,
  )
  interrupted_node = next(
      (row["name"] for row in node_states if row["status"] == "interrupted"),
      None,
  )
  failed_node = next(
      (row["name"] for row in node_states if row["status"] == "failed"),
      None,
  )
  error_event = next(
      (item for item in serialized_events if item.get("errorCode")),
      None,
  )
  running_node = next(
      (row["name"] for row in node_states if row["status"] == "running"),
      resume_node if running else None,
  )
  graph = _overlay_graph(_workflow_graph(), node_states)
  payload = {
      "sessionId": session_id,
      "userId": user_id,
      "invocationId": invocation_id,
      "phase": phase,
      "isResume": is_resume,
      "interrupted": interrupted,
      "running": running,
      "stopAfterNode": None,
      "resumeNode": resume_node,
      "interruptedNode": interrupted_node,
      "failedNode": failed_node,
      "failed": bool(failed_node) and not running,
      "errorCode": error_event["errorCode"] if error_event else None,
      "errorMessage": error_event["errorMessage"] if error_event else None,
      "runningNode": running_node,
      "skippedNodes": skipped,
      "liveExecutions": live_after,
      "liveDelta": live_delta,
      "liveLog": live_log_after[len(live_log_before) :],
      "nodes": node_states,
      "events": serialized_events,
      "graph": graph,
      "sessionService": session_info(include_graph=False),
  }
  _last_overlay_by_session[session_id] = payload
  return payload


def _snapshot(run: _ActiveRun, *, phase: str, running: bool) -> dict[str, Any]:
  return _build_payload(
      session_id=run.session_id,
      user_id=run.user_id,
      invocation_id=run.invocation_id,
      phase=phase,
      is_resume=run.is_resume,
      interrupted=run.interrupted,
      running=running,
      events=run.events,
      live_before=run.live_before,
      live_after=snapshot_live(),
      live_log_before=run.live_log_before,
      live_log_after=snapshot_live_log(),
  )


def _runner() -> Runner:
  return Runner(
      app=resume_app,
      session_service=get_sqlite_session_service(),
      auto_create_session=True,
  )


async def _iter_active_run(
    run: _ActiveRun,
    *,
    new_message: types.Content | None,
    invocation_id: str | None,
) -> AsyncIterator[dict[str, Any]]:
  runner = _runner()
  agen = runner.run_async(
      user_id=run.user_id,
      session_id=run.session_id,
      invocation_id=invocation_id,
      new_message=new_message,
  )
  run.agen = agen
  stop_waiter: asyncio.Task[bool] | None = None
  next_event: asyncio.Task[Event] | None = None
  try:
    yield _snapshot(run, phase="running", running=True)
    while True:
      if run.stop_event.is_set():
        run.interrupted = True
        break
      stop_waiter = asyncio.create_task(run.stop_event.wait())
      next_event = asyncio.create_task(anext(agen))
      done, pending = await asyncio.wait(
          {stop_waiter, next_event},
          return_when=asyncio.FIRST_COMPLETED,
      )
      for task in pending:
        task.cancel()
      for task in pending:
        try:
          await task
        except (asyncio.CancelledError, StopAsyncIteration, GeneratorExit, Exception):
          pass
      if stop_waiter in done and run.stop_event.is_set():
        run.interrupted = True
        break
      if next_event not in done:
        continue
      try:
        event = next_event.result()
      except StopAsyncIteration:
        break
      except Exception:
        run.failed = True
        break
      run.events.append(event)
      run.invocation_id = event.invocation_id or run.invocation_id
      if event.error_code:
        run.failed = True
      yield _snapshot(run, phase="running", running=True)
      if event.error_code:
        break

    if run.interrupted:
      try:
        await agen.aclose()
      except (asyncio.CancelledError, GeneratorExit, StopAsyncIteration):
        pass
      yield _snapshot(run, phase="interrupted", running=False)
      return

    if run.failed or any(event.error_code for event in run.events):
      yield _snapshot(run, phase="failed", running=False)
      return

    phase = "resumed" if run.is_resume else "completed"
    yield _snapshot(run, phase=phase, running=False)
  finally:
    for task in (stop_waiter, next_event):
      if task is not None and not task.done():
        task.cancel()
    try:
      await agen.aclose()
    except (asyncio.CancelledError, GeneratorExit, StopAsyncIteration, Exception):
      pass
    if _active_runs.get(run.session_id) is run:
      _active_runs.pop(run.session_id, None)


def _register_run(run: _ActiveRun) -> None:
  if _active_runs:
    active = next(iter(_active_runs.values()))
    raise RuntimeError(
        f"A resume demo run is already in progress for session {active.session_id}."
    )
  _active_runs[run.session_id] = run


async def iter_start_stream(
    *,
    session_id: str | None = None,
    user_id: str = USER_DEFAULT,
    message: str = "ORD-1",
    reset_counters: bool = True,
) -> AsyncIterator[dict[str, Any]]:
  if reset_counters:
    reset_live()
  session_id = (session_id or "").strip() or f"resume-{uuid.uuid4().hex[:10]}"
  run = _ActiveRun(
      session_id=session_id,
      user_id=user_id,
      is_resume=False,
      live_before=snapshot_live(),
      live_log_before=snapshot_live_log(),
  )
  _register_run(run)
  async for payload in _iter_active_run(
      run,
      new_message=types.Content(
          role="user", parts=[types.Part(text=message)]
      ),
      invocation_id=None,
  ):
    yield payload


async def iter_resume_stream(
    *,
    session_id: str,
    invocation_id: str,
    user_id: str = USER_DEFAULT,
) -> AsyncIterator[dict[str, Any]]:
  run = _ActiveRun(
      session_id=session_id,
      user_id=user_id,
      is_resume=True,
      invocation_id=invocation_id,
      live_before=snapshot_live(),
      live_log_before=snapshot_live_log(),
  )
  _register_run(run)
  async for payload in _iter_active_run(
      run,
      new_message=None,
      invocation_id=invocation_id,
  ):
    yield payload


async def stop_resume_run(*, session_id: str) -> dict[str, Any]:
  run = _active_runs.get(session_id)
  if run is None:
    raise KeyError(session_id)
  run.stop_event.set()
  return {
      "ok": True,
      "sessionId": session_id,
      "stopping": True,
  }


async def _collect_events(
    runner: Runner,
    *,
    user_id: str,
    session_id: str,
    invocation_id: str | None,
    new_message: types.Content | None,
    stop_after_node: str | None,
) -> tuple[list[Event], str | None, bool]:
  events: list[Event] = []
  seen_invocation: str | None = invocation_id
  interrupted = False
  agen = runner.run_async(
      user_id=user_id,
      session_id=session_id,
      invocation_id=invocation_id,
      new_message=new_message,
  )
  try:
    async for event in agen:
      events.append(event)
      seen_invocation = event.invocation_id or seen_invocation
      if not stop_after_node:
        continue
      node_name = _event_node_name(event)
      if node_name == stop_after_node and event.output is not None:
        interrupted = True
        break
  finally:
    try:
      await agen.aclose()
    except (asyncio.CancelledError, GeneratorExit, StopAsyncIteration):
      pass
  return events, seen_invocation, interrupted


async def start_resume_run(
    *,
    session_id: str | None = None,
    user_id: str = USER_DEFAULT,
    message: str = "ORD-1",
    stop_after_node: str | None = None,
    reset_counters: bool = True,
) -> dict[str, Any]:
  if reset_counters:
    reset_live()
  live_before = snapshot_live()
  live_log_before = snapshot_live_log()
  session_id = (session_id or "").strip() or f"resume-{uuid.uuid4().hex[:10]}"
  runner = _runner()
  events, invocation_id, interrupted = await _collect_events(
      runner,
      user_id=user_id,
      session_id=session_id,
      invocation_id=None,
      new_message=types.Content(
          role="user", parts=[types.Part(text=message)]
      ),
      stop_after_node=stop_after_node,
  )
  phase = "interrupted" if interrupted else "completed"
  return _build_payload(
      session_id=session_id,
      user_id=user_id,
      invocation_id=invocation_id,
      phase=phase,
      is_resume=False,
      interrupted=interrupted,
      running=False,
      events=events,
      live_before=live_before,
      live_after=snapshot_live(),
      live_log_before=live_log_before,
      live_log_after=snapshot_live_log(),
  )


async def resume_run(
    *,
    session_id: str,
    invocation_id: str,
    user_id: str = USER_DEFAULT,
) -> dict[str, Any]:
  live_before = snapshot_live()
  live_log_before = snapshot_live_log()
  runner = _runner()
  events, seen_invocation, _interrupted = await _collect_events(
      runner,
      user_id=user_id,
      session_id=session_id,
      invocation_id=invocation_id,
      new_message=None,
      stop_after_node=None,
  )
  return _build_payload(
      session_id=session_id,
      user_id=user_id,
      invocation_id=seen_invocation or invocation_id,
      phase="resumed",
      is_resume=True,
      interrupted=False,
      running=False,
      events=events,
      live_before=live_before,
      live_after=snapshot_live(),
      live_log_before=live_log_before,
      live_log_after=snapshot_live_log(),
  )


async def get_resume_session(
    *,
    session_id: str,
    user_id: str = USER_DEFAULT,
) -> dict[str, Any] | None:
  cached = _last_overlay_by_session.get(session_id)
  sessions = get_sqlite_session_service()
  session = await sessions.get_session(
      app_name=APP_NAME, user_id=user_id, session_id=session_id
  )
  if session is None:
    return cached
  events = [_serialize_event(event) for event in session.events]
  payload = {
      "sessionId": session.id,
      "userId": session.user_id,
      "appName": session.app_name,
      "eventCount": len(events),
      "events": events,
      "state": session.state,
      "sessionService": session_info(),
      "lastOverlay": cached,
  }
  return payload
