"""FastAPI routes exposing ADK model field metadata and React Flow graphs."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import json

from fastapi import APIRouter
from fastapi import FastAPI
from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pydantic import Field

from .graph import list_loadable_agents
from .graph import load_agent_graph
from .graph import model_fields_to_react_flow
from .model_fields import ADK_MODELS
from .model_fields import get_all_model_fields
from .model_fields import get_model_fields
from .resume_service import USER_DEFAULT
from .resume_service import get_resume_session
from .resume_service import iter_resume_stream
from .resume_service import iter_start_stream
from .resume_service import resume_run
from .resume_service import session_info
from .resume_service import start_resume_run
from .resume_service import stop_resume_run

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_AGENTS_DIR = os.environ.get("ADK_AGENTS_DIR", str(PROJECT_ROOT))
FRONTEND_DIST = Path(__file__).resolve().parent / "frontend" / "dist"

router = APIRouter(prefix="/api", tags=["ADK Explorer"])


@router.get("/adk-models")
async def list_models() -> dict[str, str]:
  """List supported ADK models exposed by this API."""
  return {name: model.__name__ for name, model in ADK_MODELS.items()}


@router.get("/adk-models/fields")
async def list_model_fields() -> dict[str, dict[str, dict[str, Any]]]:
  """Return Pydantic field metadata for Agent, Workflow, and Event."""
  return get_all_model_fields()


@router.get("/adk-models/fields/{model_name}")
async def get_model_fields_by_name(
    model_name: str,
) -> dict[str, dict[str, Any]]:
  """Return Pydantic field metadata for a single ADK model."""
  key = model_name.lower()
  if key not in ADK_MODELS:
    raise HTTPException(
        status_code=404,
        detail=(
            f"Unknown model {model_name!r}. "
            f"Supported models: {', '.join(sorted(ADK_MODELS))}"
        ),
    )
  return get_model_fields(model_name)


@router.get("/adk-models/graph")
async def get_model_schema_graph() -> dict[str, Any]:
  """Return React Flow nodes/edges for ADK model field schemas."""
  return model_fields_to_react_flow()


@router.get("/agents")
async def list_agents() -> dict[str, list[str]]:
  """List loadable agents from the configured agents directory."""
  return {"agents": list_loadable_agents(DEFAULT_AGENTS_DIR)}


@router.get("/agents/{agent_name}/graph")
async def get_agent_graph(agent_name: str) -> dict[str, Any]:
  """Return React Flow nodes/edges for a specific agent workflow."""
  try:
    return load_agent_graph(DEFAULT_AGENTS_DIR, agent_name)
  except Exception as exc:
    raise HTTPException(
        status_code=404,
        detail=f"Unable to load agent {agent_name!r}: {exc}",
    ) from exc


class ResumeStartRequest(BaseModel):
  session_id: str | None = None
  user_id: str = USER_DEFAULT
  message: str = "ORD-1"
  stop_after_node: str | None = Field(
      default=None,
      description=(
          "Optional auto-interrupt after this node completes. "
          "The canvas uses Stop instead; leave null to run until stopped."
      ),
  )


class ResumeContinueRequest(BaseModel):
  session_id: str
  invocation_id: str
  user_id: str = USER_DEFAULT


class ResumeStopRequest(BaseModel):
  session_id: str


SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _sse(payload: dict[str, Any]) -> str:
  # Padding comments defeat proxy/browser buffering so the canvas updates live.
  return (
      f"data: {json.dumps(payload, default=str)}\n\n"
      f":{' ' * 2048}\n\n"
  )


@router.get("/resume")
async def get_resume_info() -> dict[str, Any]:
  """Describe the SQLite-backed resume demo."""
  return session_info()


@router.post("/resume/start")
async def start_resume_demo(body: ResumeStartRequest) -> dict[str, Any]:
  """Start the demo workflow and optionally stop after a completed node."""
  try:
    return await start_resume_run(
        session_id=body.session_id,
        user_id=body.user_id,
        message=body.message,
        stop_after_node=body.stop_after_node,
    )
  except Exception as exc:
    raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/resume/resume")
async def continue_resume_demo(body: ResumeContinueRequest) -> dict[str, Any]:
  """Resume the same invocation; completed nodes are skipped."""
  try:
    return await resume_run(
        session_id=body.session_id,
        invocation_id=body.invocation_id,
        user_id=body.user_id,
    )
  except Exception as exc:
    raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/resume/stream/start")
async def stream_resume_start(body: ResumeStartRequest) -> StreamingResponse:
  """Start the pipeline and stream live node/event snapshots to the canvas."""

  async def generate():
    try:
      async for payload in iter_start_stream(
          session_id=body.session_id,
          user_id=body.user_id,
          message=body.message,
      ):
        yield _sse(payload)
    except Exception as exc:
      yield _sse({"error": str(exc), "sessionId": body.session_id})

  return StreamingResponse(
      generate(),
      media_type="text/event-stream",
      headers=SSE_HEADERS,
  )


@router.post("/resume/stream/resume")
async def stream_resume_continue(
    body: ResumeContinueRequest,
) -> StreamingResponse:
  """Resume the same invocation and stream skipped/running nodes live."""

  async def generate():
    try:
      async for payload in iter_resume_stream(
          session_id=body.session_id,
          invocation_id=body.invocation_id,
          user_id=body.user_id,
      ):
        yield _sse(payload)
    except Exception as exc:
      yield _sse({
          "error": str(exc),
          "sessionId": body.session_id,
          "invocationId": body.invocation_id,
      })

  return StreamingResponse(
      generate(),
      media_type="text/event-stream",
      headers=SSE_HEADERS,
  )


@router.post("/resume/stop")
async def stop_resume_demo(body: ResumeStopRequest) -> dict[str, Any]:
  """Stop the in-flight generator so the current sleeping node stays incomplete."""
  try:
    return await stop_resume_run(session_id=body.session_id)
  except KeyError as exc:
    raise HTTPException(
        status_code=409,
        detail=f"No in-flight resume demo run for session {body.session_id!r}.",
    ) from exc


@router.get("/resume/sessions/{session_id}")
async def read_resume_session(
    session_id: str,
    user_id: str = USER_DEFAULT,
) -> dict[str, Any]:
  """Return persisted SQLite session events for a resume demo run."""
  payload = await get_resume_session(session_id=session_id, user_id=user_id)
  if payload is None:
    raise HTTPException(
        status_code=404,
        detail=f"Session {session_id!r} was not found in the SQLite store.",
    )
  return payload


def register_routes(app: FastAPI) -> None:
  """Attach custom ADK explorer routes and optional frontend assets."""
  app.add_middleware(
      CORSMiddleware,
      allow_origins=["*"],
      allow_credentials=True,
      allow_methods=["*"],
      allow_headers=["*"],
  )
  app.include_router(router)

  if FRONTEND_DIST.is_dir():
    app.mount(
        "/explorer",
        StaticFiles(directory=str(FRONTEND_DIST), html=True),
        name="explorer",
    )
