"""Use the existing live OpenAI adapter and ADK 2.14's native classifiers."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from google.adk.integrations.typesafe import TypesafeClassifier
from google.adk.labs.classifiers import LlmClassifier
from google.genai import types

from decision_provider_chain.decision_provider_chain.providers import create_openai_classifier

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)

PROVIDERS = ("jev", "gemini", "openai")


def classifier_for(provider: str):
    timeout = float(os.getenv("DECISION_TIMEOUT_SECONDS", "60"))
    if provider == "jev":
        return TypesafeClassifier(
            model=os.getenv("TYPESAFE_DEFAULT_MODEL", "jev-latest"),
            api_key=os.getenv("TYPESAFE_API_KEY"),
            timeout=timeout,
        )
    if provider == "gemini":
        return LlmClassifier(
            model=os.getenv("GEMINI_CLASSIFIER_MODEL", "gemini-3.5-flash"),
            generate_content_config=types.GenerateContentConfig(temperature=0),
        )
    if provider == "openai":
        return create_openai_classifier(
            model="gpt-6-luna",
            api_key=os.getenv("OPENAI_API_KEY"),
            base_url=os.getenv("OPENAI_DECISIONS_BASE_URL", "https://api.openai.com/v1"),
            timeout=timeout,
        )
    raise ValueError(f"Unknown provider {provider!r}")
