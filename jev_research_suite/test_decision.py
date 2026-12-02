from __future__ import annotations

import asyncio
import json

import pytest
from typesafe_sdk import SystemOneResponse

from .decision import (
    DecisionConfig,
    DecisionPredicate,
    DecisionQuestion,
    DecisionRule,
    StateMapping,
    apply_policy,
    build_questions,
    config_from_template,
    resolve_state,
    template_catalog,
    make_jev_decision_node,
    run_decision,
    _normalize,
    _parse_refinement,
    DecisionRefineRequest,
    refine_decision_config,
    _tool_validation_profile,
)


def test_templates_are_json_safe_and_cover_research_scenarios() -> None:
    templates = template_catalog()
    assert {"custom", "intent_routing", "input_guardrails", "rag_evidence", "extraction_verification", "tool_response", "tool_output_validation", "answer_validation", "memory_admission", "browser_action", "long_horizon_progress", "long_horizon_result", "long_horizon_memory"} <= set(templates)
    for template in templates.values():
        assert template["questions"]
        assert template["policy_rules"]
        assert template["default_route"]


def test_every_builtin_template_builds_a_valid_runtime_config() -> None:
    for template_id in template_catalog():
        config = config_from_template(template_id)
        assert build_questions(config)


def test_builtin_templates_have_scenario_specific_test_fixtures() -> None:
    templates = template_catalog()
    assert templates["input_guardrails"]["test_fixtures"][0]["state"]["request"].startswith("What cashback")
    assert templates["intent_routing"]["test_fixtures"][0]["expected_route"] == "account_support"
    assert templates["tool_output_validation"]["test_fixtures"]
    assert templates["tool_output_validation"]["test_fixtures"][0]["state"]["tool_kind"] == "api"
    assert templates["answer_validation"]["test_fixtures"][0]["state"]["evidence"]


def test_intent_template_routes_choice_value_to_specialist() -> None:
    config = config_from_template("intent_routing")
    route, rule = apply_policy(config, {"primary_intent": {"value": "general_support_service"}, "anger_level": {"value": 0}})
    assert route == "general_support_service"
    assert rule == "route_general_support_service"


def test_intent_template_routes_high_anger_to_human_review() -> None:
    config = config_from_template("intent_routing")
    route, rule = apply_policy(config, {"primary_intent": {"value": "general_support_service"}, "anger_level": {"value": 3}})
    assert (route, rule) == ("human_review", "high_anger_human_review")


def test_state_mappings_only_resolve_safe_named_paths() -> None:
    config = config_from_template("tool_response")
    resolved, warnings = resolve_state({"request": "status", "tool_result": {"status": 200}}, config.state_mappings)
    assert resolved["request"] == "status"
    assert resolved["tool_result"]["status"] == 200
    assert warnings == []


def test_unified_tool_validator_selects_narrow_profiles() -> None:
    config = config_from_template("tool_output_validation")
    rag_profile, rag_warnings = _tool_validation_profile(
        config,
        {"tool_kind": "rag", "query": "refund policy", "passage": "Duplicate charges may be refunded."},
    )
    extraction_profile, extraction_warnings = _tool_validation_profile(
        config,
        {"tool_kind": "extraction", "document": "Total payable SGD 99.00", "extracted": {"total": "99.00"}},
    )
    assert rag_profile.template_id == "rag_evidence"
    assert extraction_profile.template_id == "extraction_verification"
    assert rag_warnings == []
    assert extraction_warnings == []


def test_previous_output_mapping_keeps_ui_metadata_but_resolves_safe_state_path() -> None:
    mapping = StateMapping(
        alias="tool_result",
        source="state.validated_search_bank_policy.documents",
        source_type="previous_action_output",
        node_id="validated_search_bank_policy",
        output_key="validated_search_bank_policy",
        field_path="documents",
    )
    resolved, warnings = resolve_state(
        {"validated_search_bank_policy": {"documents": [{"content": "Policy"}]}},
        [mapping],
    )
    assert resolved == {"tool_result": [{"content": "Policy"}]}
    assert warnings == []


def test_missing_required_state_fails_with_warning() -> None:
    config = config_from_template("extraction_verification")
    _resolved, warnings = resolve_state({"document": "invoice"}, config.state_mappings)
    assert warnings and "extracted" in warnings[0]


@pytest.mark.asyncio
async def test_missing_document_is_a_non_retryable_tool_failure() -> None:
    config = config_from_template("tool_output_validation")
    result = await run_decision(
        config,
        {
            "tool_kind": "extraction",
            "request": "Extract the total payable amount from invoice INV-104.",
            "tool_result": {
                "status": 400,
                "error_code": "required_document_missing",
                "retryable": False,
            },
        },
    )

    assert result["route"] == "review"
    assert result["failure_code"] == "required_input_missing"
    assert result["retry_allowed"] is False
    assert "required document" in result["error"]


def test_policy_uses_ordered_first_match_and_default() -> None:
    config = config_from_template("tool_response")
    config.policy_rules = [
        DecisionRule(id="block", predicates=[DecisionPredicate(question_id="safe", metric="value", operator="gte", expected=0.8)], route="block"),
        DecisionRule(id="pass", predicates=[DecisionPredicate(question_id="safe", metric="value", operator="gte", expected=0.5)], route="pass"),
    ]
    assert apply_policy(config, {"safe": {"value": 0.9}}) == ("block", "block")
    assert apply_policy(config, {"safe": {"value": 0.2}}) == (config.default_route, None)


def test_custom_question_building_supports_all_primitives() -> None:
    config = config_from_template("tool_response")
    config.questions = [
        DecisionQuestion(id="kind", type="choice", instructions="Which kind?", criteria={"a": "A", "b": "B"}),
        DecisionQuestion(id="safe", type="noul", instructions="Is it safe?", criteria={"true": "Safe", "false": "Unsafe"}),
        DecisionQuestion(id="quality", type="score", instructions="How good?", criteria=["Low", "High"]),
    ]
    questions = build_questions(config)
    assert set(questions) == {"kind", "safe", "quality"}


def test_sdk_answers_normalize_to_policy_values() -> None:
    config = config_from_template("tool_response")
    specs = build_questions(config)
    response = SystemOneResponse.model_validate(
        {
            "model": "jev-1.13.0",
            "usage": {"input_tokens": 80, "output_tokens": 10},
            "answers": {
                "relevant": {"type": "noul", "noul": 0.99},
                "complete": {"type": "noul", "noul": 0.98},
                "safe": {"type": "noul", "noul": 0.99},
                "action": {
                    "type": "choice",
                    "choice": "pass",
                    "confidence": 0.96,
                    "probabilities": {
                        "pass": 0.96,
                        "retry": 0.02,
                        "review": 0.01,
                        "block": 0.01,
                    },
                },
            },
        }
    )
    answers = _normalize(response, specs)
    assert answers["relevant"]["value"] == pytest.approx(0.99)
    assert answers["action"]["value"] == "pass"
    assert apply_policy(config, answers) == ("pass", "tool_action")


@pytest.mark.asyncio
async def test_decision_without_credentials_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    config = config_from_template("custom")
    result = await run_decision(config, {})
    assert result["status"] == "review"
    assert result["route"] == config.failure_route
    assert "TYPESAFE_API_KEY" in result["error"]


@pytest.mark.asyncio
async def test_timeout_bounds_the_complete_client_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class SlowClient:
        def __init__(self, **_kwargs: object) -> None:
            pass

        async def __aenter__(self) -> "SlowClient":
            await asyncio.sleep(1)
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

    monkeypatch.setenv("TYPESAFE_API_KEY", "test-key")
    monkeypatch.setattr("jev_research_suite.decision.AsyncTypeSafeClient", SlowClient)
    config = config_from_template("custom")
    config.timeout_seconds = 0.01
    result = await run_decision(config, {})
    assert result["status"] == "review"
    assert result["route"] == config.failure_route
    assert "timed out" in result["error"]


def test_invalid_choice_question_is_rejected() -> None:
    with pytest.raises(ValueError, match="at least two"):
        DecisionQuestion(id="kind", type="choice", instructions="Which kind?", criteria={"only": "One"})


def test_adk2_adapter_uses_configured_node_name() -> None:
    node = make_jev_decision_node(config_from_template("tool_response", name="decision_tool_response"))
    assert node.name == "decision_tool_response"


def test_custom_template_has_no_domain_specific_ports() -> None:
    config = config_from_template("custom")
    assert config.default_route == "review"
    assert [rule.route for rule in config.policy_rules] == ["review"]
    assert config.state_mappings == []


def test_refinement_payload_is_validated_before_canvas_use() -> None:
    result = _parse_refinement(
        '{"summary":"Gate evidence", "state_mappings":[{"alias":"text","source":"state.text","required":true}],'
        '"questions":[{"id":"relevant","type":"noul","instructions":"Is it relevant?",'
        '"criteria":{"true":"Directly answers.","false":"Does not answer."},"enabled":true}],'
        '"policy_rules":[{"id":"include","match":"all","predicates":[{"question_id":"relevant",'
        '"metric":"value","operator":"gte","expected":0.8}],"route":"include"}],'
        '"default_route":"review","failure_route":"review"}'
    )
    assert result.questions[0].id == "relevant"
    assert result.policy_rules[0].route == "include"


def test_refinement_normalizes_structured_score_levels() -> None:
    result = _parse_refinement(
        json.dumps(
            {
                "summary": "Route angry banking requests",
                "state_mappings": [{"alias": "request", "source": "state.request"}],
                "questions": [
                    {
                        "id": "anger_level",
                        "type": "score",
                        "instructions": "How angry is the customer?",
                        "criteria": {
                            "levels": [
                                {"score": 0, "description": "Calm"},
                                {"score": 1, "description": "Frustrated"},
                                {"score": 2, "description": "Angry"},
                            ]
                        },
                        "enabled": True,
                    }
                ],
                "policy_rules": [
                    {
                        "id": "escalate",
                        "predicates": [
                            {
                                "question_id": "anger_level",
                                "metric": "value",
                                "operator": "gte",
                                "expected": 2,
                            }
                        ],
                        "route": "human_review",
                    }
                ],
                "default_route": "review",
                "failure_route": "review",
            }
        )
    )
    assert result.questions[0].criteria == ["Calm", "Frustrated", "Angry"]


@pytest.mark.asyncio
async def test_refinement_omits_unsupported_temperature_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Luna rejects non-default temperature values; keep the payload compatible."""

    captured: dict[str, object] = {}

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "summary": "Route a request",
                                    "state_mappings": [],
                                    "questions": [
                                        {
                                            "id": "intent",
                                            "type": "choice",
                                            "instructions": "Which route fits the request?",
                                            "criteria": {
                                                "account_support": "Account access",
                                                "review": "Unclear request",
                                            },
                                            "enabled": True,
                                        }
                                    ],
                                    "policy_rules": [
                                        {
                                            "id": "route_review",
                                            "match": "all",
                                            "predicates": [
                                                {
                                                    "question_id": "intent",
                                                    "metric": "value",
                                                    "operator": "eq",
                                                    "expected": "review",
                                                }
                                            ],
                                            "route": "review",
                                        }
                                    ],
                                    "default_route": "review",
                                    "failure_route": "review",
                                }
                            )
                        }
                    }
                ]
            }

    class FakeClient:
        def __init__(self, **_kwargs: object) -> None:
            pass

        async def __aenter__(self) -> "FakeClient":
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def post(self, _url: str, *, headers: object, json: dict[str, object]) -> FakeResponse:
            captured.update(json)
            return FakeResponse()

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5.6-luna")
    monkeypatch.setattr("jev_research_suite.decision.httpx.AsyncClient", FakeClient)

    result = await refine_decision_config(
        DecisionRefineRequest(notes="Route banking requests to the right specialist.")
    )

    assert result["questions"]
    assert captured["model"] == "gpt-6-luna"
    assert "temperature" not in captured
