from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from google.adk.cli.utils.graph_serialization import serialize_agent

from classifier_builder.api import local_only
from classifier_builder.core import ClassifierConfig
from custom_web_app.graph import agent_to_react_flow

from .fixtures import FIXTURES, png_fixture
from .workflow import build_image_chain, worker_model_name

router = APIRouter(
    prefix="/api/image-workflows",
    tags=["Image decision research"],
    dependencies=[Depends(local_only)],
)


@router.get("/settings")
async def settings():
    return {
        "worker_model": worker_model_name(),
        "notice": "Image answer Agent is pinned to openai/gpt-6-luna; no automatic provider fallback.",
    }


@router.get("/fixtures")
async def fixtures():
    return {"fixtures": [{"id": key, "label": label} for key, label in FIXTURES.items()]}


@router.get("/fixtures/{name}")
async def fixture(name: str):
    if name not in FIXTURES:
        raise HTTPException(404, "Unknown synthetic fixture")
    return Response(
        png_fixture(name), media_type="image/png", headers={"Cache-Control": "no-store"}
    )


@router.post("/graph")
async def graph(config: ClassifierConfig):
    try:
        result = agent_to_react_flow(serialize_agent(build_image_chain(config)), "image_intake")
        for node in result["nodes"]:
            if node["data"]["nodeType"] == "classifier":
                node["data"]["classifierConfig"] = config.model_dump(mode="json")
        return result
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
