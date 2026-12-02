"""Default ADK Web entrypoint for the simplified comparison.

Set ``SIMPLE_DECISION_PROVIDER=jev|gemini|openai`` before starting ADK Web.
The custom explorer exposes the fixed provider variants as separate agents.
"""

from __future__ import annotations

import os

from .core import build_baseline_workflow, build_classifier_workflow


_provider = os.getenv("SIMPLE_DECISION_PROVIDER", "jev").strip().lower()
if _provider == "baseline":
    root_agent = build_baseline_workflow()
else:
    root_agent = build_classifier_workflow(_provider)  # type: ignore[arg-type]

