"""Usage observation around the real ADK adapters, without changing their API."""
from __future__ import annotations

import json
import os
from typing import Any
import httpx
from google.adk.integrations.openai import OpenAIDecisionsClassifier
from google.adk.integrations.typesafe import TypesafeClassifier
from google.adk.labs.classifiers import BaseClassifier, LlmClassifier
from google.adk.models.base_llm import BaseLlm
from google.adk.models.google_llm import Gemini
from google.adk.models.lite_llm import LiteLlm, LiteLLMClient
from google.genai import types
from pydantic import Field, PrivateAttr

from decision_provider_chain.decision_provider_chain.providers import create_openai_classifier
from .metrics import Ledger, api_usage, chat_usage, llm_usage


def request_bound(request) -> int:
    # One byte per text token is deliberately conservative. Reserve extra for
    # model/system/schema overhead and each image, rather than assuming caches.
    size = 4096 + len(str(request.config).encode("utf-8"))
    for content in request.contents or []:
        for part in content.parts or []:
            size += len((part.text or "").encode("utf-8"))
            if part.inline_data or part.file_data:
                size += 16384
    return size


class UsageLiteLLMClient(LiteLLMClient):
    """ADK's public client injection point; return the original response intact."""
    def __init__(self):
        self.last_usage = None

    async def acompletion(self, *args, **kwargs):
        self.last_usage = None
        response = await super().acompletion(*args, **kwargs)
        usage = getattr(response, "usage", None)
        self.last_usage = usage.model_dump(exclude_none=True) if hasattr(usage, "model_dump") else usage
        return response


class ObservedLlm(BaseLlm):
    delegate: BaseLlm = Field(exclude=True, repr=False)
    ledger: Any = Field(exclude=True, repr=False)
    role: str
    provider: str
    max_output: int = 1200

    @property
    def capabilities(self):
        return self.delegate.capabilities

    async def generate_content_async(self, llm_request, stream=False):
        call = self.ledger.begin(role=self.role, model=self.model,
                                 input_upper_bound=request_bound(llm_request), max_output=self.max_output)
        final = None
        error = None
        try:
            async for response in self.delegate.generate_content_async(llm_request, stream=stream):
                if not response.partial:
                    final = response
                yield response
        except BaseException as exc:
            error = exc
            raise
        finally:
            if final and self.role == "verifier" and final.content:
                text = "".join(part.text or "" for part in final.content.parts or [])
                try:
                    call["judgment"] = json.loads(text)
                except ValueError:
                    pass
            raw = getattr(getattr(self.delegate, "llm_client", None), "last_usage", None)
            usage = chat_usage(raw) if self.provider == "openai" else None
            self.ledger.finish(call, usage=usage or (llm_usage(final, self.provider) if final else None),
                               resolved=final.model_version if final else None, error=error)


def actor_model(ledger: Ledger | None, role="actor"):
    model = "openai/gpt-6-luna"
    delegate = LiteLlm(model=model, reasoning_effort="none", num_retries=0, max_retries=0, llm_client=UsageLiteLLMClient())
    return ObservedLlm(model=model, delegate=delegate, ledger=ledger, role=role, provider="openai") if ledger else delegate


class HttpObservedClassifier(BaseClassifier):
    delegate: BaseClassifier = Field(exclude=True, repr=False)
    ledger: Any = Field(exclude=True, repr=False)
    price_key: str
    _raw: dict | None = PrivateAttr(default=None)
    _status: int | None = PrivateAttr(default=None)

    async def observe_response(self, response):
        self._status = response.status_code
        await response.aread()
        try:
            self._raw = response.json()
        except ValueError:
            self._raw = None

    async def classify(self, *, input, questions):
        from google.genai import types
        if isinstance(input, types.Content):
            size = 4096 + sum(len((part.text or "").encode()) + (16384 if part.inline_data or part.file_data else 0) for part in input.parts or [])
        else:
            size = 4096 + len(json.dumps(input, ensure_ascii=False).encode())
        size += len(json.dumps({key: q.model_dump(mode="json") for key, q in questions.items()}, ensure_ascii=False).encode())
        call = self.ledger.begin(role="verifier", model=self.model, price_key=self.price_key,
                                 input_upper_bound=size, max_output=1024)
        self._raw = None
        self._status = None
        error = None
        try:
            response = await self.delegate.classify(input=input, questions=questions)
            call["judgment"] = response.model_dump(mode="json")
            return response
        except BaseException as exc:
            error = exc
            raise
        finally:
            raw = self._raw or {}
            call["http_status"] = self._status
            self.ledger.finish(call, usage=api_usage(raw.get("usage")), resolved=raw.get("model"), error=error)


class JudgmentObservedClassifier(BaseClassifier):
    delegate: BaseClassifier = Field(exclude=True, repr=False)
    ledger: Any = Field(exclude=True, repr=False)

    async def classify(self, *, input, questions):
        offset = len(self.ledger.calls)
        response = await self.delegate.classify(input=input, questions=questions)
        if len(self.ledger.calls) > offset:
            self.ledger.calls[-1]["judgment"] = response.model_dump(mode="json")
        return response


def classifier(config, ledger: Ledger | None = None, clients: list | None = None):
    if config.variant == "gemini":
        model = config.gemini_model
        delegate = Gemini(model=model, retry_options=types.HttpRetryOptions(attempts=1))
        if ledger is not None and clients is not None:
            clients.append(delegate.api_client.aio)
        llm = ObservedLlm(model=model, delegate=delegate, ledger=ledger, role="verifier", provider="gemini", max_output=1024) if ledger else delegate
        result = LlmClassifier(model=llm, generate_content_config=types.GenerateContentConfig(temperature=0, max_output_tokens=1024))
        return JudgmentObservedClassifier(model=model, delegate=result, ledger=ledger) if ledger else result
    if config.variant == "jev":
        delegate = TypesafeClassifier(model=config.jev_model, timeout=30, max_attempts=1)
        price_key = config.jev_model
    elif config.variant == "openai":
        # Leave client construction until the response observer can be wired.
        delegate = OpenAIDecisionsClassifier(model="gpt-6-luna")
        price_key = "decisions:gpt-6-luna"
    else:
        raise ValueError("Only openai, gemini and jev use BaseClassifier adapters")
    if ledger is None:
        return (create_openai_classifier(model="gpt-6-luna", timeout=30, max_retries=0,
                                        images=config.evidence_mode == "vision")
                if config.variant == "openai" else delegate)
    observed = HttpObservedClassifier(model=delegate.model, delegate=delegate, ledger=ledger, price_key=price_key)
    client_kwargs = {"timeout": 30, "event_hooks": {"response": [observed.observe_response]}}
    client = httpx.AsyncClient(**client_kwargs)
    if config.variant == "openai":
        # Rebuild via ADK's public AsyncOpenAI injection point so HTTP usage
        # hooks survive the migration and SDK retries cannot evade the budget.
        delegate = create_openai_classifier(model="gpt-6-luna", timeout=30, max_retries=0,
                    http_client=client, images=config.evidence_mode == "vision")
        observed.delegate = delegate
    else:
        delegate.http_client = client
    if clients is not None:
        clients.append(client)
    return observed


def credentials(variants, *, actor=True):
    required = {}
    if actor or any(variant in {"openai", "llm_verifier"} for variant in variants):
        required["OPENAI_API_KEY"] = bool(os.getenv("OPENAI_API_KEY"))
    if "gemini" in variants:
        required["GOOGLE_API_KEY or GEMINI_API_KEY / Vertex"] = bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").lower() == "true")
    if "jev" in variants:
        required["TYPESAFE_API_KEY"] = bool(os.getenv("TYPESAFE_API_KEY"))
    return required
