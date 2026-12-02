"""Audience-facing descriptions; never changes executable node names or routes."""
from __future__ import annotations

from importlib.metadata import version
from pathlib import Path
import os
import re
import tomllib

PROJECT = Path(__file__).resolve().parent.parent
STORIES = {
    "simple_router_baseline": {
        "title": "1 · Existing approach: an Agent chooses the specialist",
        "input": "Customer asks: 'Please investigate the duplicate charge on my card.'",
        "decision": "Intent Router Agent reads its instructions and chooses one bank specialist for handoff.",
        "work": "That specialist explains the next useful step. No real account or payment is accessed.",
        "takeaway": "Keep this legitimate baseline. Classifiers must demonstrate value against it, not replace it by assumption.",
        "boundary": "Matches the Agent handoff pattern; does not execute Atenxion's Mongo-backed compiler, tool registry or approval workflow.",
    },
    "simple_classifier": {
        "title": "2 · Same job: a classifier chooses the specialist",
        "input": "Use the same duplicate-charge request as demo 1.",
        "decision": "A typed decision chooses a graph route. Choice/Binary use ClassifierNode; Score maps its numeric answer through a FunctionNode.",
        "work": "The same specialist instructions and model as the Agent baseline do the work. Only one branch runs.",
        "takeaway": "See the difference in the decision contract—not a claim that ordinary Agents cannot route.",
        "boundary": "Jev, Gemini or OpenAI can supply text/JSON judgments. Adding this native node to production requires a schema/compiler integration.",
    },
    "image_intake": {
        "title": "3 · Beyond intent: check whether an invoice image is usable",
        "input": "Choose a readable invoice, a blurry invoice, or an unrelated picture.",
        "decision": "One visual ClassifierNode selects extract, request_reupload, or manual_review.",
        "work": "One Agent extracts visible fields, asks for a clearer image, or explains why review is needed.",
        "takeaway": "The classifier judges evidence readiness; the Agent does the work. Both receive the actual image.",
        "boundary": "OpenAI/Gemini only; Jev images are disabled. 'Review' is guidance, not a connected human-approval ticket. Atenxion needs multimodal handoff changes.",
    },
}

RECIPE_STORIES = {
    "native_dataflow": {
        "title": "Native ADK data flow · output, state binding and routing",
        "input": "Your question plus a declared synthetic retrieval fixture.",
        "decision": "ADK binds retrieved_evidence from state to a typed function parameter, then forwards its output to ClassifierNode.",
        "work": "Native Workflow edges select accept/review; the selected function receives the classifier's original input.",
        "takeaway": "No dot-path parser, custom input-source mapper or custom graph scheduler.",
        "boundary": "Synthetic retrieval, real classifier inference. FunctionNode parameter binding is native; choosing which business data to publish is still application code.",
    },
    "document_stop": {
        "title": "Advanced · Stop reading when enough evidence exists",
        "input": "A fixed synthetic policy question and up to three document batches.",
        "decision": "Each Binary ClassifierNode asks whether the evidence so far is sufficient.",
        "work": "The answer Agent runs on sufficient evidence; otherwise scan the next batch or explain the review need.",
        "takeaway": "A bounded evidence-check loop, not another intent router.",
        "boundary": "Synthetic documents, real inference. Arbitrary chat text does not replace the fixed fixture.",
    },
    "evidence_audit": {
        "title": "Advanced · Check retrieved evidence before writing an answer",
        "input": "Four fixed synthetic policy passages, including archived and untrusted material.",
        "decision": "Batched classify() judges passages; code filters sources; one ClassifierNode asks whether an answer is supported.",
        "work": "A normal Agent writes an evidence-based answer or explains what is missing.",
        "takeaway": "Batch independent judgments in classify(); use the native node for one final branch.",
        "boundary": "A fixture-backed RAG pattern, not a connection to Atenxion's production retriever.",
    },
    "trace_radar": {
        "title": "Advanced · Find a repeated failure across Agent runs",
        "input": "Four fixed synthetic run records, including unsupported claims of completed refunds.",
        "decision": "Batched classify() checks runs; one ClassifierNode decides whether the recurring defect needs investigation.",
        "work": "An investigation Agent examines the pattern; otherwise the workflow ends without investigation.",
        "takeaway": "Use decisions after execution for quality analysis, not just before execution for routing.",
        "boundary": "Offline-style quality workflow with real inference; no production traces, telemetry subscription or automated fixes.",
    },
}

LABELS = {
    "synthetic_retrieval": "Retrieve demo evidence", "native_state_parameter_binding": "ADK binds saved evidence",
    "native_evidence_gate": "Evidence sufficient?", "accept_evidence": "Accept same evidence", "request_more_evidence": "Request more evidence",
    "__START__": "Start", "prepare_classifier_input": "Read customer request",
    "intent_router_agent": "Intent Router Agent", "prepare_uploaded_document": "Read uploaded image",
    "invoice_extraction_agent": "Extract invoice fields", "document_reupload_agent": "Ask for a clearer image",
    "document_review_agent": "Explain review needed", "image_intake_report": "Show intake result",
}
for route, label in {"transaction_query": "Transaction enquiries", "transaction_executor": "Transaction action guidance",
                     "products_info": "Product information", "general_support": "General support"}.items():
    LABELS[f"{route}_agent"] = label
    LABELS[f"specialist_{route}"] = label


def story_for(agent_name):
    if agent_name in STORIES:
        return STORIES[agent_name]
    if agent_name == "native_dataflow_example":
        return RECIPE_STORIES["native_dataflow"]
    return next((story for pattern, story in RECIPE_STORIES.items() if agent_name.startswith(f"recipe_{pattern}_")), None)


def adk_pin(manifest):
    try:
        data = tomllib.loads(Path(manifest).read_text())
        for dependency in data["project"]["dependencies"]:
            match = re.fullmatch(r"google-adk(?:\[[^\]]+\])?==([0-9.]+)", dependency)
            if match:
                return match[1]
    except (OSError, ValueError, KeyError):
        pass
    return None


def alignment_status():
    production = PROJECT.parent / "atenxion-agentic-gemini-2.0" / "pyproject.toml"
    return {"research_pin": adk_pin(PROJECT / "pyproject.toml"), "research_runtime": version("google-adk"),
        "atenxion_pin": adk_pin(production), "production_integrated": False,
        "text_worker_model": "openai/gpt-6-luna",
        "notice": "Research pattern alignment only. Production schema/compiler, persistence, approvals and voice transport are not connected by these demos."}


def present_graph(graph, agent_name):
    if agent_name not in STORIES and agent_name != "native_dataflow_example":
        return graph
    for node in graph["nodes"]:
        name = node["data"].get("details", {}).get("name") or node["id"].split(":")[-1]
        label = LABELS.get(name)
        if node["data"].get("nodeType") == "classifier":
            question = node["data"].get("classifierConfig", {}).get("question", {})
            bank_routes = {"transaction_query", "transaction_executor", "products_info", "general_support"}
            bank_question = question.get("type") == "choice" and set(question.get("criteria", {})) == bank_routes
            label = "Evidence sufficient?" if agent_name == "native_dataflow_example" else "Check invoice readability" if agent_name == "image_intake" else "Choose one specialist" if bank_question else "Make one decision"
        if label:
            node["data"]["displayLabel"] = label
    return graph
