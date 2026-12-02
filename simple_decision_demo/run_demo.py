"""Run the simplified live provider comparison from the repository root."""

from __future__ import annotations

import argparse
import asyncio
import json
import uuid
from typing import Any

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .core import build_baseline_workflow, build_classifier_workflow


def _json_safe(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


async def run_once(*, workflow: str, provider: str, message: str) -> dict[str, Any]:
    agent = (
        build_baseline_workflow()
        if workflow == "baseline"
        else build_classifier_workflow(provider)  # type: ignore[arg-type]
    )
    runner = Runner(
        app_name=agent.name,
        agent=agent,
        session_service=InMemorySessionService(),
        auto_create_session=True,
    )
    trace: list[dict[str, Any]] = []
    try:
        async for event in runner.run_async(
            user_id="simple-demo-user",
            session_id=str(uuid.uuid4()),
            new_message=types.Content(role="user", parts=[types.Part(text=message)]),
        ):
            trace.append({
                "node": event.node_info.name if event.node_info else event.author,
                "route": event.actions.route if event.actions else None,
                "output": _json_safe(event.output),
                "error": event.error_message,
            })
    finally:
        await runner.close()
    return {
        "workflow": workflow,
        "provider": None if workflow == "baseline" else provider,
        "trace": trace,
    }


async def main_async(args: argparse.Namespace) -> int:
    result = await run_once(workflow=args.workflow, provider=args.provider, message=args.message)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow", choices=("classifier", "baseline"), default="classifier")
    parser.add_argument("--provider", choices=("jev", "gemini", "openai"), default="jev")
    parser.add_argument(
        "--message",
        default="I was charged twice for my subscription and need a refund.",
    )
    return asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
