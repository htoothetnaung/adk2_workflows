"""FastAPI routes exposing ADK model field metadata and React Flow graphs."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter
from fastapi import FastAPI
from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .graph import list_loadable_agents
from .graph import load_agent_graph
from .graph import model_fields_to_react_flow
from .model_fields import ADK_MODELS
from .model_fields import get_all_model_fields
from .model_fields import get_model_fields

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
