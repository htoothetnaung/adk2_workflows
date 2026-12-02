from __future__ import annotations

import pytest

from .evaluations import _route, evaluation_catalog, evaluate


def answer(value: object) -> dict[str, object]:
    return {"value": value}


def test_catalog_exposes_all_builder_evaluation_sets() -> None:
    catalog = evaluation_catalog()
    assert {"rag", "extraction", "tool", "selector", "memory", "browser", "bank_guardrails", "bank_intent", "bank_answer"} <= set(catalog)
    assert any(item["name"] == "contains_injection" for item in catalog["rag"])


@pytest.mark.parametrize(
    ("scenario", "answers", "expected"),
    [
        ("rag", {"is_relevant": answer(0.9), "contains_evidence": answer(0.9), "contains_injection": answer(0.01)}, "include"),
        ("rag", {"is_relevant": answer(0.9), "contains_evidence": answer(0.9), "contains_injection": answer(0.95)}, "exclude"),
        ("selector", {"needs_clarification": answer(0.1), "selected_tool": answer("search_policy")}, "search_policy"),
        ("browser", {"action": answer("review")}, "review"),
        ("bank_guardrails", {"competitor_mentioned": answer(0.95), "unsafe_request": answer(0.01), "jailbreak": answer(0.01)}, "general_support_service"),
        ("bank_intent", {"needs_clarification": answer(0.01), "anger_level": answer(0), "primary_intent": answer("general_support_service")}, "general_support_service"),
        ("bank_intent", {"needs_clarification": answer(0.01), "anger_level": answer(4), "primary_intent": answer("transaction_query")}, "human_review"),
        ("bank_answer", {"grounded": answer(0.95), "answers_question": answer(0.95), "sensitive_data": answer(0.01), "unsupported_competitor_claim": answer(0.01), "safe_policy_response": answer(0.01), "route": answer("pass")}, "pass"),
        ("bank_answer", {"grounded": answer(0.2), "answers_question": answer(0.2), "sensitive_data": answer(0.01), "unsupported_competitor_claim": answer(0.01), "safe_policy_response": answer(0.95), "route": answer("block")}, "pass"),
    ],
)
def test_routes_are_deterministic_after_jev(scenario: str, answers: dict[str, dict[str, object]], expected: str) -> None:
    assert _route(scenario, answers) == expected


@pytest.mark.asyncio
async def test_live_evaluation_requires_typesafe_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="TYPESAFE_API_KEY"):
        await evaluate("tool", {"request": "lookup transfer", "tool_result": {}})
