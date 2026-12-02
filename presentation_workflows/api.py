"""Canvas metadata/graph endpoints for the presentation workflows.

Loading a graph calls graph_for(); executing it is a separate chat request
dispatched in custom_web_app/routes.py to service.run_problem().
"""

import os

from fastapi import APIRouter, Depends
from google.adk.cli.utils.graph_serialization import serialize_agent

from classifier_builder.api import local_only
from classifier_builder.core import ClassifierConfig, make_classifier
from custom_web_app.graph import agent_to_react_flow
from custom_web_app.showcase import alignment_status

from .catalog import (
    CAPABILITY_QUESTIONS,
    CASES,
    CUSTOMER_TONE_QUESTION,
    EXPECTED_JUDGMENTS,
    PATTERNS,
    REGRESSION_QUESTIONS,
    evidence_for,
)
from .config import ProblemConfig, default_config, worker_options
from .workflows import build_workflow

router = APIRouter(
    prefix="/api/problems", tags=["Problem-led presentation"], dependencies=[Depends(local_only)]
)


@router.get("/catalog")
async def catalog():
    # Populate workflow controls and human reference judgments, without inference.
    return {
        "patterns": {
            key: {
                **value,
                "agent_name": f"problem_{key}",
                "decision_questions": REGRESSION_QUESTIONS
                if key == "regression"
                else CAPABILITY_QUESTIONS
                if key == "capability_dispatch"
                else [],
                "default_config": default_config(key).model_dump(mode="json"),
                "cases": [
                    {
                        "id": case_id,
                        "label": case["label"],
                        "evidence": evidence_for(key, case_id),
                        "expected_judgment": EXPECTED_JUDGMENTS[key][case_id],
                    }
                    for case_id, case in CASES[key].items()
                ],
            }
            for key, value in PATTERNS.items()
        },
        "default_config": default_config().model_dump(mode="json"),
        "worker_setting": "Agent worker",
        "worker_model": default_config().worker_model,
        "worker_options": [
            {
                "id": model,
                "provider": "openai" if model.startswith("openai/") else "gemini",
                "credentials_present": bool(os.getenv("OPENAI_API_KEY"))
                if model.startswith("openai/")
                else bool(
                    os.getenv("GOOGLE_API_KEY")
                    or os.getenv("GEMINI_API_KEY")
                    or os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").lower() == "true"
                ),
            }
            for model in worker_options()
        ],
        "alignment": alignment_status(),
        "notice": "Fixed synthetic business evidence; live provider inference. No production bank/retriever/cache is connected. No cost or accuracy advantage is assumed.",
    }


def graph_for(config: ProblemConfig):
    # Build and serialize the actual ADK graph into canvas nodes/edges.
    # This displays the graph; it does not run its Agents or classifiers.
    name = f"problem_{config.pattern}"
    graph = agent_to_react_flow(
        serialize_agent(build_workflow(config, make_classifier(config.classifier_config()))), name
    )
    graph["problemConfig"] = config.model_dump(mode="json")
    # Workflows 8, 9 and 11 call classify() inside FunctionNodes. Attach question
    # metadata so their drawers can expose what happens inside those functions.
    if config.pattern == "regression":
        call_node = "batch_three_independent_trace_questions"
        questions = [{**question, "type": "Choice"} for question in REGRESSION_QUESTIONS]
        input_summary = "The upstream serialized recorded-run trace: tool calls/results and the recorded Agent reply."
        output_keys = ["trace_judgments"]
        next_step = "combine_named_audit_answers reads the three named judgments and computes the explicit attention route."
    elif config.pattern == "customer_tone_score":
        call_node = "score_customer_frustration_and_route"
        questions = [CUSTOMER_TONE_QUESTION]
        input_summary = (
            "The upstream read_synthetic_case output containing the customer message to evaluate."
        )
        output_keys = ["customer_tone_assessment", "presentation_work"]
        next_step = "This FunctionNode maps the typed Score level to a named tone route; native Workflow edges select the response Agent."
    elif config.pattern == "capability_dispatch":
        call_node = "classify_capability_and_typed_arguments"
        questions = [{**question, "type": "Choice"} for question in CAPABILITY_QUESTIONS]
        input_summary = "The upstream request plus allow-listed capability/argument values and the read-only safety boundary."
        output_keys = ["capability_decisions"]
        next_step = "validate_capability_and_argument_schema checks the named answers and emits a route for native Workflow edges."
    else:
        call_node = None
        questions = []
        input_summary = ""
        output_keys = []
        next_step = ""
    classifier_call = (
        {
            "method": "BaseClassifier.classify()",
            "provider": config.provider,
            "model": config.model or config.classifier_config().model,
            "inputSummary": input_summary,
            "outputStateKeys": output_keys,
            "nextStep": next_step,
            "questions": questions,
        }
        if call_node
        else None
    )
    for node in graph["nodes"]:
        details = node["data"].get("details", {})
        node_name = details.get("name") or node["id"].split(":")[-1]
        node["data"]["displayLabel"] = node_name.replace("_", " ")
        if call_node == node_name and classifier_call is not None:
            node["data"]["classifierCall"] = classifier_call
        if node["data"].get("nodeType") == "classifier":
            # Native ClassifierNodes already serialize their one question.
            # Hydrate provider/settings fields for the classifier inspection drawer.
            native = ClassifierConfig(
                **{
                    **config.classifier_config().model_dump(mode="json"),
                    "name": node_name,
                    "question": details["question"],
                    "answer_key": details.get("answer_key"),
                    "threshold": details.get("threshold")
                    if details["question"]["type"] == "binary"
                    else None,
                }
            )
            node["data"]["classifierConfig"] = native.model_dump(mode="json")
    # The detached Workflow wrapper is metadata, not an executable graph step.
    connected = {edge[end] for edge in graph["edges"] for end in ("source", "target")}
    graph["nodes"] = [node for node in graph["nodes"] if node["id"] in connected]
    return graph


@router.post("/graph")
async def compile_graph(config: ProblemConfig):
    return graph_for(config)
