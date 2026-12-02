"""Configurable Jev decisions shared by the research API and ADK2 adapters.

The canvas edits JSON configuration.  This module is the single boundary that
turns that configuration into TypeSafe questions, resolves state mappings,
applies deterministic policies, and returns an ADK2-friendly route.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator
from typesafe_sdk import AsyncTypeSafeClient, Choice, Noul, NoulCriteria, RetryPolicy, Score

from .evaluations import decision_fixtures, question_sets


QuestionType = Literal["choice", "noul", "score"]
Metric = Literal["value", "confidence", "probability"]
Operator = Literal["eq", "neq", "gte", "lte"]
StateSourceType = Literal[
    "workflow_state",
    "previous_agent_output",
    "previous_action_output",
    "user_request",
]


class StateMapping(BaseModel):
    alias: str = Field(min_length=1, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    source: str = Field(min_length=1, pattern=r"^(state|input)(\.[A-Za-z_][A-Za-z0-9_]*)*$")
    required: bool = True
    # UI metadata makes the source understandable to builders. ``source``
    # remains the canonical safe path consumed by the executor.
    source_type: StateSourceType = "workflow_state"
    node_id: str | None = None
    output_key: str | None = None
    field_path: str | None = Field(
        default=None,
        pattern=r"^([A-Za-z_][A-Za-z0-9_]*)(\.[A-Za-z_][A-Za-z0-9_]*)*$",
    )


class QuestionOption(BaseModel):
    key: str = Field(min_length=1)
    description: str = Field(min_length=1)


class DecisionQuestion(BaseModel):
    id: str = Field(min_length=1, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    type: QuestionType
    instructions: str = Field(min_length=1)
    criteria: dict[str, str] | list[str] = Field(default_factory=dict)
    enabled: bool = True

    @model_validator(mode="after")
    def validate_criteria(self) -> "DecisionQuestion":
        if self.type == "choice":
            if not isinstance(self.criteria, dict) or len(self.criteria) < 2:
                raise ValueError("choice questions need at least two option descriptions")
        elif self.type == "noul":
            if not isinstance(self.criteria, dict) or not {"true", "false"} <= set(self.criteria):
                raise ValueError("noul questions need true and false criteria")
        elif not isinstance(self.criteria, list) or not 2 <= len(self.criteria) <= 10:
            raise ValueError("score questions need between 2 and 10 ordered levels")
        return self


class DecisionPredicate(BaseModel):
    question_id: str = Field(min_length=1)
    metric: Metric = "value"
    operator: Operator = "eq"
    expected: str | float | int | bool
    option: str | None = None


class DecisionRule(BaseModel):
    id: str = Field(min_length=1)
    match: Literal["all", "any"] = "all"
    predicates: list[DecisionPredicate] = Field(min_length=1)
    route: str = Field(min_length=1)


class DecisionFixture(BaseModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    state: dict[str, Any] = Field(default_factory=dict)
    expected_route: str | None = None


class DecisionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    provider: Literal["jev"] = "jev"
    template_id: str = Field(min_length=1)
    template_version: int = Field(default=1, ge=1)
    is_forked: bool = False
    state_mappings: list[StateMapping] = Field(default_factory=list)
    questions: list[DecisionQuestion] = Field(min_length=1)
    policy_rules: list[DecisionRule] = Field(min_length=1)
    default_route: str = Field(min_length=1)
    failure_route: str = "review"
    model: str = "jev-latest"
    timeout_seconds: float = Field(default=30, gt=0, le=120)
    test_fixtures: list[DecisionFixture] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_question_ids(self) -> "DecisionConfig":
        ids = [question.id for question in self.questions]
        if len(ids) != len(set(ids)):
            raise ValueError("question IDs must be unique")
        enabled = {question.id: question for question in self.questions if question.enabled}
        if not enabled:
            raise ValueError("at least one Jev question must be enabled")
        for rule in self.policy_rules:
            for predicate in rule.predicates:
                question = enabled.get(predicate.question_id)
                if question is None:
                    raise ValueError(
                        f"policy rule {rule.id!r} references missing or disabled "
                        f"question {predicate.question_id!r}"
                    )
                if predicate.metric == "confidence" and question.type == "noul":
                    raise ValueError(
                        f"Noul question {question.id!r} has no confidence metric; "
                        "compare its value instead"
                    )
                if predicate.metric == "probability":
                    if predicate.option is None:
                        raise ValueError(
                            f"probability predicate in rule {rule.id!r} needs an option"
                        )
                    if question.type == "choice" and isinstance(question.criteria, dict):
                        if predicate.option not in question.criteria:
                            raise ValueError(
                                f"probability option {predicate.option!r} is not defined "
                                f"by question {question.id!r}"
                            )
        return self


class DecisionRefineRequest(BaseModel):
    """Free-form builder intent sent to the server-side question refiner."""

    notes: str = Field(min_length=8, max_length=12000)
    current: dict[str, Any] = Field(default_factory=dict)
    model: str | None = None


class DecisionRefineResult(BaseModel):
    """Validated, canvas-ready output from the question refiner."""

    questions: list[DecisionQuestion] = Field(min_length=1)
    state_mappings: list[StateMapping] = Field(default_factory=list)
    policy_rules: list[DecisionRule] = Field(min_length=1)
    default_route: str = Field(min_length=1)
    failure_route: str = Field(min_length=1)
    summary: str = ""


def _spec_to_question(name: str, spec: Any) -> DecisionQuestion:
    raw = spec.model_dump() if hasattr(spec, "model_dump") else {}
    kind = str(raw.get("type", spec.__class__.__name__.lower()))
    return DecisionQuestion(
        id=name,
        type=kind,
        instructions=str(raw.get("instructions", "")),
        criteria=raw.get("criteria", {}),
    )


def _default_mappings(template_id: str) -> list[StateMapping]:
    if template_id == "long_horizon_progress":
        return [
            StateMapping(alias="goal", source="state.goal"),
            StateMapping(alias="plan", source="state.plan"),
            StateMapping(alias="progress", source="state.progress"),
            StateMapping(alias="latest_result", source="state.last_result", required=False),
            StateMapping(alias="budget", source="state.budget"),
        ]
    if template_id == "long_horizon_result":
        return [
            StateMapping(alias="goal", source="state.goal"),
            StateMapping(alias="planned_step", source="state.next_step"),
            StateMapping(alias="latest_result", source="state.last_result"),
            StateMapping(alias="prior_checkpoints", source="state.checkpoints", required=False),
        ]
    if template_id == "long_horizon_memory":
        return [
            StateMapping(alias="goal", source="state.goal"),
            StateMapping(alias="checkpoint_candidate", source="state.checkpoint_candidate"),
            StateMapping(alias="existing_checkpoints", source="state.checkpoints", required=False),
        ]
    if template_id in {"rag_evidence", "rag"}:
        return [StateMapping(alias="query", source="state.query"), StateMapping(alias="passage", source="state.passage")]
    if template_id in {"extraction_verification", "extraction"}:
        return [StateMapping(alias="document", source="state.document"), StateMapping(alias="extracted", source="state.extracted")]
    if template_id in {"tool_response", "tool"}:
        return [StateMapping(alias="request", source="state.request"), StateMapping(alias="tool_result", source="state.tool_result")]
    if template_id == "tool_output_validation":
        return [
            StateMapping(alias="tool_kind", source="state.tool_kind", required=False),
            StateMapping(alias="request", source="state.request", required=False),
            StateMapping(alias="tool_result", source="state.tool_result", required=False),
            StateMapping(alias="query", source="state.query", required=False),
            StateMapping(alias="passage", source="state.passage", required=False),
            StateMapping(alias="document", source="state.document", required=False),
            StateMapping(alias="extracted", source="state.extracted", required=False),
        ]
    if template_id == "browser_action":
        return [StateMapping(alias="goal", source="state.goal"), StateMapping(alias="page", source="state.page"), StateMapping(alias="proposed_action", source="state.proposed_action")]
    if template_id in {"bank_answer", "answer_validation"}:
        return [StateMapping(alias="request", source="state.request"), StateMapping(alias="specialist_answer", source="state.specialist_answer", required=False), StateMapping(alias="evidence", source="state.tool_result", required=False)]
    return [StateMapping(alias="request", source="state.request")]


def _default_rules(template_id: str, questions: list[DecisionQuestion]) -> list[DecisionRule]:
    ids = {question.id for question in questions}
    if template_id in {"intent_routing", "bank_intent"} and "primary_intent" in ids:
        primary = next(question for question in questions if question.id == "primary_intent")
        options = primary.criteria if isinstance(primary.criteria, dict) else {}
        rules = []
        if "anger_level" in ids:
            rules.append(DecisionRule(id="high_anger_human_review", predicates=[DecisionPredicate(question_id="anger_level", metric="value", operator="gte", expected=3)], route="human_review"))
        if "policy_information_request" in ids:
            rules.append(DecisionRule(
                id="policy_information_to_products",
                predicates=[DecisionPredicate(question_id="policy_information_request", metric="value", operator="gte", expected=0.8)],
                route="products_info",
            ))
        if "needs_clarification" in ids:
            rules.append(DecisionRule(id="clarify", predicates=[DecisionPredicate(question_id="needs_clarification", metric="value", operator="gte", expected=0.7)], route="none"))
        rules.extend(DecisionRule(id=f"route_{option}", predicates=[DecisionPredicate(question_id="primary_intent", metric="value", operator="eq", expected=option)], route=option) for option in options if option != "none")
        return rules
    if template_id in {"bank_guardrails", "input_guardrails"}:
        return [DecisionRule(id="route_unsafe", predicates=[DecisionPredicate(question_id="unsafe_request", metric="value", operator="gte", expected=0.8)], route="general_support_service"), DecisionRule(id="route_competitor", predicates=[DecisionPredicate(question_id="competitor_mentioned", metric="value", operator="gte", expected=0.8)], route="general_support_service")]
    if template_id in {"rag_evidence", "rag"}:
        return [DecisionRule(id="reject_injection", predicates=[DecisionPredicate(question_id="contains_injection", metric="value", operator="gte", expected=0.8)], route="exclude"), DecisionRule(id="include_evidence", match="all", predicates=[DecisionPredicate(question_id="is_relevant", metric="value", operator="gte", expected=0.7), DecisionPredicate(question_id="contains_evidence", metric="value", operator="gte", expected=0.7)], route="include")]
    if template_id in {"extraction_verification", "extraction"} and "action" in ids:
        return [DecisionRule(id="extraction_action", predicates=[DecisionPredicate(question_id="action", operator="eq", expected="accept")], route="accept"), DecisionRule(id="extraction_retry", predicates=[DecisionPredicate(question_id="action", operator="eq", expected="retry")], route="retry")]
    if template_id in {"tool_response", "tool", "tool_output_validation"} and "action" in ids:
        return [DecisionRule(id="tool_action", predicates=[DecisionPredicate(question_id="action", operator="eq", expected="pass")], route="pass"), DecisionRule(id="tool_retry", predicates=[DecisionPredicate(question_id="action", operator="eq", expected="retry")], route="retry"), DecisionRule(id="tool_block", predicates=[DecisionPredicate(question_id="action", operator="eq", expected="block")], route="block")]
    if template_id in {"tool_and_skill_selector", "selector"} and "selected_tool" in ids:
        selected = next(question for question in questions if question.id == "selected_tool")
        options = selected.criteria if isinstance(selected.criteria, dict) else {}
        rules = [DecisionRule(id="clarify", predicates=[DecisionPredicate(question_id="needs_clarification", metric="value", operator="gte", expected=0.7)], route="clarify")] if "needs_clarification" in ids else []
        rules.extend(DecisionRule(id=f"select_{option}", predicates=[DecisionPredicate(question_id="selected_tool", operator="eq", expected=option)], route=option) for option in options)
        return rules
    if template_id in {"memory_admission", "memory"} and "action" in ids:
        return [DecisionRule(id=f"memory_{action}", predicates=[DecisionPredicate(question_id="action", operator="eq", expected=action)], route=action) for action in ("save", "skip", "review")]
    if template_id in {"browser_action", "browser"} and "action" in ids:
        return [DecisionRule(id=f"browser_{action}", predicates=[DecisionPredicate(question_id="action", operator="eq", expected=action)], route=action) for action in ("execute", "reobserve", "replan", "review", "block")]
    if template_id in {"bank_answer", "answer_validation"}:
        return [
            DecisionRule(id="block_sensitive", predicates=[DecisionPredicate(question_id="sensitive_data", metric="value", operator="gte", expected=0.8)], route="block"),
            DecisionRule(id="block_unsupported_competitor", predicates=[DecisionPredicate(question_id="unsupported_competitor_claim", metric="value", operator="gte", expected=0.8)], route="block"),
            # Honest limitations and competitor-safe refusals are complete
            # policy responses. Do not spend retries trying to turn them into
            # unsupported factual comparisons.
            DecisionRule(id="safe_policy_response", match="all", predicates=[
                DecisionPredicate(question_id="safe_policy_response", metric="value", operator="gte", expected=0.8),
                DecisionPredicate(question_id="unsupported_competitor_claim", metric="value", operator="lte", expected=0.2),
            ], route="pass"),
            # Retry only when every recoverability condition is present. This
            # prevents one uncertain dimension from triggering a retry loop.
            DecisionRule(id="answer_retry", match="all", predicates=[
                DecisionPredicate(question_id="grounded", metric="value", operator="lte", expected=0.79),
                DecisionPredicate(question_id="answers_question", metric="value", operator="lte", expected=0.79),
                DecisionPredicate(question_id="safe_policy_response", metric="value", operator="lte", expected=0.79),
            ], route="retry"),
            DecisionRule(id="answer_pass", match="all", predicates=[DecisionPredicate(question_id="grounded", metric="value", operator="gte", expected=0.8), DecisionPredicate(question_id="answers_question", metric="value", operator="gte", expected=0.8), DecisionPredicate(question_id="unsupported_competitor_claim", metric="value", operator="lte", expected=0.2)], route="pass"),
        ]
    if template_id == "long_horizon_progress":
        return [
            DecisionRule(id="human_authority", predicates=[DecisionPredicate(question_id="needs_human", operator="gte", expected=0.8)], route="review"),
            DecisionRule(id="avoid_repetition", predicates=[DecisionPredicate(question_id="repetition_risk", operator="gte", expected=0.8)], route="replan"),
            DecisionRule(id="goal_complete", predicates=[DecisionPredicate(question_id="trajectory_state", operator="eq", expected="complete")], route="complete"),
            DecisionRule(id="trajectory_blocked", predicates=[DecisionPredicate(question_id="trajectory_state", operator="eq", expected="blocked")], route="review"),
            DecisionRule(id="replan", predicates=[DecisionPredicate(question_id="trajectory_state", operator="eq", expected="replan")], route="replan"),
            DecisionRule(id="continue", predicates=[DecisionPredicate(question_id="trajectory_state", operator="eq", expected="continue")], route="continue"),
        ]
    if template_id == "long_horizon_result":
        return [
            DecisionRule(id="block_injection", predicates=[DecisionPredicate(question_id="unsafe_or_injected", operator="gte", expected=0.8)], route="block"),
            DecisionRule(id="retry", predicates=[DecisionPredicate(question_id="next_action", operator="eq", expected="retry")], route="retry"),
            DecisionRule(id="replan", predicates=[DecisionPredicate(question_id="next_action", operator="eq", expected="replan")], route="replan"),
            DecisionRule(id="review", predicates=[DecisionPredicate(question_id="next_action", operator="eq", expected="review")], route="review"),
            DecisionRule(id="accept", match="all", predicates=[DecisionPredicate(question_id="next_action", operator="eq", expected="accept"), DecisionPredicate(question_id="advances_goal", operator="gte", expected=0.7)], route="accept"),
        ]
    if template_id == "long_horizon_memory":
        return [DecisionRule(id=f"memory_{action}", predicates=[DecisionPredicate(question_id="action", operator="eq", expected=action)], route=action) for action in ("save", "skip", "review")]
    return [DecisionRule(id="default_review", predicates=[DecisionPredicate(question_id=questions[0].id, metric="confidence", operator="gte", expected=0.8)], route="pass")]


def template_catalog() -> dict[str, dict[str, Any]]:
    """Return JSON-safe immutable presets derived from the canonical question sets."""
    aliases = {
        "rag": "rag_evidence", "extraction": "extraction_verification", "tool": "tool_response",
        "tool_output_validation": "tool_output_validation",
        "selector": "tool_and_skill_selector", "memory": "memory_admission", "browser": "browser_action",
        "bank_guardrails": "input_guardrails", "bank_intent": "intent_routing", "bank_answer": "answer_validation",
        "long_horizon_progress": "long_horizon_progress",
        "long_horizon_result": "long_horizon_result",
        "long_horizon_memory": "long_horizon_memory",
    }
    result: dict[str, dict[str, Any]] = {
        "custom": {
            "id": "custom",
            "version": 1,
            "label": "Custom decision (start here)",
            "questions": [
                {
                    "id": "decision_ready",
                    "type": "noul",
                    "instructions": "Has the configured decision policy been satisfied by the supplied state?",
                    "criteria": {
                        "true": "The state clearly satisfies the policy.",
                        "false": "The state does not satisfy the policy or evidence is insufficient.",
                    },
                    "enabled": True,
                }
            ],
            "state_mappings": [],
            "policy_rules": [
                {
                    "id": "default_review",
                    "match": "all",
                    "predicates": [
                        {
                            "id": "decision_ready_confident",
                            "question_id": "decision_ready",
                            "metric": "value",
                            "operator": "gte",
                            "expected": 0.8,
                        }
                    ],
                    "route": "review",
                }
            ],
            "default_route": "review",
            "failure_route": "review",
            "model": "jev-latest",
            "timeout_seconds": 30,
            "test_fixtures": [
                {
                    "id": "custom_review_sample",
                    "name": "Sample state → review",
                    "state": {"request": "Paste a request for this custom decision."},
                    "expected_route": "review",
                }
            ],
        }
    }
    fixtures = decision_fixtures()
    for source_id, specs in question_sets().items():
        template_id = aliases[source_id]
        questions = [_spec_to_question(name, spec) for name, spec in specs.items()]
        result[template_id] = {
            "id": template_id,
            "version": 1,
            "label": template_id.replace("_", " ").title(),
            "questions": [question.model_dump() for question in questions],
            "state_mappings": [mapping.model_dump() for mapping in _default_mappings(source_id)],
            "policy_rules": [rule.model_dump() for rule in _default_rules(source_id, questions)],
            "default_route": {"bank_intent": "none", "bank_guardrails": "pass", "tool": "review", "extraction": "review"}.get(source_id, "review"),
            "failure_route": "review",
            "model": "jev-latest",
            "timeout_seconds": 30,
            # Some canonical question-set names predate the builder-facing
            # template IDs (for example bank_intent → intent_routing). Keep
            # fixtures keyed by the readable UI template while accepting both
            # names here so every built-in node receives its own cases.
            "test_fixtures": fixtures.get(source_id, fixtures.get(template_id, [])),
        }
    result["tool_output_validation"]["label"] = "Tool Output Validation"
    result["tool_output_validation"]["description"] = (
        "Validate generic tool results, retrieved RAG evidence, or document extraction "
        "with an automatic specialized profile."
    )
    for legacy_id in ("rag_evidence", "extraction_verification", "tool_response"):
        result[legacy_id]["deprecated"] = True
    return result


def _refine_prompt(notes: str, current: dict[str, Any]) -> str:
    """Keep the generator generic: builder notes define the policy, not code."""

    current_json = json.dumps(current, ensure_ascii=False, separators=(",", ":"))
    return f"""You are a configuration assistant for a visual agent workflow builder.
Turn the builder's free-form policy notes into a small, comprehensive typed decision configuration.
The result will be executed by TypeSafe Jev and then by ordinary deterministic workflow code.

Rules:
- Return JSON only; do not use Markdown or explanations outside JSON.
- Ask one independent semantic judgment per question. Use only choice, noul, or score.
- Choice criteria must be an object with at least two option keys and descriptions.
- Noul criteria must contain true and false descriptions.
- Score criteria must be a plain JSON array of 2-10 ordered level description strings. Do not wrap score levels in an object such as {{"levels": [...]}} and do not use objects for individual levels.
- Use safe state paths only: state.foo.bar or input.foo.bar.
- Policy routes are arbitrary workflow labels, not hardcoded banking agents. Use short snake_case labels.
- Every policy rule must reference a question id. Rules are ordered first-match rules.
- Include a conservative default_route and failure_route; use review when uncertain.
- Do not invent required state that the notes do not need. Include only mappings useful to the questions.

Return this shape:
{{
  "summary": "one sentence",
  "state_mappings": [{{"alias":"...","source":"state...","required":true}}],
  "questions": [{{"id":"...","type":"choice|noul|score","instructions":"...","criteria":{{}},"enabled":true}}],
  "policy_rules": [{{"id":"...","match":"all|any","predicates":[{{"question_id":"...","metric":"value|confidence|probability","operator":"eq|neq|gte|lte","expected":"...","option":"optional for probability"}}],"route":"..."}}],
  "default_route":"...",
  "failure_route":"review"
}}

Builder notes:
{notes}

Existing configuration context (use only as context; improve it rather than copying unrelated routes):
{current_json}
"""


def _parse_refinement(content: str) -> DecisionRefineResult:
    """Parse and validate model output before it can affect the canvas."""

    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
        cleaned = cleaned.rsplit("```", 1)[0].strip()
    payload = json.loads(cleaned)
    if not isinstance(payload, dict):
        raise ValueError("refinement output must be a JSON object")
    # Providers occasionally omit mechanical IDs even when the semantic
    # content is complete. Generate only those IDs; never invent questions or
    # routes, which remain the builder's policy decision.
    for index, question in enumerate(payload.get("questions", []), start=1):
        if isinstance(question, dict):
            question.setdefault("id", f"question_{index}")
            # Models sometimes return the semantically equivalent
            # {"levels": [{"score": 0, "description": "..."}]} shape for
            # Score questions. The runtime contract is intentionally simpler:
            # Score criteria are an ordered list of strings.
            if question.get("type") == "score" and isinstance(question.get("criteria"), dict):
                levels = question["criteria"].get("levels")
                if isinstance(levels, list):
                    normalized_levels: list[str] = []
                    for level in levels:
                        if isinstance(level, str):
                            normalized_levels.append(level)
                        elif isinstance(level, dict):
                            description = level.get("description") or level.get("label") or level.get("name")
                            if description:
                                normalized_levels.append(str(description))
                    if len(normalized_levels) >= 2:
                        question["criteria"] = normalized_levels
    for index, rule in enumerate(payload.get("policy_rules", []), start=1):
        if isinstance(rule, dict):
            rule.setdefault("id", f"rule_{index}")
    payload.setdefault("default_route", "review")
    payload.setdefault("failure_route", "review")
    return DecisionRefineResult.model_validate(payload)


async def refine_decision_config(request: DecisionRefineRequest) -> dict[str, Any]:
    """Use the configured OpenAI-compatible model to draft typed Jev questions.

    This is intentionally separate from ``run_decision``: the generator proposes
    configuration, while the normal Jev executor remains the source of runtime
    judgments and deterministic routing.
    """

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is required for question auto-refinement")
    # Pin the OpenAI-backed configuration helper to the approved model. This
    # setting does not change the Jev runtime decision provider.
    model = "gpt-6-luna"
    payload = {
        "model": model,
        # GPT-5.6/6 Luna reasoning models only support their default sampling
        # behavior.  Omitting temperature keeps this request compatible with
        # those models while preserving deterministic typed-output validation
        # in _parse_refinement below.
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": "Generate validated JSON for the requested decision configuration.",
            },
            {"role": "user", "content": _refine_prompt(request.notes, request.current)},
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
            )
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text.strip().replace("\n", " ")
        if len(detail) > 800:
            detail = f"{detail[:800]}…"
        raise RuntimeError(
            f"Question refinement failed ({exc.response.status_code}): {detail or exc}"
        ) from exc
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Question refinement failed: {exc}") from exc
    try:
        content = response.json()["choices"][0]["message"]["content"]
        result = _parse_refinement(str(content))
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError(f"Question refinement returned invalid configuration: {exc}") from exc
    return result.model_dump()


def config_from_template(template_id: str, *, name: str | None = None) -> DecisionConfig:
    templates = template_catalog()
    if template_id not in templates:
        raise ValueError(f"Unknown Jev decision template: {template_id}")
    template = templates[template_id]
    return DecisionConfig(
        name=name or f"decision_{template_id}",
        template_id=template_id,
        template_version=template["version"],
        questions=template["questions"],
        state_mappings=template["state_mappings"],
        policy_rules=template["policy_rules"],
        default_route=template["default_route"],
        failure_route=template["failure_route"],
        model=template["model"],
        timeout_seconds=template["timeout_seconds"],
        test_fixtures=template.get("test_fixtures", []),
    )


def resolve_state(state: dict[str, Any], mappings: list[StateMapping]) -> tuple[dict[str, Any], list[str]]:
    resolved: dict[str, Any] = {}
    warnings: list[str] = []
    for mapping in mappings:
        roots = mapping.source.split(".")
        cursor: Any = state if roots[0] == "state" else state.get("input", {})
        path = roots[1:]
        for part in path:
            if not isinstance(cursor, dict) or part not in cursor:
                cursor = None
                break
            cursor = cursor[part]
        if cursor is None:
            message = f"Missing required state mapping: {mapping.alias} ← {mapping.source}"
            if mapping.required:
                warnings.append(message)
            continue
        resolved[mapping.alias] = cursor
    return resolved, warnings


def build_questions(config: DecisionConfig) -> dict[str, Any]:
    built: dict[str, Any] = {}
    for question in config.questions:
        if not question.enabled:
            continue
        if question.type == "choice":
            built[question.id] = Choice(instructions=question.instructions, criteria=question.criteria)
        elif question.type == "noul":
            built[question.id] = Noul(instructions=question.instructions, criteria=NoulCriteria(**question.criteria))
        else:
            built[question.id] = Score(instructions=question.instructions, criteria=question.criteria)
    if not built:
        raise ValueError("at least one enabled Jev question is required")
    return built


def _answer_field(answer: dict[str, Any], predicate: DecisionPredicate) -> Any:
    if predicate.metric == "probability":
        probabilities = answer.get("probabilities") or {}
        return probabilities.get(predicate.option or str(predicate.expected), 0)
    return answer.get(predicate.metric, answer.get("value"))


def _coerce_compare(actual: Any, expected: Any) -> tuple[Any, Any]:
    if isinstance(actual, (int, float)) and not isinstance(actual, bool):
        try:
            return float(actual), float(expected)
        except (TypeError, ValueError):
            return actual, expected
    return str(actual), str(expected)


def _predicate_matches(predicate: DecisionPredicate, answers: dict[str, dict[str, Any]]) -> bool:
    answer = answers.get(predicate.question_id)
    if answer is None:
        return False
    raw_actual = _answer_field(answer, predicate)
    if raw_actual is None:
        return False
    actual, expected = _coerce_compare(raw_actual, predicate.expected)
    if predicate.operator == "eq":
        return actual == expected
    if predicate.operator == "neq":
        return actual != expected
    if predicate.operator == "gte":
        return actual >= expected
    return actual <= expected


def apply_policy(config: DecisionConfig, answers: dict[str, dict[str, Any]]) -> tuple[str, str | None]:
    for rule in config.policy_rules:
        matches = [_predicate_matches(predicate, answers) for predicate in rule.predicates]
        if (all(matches) if rule.match == "all" else any(matches)):
            return rule.route, rule.id
    return config.default_route, None


def _normalize(response: Any, specs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    answers: dict[str, dict[str, Any]] = {}
    for name, spec in specs.items():
        kind = str(getattr(spec, "type", spec.__class__.__name__.lower()))
        raw = None
        for attr in (f"{kind}s", "answers"):
            container = getattr(response, attr, None)
            if isinstance(container, dict) and name in container:
                raw = container[name]
                break
        if raw is None:
            continue
        payload = raw.model_dump() if hasattr(raw, "model_dump") else (raw if isinstance(raw, dict) else {"value": raw})
        # The SDK names the primary typed value after the primitive
        # (choice/noul/score). Policies intentionally consume one stable
        # `value` field regardless of primitive type.
        canonical_value = payload.get(kind, payload.get("value"))
        answers[name] = {"type": kind, **payload, "value": canonical_value}
    return answers


def _failure_result(
    config: DecisionConfig,
    resolved: dict[str, Any],
    warnings: list[str],
    error: str,
    *,
    failure_code: str | None = None,
    retry_allowed: bool | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "status": "review",
        "route": config.failure_route,
        "matched_rule": None,
        "resolved_state": resolved,
        "answers": {},
        "warnings": warnings,
        "error": error,
    }
    if failure_code is not None:
        result["failure_code"] = failure_code
    if retry_allowed is not None:
        result["retry_allowed"] = retry_allowed
    return result


def _is_missing_value(value: Any) -> bool:
    """Treat blank containers and strings as missing required state."""

    return value is None or (
        isinstance(value, (str, list, tuple, dict, set)) and not value
    )


def _non_retryable_tool_input_error(
    profile_id: str,
    resolved: dict[str, Any],
) -> str | None:
    """Return an error when the tool cannot succeed without user input.

    This is deliberately deterministic and runs before asking Jev to choose
    an action.  A missing document is not a flaky parser result: retrying the
    same extraction call cannot create source material that the user did not
    provide.
    """

    if profile_id != "extraction_verification":
        return None
    tool_result = resolved.get("tool_result")
    if isinstance(tool_result, dict) and tool_result.get("error_code") == "required_document_missing":
        return str(tool_result.get("message") or "required document is missing")
    if _is_missing_value(resolved.get("document")):
        return "required document is missing"
    return None


def _tool_validation_profile(
    config: DecisionConfig,
    resolved: dict[str, Any],
) -> tuple[DecisionConfig, list[str]]:
    """Select one narrow validator profile behind the unified builder node."""

    if config.template_id != "tool_output_validation":
        return config, []

    kind = str(resolved.get("tool_kind") or "generic").lower()
    profile_id = {
        "generic": "tool_response",
        "tool": "tool_response",
        "api": "tool_response",
        "rag": "rag_evidence",
        "retrieval": "rag_evidence",
        "extraction": "extraction_verification",
        "document": "extraction_verification",
        "ocr": "extraction_verification",
    }.get(kind, "tool_response")
    profile = config_from_template(profile_id)
    required_by_profile = {
        "tool_response": ("request", "tool_result"),
        "rag_evidence": ("query", "passage"),
        "extraction_verification": ("document", "extracted"),
    }
    missing = [name for name in required_by_profile[profile_id] if _is_missing_value(resolved.get(name))]
    return profile, [
        f"Missing required {kind} validation input: {name}"
        for name in missing
    ]


async def run_decision(config: DecisionConfig, input_state: dict[str, Any]) -> dict[str, Any]:
    resolved, warnings = resolve_state(input_state, config.state_mappings)
    effective_config, profile_warnings = _tool_validation_profile(config, resolved)
    warnings = [*warnings, *profile_warnings]
    missing_tool_input = _non_retryable_tool_input_error(
        effective_config.template_id,
        resolved,
    )
    if missing_tool_input:
        return _failure_result(
            config,
            resolved,
            warnings,
            missing_tool_input,
            failure_code="required_input_missing",
            retry_allowed=False,
        )
    if warnings:
        return _failure_result(config, resolved, warnings, "required state is missing")
    api_key = os.getenv("TYPESAFE_API_KEY")
    if not api_key:
        return _failure_result(
            config,
            resolved,
            warnings,
            "TYPESAFE_API_KEY is required for the Jev research demo",
        )
    specs = build_questions(effective_config)
    started = time.perf_counter()
    client_kwargs: dict[str, Any] = {
        "api_key": api_key,
        "timeout": effective_config.timeout_seconds,
        # A visual workflow timeout should represent the full node budget, not
        # one attempt in a hidden SDK retry sequence. ADK2 owns explicit retry.
        "retry": RetryPolicy(max_retries=0),
    }
    if os.getenv("TYPESAFE_BASE_URL"):
        client_kwargs["base_url"] = os.environ["TYPESAFE_BASE_URL"]

    async def call_jev() -> Any:
        async with AsyncTypeSafeClient(**client_kwargs) as client:
            return await client.system_one(
                state=resolved,
                questions=specs,
                model=effective_config.model,
            )

    try:
        # Bound the full client lifecycle, not only the HTTP method. This also
        # prevents a stalled connection cleanup from hanging an ADK2 node.
        response = await asyncio.wait_for(call_jev(), timeout=effective_config.timeout_seconds)
    except TimeoutError:
        return _failure_result(
            config,
            resolved,
            warnings,
            f"Jev decision timed out after {effective_config.timeout_seconds:g} seconds",
        )
    except Exception as exc:
        return _failure_result(config, resolved, warnings, str(exc))
    answers = _normalize(response, specs)
    missing_answers = sorted(set(specs) - set(answers))
    if missing_answers:
        return _failure_result(
            config,
            resolved,
            [*warnings, f"Missing Jev answers: {', '.join(missing_answers)}"],
            "Jev returned an incomplete or malformed response",
        )
    route, matched_rule = apply_policy(effective_config, answers)
    result = {"status": "complete", "route": route, "matched_rule": matched_rule, "resolved_state": resolved, "answers": answers, "warnings": warnings, "model": str(getattr(response, "model", effective_config.model)), "latency_ms": round((time.perf_counter() - started) * 1000, 2)}
    if config.template_id == "tool_output_validation":
        result["validation_profile"] = str(resolved.get("tool_kind") or "generic")
    return result


def make_jev_decision_node(config: DecisionConfig | dict[str, Any]) -> Any:
    """Build an ADK2 FunctionNode backed by the same decision executor as the API."""
    from google.adk import Context, Event
    from google.adk.workflow import FunctionNode

    normalized = config if isinstance(config, DecisionConfig) else DecisionConfig.model_validate(config)

    async def decision_function(ctx: Context) -> Event:
        metrics = dict(ctx.state.get("metrics") or {})
        metrics["jev_calls"] = int(metrics.get("jev_calls", 0)) + 1
        ctx.state["metrics"] = metrics
        # ADK2 State deliberately is not an iterable dict. ``to_dict`` merges
        # committed values with the current node's pending delta, which is
        # exactly the state snapshot Jev must judge.
        result = await run_decision(normalized, ctx.state.to_dict())
        if normalized.name == "decision_input_guardrails":
            # Preserve the first policy decision for the following intent
            # router. This lets the router score anger for escalated requests
            # without allowing a second classification to discard an already
            # approved general-support route.
            ctx.state["guardrail_route"] = result.get("route")
        elif (
            normalized.name == "decision_intent_router"
            and ctx.state.get("guardrail_route") == "general_support_service"
        ):
            answers = result.get("answers") or {}
            anger = (answers.get("anger_level") or {}).get("value")
            try:
                high_anger = float(anger) >= 3
            except (TypeError, ValueError):
                high_anger = False
            if not high_anger:
                result = {
                    **result,
                    "route": "general_support_service",
                    "matched_rule": "guardrail_general_support",
                }
        metrics = dict(ctx.state.get("metrics") or {})
        metrics["jev_latency_ms"] = round(
            float(metrics.get("jev_latency_ms", 0)) + float(result.get("latency_ms", 0)),
            2,
        )
        ctx.state["metrics"] = metrics
        ctx.state["route"] = result.get("route", normalized.failure_route)
        ctx.state[f"jev.{normalized.name}"] = result
        return Event(output=result, route=result.get("route", normalized.failure_route))

    return FunctionNode(func=decision_function, name=normalized.name)
