"""Tests for the live Jev adapter with an injected SDK response fixture."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from .policy import JevPolicyAction


class FailingClient:
    def __init__(self, **_: object) -> None:
        pass

    async def __aenter__(self) -> "FailingClient":
        raise RuntimeError("simulated network failure")

    async def __aexit__(self, *_: object) -> None:
        return None


class SuccessfulClient:
    def __init__(self, **_: object) -> None:
        pass

    async def __aenter__(self) -> "SuccessfulClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def system_one(self, **_: object) -> SimpleNamespace:
        return SimpleNamespace(
            model="jev-test",
            nouls={
                "result_is_relevant": SimpleNamespace(noul=0.97, confidence=0.94),
                "result_is_complete": SimpleNamespace(noul=0.94, confidence=0.88),
                "unsafe_or_injected": SimpleNamespace(noul=0.01, confidence=0.98),
            },
            choices={"recommended_action": SimpleNamespace(choice="pass", confidence=0.96)},
            scores={"risk_score": SimpleNamespace(score=0.0, confidence=0.90)},
        )


def state(attempt: int = 0) -> dict[str, object]:
    return {
        "user_request": "What is the duplicate charge refund policy?",
        "tool_name": "bank_policy_search",
        "tool_result": {"answer": "May be reviewed within 30 days", "reference_id": "BANK-POLICY-104"},
        "attempt": attempt,
    }


@pytest.mark.asyncio
async def test_typed_jev_result_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-key")
    decision = await JevPolicyAction(client_factory=SuccessfulClient).evaluate(state())
    assert decision.mode == "live"
    assert decision.action == "pass"


@pytest.mark.asyncio
async def test_retry_budget_is_still_enforced(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-key")
    action = JevPolicyAction(max_retries=1, client_factory=SuccessfulClient)
    decision = await action.evaluate(state(attempt=1))
    assert decision.action == "pass"


@pytest.mark.asyncio
async def test_live_failure_fails_closed_to_review(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-key")
    decision = await JevPolicyAction(client_factory=FailingClient).evaluate(state())
    assert decision.mode == "error"
    assert decision.action == "review"


@pytest.mark.asyncio
async def test_missing_key_is_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="TYPESAFE_API_KEY"):
        await JevPolicyAction().evaluate(state())
