"""Local-only browser research operations; no credentials leave the server."""
import asyncio
import csv
import io
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from google.adk.cli.utils.graph_serialization import serialize_agent

from classifier_builder.api import local_only
from .config import RunRequest, VARIANTS, WorkflowConfig
from .metrics import PRICES
from .providers import credentials
from .scenarios import CASES
from .service import ACTIVE, TERMINAL, _all_events, cancel_run, start_run
from .store import get_store
from .workflow import build_replay_workflow, build_workflow
from .standup import (StandupBrowserError, StandupDraftRequest, cancel_standup_draft, confirm_standup_save,
                      close_pending_standup_sessions, standup_graph, start_standup_draft)

router = APIRouter(prefix="/api/browser-benchmark", tags=["Browser decision benchmark"], dependencies=[Depends(local_only)])


def graph_for(config):
    from custom_web_app.graph import agent_to_react_flow
    workflow = build_replay_workflow(config) if config.execution_scope == "replay" else build_workflow(config)
    graph = agent_to_react_flow(serialize_agent(workflow), "browser_decision_benchmark")
    # Presentation coordinates only; topology is serialized from native ADK.
    positions = {"__START__": (0, 220), "open_public_browser": (240, 220), "browser_action_budget": (500, 220),
                 "browser_step_agent": (760, 220), "dispatch_browser_proposal": (1020, 220),
                 "execute_and_observe": (1020, 470), "browser_completion_check": (1300, 160),
                 "llm_completion_verifier": (1300, 160), "route_llm_judgment": (1570, 160),
                 "browser_result": (1850, 30), "repair_rejected_answer": (1850, 380), "browser_stopped": (1300, 650)}
    if config.execution_scope == "replay":
        positions = {"__START__": (0, 200), "captured_public_evidence": (240, 200), "browser_completion_check": (550, 150),
                     "llm_completion_verifier": (550, 200), "route_llm_judgment": (850, 200),
                     "replay_complete": (1150, 0), "replay_incomplete": (1150, 250), "replay_blocked": (1150, 500)}
    graph["nodes"] = [node for node in graph["nodes"] if node["data"].get("nodeType") != "workflow"]
    graph["browserConfig"] = config.model_dump(mode="json")
    for node in graph["nodes"]:
        name = (node["data"].get("details") or {}).get("name", "")
        name = name or node["id"].split(":")[-1]
        node["data"]["displayLabel"] = name.replace("_", " ")
        if name in positions:
            x, y = positions[name]
            node["position"] = {"x": x, "y": y}
    return graph


@router.get("/catalog")
async def catalog():
    return {"scenarios": [case.public() for case in CASES.values()], "variants": VARIANTS,
            "credentials": credentials(list(VARIANTS)), "default_config": WorkflowConfig().model_dump(),
            "pricing": {key: vars(value) for key, value in PRICES.items()}, "adk_version": "2.14.0"}


@router.post("/graph")
async def compile_graph(config: WorkflowConfig):
    return graph_for(config)


@router.get("/standup-draft/status")
async def standup_draft_status():
    """Credential readiness only; secret values are never returned."""
    import os
    return {"credentials_ready": bool(os.getenv("BRILLAR_BOARD_EMAIL") and os.getenv("BRILLAR_BOARD_PASSWORD")),
            "provider_keys": {"openai": bool(os.getenv("OPENAI_API_KEY")),
                              "gemini": bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").lower() == "true"),
                              "jev": bool(os.getenv("TYPESAFE_API_KEY"))}}


@router.post("/standup-draft/graph")
async def compile_standup_graph(config: WorkflowConfig):
    if config.variant not in {"openai", "gemini", "jev"}:
        raise HTTPException(422, "Select OpenAI Decisions, Gemini LlmClassifier, or Jev.")
    return standup_graph(config)


@router.post("/standup-draft")
async def run_standup_draft(body: StandupDraftRequest):
    try:
        return await start_standup_draft(body)
    except StandupBrowserError as exc:
        raise HTTPException(502, f"{exc} Nothing was submitted.") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        # Do not echo exception text: browser/login errors may contain private URLs.
        raise HTTPException(502, f"Standup draft failed ({type(exc).__name__}); nothing was submitted.") from exc


@router.post("/standup-draft/{session_id}/confirm-save")
async def save_standup_draft(session_id: str):
    try:
        return await confirm_standup_save(session_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, f"Standup save failed ({type(exc).__name__}); check the board before retrying.") from exc


@router.delete("/standup-draft/{session_id}")
async def discard_standup_draft(session_id: str):
    return await cancel_standup_draft(session_id)


@router.get("/runs")
async def runs():
    return [row for row in get_store().recent() if row["mode"] != "navigation_preflight"]


@router.post("/runs", status_code=202)
async def start(body: RunRequest):
    try:
        return start_run(body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def require_run(rid):
    run = get_store().get(rid)
    if not run:
        raise HTTPException(404, "Run not found")
    return run


@router.get("/runs/{rid}")
async def run(rid: str):
    return require_run(rid)


@router.post("/runs/{rid}/cancel")
async def cancel(rid: str):
    require_run(rid)
    return cancel_run(rid)


@router.get("/runs/{rid}/events")
async def stream(rid: str, request: Request, after: int = 0):
    require_run(rid)
    async def events():
        try:
            cursor = max(0, after, int(request.headers.get("last-event-id", "0")))
        except ValueError:
            cursor = max(0, after)
        while not await request.is_disconnected():
            batch = get_store().events(rid, cursor)
            for event in batch:
                cursor = event["seq"]
                yield f"id: {cursor}\ndata: {json.dumps(event)}\n\n"
            if batch:
                continue
            if require_run(rid)["status"] in TERMINAL:
                yield 'event: done\ndata: {}\n\n'
                return
            yield ": heartbeat\n\n"
            await asyncio.sleep(.5)
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.get("/runs/{rid}/report.json")
async def report_json(rid: str):
    payload = require_run(rid)
    payload["events"] = list(_all_events(get_store(), rid))
    return Response(json.dumps(payload, indent=2), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="browser-{uuid.UUID(rid)}.json"'})


@router.get("/runs/{rid}/report.csv")
async def report_csv(rid: str):
    run = require_run(rid)
    buffer = io.StringIO()
    fields = ["id", "case_id", "variant", "evidence_mode", "scope", "status", "success", "field_accuracy",
              "claimed_complete", "action_attempts", "recovery_attempts", "latency_ms", "browser_ms", "verifier_latency_ms", "estimated_usd", "error"]
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for trial in run["trials"]:
        writer.writerow({**trial, **trial.get("grade", {})})
    return Response(buffer.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="browser-{uuid.UUID(rid)}.csv"'})


@router.get("/artifacts/{rid}/{tid}/{filename}")
async def artifact(rid: str, tid: str, filename: str):
    try:
        uuid.UUID(rid); uuid.UUID(tid)
        uuid.UUID(filename.removesuffix(".png"))
        if not filename.endswith(".png"):
            raise ValueError()
    except ValueError as exc:
        raise HTTPException(404, "Artifact not found") from exc
    path = get_store().root / "artifacts" / rid / tid / filename
    if not path.is_file():
        raise HTTPException(404, "Artifact not found")
    return FileResponse(path, media_type="image/png")


async def startup():
    get_store().recover()


async def shutdown():
    tasks = list(ACTIVE.values())
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
    await close_pending_standup_sessions()
