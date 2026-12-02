"""One persisted config -> native ClassifierNode or Score FunctionNode.

No keys, arbitrary endpoint URLs or executable code are accepted from the browser.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Literal

from google.adk import Context, Event, Workflow
from google.adk.integrations.typesafe import TypesafeClassifier
from google.adk.labs.classifiers import Binary, Choice, ClassifierNode, LlmClassifier, Score, ScoreAnswer
from google.adk.workflow import FunctionNode
from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, model_validator
from dotenv import load_dotenv

from decision_provider_chain.decision_provider_chain.providers import create_openai_classifier
from simple_decision_demo.core import ROUTING_QUESTION, _specialist_agent

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)


class GeminiSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    temperature: float = Field(default=0, ge=0, le=2)
    top_p: float | None = Field(default=None, gt=0, le=1)
    max_output_tokens: int = Field(default=2048, ge=256, le=8192)


class ClassifierConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(default="intent_classifier", pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
    provider: Literal["jev", "gemini", "openai"] = "jev"
    model: str = Field(default="jev-latest", min_length=1, max_length=120)
    question: Choice | Binary | Score = Field(default_factory=lambda: ROUTING_QUESTION.model_copy(deep=True))
    answer_key: str | None = Field(default="department_decision", pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
    threshold: float | None = Field(default=None, ge=0, le=1)
    timeout_seconds: float = Field(default=30, ge=1, le=120)
    # Compatibility fields for existing browser drafts. Non-native mappings are
    # rejected rather than silently interpreting an old config differently.
    input_source: Literal["node_input"] = "node_input"
    input_path: str | None = Field(default=None, max_length=200)
    gemini: GeminiSettings | None = None
    jev_max_attempts: int | None = Field(default=None, ge=1, le=5)
    # Retain false for old saved configs; the former opt-in can no longer enable images.
    experimental_images: bool = False

    @model_validator(mode="after")
    def supported(self):
        if self.name in {"prepare_classifier_input", "simple_classifier", "START", "END", "__START__", "__END__"} or self.name.startswith(("specialist_", "classifier_result_")):
            raise ValueError("Node name collides with a reserved demo scaffold node")
        if self.answer_key == "selected_route":
            raise ValueError("selected_route is reserved for the demo's emitted route; choose another answer_key")
        if not isinstance(self.question, Binary) and self.threshold is not None:
            raise ValueError("threshold applies only to Binary questions")
        if not self.question.instructions:
            raise ValueError("A reusable question instruction is required")
        if isinstance(self.question, Choice):
            if len(self.question.criteria) > 30:
                raise ValueError("This demo supports at most 30 route labels")
            if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", label) for label in self.question.criteria):
                raise ValueError("Route labels must be identifiers (letters, numbers, underscores)")
        if isinstance(self.question, Score):
            if len(self.question.criteria) > 30:
                raise ValueError("This demo supports at most 30 score levels")
            if any(not isinstance(level, str) or not level.strip() for level in self.question.criteria):
                raise ValueError("Score levels must be non-empty descriptions")
        if self.provider == "openai" and self.model != "gpt-6-luna":
            raise ValueError("OpenAI Decisions currently supports gpt-6-luna, not arbitrary chat models")
        if self.provider == "jev" and not self.model.startswith("jev-"):
            raise ValueError("Select a Jev model name, for example jev-latest")
        if self.provider == "gemini" and not self.model.startswith("gemini-"):
            raise ValueError("This drawer supports Gemini model IDs through native LlmClassifier")
        if self.provider != "gemini" and self.gemini is not None:
            raise ValueError("Gemini generation settings cannot be sent to this provider")
        if self.provider != "jev" and self.jev_max_attempts is not None:
            raise ValueError("jev_max_attempts is specific to TypesafeClassifier")
        if self.experimental_images:
            raise ValueError("Experimental Jev images are disabled. Use OpenAI or Gemini for image inputs; Jev supports text/JSON in this demo.")
        if self.input_path is not None:
            raise ValueError("Custom input paths are removed. Use native edge output/node_input, or an explicit ADK FunctionNode with native parameter_binding='state'.")
        return self

    def routes(self) -> list[str | bool]:
        if isinstance(self.question, Choice):
            return list(self.question.criteria)
        if isinstance(self.question, Score):
            return [f"level_{index}" for index in range(len(self.question.criteria))]
        return [True, False]


def make_classifier(config: ClassifierConfig, *, images: bool = False):
    # SHARED PROVIDER FACTORY — Used by the configurable classifier canvas and
    # presentation workflows. These objects answer questions; they do not run graphs.
    # Jev uses TypesafeClassifier, Gemini uses structured-output LlmClassifier,
    # and OpenAI uses the native Decisions adapter (plus an image extension if needed).
    if config.provider == "jev":
        return TypesafeClassifier(model=config.model, timeout=config.timeout_seconds,
                                  max_attempts=config.jev_max_attempts or 3)
    if config.provider == "gemini":
        generation = (config.gemini or GeminiSettings()).model_dump(exclude_none=True)
        return LlmClassifier(model=config.model, generate_content_config=types.GenerateContentConfig(**generation))
    return create_openai_classifier(model=config.model, timeout=config.timeout_seconds, images=images)


def require_credentials(config: ClassifierConfig):
    present = {"jev": bool(os.getenv("TYPESAFE_API_KEY")), "openai": bool(os.getenv("OPENAI_API_KEY")),
               "gemini": bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or
                               os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").lower() == "true")}
    if not present[config.provider]:
        raise ValueError(f"Configure {config.provider} credentials on the server. No fallback provider was used.")


def build_chain(config: ClassifierConfig, *, classifier=None, node_only: bool = False,
                test_input: Any = None, image_parts=None) -> Workflow:
    # UNNUMBERED DEMO — Intent routing: ClassifierNode (or its isolated node test).
    # Numbered presentation graphs each own a module under presentation_workflows/.
    if image_parts and config.provider == "jev":
        raise ValueError("Jev images are disabled because they are dreamer-ready. Select OpenAI or Gemini.")
    if image_parts and not node_only:
        raise ValueError("Full multimodal runs use the Image intake workflow; isolated attachments belong to node tests.")

    def supply_test_fixture():
        # Isolated test input is an explicit fixture, not a graph/state mapper.
        value = test_input
        if value is None:
            raise ValueError("Classifier input cannot be empty")
        if image_parts:
            from image_decision_demo.media import content_with_images
            value = content_with_images(value, image_parts)
        yield Event(output=value)

    active_classifier = classifier or make_classifier(config)
    if isinstance(config.question, Score):
        # Score is not a native ClassifierNode question. This FunctionNode owns
        # the explicit score-to-route policy while ADK still executes the edges.
        async def score_and_route(ctx: Context, node_input: Any = None):
            response = await active_classifier.classify(input=node_input, questions={"score": config.question})
            answer = response.answers.get("score")
            if not isinstance(answer, ScoreAnswer):
                raise ValueError("Classifier did not return the configured Score answer")
            # ADK Score is the expected rubric level (0..N-1). Convert it to
            # the nearest named graph level so normal Workflow edges can route.
            level = min(len(config.question.criteria) - 1, max(0, int(answer.score + 0.5)))
            route = f"level_{level}"
            state = {config.answer_key: answer.model_dump(mode="json")} if config.answer_key else None
            yield Event(output=node_input, route=route, state=state)

        native = FunctionNode(name=config.name, func=score_and_route, timeout=config.timeout_seconds)
        native_is_classifier_node = False
    else:
        # Binary/Choice use ADK's native node: one answer, one selected route,
        # original input forwarded to the downstream specialist Agent.
        kwargs = {"threshold": config.threshold if config.threshold is not None else 0.5} if isinstance(config.question, Binary) else {}
        native = ClassifierNode(name=config.name, classifier=active_classifier,
                               question=config.question, answer_key=config.answer_key, timeout=config.timeout_seconds, **kwargs)
        native_is_classifier_node = True

    def complete(route: str | bool):
        def emit(ctx: Context, node_input: Any = None):
            answer = ctx.state.get(config.answer_key) if config.answer_key else None
            yield Event(output={"answer": f"Selected route: {route}." if node_only else node_input,
                                "route": route, "provider": config.provider, "model": config.model,
                                "answers": {"route": answer} if answer else {},
                                "native_classifier": native_is_classifier_node,
                                "classifier_result": True,
                                "decision_method": "ClassifierNode" if native_is_classifier_node else "BaseClassifier.classify via FunctionNode"},
                        state={"selected_route": route})
        return FunctionNode(name=f"classifier_result_{str(route).lower()}", func=emit)

    if node_only:
        fixture = FunctionNode(name="supply_classifier_test_fixture", func=supply_test_fixture)
        edges = [("START", fixture), (fixture, native)]
    else:
        # Native ADK data flow: START supplies the user Content, and the node
        # forwards the same input to the selected worker. No custom mapper.
        edges = [("START", native)]
    targets = {}
    for route in config.routes():
        finish = complete(route)
        if node_only:
            targets[route] = finish
        else:
            # The audience comparison changes the decision-maker, not specialist quality.
            specialist = _specialist_agent(str(route), name=f"specialist_{str(route).lower()}")
            targets[route] = specialist
    edges.append((native, targets))
    return Workflow(name="simple_classifier", edges=edges,
                    description="One native classifier, selectable Jev/Gemini/OpenAI provider, shared specialist lanes.")


def config_from_serialized(node: dict[str, Any]) -> dict[str, Any]:
    """Hydrate existing native classifier nodes into an editable, non-secret config."""
    raw = node.get("classifier") or {}
    model = raw.get("model", "jev-latest")
    # Native LlmClassifier accepts either a model ID or a BaseLlm instance.
    if isinstance(model, dict):
        model = model.get("model", "gemini-3.5-flash")
    provider = "openai" if str(model).startswith("gpt-") else "gemini" if str(model).startswith("gemini-") else "jev"
    question = node.get("question") or ROUTING_QUESTION.model_dump(mode="json")
    generation = raw.get("generate_content_config") or {}
    gemini_settings = {key: generation[key] for key in ("temperature", "top_p", "max_output_tokens") if generation.get(key) is not None} if provider == "gemini" else None
    config = ClassifierConfig(name=node["name"], provider=provider, model=model, question=question,
        answer_key=node.get("answer_key"), threshold=node.get("threshold", 0.5) if question["type"] == "binary" else None,
        timeout_seconds=min(120, max(1, node.get("timeout") or raw.get("timeout") or 30)),
        gemini=gemini_settings,
        jev_max_attempts=raw.get("max_attempts", 3) if provider == "jev" else None)
    return config.model_dump(mode="json")
