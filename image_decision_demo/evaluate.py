"""Explicit live image smoke tests. No runtime test doubles or fixture-route lookup.

uv run python -m image_decision_demo.evaluate --providers openai gemini
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json

from fastapi import HTTPException

from classifier_builder.api import NodeTest, test_node
from classifier_builder.core import ClassifierConfig

from .fixtures import FIXTURES, png_fixture
from .media import ImageUpload
from .workflow import QUESTION, run_image_chain, safe_provider_error

EXPECTED = {"invoice": "extract", "blurred": "request_reupload", "other": "manual_review"}
REQUEST = "Review the attached image evidence. Extract invoice fields only when reliably readable."


async def evaluate(args):
    for provider in args.providers:
        model = {"openai": "gpt-6-luna", "gemini": args.gemini_model}[provider]
        config = ClassifierConfig(
            name="visual_document_gate",
            provider=provider,
            model=model,
            question=QUESTION,
            answer_key="image_gate_answer",
            timeout_seconds=45,
        )
        for fixture in args.fixtures:
            upload = ImageUpload(
                mime_type="image/png", data_base64=base64.b64encode(png_fixture(fixture)).decode()
            )
            row = {
                "provider": provider,
                "model": model,
                "fixture": fixture,
                "mode": "full_chain" if args.full_chain else "native_node",
                "expected_route": EXPECTED[fixture],
            }
            try:
                if args.full_chain:
                    result = await run_image_chain(config, [upload], REQUEST)
                    row.update(
                        status=result["status"],
                        route=(result.get("imageResult") or {}).get("route"),
                        latency_ms=result["latencyMs"],
                        extraction=(result.get("imageResult") or {}).get("extraction"),
                        errors=result["errors"],
                        nodes=[item["node"] for item in result["trace"]],
                    )
                else:
                    result = await test_node(
                        NodeTest(config=config, input=REQUEST, images=[upload])
                    )
                    row.update(
                        status="complete",
                        route=result["route"],
                        latency_ms=result["latencyMs"],
                        answers=result["answers"],
                    )
                row["matches_fixture_expectation"] = (
                    row["route"] == row["expected_route"] if row["status"] == "complete" else None
                )
            except Exception as exc:
                row.update(
                    status="error",
                    error=exc.detail
                    if isinstance(exc, HTTPException)
                    else safe_provider_error(exc),
                    matches_fixture_expectation=None,
                )
            print(json.dumps(row), flush=True)


def main():
    parser = argparse.ArgumentParser(
        description="Runs real billable image requests. Fixture expectations are evaluation-only, never model hints."
    )
    parser.add_argument("--providers", nargs="+", choices=["openai", "gemini"], default=["openai"])
    parser.add_argument("--fixtures", nargs="+", choices=list(FIXTURES), default=list(FIXTURES))
    parser.add_argument("--gemini-model", default="gemini-2.5-flash")
    parser.add_argument(
        "--full-chain",
        action="store_true",
        help="Also run the real server-configured vision Agent after the gate",
    )
    args = parser.parse_args()
    asyncio.run(evaluate(args))


if __name__ == "__main__":
    main()
