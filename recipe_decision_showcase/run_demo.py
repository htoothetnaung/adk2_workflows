"""Run one live ADK 2.14 recipe-inspired workflow and print its node trace."""

from __future__ import annotations

import argparse
import asyncio
import json
import uuid
from typing import Any

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .providers import PROVIDERS
from .workflows import PATTERNS, build_workflow


def _safe(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {str(key): _safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe(item) for item in value]
    return value


async def run_once(pattern: str, provider: str) -> dict[str, Any]:
    workflow = build_workflow(pattern, provider)
    runner = Runner(
        app_name=workflow.name,
        agent=workflow,
        session_service=InMemorySessionService(),
        auto_create_session=True,
    )
    trace = []
    try:
        async for event in runner.run_async(
            user_id="atenxion-recipe-reviewer",
            session_id=str(uuid.uuid4()),
            new_message=types.Content(
                role="user",
                parts=[types.Part(text=f"Run the synthetic {pattern} review fixture.")],
            ),
        ):
            trace.append(
                {
                    "node": event.node_info.name if event.node_info else event.author,
                    "route": event.actions.route if event.actions else None,
                    "output": _safe(event.output),
                    "error": event.error_message,
                }
            )
    finally:
        await runner.close()
    return {"pattern": pattern, "provider": provider, "synthetic_fixture": True, "trace": trace}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pattern", choices=PATTERNS, required=True)
    parser.add_argument("--provider", choices=PROVIDERS, required=True)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run_once(args.pattern, args.provider)), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
