"""Canvas settings for workflows 1, 2, 5, 6, 7, 8, 9, and 11.

Configuration chooses a graph, fixture, provider and worker; it contains no
model answer. Each standalone workflow module accepts these canvas settings.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from classifier_builder.core import ClassifierConfig

from .catalog import CASES

MODELS = {"openai": "gpt-6-luna", "gemini": "gemini-3.5-flash", "jev": "jev-latest"}


def worker_options():
    # Research answer-generation Agents are deliberately pinned to one OpenAI
    # model so a stale environment override cannot silently select another.
    return ["openai/gpt-6-luna"]


def default_worker_model():
    return "openai/gpt-6-luna"


class ProblemConfig(BaseModel):
    # `pattern` picks the workflow branch; `case_id` picks its catalog input.
    # The decision provider and the answering Agent's worker_model are separate.
    model_config = ConfigDict(extra="forbid")
    pattern: Literal[
        "opinionated",
        "efficiency",
        "uncertainty",
        "evidence",
        "verification",
        "regression",
        "customer_tone_score",
        "capability_dispatch",
    ] = "opinionated"
    case_id: str = "ready"
    provider: Literal["openai", "gemini", "jev"] = "openai"
    model: str | None = Field(default=None, max_length=120)
    worker_model: str = Field(default_factory=default_worker_model, max_length=160)
    threshold: float = Field(default=0.8, ge=0.6, le=0.99)
    timeout_seconds: float = Field(default=90, ge=5, le=180)

    @model_validator(mode="after")
    def validate_case(self):
        # Validate builder choices before graph construction or any inference.
        if self.case_id not in CASES[self.pattern]:
            raise ValueError("Choose a case belonging to this problem workflow")
        if self.worker_model not in worker_options():
            raise ValueError("Choose a worker model offered by the research workflow controls")
        if self.pattern == "customer_tone_score" and self.provider != "openai":
            raise ValueError(
                "The customer-tone Score demo is pinned to OpenAI Decisions with gpt-6-luna for its decision and response Agents."
            )
        self.classifier_config()
        return self

    def classifier_config(self):
        # Convert shared presentation settings to the provider factory's config.
        # Each workflow supplies its own actual question and answer_key later.
        return ClassifierConfig(
            provider=self.provider,
            model=self.model or MODELS[self.provider],
            timeout_seconds=min(60, self.timeout_seconds),
        )


def default_config(pattern="opinionated"):
    # Initial UI selection only; choosing a default does not make a provider call.
    provider = "jev" if pattern == "capability_dispatch" else "openai"
    return ProblemConfig(
        pattern=pattern,
        case_id=next(iter(CASES[pattern])),
        provider=provider,
        worker_model=default_worker_model(),
    )
