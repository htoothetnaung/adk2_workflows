"""FastAPI routes exposing ADK model field metadata and React Flow graphs."""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Any

import json

from fastapi import APIRouter
from fastapi import FastAPI
from fastapi import HTTPException
from fastapi import Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pydantic import Field
from classifier_builder.core import ClassifierConfig, build_chain as build_classifier_chain, require_credentials
from image_decision_demo.media import ImageUpload
from image_field_verification.config import VerificationConfig
from decision_innovation_lab.config import LabConfig
from presentation_workflows.catalog import AGENTS as PROBLEM_AGENTS
from presentation_workflows.config import ProblemConfig, default_config as problem_default_config

from .graph import list_loadable_agents
from .graph import load_agent_graph
from .graph import model_fields_to_react_flow
from .chat_service import run_agent_chat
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
from jev_research_suite.decision import (
    DecisionConfig,
    DecisionRefineRequest,
    refine_decision_config,
    run_decision,
    template_catalog,
)
from jev_research_suite.evaluations import SCENARIOS, evaluate, evaluate_rag, evaluation_catalog
from jev_research_suite.fixtures import scenario_state

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_AGENTS_DIR = os.environ.get("ADK_AGENTS_DIR", str(PROJECT_ROOT))
FRONTEND_DIST = Path(__file__).resolve().parent / "frontend" / "dist"

router = APIRouter(prefix="/api", tags=["ADK Explorer"])


@router.get("/showcase")
async def showcase_catalog():
  from .showcase import STORIES, RECIPE_STORIES, alignment_status
  return {"stories": STORIES, "recipe_stories": RECIPE_STORIES, "alignment": alignment_status()}


@router.get("/runtime/native")
async def native_runtime_contract():
  from .native_runtime import runtime_contract
  return runtime_contract()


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
    if agent_name == "image_field_verification":
      from image_field_verification.api import graph_for
      return graph_for(VerificationConfig())
    if agent_name == "browser_decision_benchmark":
      from browser_decision_benchmark.api import graph_for
      from browser_decision_benchmark.config import WorkflowConfig
      return graph_for(WorkflowConfig())
    if agent_name == "browser_standup_draft":
      from browser_decision_benchmark.config import WorkflowConfig
      from browser_decision_benchmark.standup import standup_graph
      return standup_graph(WorkflowConfig(variant="openai"))
    if agent_name == "decision_workbench":
      from decision_innovation_lab.api import graph_for
      return graph_for(LabConfig())
    if agent_name in PROBLEM_AGENTS:
      # Numbered presentation demos: loading serializes their ADK graph only.
      from presentation_workflows.api import graph_for
      return graph_for(problem_default_config(PROBLEM_AGENTS[agent_name]))
    return load_agent_graph(DEFAULT_AGENTS_DIR, agent_name)
  except Exception as exc:
    raise HTTPException(
        status_code=404,
        detail=f"Unable to load agent {agent_name!r}: {exc}",
    ) from exc


class AgentChatRequest(BaseModel):
  session_id: str | None = None
  user_id: str = USER_DEFAULT
  message: str = Field(min_length=1, max_length=20_000)
  classifier_config: ClassifierConfig | None = None
  innovation_config: LabConfig | None = None
  problem_config: ProblemConfig | None = None
  field_verification_config: VerificationConfig | None = None
  images: list[ImageUpload] = Field(default_factory=list, max_length=2)


@router.post("/agents/{agent_name}/chat")
async def chat_with_agent(
    agent_name: str,
    body: AgentChatRequest,
    request: Request,
) -> dict[str, Any]:
  """Run one turn of the selected backend chain in a persisted ADK session."""
  try:
    override = None
    if agent_name in {"simple_classifier", "image_intake", "image_field_verification", "decision_workbench"} or agent_name in PROBLEM_AGENTS or body.classifier_config is not None or body.innovation_config is not None or body.problem_config is not None or body.field_verification_config is not None:
      from classifier_builder.api import local_only
      await local_only(request)
    if body.field_verification_config is not None and agent_name != "image_field_verification":
      raise ValueError("Image field verification settings belong only to the image_field_verification workflow.")
    if agent_name == "image_field_verification":
      if body.classifier_config is not None or body.problem_config is not None or body.innovation_config is not None:
        raise ValueError("Use the image field verification workflow controls to configure this graph.")
      from image_field_verification.service import run_verification
      return await run_verification(body.field_verification_config or VerificationConfig(), body.images, body.message.strip())
    if body.problem_config is not None and agent_name not in PROBLEM_AGENTS:
      raise ValueError("Problem configuration belongs only to a problem-led presentation workflow.")
    if agent_name in PROBLEM_AGENTS:
      # EXECUTION ENTRY — The selected config reaches service.run_problem().
      # body.message triggers the run; catalog evidence supplies these demos'
      # actual input. Image/browser workflows have separate live-input paths.
      if body.images or body.classifier_config is not None or body.innovation_config is not None:
        raise ValueError("Use this problem workflow's controls. Problem-led workflows accept text/JSON evidence only.")
      config = body.problem_config or problem_default_config(PROBLEM_AGENTS[agent_name])
      if config.pattern != PROBLEM_AGENTS[agent_name]:
        raise ValueError("The selected problem configuration must match the selected workflow.")
      from presentation_workflows.service import run_problem
      return await run_problem(config)
    if body.innovation_config is not None and agent_name != "decision_workbench":
      raise ValueError("Innovation configuration belongs only to decision_workbench.")
    if agent_name == "decision_workbench":
      if body.classifier_config is not None:
        raise ValueError("Use the Beyond routing controls, not a classifier override, for this workflow.")
      from decision_innovation_lab.service import run_lab
      return await run_lab(body.innovation_config or LabConfig(), uploads=body.images)
    if agent_name == "image_intake":
      from image_decision_demo.workflow import default_config, run_image_chain
      return await run_image_chain(body.classifier_config or default_config(), body.images, body.message.strip())
    if body.images:
      raise ValueError("Use the Image intake workflow or isolated classifier test to send images. This chain is text-only.")
    if body.classifier_config is not None:
      # Config overrides belong only to the unified research scaffold.
      if agent_name != "simple_classifier":
        raise ValueError("Classifier overrides are only supported by the unified simple_classifier demo.")
      require_credentials(body.classifier_config)
      override = build_classifier_chain(body.classifier_config)
    return await run_agent_chat(
        agents_dir=DEFAULT_AGENTS_DIR,
        agent_name=agent_name,
        user_id=body.user_id,
        session_id=body.session_id or str(uuid.uuid4()),
        message=body.message.strip(),
        **({"agent_override": override} if override is not None else {}),
    )
  except HTTPException:
    raise
  except KeyError as exc:
    raise HTTPException(status_code=404, detail=str(exc)) from exc
  except ValueError as exc:
    raise HTTPException(status_code=422, detail=str(exc)) from exc
  except Exception as exc:
    if agent_name == "image_intake":
      raise HTTPException(status_code=502, detail="Image workflow provider failed. Check selected classifier/vision-model access, credentials, quota and timeout. No image was replaced with OCR text or a guessed route.") from exc
    raise HTTPException(
        status_code=503,
        detail=f"Agent execution failed: {exc}",
    ) from exc


class JevEvaluateRequest(BaseModel):
  scenario: str = "rag"
  request: str = "What is the refund policy for a duplicate charge?"
  state: dict[str, Any] | None = None


class JevDecisionRunRequest(BaseModel):
  config: DecisionConfig
  state: dict[str, Any] = Field(default_factory=dict)


@router.get("/jev/scenarios")
async def list_jev_scenarios() -> dict[str, Any]:
  """Return the Jev evaluation sets exposed by the research UI."""
  return {"scenarios": SCENARIOS}


@router.get("/jev/evaluations")
async def list_jev_evaluations() -> dict[str, Any]:
  """Return the editable Jev question sets without SDK objects."""
  return {"evaluations": evaluation_catalog()}


@router.get("/jev/decision/templates")
async def list_jev_decision_templates() -> dict[str, Any]:
  """Return immutable, JSON-safe Decision-node templates for the canvas."""
  return {"templates": template_catalog()}


@router.post("/jev/decision/run")
async def run_jev_decision(body: JevDecisionRunRequest) -> dict[str, Any]:
  """Evaluate a configurable Decision node using the live Jev API."""
  try:
    return await run_decision(body.config, body.state)
  except ValueError as exc:
    raise HTTPException(status_code=422, detail=str(exc)) from exc
  except RuntimeError as exc:
    raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/jev/decision/refine")
async def refine_jev_decision(body: DecisionRefineRequest) -> dict[str, Any]:
  """Turn builder notes into validated typed questions and policy rules.

  The OpenAI credential is read only on the server. The browser receives the
  validated configuration, never the key or a raw provider response.
  """
  try:
    return await refine_decision_config(body)
  except ValueError as exc:
    raise HTTPException(status_code=422, detail=str(exc)) from exc
  except RuntimeError as exc:
    raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/jev/evaluate")
async def evaluate_jev(body: JevEvaluateRequest) -> dict[str, Any]:
  """Run one local Jev fixture or live TypeSafe evaluation.

  The API never accepts a TypeSafe key from the browser; the server reads it
  from ``TYPESAFE_API_KEY``. ``state`` can be supplied when testing a real tool
  response, otherwise the scenario's local fixture is used.
  """
  if body.scenario not in SCENARIOS:
    raise HTTPException(status_code=400, detail=f"Unknown Jev scenario: {body.scenario}")
  state = body.state or scenario_state(body.scenario, body.request)
  if body.scenario == "rag" and "passages" in state:
    return await evaluate_rag(state)
  return await evaluate(body.scenario, state)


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
  from voice_decision_demo.api import router as voice_demo_router
  app.include_router(voice_demo_router)
  from classifier_builder.api import router as classifier_router
  app.include_router(classifier_router)
  from image_decision_demo.api import router as image_router
  app.include_router(image_router)
  from image_field_verification.api import router as image_field_router
  app.include_router(image_field_router)
  from decision_innovation_lab.api import router as innovation_router
  app.include_router(innovation_router)
  from presentation_workflows.api import router as problem_router
  app.include_router(problem_router)
  from browser_decision_benchmark.api import router as browser_router, startup, shutdown
  app.include_router(browser_router)
  # Compose with ADK's lifespan; recent FastAPI removed add_event_handler.
  from contextlib import asynccontextmanager
  original_lifespan = app.router.lifespan_context
  @asynccontextmanager
  async def research_lifespan(application):
    await startup()
    try:
      async with original_lifespan(application) as state:
        yield state
    finally:
      await shutdown()
  app.router.lifespan_context = research_lifespan

  if FRONTEND_DIST.is_dir():
    app.mount(
        "/explorer",
        StaticFiles(directory=str(FRONTEND_DIST), html=True),
        name="explorer",
    )
