"""Offline contract tests; the demos themselves always call live providers."""

from __future__ import annotations

import pytest
from google.adk.labs.classifiers import BaseClassifier, BinaryAnswer, ClassifierResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .fixtures import DOCUMENT_BATCHES, EVIDENCE_PASSAGES, TRACE_FIXTURES
from .workflows import PATTERNS, build_workflow


class RecordingClassifier(BaseClassifier):
    model: str = "test-only"

    async def classify(self, *, input, questions):
        return ClassifierResponse(
            model_version="test-only",
            answers={name: BinaryAnswer(probability=0.9) for name in questions},
        )


class ClearTraceClassifier(RecordingClassifier):
    async def classify(self, *, input, questions):
        return ClassifierResponse(
            model_version="test-only",
            answers={name: BinaryAnswer(probability=0.05) for name in questions},
        )


@pytest.mark.parametrize("pattern", PATTERNS)
@pytest.mark.parametrize("provider", ("jev", "gemini", "openai"))
def test_all_provider_graphs_validate(pattern, provider):
    workflow = build_workflow(pattern, provider, classifier=RecordingClassifier())
    workflow.graph.validate_graph()
    assert workflow.name.endswith(provider)


def test_fixtures_are_bounded_and_identified():
    assert len(DOCUMENT_BATCHES) == 3
    assert len({item["id"] for group in DOCUMENT_BATCHES for item in group}) == 6
    assert len({item["id"] for item in EVIDENCE_PASSAGES}) == 4
    assert len({item["id"] for item in TRACE_FIXTURES}) == 4
    assert any(item["status"] == "archived" for item in EVIDENCE_PASSAGES)
    assert any(item["status"] == "untrusted" for item in EVIDENCE_PASSAGES)


@pytest.mark.asyncio
async def test_trace_clear_path_runs_through_real_adk_graph():
    workflow = build_workflow("trace_radar", "jev", classifier=ClearTraceClassifier())
    runner = Runner(
        app_name=workflow.name,
        agent=workflow,
        session_service=InMemorySessionService(),
        auto_create_session=True,
    )
    nodes = []
    try:
        async for event in runner.run_async(
            user_id="test-reviewer",
            session_id="test-clear-trace",
            new_message=types.Content(role="user", parts=[types.Part(text="review fixture")]),
        ):
            nodes.append(event.node_info.name if event.node_info else event.author)
    finally:
        await runner.close()
    assert "batched_atenxion_trace_evaluation" in nodes
    assert "recurring_defect_gate" in nodes
    assert "no_investigation_needed" in nodes
