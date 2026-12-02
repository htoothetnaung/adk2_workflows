import os

from fastapi import APIRouter, Depends
from google.adk.cli.utils.graph_serialization import serialize_agent

from classifier_builder.api import local_only
from custom_web_app.graph import agent_to_react_flow

from .config import FIELD_LABELS, VerificationConfig
from .workflow import build_workflow, field_questions, worker_model_name

router = APIRouter(
    prefix="/api/image-field-verification",
    tags=["Image field verification"],
    dependencies=[Depends(local_only)],
)


@router.get("/settings")
async def settings():
    return {
        "default_config": VerificationConfig().model_dump(mode="json"),
        "worker_model": worker_model_name(),
        "fields": FIELD_LABELS,
        "questions": {
            key: value.model_dump(mode="json") for key, value in field_questions().items()
        },
        "credentials": {
            "openai": bool(os.getenv("OPENAI_API_KEY")),
            "gemini": bool(
                os.getenv("GOOGLE_API_KEY")
                or os.getenv("GEMINI_API_KEY")
                or os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").lower() == "true"
            ),
        },
    }


def graph_for(config: VerificationConfig):
    graph = agent_to_react_flow(serialize_agent(build_workflow(config)), "image_field_verification")
    graph["fieldVerificationConfig"] = config.model_dump(mode="json")
    classifier_call = {
        "method": "BaseClassifier.classify()",
        "provider": config.provider,
        "model": config.model,
        "inputSummary": "The previous join_saved_image_and_candidate_fields output: the original uploaded image pixels plus the candidate invoice fields as JSON.",
        "outputStateKeys": ["image_field_judgments"],
        "nextStep": "require_supported_values_for_every_field reviews all three typed judgments and routes to supported output or field review.",
        "questions": [
            {"name": key, "type": "Choice", **question.model_dump(mode="json")}
            for key, question in field_questions().items()
        ],
    }
    labels = {
        "__START__": "Start",
        "read_original_invoice_image": "Read invoice image",
        "extract_candidate_invoice_fields": "Extract candidate fields",
        "read_supplied_candidate_fields": "Read supplied fields",
        "join_saved_image_and_candidate_fields": "Combine image + fields",
        "batch_verify_three_image_fields": f"Verify 3 fields · {config.provider}",
        "require_supported_values_for_every_field": "Do all fields pass?",
        "show_supported_fields": "Show supported fields",
        "show_fields_needing_review": "Show fields needing review",
    }
    connected = {edge[end] for edge in graph["edges"] for end in ("source", "target")}
    graph["nodes"] = [node for node in graph["nodes"] if node["id"] in connected]
    for node in graph["nodes"]:
        name = node["data"].get("details", {}).get("name") or node["id"].split(":")[-1]
        node["data"]["displayLabel"] = labels.get(name, name.replace("_", " "))
        if name == "batch_verify_three_image_fields":
            node["data"]["classifierCall"] = classifier_call
    return graph


@router.post("/graph")
async def graph(config: VerificationConfig):
    return graph_for(config)
