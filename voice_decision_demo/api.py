"""Local-only lab endpoints. API keys never leave the server."""
from __future__ import annotations

import asyncio
import logging
import os
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .workflow import ACK, CORRECTION, TONE, Mode, Provider, Snapshot, evaluate, gate

log = logging.getLogger(__name__)


async def local_only(request: Request):
    origin = request.headers.get("origin")
    if (request.client and request.client.host not in {"127.0.0.1", "::1", "localhost"}) or (
        origin and urlparse(origin).hostname not in {"localhost", "127.0.0.1", "::1"}
    ):
        raise HTTPException(403, "Voice lab is local-only. Add application authentication before deploying it.")


router = APIRouter(prefix="/api/voice-demo", tags=["Voice decision lab"], dependencies=[Depends(local_only)])
_slots = asyncio.Semaphore(4)


def readiness():
    return {"openai": bool(os.getenv("OPENAI_API_KEY")), "jev": bool(os.getenv("TYPESAFE_API_KEY")),
            "gemini": bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or
                           os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").lower() == "true")}


@router.get("/config")
async def config():
    return {"adk_version": "2.14.0", "credentials_present": readiness(),
            "questions": {"behaviour": ACK.model_dump(), "tone": TONE.model_dump(), "correction": CORRECTION.model_dump()},
            "voice_model": os.getenv("VOICE_DEMO_MODEL", "gpt-live-1"),
            "notice": "Presence is not an access check. Providers are always real. Lookup data is a synthetic read-only policy fixture."}


class Evaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    snapshot: Snapshot
    mode: Mode = "node"
    provider: Provider = "openai"


@router.post("/evaluate")
async def decide(body: Evaluation):
    provider = "gemini" if body.mode == "agent" else body.provider
    if not gate(body.snapshot) and not readiness()[provider]:
        raise HTTPException(503, f"Configure {provider} credentials in google-adk-2.0/.env, then restart the backend. No fallback model was called.")
    async with _slots:
        try:
            return await asyncio.wait_for(evaluate(body.snapshot, body.mode, body.provider), timeout=65)
        except Exception as exc:
            log.warning("Voice decision failed (%s)", type(exc).__name__)
            raise HTTPException(502, "Decision provider failed or timed out. Check the selected provider's API key, model access and quota. No speech guidance was applied.") from exc


class Lookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)
    delay_ms: int = Field(default=6000, ge=0, le=10000)


@router.post("/lookup")
async def lookup(body: Lookup):
    # Controlled delay makes the real voice/decision overlap observable. Not a mock API/model.
    await asyncio.sleep(body.delay_ms / 1000)
    return {"revision": body.revision, "synthetic_fixture": True,
            "result": "Demo policy P-101: duplicate-charge disputes need both transaction references for review. A review is not a refund approval. No customer account was accessed or changed."}


class Offer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sdp: str = Field(min_length=10, max_length=64000)
    baseline: bool = False


def live_config(baseline: bool):
    common = (
        "You are a concise voice interface for a local Atenxion research demo, not a real bank. "
        "Delegate only duplicate-charge dispute policy lookups to the client backend. "
        "For other requests explain that this demonstration is limited to that policy. "
        "The backend supplies a synthetic policy only; "
        "never claim account access, refunds or transaction execution. Listen to corrections. "
        "Do not repeat acknowledgements. Backend progress is not a completed result. "
    )
    return {"model": os.getenv("VOICE_DEMO_MODEL", "gpt-live-1"), "delegation": {"type": "client"},
            "instructions": common + (
                "Manage brief, context-sensitive acknowledgements yourself while waiting; be empathetic when appropriate. "
                "Use the supplied thinking updates; do not fill every silence."
                if baseline else
                "The ADK backend may append guidance selecting progress, empathy, clarification or quiet. "
                "Use that guidance at a natural gap, without interrupting the caller. You still own natural delivery."
            )}


@router.post("/live/session")
async def create_live(body: Offer):
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise HTTPException(503, "OPENAI_API_KEY is required for GPT-Live audio, regardless of the decision provider.")
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post("https://api.openai.com/v1/live/sessions",
                headers={"Authorization": f"Bearer {key}"},
                json={"session": live_config(body.baseline), "transport": {"type": "webrtc", "sdp": body.sdp}})
        if not response.is_success:
            raise HTTPException(502, f"OpenAI Live rejected session creation (HTTP {response.status_code}). Check GPT-Live model access and quota; this is not the Realtime endpoint.")
        payload = response.json()
        return {"session": {"id": payload["session"]["id"]}, "transport": {"type": "webrtc", "sdp": payload["transport"]["sdp"]}}
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("Live connection failed (%s)", type(exc).__name__)
        raise HTTPException(502, "Could not establish GPT-Live session. Check network and provider availability.") from exc
