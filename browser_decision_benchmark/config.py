from __future__ import annotations

import os
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Variant = Literal["agent_only", "llm_verifier", "openai", "gemini", "jev"]
VARIANTS = {
    "agent_only": "Browser Agent · own completion judgment",
    "llm_verifier": "Browser Agent + GPT-6 Luna verifier Agent",
    "openai": "Browser Agent + OpenAI Decisions",
    "gemini": "Browser Agent + Gemini LlmClassifier (structured-output LLM)",
    "jev": "Browser Agent + Jev TypesafeClassifier",
}


class WorkflowConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variant: Variant = "openai"
    evidence_mode: Literal["text", "vision"] = "text"
    execution_scope: Literal["workflow", "replay"] = "workflow"
    actor_model: str = "openai/gpt-6-luna"
    gemini_model: str = Field(default_factory=lambda: os.getenv("BROWSER_GEMINI_MODEL", "gemini-3.5-flash-lite"))
    jev_model: str = "jev-1.14.0"
    max_actions: int = Field(default=12, ge=1, le=30)
    max_rejections: int = Field(default=2, ge=1, le=5)
    task_timeout_seconds: float = Field(default=180, ge=15, le=300)

    @model_validator(mode="after")
    def supported(self):
        if self.execution_scope == "replay" and self.variant == "agent_only":
            raise ValueError("Captured-evidence replay evaluates a verifier, not the browser actor baseline")
        if self.variant == "jev" and self.evidence_mode == "vision":
            raise ValueError("Jev receives text/JSON only. Use the common text comparison or select another verifier.")
        if self.actor_model != "openai/gpt-6-luna":
            raise ValueError("This benchmark fixes the actor and ordinary verifier to openai/gpt-6-luna for a fair comparison.")
        if not self.gemini_model.startswith("gemini-") or not self.jev_model.startswith("jev-"):
            raise ValueError("Use a Gemini model ID and a Jev model ID, not endpoint URLs.")
        return self


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["showcase", "benchmark", "replay"] = "showcase"
    case_ids: list[str] = Field(default_factory=lambda: ["books_details"], min_length=1, max_length=9)
    variants: list[Variant] = Field(default_factory=lambda: ["agent_only", "openai"], min_length=1, max_length=5)
    evidence_mode: Literal["text", "vision"] = "text"
    repetitions: int = Field(default=3, ge=1, le=10)
    seed: int = 17
    budget_usd: float = Field(default=5, gt=0, le=100)
    replay_run_id: str | None = None

    @model_validator(mode="after")
    def valid_comparison(self):
        if len(set(self.case_ids)) != len(self.case_ids) or len(set(self.variants)) != len(self.variants):
            raise ValueError("Cases and variants must be distinct")
        if self.evidence_mode == "vision" and "jev" in self.variants:
            raise ValueError("Jev is unavailable in screenshot comparisons; select text or remove Jev.")
        if self.mode == "replay" and not self.replay_run_id:
            raise ValueError("Select a completed source run for captured-evidence replay.")
        return self


class ResultField(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    value: str


class BrowserAction(BaseModel):
    """A single proposal; controls are resolved against a specific observation."""
    model_config = ConfigDict(extra="forbid")
    action: Literal["navigate", "click", "type", "select", "scroll", "back", "finish", "blocked"]
    observation_id: str
    # ADK serializes Agent output with exclude_none=True before the next
    # node validates it. Nullable action operands must therefore have defaults.
    target_id: str | None = None
    url: str | None = None
    text: str | None = None
    direction: Literal["up", "down"] | None = None
    fields: list[ResultField]
    citations: list[str]


class CompletionJudgment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route: Literal["complete", "incomplete", "blocked"]
