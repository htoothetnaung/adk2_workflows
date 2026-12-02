"""Offline contracts run real ADK graphs. Test doubles are not runtime providers."""

import base64
import io
import json
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from google.adk.integrations.typesafe import TypesafeClassifier
from google.adk.labs.classifiers import (
    BaseClassifier,
    ChoiceAnswer,
    ClassifierResponse,
    LlmClassifier,
)
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from PIL import Image

import classifier_builder.api as classifier_api
import custom_web_app.routes as canvas_routes
from classifier_builder.api import router as classifier_router
from classifier_builder.core import ClassifierConfig, build_chain
from decision_provider_chain.decision_provider_chain.providers import (
    create_openai_classifier,
)

from .api import router
from .classifiers import make_image_classifier
from .fixtures import png_fixture
from .media import (
    ImageUpload,
    content_with_images,
    image_parts,
    validate_image,
)
from .workflow import (
    QUESTION,
    build_image_chain,
    default_config,
    run_image_chain,
    safe_provider_error,
    worker_model,
    worker_model_name,
)


def upload(kind="invoice"):
    return ImageUpload(
        name="not-a-model-hint.png",
        mime_type="image/png",
        data_base64=base64.b64encode(png_fixture(kind)).decode(),
    )


def test_image_worker_is_pinned_to_gpt6_even_with_stale_environment_overrides(monkeypatch):
    monkeypatch.setenv("IMAGE_DEMO_AGENT_MODEL", "openai/gpt-4.1-mini")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5.6-luna")
    assert worker_model_name() == "openai/gpt-6-luna"


def test_image_worker_ignores_non_openai_worker_override(monkeypatch):
    monkeypatch.setenv("IMAGE_DEMO_AGENT_MODEL", "gemini-2.5-flash")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5.6-luna")
    assert worker_model_name() == "openai/gpt-6-luna"


@pytest.mark.parametrize("kind", ["invoice", "blurred", "other"])
def test_fixture_and_upload_validation(kind):
    part = validate_image(upload(kind))
    assert part.inline_data.mime_type == "image/png"
    assert Image.open(io.BytesIO(part.inline_data.data)).size == (800, 1000)


@pytest.mark.parametrize(
    "data,mime",
    [
        ("abcd", "image/png"),
        ("!!!!", "image/png"),
        (base64.b64encode(b"not an image").decode(), "image/jpeg"),
    ],
)
def test_invalid_bytes_rejected(data, mime):
    with pytest.raises(ValueError):
        validate_image(ImageUpload(mime_type=mime, data_base64=data))


def test_wrong_mime_oversized_dimensions_and_too_many_images():
    with pytest.raises(ValueError):
        validate_image(upload().model_copy(update={"mime_type": "image/jpeg"}))
    buffer = io.BytesIO()
    Image.new("RGB", (4097, 2)).save(buffer, format="PNG")
    with pytest.raises(ValueError, match="4096"):
        validate_image(
            ImageUpload(
                mime_type="image/png", data_base64=base64.b64encode(buffer.getvalue()).decode()
            )
        )
    with pytest.raises(ValueError, match="two"):
        image_parts([upload(), upload(), upload()])


def test_pixels_not_filename_or_expected_result_in_model_input():
    content = content_with_images("Inspect the document", image_parts([upload()]))
    texts = " ".join(part.text or "" for part in content.parts)
    assert "not-a-model-hint" not in texts
    assert "123.45" not in texts  # Ground truth lives only in the image pixels.
    assert any(part.inline_data for part in content.parts)


@pytest.mark.asyncio
async def test_native_jev_adapter_and_demo_policy_reject_images():
    content = content_with_images("Inspect", image_parts([upload()]))
    with pytest.raises(ValueError, match="text and JSON"):
        await TypesafeClassifier(api_key="test-only").classify(
            input=content, questions={"route": QUESTION}
        )
    config = ClassifierConfig()
    for candidate in (config, config.model_copy(update={"experimental_images": True})):
        with pytest.raises(ValueError, match="Jev images are disabled"):
            make_image_classifier(candidate)
    with pytest.raises(ValueError, match="Experimental Jev images are disabled"):
        ClassifierConfig(experimental_images=True)


class RecordingImageClassifier(BaseClassifier):
    model: str = "offline-image-only"
    route: str = "extract"
    seen: Any = None

    async def classify(self, *, input, questions):
        self.seen = input
        assert isinstance(input, types.Content)
        assert any(part.inline_data for part in input.parts)
        return ClassifierResponse(
            model_version=self.model,
            answers={
                "route": ChoiceAnswer(
                    choice=self.route,
                    probabilities={
                        label: float(label == self.route) for label in questions["route"].criteria
                    },
                )
            },
        )


class ImageWorkerModel(BaseLlm):
    model: str = "gemini-offline-image-worker"
    calls: int = 0
    incomplete: bool = False

    async def generate_content_async(self, llm_request, stream=False):
        self.calls += 1
        assert any(
            part.inline_data for content in llm_request.contents for part in content.parts or []
        )
        if llm_request.config.response_schema or llm_request.config.response_json_schema:
            text = json.dumps(
                {
                    "invoice_number": "INV-DEMO-104",
                    "total_amount": None if self.incomplete else "123.45",
                    "currency": "SGD",
                    "evidence_note": "Visible document evidence",
                }
            )
        else:
            text = "Please provide a clearer and complete invoice image for review."
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))


@pytest.mark.parametrize("route", ["extract", "request_reupload", "manual_review"])
@pytest.mark.asyncio
async def test_original_image_reaches_classifier_and_correct_agent(route):
    classifier = RecordingImageClassifier(route=route)
    model = ImageWorkerModel()
    result = await run_image_chain(
        default_config(),
        [upload()],
        "Inspect this invoice",
        classifier=classifier,
        agent_model=model,
    )
    assert result["imageResult"]["route"] == route
    assert model.calls == 1
    nodes = [step["node"] for step in result["trace"]]
    expected = {
        "extract": "invoice_extraction_agent",
        "request_reupload": "document_reupload_agent",
        "manual_review": "document_review_agent",
    }[route]
    assert expected in nodes
    assert (
        sum(
            node in nodes
            for node in (
                "invoice_extraction_agent",
                "document_reupload_agent",
                "document_review_agent",
            )
        )
        == 1
    )
    serialized = json.dumps(result)
    assert upload().data_base64 not in serialized
    assert '"data": "[omitted]"' in serialized
    assert "not-a-model-hint" not in serialized


@pytest.mark.asyncio
async def test_missing_extracted_field_is_not_auto_accepted():
    result = await run_image_chain(
        default_config(),
        [upload()],
        "Inspect",
        classifier=RecordingImageClassifier(),
        agent_model=ImageWorkerModel(incomplete=True),
    )
    assert result["imageResult"]["review_required"] is True


@pytest.mark.asyncio
async def test_worker_error_preserves_gate_answer_without_raw_error_data():
    class FailingWorker(BaseLlm):
        model: str = "gemini-test-only"

        async def generate_content_async(self, llm_request, stream=False):
            raise RuntimeError(
                "User location is not supported for the API use. PRIVATE_PROVIDER_BODY"
            )
            yield  # async generator contract

    result = await run_image_chain(
        default_config(),
        [upload()],
        "Inspect",
        classifier=RecordingImageClassifier(),
        agent_model=FailingWorker(),
    )
    assert result["status"] == "error"
    assert result["decisions"][0]["route"] == "extract"
    assert "location is not supported" in result["answer"]
    assert "PRIVATE_PROVIDER_BODY" not in json.dumps(result)
    assert upload().data_base64 not in json.dumps(result)


def test_explicit_server_worker_model_and_safe_error_messages(monkeypatch):
    monkeypatch.setenv("IMAGE_DEMO_AGENT_MODEL", "openai/gpt-4.1-mini")
    assert worker_model().model == "openai/gpt-6-luna"
    monkeypatch.setenv("IMAGE_DEMO_AGENT_MODEL", "arbitrary-provider/model")
    assert worker_model().model == "openai/gpt-6-luna"
    assert "timed out" in safe_provider_error(TimeoutError())
    assert "SECRET" not in safe_provider_error(RuntimeError("SECRET"))


@pytest.mark.asyncio
async def test_gemini_native_classifier_preserves_image_parts():
    class ClassifierModel(BaseLlm):
        model: str = "gemini-offline-classifier"

        async def generate_content_async(self, llm_request, stream=False):
            assert any(
                part.inline_data for content in llm_request.contents for part in content.parts or []
            )
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            text=json.dumps(
                                {"route": {"extract": 1, "request_reupload": 0, "manual_review": 0}}
                            )
                        )
                    ],
                )
            )

    response = await LlmClassifier(model=ClassifierModel()).classify(
        input=content_with_images("Inspect", image_parts([upload()])), questions={"route": QUESTION}
    )
    assert response.answers["route"].choice == "extract"


@pytest.mark.asyncio
async def test_image_routes_reject_jev_before_provider_calls(monkeypatch):
    def must_not_call(*args, **kwargs):
        pytest.fail("Rejected Jev images must not reach a provider factory")

    monkeypatch.setattr(classifier_api, "make_image_classifier", must_not_call)
    app = FastAPI()
    app.include_router(classifier_router)
    app.include_router(router)
    app.include_router(canvas_routes.router)
    config = ClassifierConfig().model_dump(mode="json")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)), base_url="http://localhost"
    ) as client:
        body = {"config": config, "input": "Inspect", "images": [upload().model_dump()]}
        response = await client.post("/api/classifiers/test", json=body)
        assert response.status_code == 422
        assert "Jev images are disabled" in response.text
        response = await client.post("/api/image-workflows/graph", json=config)
        assert response.status_code == 422
        response = await client.post(
            "/api/agents/image_intake/chat",
            json={"message": "Inspect", "images": body["images"], "classifier_config": config},
        )
        assert response.status_code == 422
        assert "Jev images are disabled" in response.text
        body["config"]["experimental_images"] = True
        assert (await client.post("/api/classifiers/test", json=body)).status_code == 422
        catalog = (await client.get("/api/classifiers/providers")).json()["providers"]
        assert {item["id"]: item["supports_images"] for item in catalog} == {
            "jev": False,
            "openai": True,
            "gemini": True,
        }


@pytest.mark.asyncio
async def test_image_workflow_rejects_jev_even_with_injected_classifier():
    config = ClassifierConfig()
    with pytest.raises(ValueError, match="Jev images are disabled"):
        build_image_chain(config, classifier=RecordingImageClassifier())
    with pytest.raises(ValueError, match="Jev images are disabled"):
        await run_image_chain(
            config,
            [upload()],
            "Inspect",
            classifier=RecordingImageClassifier(),
            agent_model=ImageWorkerModel(),
        )


def test_native_node_scaffold_rejects_jev_image_parts():
    with pytest.raises(ValueError, match="Jev images are disabled"):
        build_chain(
            ClassifierConfig(),
            image_parts=image_parts([upload()]),
            classifier=RecordingImageClassifier(),
        )


@pytest.mark.parametrize(
    "provider,model", [("openai", "gpt-6-luna"), ("gemini", "gemini-2.5-flash")]
)
def test_image_factory_accepts_supported_providers(provider, model):
    assert make_image_classifier(ClassifierConfig(provider=provider, model=model)).model == model


@pytest.mark.asyncio
async def test_openai_adapter_transports_actual_image_bytes():
    seen = {}

    def upstream(request):
        seen.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "model": "gpt-6-luna",
                "answers": [
                    {
                        "name": "route",
                        "type": "choice",
                        "choice": "extract",
                        "probabilities": [
                            {"value": label, "probability": float(label == "extract")}
                            for label in QUESTION.criteria
                        ],
                        "confidence": 1,
                    }
                ],
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(upstream), base_url="https://api.openai.com/v1/"
    ) as client:
        classifier = create_openai_classifier(api_key="test-only", http_client=client, images=True)
        response = await classifier.classify(
            input=content_with_images("Inspect", image_parts([upload()])),
            questions={"route": QUESTION},
        )
    image_part = next(
        part
        for message in seen["input"]
        for part in message["content"]
        if part["type"] == "input_image"
    )
    assert base64.b64decode(image_part["image_url"].split(",")[1]).startswith(b"\x89PNG")
    assert response.answers["route"].choice == "extract"


@pytest.mark.asyncio
async def test_image_api_validation_and_no_pixels_in_trace(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    monkeypatch.setattr(
        classifier_api, "make_image_classifier", lambda config: RecordingImageClassifier()
    )
    app = FastAPI()
    app.include_router(classifier_router)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)), base_url="http://localhost"
    ) as client:
        body = {
            "config": default_config().model_dump(mode="json"),
            "input": "Inspect",
            "images": [upload().model_dump()],
        }
        response = await client.post("/api/classifiers/test", json=body)
        assert response.status_code == 200, response.text
        assert response.json()["route"] == "extract"
        assert upload().data_base64 not in response.text
        body["images"][0]["data_base64"] = "abcd"
        assert (await client.post("/api/classifiers/test", json=body)).status_code == 422


@pytest.mark.asyncio
async def test_image_graph_settings_and_local_only_contract(monkeypatch):
    monkeypatch.setenv("IMAGE_DEMO_AGENT_MODEL", "openai/gpt-4.1-mini")
    app = FastAPI()
    app.include_router(router)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)), base_url="http://localhost"
    ) as client:
        assert (await client.get("/api/image-workflows/settings")).json()[
            "worker_model"
        ] == "openai/gpt-6-luna"
        config = default_config().model_dump(mode="json")
        response = await client.post("/api/image-workflows/graph", json=config)
        assert response.status_code == 200, response.text
        classifier = next(
            node for node in response.json()["nodes"] if node["data"]["nodeType"] == "classifier"
        )
        assert classifier["data"]["classifierConfig"] == config
        assert len(response.json()["edges"]) == 8
        assert "api_key" not in response.text.lower()
        config["question"]["criteria"] = {"yes": "yes", "no": "no"}
        assert (await client.post("/api/image-workflows/graph", json=config)).status_code == 422
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("203.0.113.1", 1)),
        base_url="http://localhost",
    ) as client:
        assert (await client.get("/api/image-workflows/fixtures")).status_code == 403
