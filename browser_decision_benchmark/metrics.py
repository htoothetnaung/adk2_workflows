from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
import math
import statistics
import time
from typing import Callable


@dataclass(frozen=True)
class Price:
    input: float
    output: float
    cached: float
    write_30m: float
    write_12h: float
    source: str
    checked: str = "2026-11-04"


# USD per million tokens. These are standard public list-price estimates,
# not a claim about a customer's invoice, credits, region or negotiated rates.
PRICES = {
    "openai/gpt-6-luna": Price(.10, .50, .01, .125, .25, "https://developers.openai.com/api/docs/pricing"),
    "decisions:gpt-6-luna": Price(.10, 0, .01, .125, .25, "https://developers.openai.com/api/docs/guides/decisions"),
    "gemini-3.5-flash-lite": Price(.30, 2.50, .03, .30, .30, "https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite"),
    "jev-1.14.0": Price(.042, 0, .042, .042, .042, "https://docs.typesafe.ai/models"),
    "jev-latest": Price(.042, 0, .042, .042, .042, "https://docs.typesafe.ai/models"),
}


class BudgetExceeded(RuntimeError):
    pass


def token_cost(usage: dict | None, price: Price | None) -> float | None:
    if usage is None or price is None or usage.get("input_tokens") is None or usage.get("output_tokens") is None:
        return None
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0
           for key in ("input_tokens", "output_tokens", "cached_tokens", "cache_write_tokens", "cache_write_12h_tokens")
           if (value := usage.get(key, 0)) is not None):
        return None
    total = usage["input_tokens"]
    cached = usage.get("cached_tokens", 0) or 0
    write = usage.get("cache_write_tokens", 0) or 0
    write_12h = usage.get("cache_write_12h_tokens", 0) or 0
    if cached + write + write_12h > total:
        return None
    return ((total - cached - write - write_12h) * price.input + cached * price.cached +
            write * price.write_30m + write_12h * price.write_12h + usage["output_tokens"] * price.output) / 1_000_000


class Ledger:
    def __init__(self, budget: float, emit: Callable[[dict], None] | None = None):
        self.budget = budget
        self.calls: list[dict] = []
        self.accounted = 0.0
        self.reserved = 0.0
        self.exhausted = False
        self.emit = emit or (lambda event: None)

    def begin(self, *, role, model, input_upper_bound, max_output, price_key=None):
        price = PRICES.get(price_key or model)
        if price is None:
            self.exhausted = True
            raise BudgetExceeded(f"No verified price entry for {model}; configure a known model before a paid run.")
        reserve = (input_upper_bound * max(price.input, price.cached, price.write_30m, price.write_12h) + max_output * price.output) / 1_000_000
        if self.accounted + self.reserved + reserve > self.budget:
            self.exhausted = True
            raise BudgetExceeded("Estimated budget remaining is insufficient for the next bounded model call.")
        self.reserved += reserve
        call = {"id": len(self.calls) + 1, "role": role, "model": model, "resolved_model": None,
                "attempt": 1, "retry_policy": "No automatic retries; graph-level recovery is counted separately", "processing": "standard",
                "status": "running", "usage": None, "estimated_usd": None,
                "pricing": asdict(price), "reservation_usd": reserve, "_started": time.perf_counter()}
        self.calls.append(call)
        return call

    def finish(self, call, *, usage=None, resolved=None, error=None):
        call["usage"] = usage
        call["resolved_model"] = resolved
        call["latency_ms"] = round((time.perf_counter() - call.pop("_started")) * 1000, 2)
        price = Price(**call["pricing"])
        cost = token_cost(usage, price)
        call["estimated_usd"] = cost
        call["status"] = "error" if error else "complete"
        if error:
            call["error_type"] = type(error).__name__
        self.reserved -= call["reservation_usd"]
        # Unknown usage remains visibly unknown; reserve its conservative
        # allowance in budget accounting instead of treating it as free.
        self.accounted += cost if cost is not None else call["reservation_usd"]
        self.emit({"type": "model_call", "call": call.copy(), "accounted_usd": self.accounted})


def api_usage(raw: dict | None) -> dict | None:
    if not raw or "input_tokens" not in raw or "output_tokens" not in raw:
        return None
    details = raw.get("input_tokens_details") or {}
    return {"input_tokens": raw["input_tokens"], "output_tokens": raw["output_tokens"],
            "cached_tokens": details.get("cached_tokens", 0),
            "cache_write_tokens": details.get("cache_write_tokens", 0),
            "cache_write_12h_tokens": details.get("cache_write_12h_tokens", 0), "raw": raw}


def llm_usage(response, provider):
    usage = response.usage_metadata
    if usage is None or usage.prompt_token_count is None or usage.candidates_token_count is None:
        return None
    # LiteLLM completion_tokens already includes OpenAI reasoning tokens;
    # Gemini reports thoughts separately from candidate tokens.
    output = usage.candidates_token_count + ((usage.thoughts_token_count or 0) if provider == "gemini" else 0)
    return {"input_tokens": usage.prompt_token_count, "output_tokens": output,
            "cached_tokens": usage.cached_content_token_count or 0,
            "cache_write_tokens": 0, "cache_write_12h_tokens": 0,
            "raw": usage.model_dump(mode="json", exclude_none=True)}


def chat_usage(raw):
    """Retain Chat Completions cache details that ADK's common usage omits."""
    if not raw or raw.get("prompt_tokens") is None or raw.get("completion_tokens") is None:
        return None
    details = raw.get("prompt_tokens_details") or {}
    result = api_usage({"input_tokens": raw["prompt_tokens"], "output_tokens": raw["completion_tokens"],
                        "input_tokens_details": details})
    result["raw"] = raw
    result["source"] = "provider_chat_completion"
    return result


def wilson(successes, count):
    if not count:
        return None
    z = 1.96
    p = successes / count
    denominator = 1 + z * z / count
    center = (p + z * z / (2 * count)) / denominator
    width = z * math.sqrt(p * (1 - p) / count + z * z / (4 * count * count)) / denominator
    return [max(0, center - width), min(1, center + width)]


def summarize(trials):
    groups = defaultdict(list)
    for trial in trials:
        groups[(trial["variant"], trial["evidence_mode"], trial.get("scope", "workflow"))].append(trial)
    result = []
    for (variant, evidence, scope), rows in groups.items():
        eligible = [row for row in rows if row["status"] not in {"environment_failure", "provider_failure", "cancelled", "budget_exhausted"}]
        successes = sum(bool(row.get("grade", {}).get("success")) for row in eligible)
        latency = sorted(row["latency_ms"] for row in eligible)
        known_cost = all(row.get("estimated_usd") is not None for row in rows)
        cost = sum(row["estimated_usd"] for row in rows) if known_cost else None
        result.append({"variant": variant, "evidence_mode": evidence, "scope": scope, "attempts": len(rows),
                       "graded_attempts": len(eligible), "successes": successes,
                       "success_rate": successes / len(eligible) if eligible else None,
                       "success_95ci": wilson(successes, len(eligible)),
                       "field_accuracy": statistics.mean(row.get("grade", {}).get("field_accuracy", 0) for row in eligible) if eligible else None,
                       "false_completions": sum(bool(row.get("claimed_complete") and not row.get("grade", {}).get("success")) for row in eligible),
                       "false_completion_rate": sum(bool(row.get("claimed_complete") and not row.get("grade", {}).get("success")) for row in eligible) / sum(bool(row.get("claimed_complete")) for row in eligible) if any(row.get("claimed_complete") for row in eligible) else None,
                       "environment_failures": sum(row["status"] == "environment_failure" for row in rows),
                       "provider_failures": sum(row["status"] == "provider_failure" for row in rows),
                       "mean_browser_actions": statistics.mean(row.get("action_attempts", 0) for row in eligible) if eligible else None,
                       "recovery_attempts": sum(row.get("recovery_attempts", 0) for row in rows),
                       "errors": sum(row["status"] not in {"complete", "blocked"} for row in rows),
                       "median_ms": statistics.median(latency) if latency else None,
                       "p95_ms": latency[max(0, math.ceil(.95 * len(latency)) - 1)] if latency else None,
                       "estimated_usd": cost, "cost_per_attempt_usd": cost / len(rows) if cost is not None else None,
                       "actor_estimated_usd": _role_cost(rows, "actor"), "verifier_estimated_usd": _role_cost(rows, "verifier"),
                       "cost_per_success_usd": cost / successes if cost is not None and successes else None})
    return result


def _role_cost(rows, role):
    calls = [call for row in rows for call in row.get("calls", []) if call["role"] == role]
    return sum(call["estimated_usd"] for call in calls) if all(call["estimated_usd"] is not None for call in calls) else None
