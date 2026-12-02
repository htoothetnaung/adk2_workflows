"""Exercise actual ADK Runner/Workflow routing; test doubles never ship as providers."""

import base64
import json
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from google.adk.labs.classifiers import BaseClassifier, ChoiceAnswer, ClassifierResponse
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import ValidationError

import image_field_verification.service as verification_service
from custom_web_app.routes import router as canvas_router
from image_decision_demo.fixtures import png_fixture
from image_decision_demo.media import ImageUpload, image_parts

from .api import router
from .config import InvoiceFields, VerificationConfig
from .service import run_verification

VALUES = {"invoice_number": "INV-DEMO-104", "total_amount": "123.45", "currency": "SGD"}


def upload():
    return ImageUpload(
        mime_type="image/png",
        data_base64=base64.b64encode(png_fixture("invoice")).decode(),
        name="filename-is-not-evidence.png",
    )


class RecordingVerifier(BaseClassifier):
    model: str = "test-verifier"
    statuses: dict[str, str] = {}
    probability: float = 0.99
    calls: int = 0
    seen: Any = None
    fail: bool = False

    async def classify(self, *, input, questions):
        self.calls += 1
        self.seen = input
        assert isinstance(input, types.Content)
        assert any(part.inline_data for part in input.parts)
        assert set(questions) == set(VALUES)
        if self.fail:
            raise RuntimeError("private-provider-body-secret")
        return ClassifierResponse(
            model_version="test-resolved-version",
            answers={
                key: ChoiceAnswer(
                    choice=self.statuses.get(key, "supported"),
                    probabilities={
                        label: self.probability
                        if label == self.statuses.get(key, "supported")
                        else (1 - self.probability) / (len(question.criteria) - 1)
                        for label in question.criteria
                    },
                )
                for key, question in questions.items()
            },
        )


class Extractor(BaseLlm):
    model: str = "test-vision-worker"
    values: dict[str, str | None] = VALUES
    calls: int = 0

    async def generate_content_async(self, llm_request, stream=False):
        self.calls += 1
        assert any(
            part.inline_data for content in llm_request.contents for part in content.parts or []
        )
        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part(text=json.dumps(self.values))])
        )


@pytest.mark.asyncio
async def test_agent_fields_original_image_and_one_batched_call_reach_verifier():
    classifier, extractor = RecordingVerifier(), Extractor()
    result = await run_verification(
        VerificationConfig(),
        [upload()],
        "Read and verify",
        classifier=classifier,
        agent_model=extractor,
    )
    assert result["status"] == "complete", result
    report = result["fieldVerificationResult"]["result"]
    assert report["route"] == "supported" and report["candidate"] == VALUES
    assert report["review_fields"] == []
    assert classifier.calls == extractor.calls == 1
    assert [part.inline_data.data for part in classifier.seen.parts if part.inline_data] == [
        image_parts([upload()])[0].inline_data.data
    ]
    candidate_input = json.loads(classifier.seen.parts[0].text)
    assert candidate_input == {"candidate_fields": VALUES}
    serialized = json.dumps(result)
    assert "filename-is-not-evidence" not in serialized
    assert upload().data_base64 not in serialized
    nodes = [event["node"] for event in result["trace"]]
    assert "extract_candidate_invoice_fields" in nodes
    assert "show_supported_fields" in nodes and "show_fields_needing_review" not in nodes
    assert (
        next(
            event
            for event in result["trace"]
            if event["node"] == "require_supported_values_for_every_field"
        )["route"]
        == "supported"
    )


@pytest.mark.parametrize(
    "status,probability", [("mismatch", 0.99), ("unreadable", 0.99), ("supported", 0.6)]
)
@pytest.mark.asyncio
async def test_supplied_candidate_skips_agent_and_native_edge_routes_field_review(
    status, probability
):
    classifier, extractor = (
        RecordingVerifier(statuses={"total_amount": status}, probability=probability),
        Extractor(),
    )
    fields = {**VALUES, "total_amount": "999.99"}
    config = VerificationConfig(
        candidate_source="supplied", supplied_fields=InvoiceFields(**fields)
    )
    result = await run_verification(
        config,
        [upload()],
        "Verify the supplied fields",
        classifier=classifier,
        agent_model=extractor,
    )
    assert result["status"] == "complete", result
    report = result["fieldVerificationResult"]["result"]
    assert report["route"] == "review" and "total_amount" in report["review_fields"]
    assert (
        report["candidate"]["total_amount"] == "999.99"
    )  # Never silently correct an extractor's value.
    assert extractor.calls == 0 and classifier.calls == 1
    nodes = [event["node"] for event in result["trace"]]
    assert (
        "read_supplied_candidate_fields" in nodes
        and "extract_candidate_invoice_fields" not in nodes
    )
    assert "show_fields_needing_review" in nodes and "show_supported_fields" not in nodes


@pytest.mark.asyncio
async def test_missing_value_cannot_pass_even_if_classifier_erroneously_says_supported():
    config = VerificationConfig(
        candidate_source="supplied",
        supplied_fields=InvoiceFields(**{**VALUES, "total_amount": None}),
    )
    result = await run_verification(config, [upload()], "Verify", classifier=RecordingVerifier())
    report = result["fieldVerificationResult"]["result"]
    assert report["route"] == "review" and report["review_fields"] == ["total_amount"]


@pytest.mark.asyncio
async def test_provider_failure_has_no_pass_result_or_raw_provider_body():
    result = await run_verification(
        VerificationConfig(candidate_source="supplied"),
        [upload()],
        "Verify",
        classifier=RecordingVerifier(fail=True),
    )
    assert result["status"] == "error" and result["fieldVerificationResult"]["result"] is None
    assert "private-provider-body-secret" not in json.dumps(result)
    assert not any(event["node"] == "show_supported_fields" for event in result["trace"])


@pytest.mark.asyncio
async def test_upload_required_before_inference():
    classifier = RecordingVerifier()
    with pytest.raises(ValueError, match="Attach an invoice"):
        await run_verification(VerificationConfig(), [], "Verify", classifier=classifier)
    assert classifier.calls == 0


@pytest.mark.asyncio
async def test_settings_and_graph_describe_actual_agent_vs_supplied_topology():
    app = FastAPI()
    app.include_router(router)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
    ) as client:
        settings = await client.get("/api/image-field-verification/settings")
        assert settings.status_code == 200
        assert len(settings.json()["questions"]) == 3
        graphs = []
        for source in ("agent", "supplied"):
            response = await client.post(
                "/api/image-field-verification/graph",
                json=VerificationConfig(candidate_source=source).model_dump(mode="json"),
            )
            assert response.status_code == 200, response.text
            graphs.append(response.json())
        assert any(node["data"]["nodeType"] == "agent" for node in graphs[0]["nodes"])
        assert not any(node["data"]["nodeType"] == "agent" for node in graphs[1]["nodes"])
        assert graphs[0]["agentName"] == "image_field_verification"
        verifier = next(node for node in graphs[0]["nodes"] if node["data"].get("classifierCall"))
        call = verifier["data"]["classifierCall"]
        assert call["method"] == "BaseClassifier.classify()"
        assert [question["name"] for question in call["questions"]] == [
            "invoice_number",
            "total_amount",
            "currency",
        ]
        assert call["outputStateKeys"] == ["image_field_judgments"]
        assert {edge["label"] for edge in graphs[0]["edges"] if edge.get("label")} == {
            "supported",
            "review",
        }
        bad = await client.post(
            "/api/image-field-verification/graph", json={"provider": "jev", "model": "jev-latest"}
        )
        assert bad.status_code == 422


def test_invalid_models_and_unknown_payload_fields_are_rejected():
    for fields in (
        {"provider": "openai", "model": "other-chat-model"},
        {"provider": "gemini", "model": "gpt-6-luna"},
        {"api_key": "never-from-browser"},
    ):
        with pytest.raises(ValidationError):
            VerificationConfig(**fields)


@pytest.mark.asyncio
async def test_canvas_chat_and_graph_routes_use_new_configuration(monkeypatch):
    seen = []

    async def run(config, uploads, message):
        seen.append((config, uploads, message))
        return {"status": "complete", "answer": "checked"}

    monkeypatch.setattr(verification_service, "run_verification", run)
    app = FastAPI()
    app.include_router(canvas_router)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
    ) as client:
        graph = await client.get("/api/agents/image_field_verification/graph")
        assert graph.status_code == 200, graph.text
        response = await client.post(
            "/api/agents/image_field_verification/chat",
            json={
                "message": "Verify",
                "field_verification_config": VerificationConfig(
                    candidate_source="supplied"
                ).model_dump(),
                "images": [upload().model_dump()],
            },
        )
        assert response.status_code == 200 and seen[0][0].candidate_source == "supplied"
        assert len(seen[0][1]) == 1
        misplaced = await client.post(
            "/api/agents/image_intake/chat",
            json={
                "message": "Verify",
                "field_verification_config": VerificationConfig().model_dump(),
            },
        )
        assert misplaced.status_code == 422
