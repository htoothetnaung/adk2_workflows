"""Deterministic workflow used to inspect ADK 2.0 resume / skip behavior.

``process`` raises on its first live run so the canvas can show a real error
event. On resume ADK replays from START, fast-forwards completed
``node@run_id`` executions, and re-runs the failed node.
"""

from __future__ import annotations

import asyncio
import threading
from collections import defaultdict

from google.adk import Event
from google.adk import Workflow
from google.adk.apps import App
from google.adk.apps import ResumabilityConfig
from google.adk.workflow import node

PIPELINE_NODES = ("prepare", "enrich", "process", "finalize")
NODE_SLEEP_SECONDS = {
    "prepare": 2.0,
    "enrich": 2.0,
    "process": 2.0,
    "finalize": 2.0,
}
PROCESS_FAIL_AT_LIVE_COUNT = 1
PROCESS_FAIL_MESSAGE = "simulated payment gateway timeout"


class ProcessSimulatedError(RuntimeError):
  """Raised on the first live ``process`` run so resume can retry it."""


_lock = threading.Lock()
_live_counts: dict[str, int] = defaultdict(int)
_live_log: list[str] = []


def record_live(name: str) -> int:
  """Record that this Python function actually ran (not a history fast-forward)."""
  with _lock:
    _live_counts[name] += 1
    count = _live_counts[name]
    _live_log.append(name)
    return count


def snapshot_live() -> dict[str, int]:
  with _lock:
    return {name: int(_live_counts.get(name, 0)) for name in PIPELINE_NODES}


def snapshot_live_log() -> list[str]:
  with _lock:
    return list(_live_log)


def reset_live() -> None:
  with _lock:
    _live_counts.clear()
    _live_log.clear()


@node(rerun_on_resume=True)
async def prepare(node_input: str):
  count = record_live("prepare")
  yield Event(message=f"prepare started (live={count})")
  await asyncio.sleep(NODE_SLEEP_SECONDS["prepare"])
  yield Event(
      output={
          "order_id": str(node_input or "ORD-1"),
          "stage": "prepare",
          "live_count": count,
      }
  )


@node(rerun_on_resume=True)
async def enrich(node_input: dict):
  count = record_live("enrich")
  yield Event(message=f"enrich started (live={count})")
  await asyncio.sleep(NODE_SLEEP_SECONDS["enrich"])
  yield Event(
      output={
          **node_input,
          "stage": "enrich",
          "amount": 42,
          "live_count": count,
      }
  )


@node(rerun_on_resume=True)
async def process(node_input: dict):
  count = record_live("process")
  yield Event(message=f"process started (live={count})")
  await asyncio.sleep(NODE_SLEEP_SECONDS["process"])
  if count <= PROCESS_FAIL_AT_LIVE_COUNT:
    raise ProcessSimulatedError(PROCESS_FAIL_MESSAGE)
  yield Event(
      output={
          **node_input,
          "stage": "process",
          "processed": True,
          "live_count": count,
      }
  )


@node(rerun_on_resume=True)
async def finalize(node_input: dict):
  count = record_live("finalize")
  yield Event(message=f"finalize started (live={count})")
  await asyncio.sleep(NODE_SLEEP_SECONDS["finalize"])
  yield Event(
      output={
          **node_input,
          "stage": "finalize",
          "ok": True,
          "live_count": count,
      }
  )


root_agent = Workflow(
    name="resume_pipeline",
    description=(
        "Linear workflow for testing ADK resume: completed nodes are "
        "fast-forwarded; a failed node is retried."
    ),
    edges=[("START", prepare, enrich, process, finalize)],
)

app = App(
    name="resume_demo_agent",
    root_agent=root_agent,
    resumability_config=ResumabilityConfig(is_resumable=True),
)
