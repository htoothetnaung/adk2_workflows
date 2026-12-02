"""Validated graph compilation and live isolated node tests for the classifier drawer."""
from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from google.adk.cli.utils.graph_serialization import serialize_agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .core import ClassifierConfig, build_chain, require_credentials
from image_decision_demo.media import ImageUpload, image_parts, safe_event_record
from image_decision_demo.classifiers import make_image_classifier, require_image_provider
from image_decision_demo.workflow import safe_provider_error

log = logging.getLogger(__name__)


async def local_only(request: Request):
    if request.client and request.client.host not in {"127.0.0.1", "localhost", "::1"}:
        raise HTTPException(403, "Classifier builder is local-only until application authentication is added.")
    if request.headers.get("origin") and urlparse(request.headers["origin"]).hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise HTTPException(403, "Unexpected request origin")


router = APIRouter(prefix="/api/classifiers", tags=["Native classifier builder"], dependencies=[Depends(local_only)])


@router.get("/providers")
async def providers():
    return {"providers": [
        {"id": "jev", "name": "TypeSafe Jev", "adapter": "TypesafeClassifier", "default_model": "jev-latest",
         "credentials_present": bool(os.getenv("TYPESAFE_API_KEY")), "supports_images": False, "input": "Text/JSON only. Jev images are disabled: dreamer-ready, not production-ready.", "controls": ["model", "timeout_seconds", "jev_max_attempts"]},
        {"id": "gemini", "name": "Gemini", "adapter": "LlmClassifier", "default_model": "gemini-3.5-flash",
         "credentials_present": bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").lower() == "true"),
         "supports_images": True, "input": "Text/JSON and inline PNG/JPEG through native LlmClassifier, with a vision-capable model.", "controls": ["model", "temperature", "top_p", "max_output_tokens"]},
        {"id": "openai", "name": "OpenAI Decisions", "adapter": "OpenAIDecisionsClassifier", "default_model": "gpt-6-luna",
         "credentials_present": bool(os.getenv("OPENAI_API_KEY")), "supports_images": True,
         "input": "Native ADK OpenAIDecisionsClassifier for text/JSON; a separate image extension for uploads (ADK 2.14's adapter is text-only).",
         "native_supports_images": False, "image_adapter": "OpenAIImageDecisionsClassifier",
         "controls": ["model (fixed)", "timeout_seconds"]},
    ], "default_config": ClassifierConfig().model_dump(mode="json"),
        "notice": "Credentials are server-owned; presence does not prove account access. Choice/Binary use ClassifierNode. Score calls BaseClassifier.classify() inside an ADK FunctionNode, then maps the numeric result to a Workflow route."}


@router.post("/graph")
async def compile_graph(config: ClassifierConfig):
    from custom_web_app.graph import agent_to_react_flow
    try:
        graph = agent_to_react_flow(serialize_agent(build_chain(config)), "simple_classifier")
        for node in graph["nodes"]:
            details = node["data"].get("details") or {}
            if node["data"]["nodeType"] == "classifier" or details.get("name") == config.name:
                node["data"]["classifierConfig"] = config.model_dump(mode="json")
                if config.question.type == "score":
                    # A Score cannot be a native ClassifierNode. The ADK
                    # FunctionNode calls classify(), then emits level_N.
                    node["data"]["nodeType"] = "classifier"
                    node["data"]["score_via_function"] = True
                    node["data"]["routes"] = [
                        {"id": f"{config.name}:level_{index}", "route": f"level_{index}",
                         "label": f"Level {index}: {level}"}
                        for index, level in enumerate(config.question.criteria)
                    ]
        return graph
    except Exception as exc:
        raise HTTPException(422, "Classifier graph could not be built. Check names and route definitions.") from exc


class NodeTest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    config: ClassifierConfig
    input: str | dict[str, Any] | list[Any]
    state: dict[str, Any] = Field(default_factory=dict)
    images: list[ImageUpload] = Field(default_factory=list, max_length=2)

    @model_validator(mode="after")
    def image_provider(self):
        if self.images:
            require_image_provider(self.config)
        return self


@router.post("/test")
async def test_node(body: NodeTest):
    try:
        require_credentials(body.config)
    except ValueError as exc:
        raise HTTPException(503, str(exc)) from exc
    started = time.perf_counter()
    sessions = InMemorySessionService()
    sid = str(uuid.uuid4())
    try:
        parts = image_parts(body.images)
        classifier = make_image_classifier(body.config) if parts else None
        workflow = build_chain(body.config, node_only=True, test_input=body.input, image_parts=parts, classifier=classifier)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    await sessions.create_session(app_name="simple_classifier", user_id="classifier-test", session_id=sid, state=body.state)
    runner = Runner(app_name="simple_classifier", agent=workflow, session_service=sessions)
    trace = []
    try:
        async with asyncio.timeout(body.config.timeout_seconds + 3):
            async for event in runner.run_async(user_id="classifier-test", session_id=sid,
                new_message=types.Content(role="user", parts=[types.Part(text="Evaluate the configured test input.")])):
                if event.error_message:
                    raise RuntimeError(event.error_message)
                trace.append(safe_event_record(event))
        result = next((record["output"] for record in reversed(trace) if isinstance(record.get("output"), dict) and record["output"].get("classifier_result")), None)
        if result is None:
            raise RuntimeError("Classifier did not produce a result")
        return {**result, "trace": trace, "latencyMs": round((time.perf_counter() - started) * 1000, 2)}
    except Exception as exc:
        log.warning("Classifier node test failed (%s)", type(exc).__name__)
        hint = safe_provider_error(exc) if "location is not supported" in str(exc).lower() else "Classifier failed: check input mapping, credentials, model access, quota and timeout. No fallback provider or guessed route was used."
        raise HTTPException(502, hint) from exc
    finally:
        await runner.close()
