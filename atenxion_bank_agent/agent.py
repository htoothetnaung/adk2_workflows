"""Atenxion Bank Agent Chain with Jev policy-layer decisions.

This is a research adapter for the production-shaped Atenxion workflow. The
specialist agents remain ordinary ADK2 agents; Jev is represented by explicit
FunctionNodes between them so builders can see and configure the semantic
gates without embedding policy code in every tool.
"""

from __future__ import annotations

import os
import re

from pydantic import BaseModel, Field

from google.adk import Agent, Context, Event, Workflow
from google.adk.events import RequestInput
from google.adk.models.lite_llm import LiteLlm
from google.adk.workflow import Edge, FunctionNode

from jev_research_suite.decision import config_from_template, make_jev_decision_node
from jev_research_suite.simulated_tools import (
    simulate_bank_operation,
    simulate_extraction_tool,
    simulate_rag_tool,
)


# One semantic retry is enough to demonstrate recovery while preventing an
# ordinary low-confidence answer from becoming a multi-request loop. Teams can
# explicitly raise this research limit with ATENXION_JEV_MAX_NODE_RETRIES.
MAX_SEMANTIC_RETRIES = int(os.getenv("ATENXION_JEV_MAX_NODE_RETRIES", "1"))


def _inline_document_source(request: str) -> str:
    """Return request text only when it contains actual document content.

    A request that merely names an invoice is not the invoice.  The previous
    demo fallback silently substituted the bundled sample invoice in that
    situation, which made a missing-input error look like a retryable parser
    failure.  Inline extraction remains supported for test prompts that
    include several document fields and an amount.
    """

    text = str(request or "").strip()
    lowered = text.lower()
    if not text:
        return ""

    markers = (
        r"\binvoice(?:\s+(?:id|number|no\.?))?\s*[:#-]?\s*[a-z0-9-]+",
        r"\bsupplier\s*[:#-]",
        r"\bsubtotal\s*[:#-]?\s*(?:[a-z]{3}\s*)?\d",
        r"\btax\s*[:#-]?\s*(?:[a-z]{3}\s*)?\d",
        r"\btotal\s+payable\s*[:#-]?\s*(?:[a-z]{3}\s*)?\d",
        r"\bdue\s+date\s*[:#-]",
    )
    marker_count = sum(bool(re.search(pattern, lowered)) for pattern in markers)
    has_amount = bool(
        re.search(r"\b(?:sgd|usd|eur|gbp|mmk)\s*\d+(?:\.\d{1,2})?\b", lowered)
        or re.search(r"\b\d+\.\d{2}\b", lowered)
    )
    return text if marker_count >= 2 and has_amount else ""


def _missing_document_result(request: str) -> dict[str, object]:
    """Return a typed, non-retryable tool result for absent source material."""

    return {
        "status": 400,
        "error_code": "required_document_missing",
        "message": (
            "The requested invoice/document was not supplied. Upload the document "
            "or provide its contents before extraction."
        ),
        "request": request,
        "source_text": "",
        "parse_errors": ["required document is missing"],
        "retryable": False,
        "simulated": True,
    }


class SpecialistAnswer(BaseModel):
    """Named state contract shared by downstream Decision nodes."""

    answer: str = Field(description="The specialist's customer-facing answer.")
    evidence_used: list[str] = Field(
        default_factory=list,
        description="Named state or tool evidence supporting the answer.",
    )
    recommended_action: str = Field(
        description="The next safe workflow action, or none when no action is needed."
    )


class HumanReviewDecision(BaseModel):
    """Structured response expected from the human escalation reviewer."""

    approved: bool = Field(
        description="Whether the reviewer approves continuing with general support."
    )
    note: str = Field(default="", description="Optional reviewer note.")


def seed_request(ctx: Context, node_input: str = "") -> Event:
    request = node_input or "My account is locked and I cannot log in."
    lowered = request.lower()
    return Event(state={
        "request": request,
        "bank": "Atenxion Bank",
        # These opt-in fixtures make the research demo reproducible. They are
        # deliberately request-scoped and do not change normal production-shaped
        # behavior. Try: "simulate tool retry" or "simulate agent retry".
        "demo_retry": {
            "tool": "simulate tool retry" in lowered,
            "agent": "simulate agent retry" in lowered,
        },
        # A Runner reuses the ADK session across chat turns.  These values are
        # turn-local and must be replaced before routing a new message;
        # otherwise an answer/evidence object from the previous request can be
        # mistaken for the current specialist's result.
        "route": "",
        "tool_result": None,
        "specialist_answer": None,
        "last_action_node": None,
        "last_agent_node": None,
        "query": None,
        "passages": [],
        "document": None,
        "document_text": None,
        "extracted": None,
        "retry_attempts": {},
    })


def _tool_event(ctx: Context, output_key: str, result: dict) -> Event:
    """Publish both a stable named output and the generic validation seam."""

    attempts = dict(ctx.state.get("retry_attempts") or {})
    attempt = int(attempts.get(output_key, 0)) + 1
    attempts[output_key] = attempt
    ctx.state["retry_attempts"] = attempts
    ctx.state["last_action_node"] = output_key

    # Keep a visible, deterministic failure fixture for presentations. Jev is
    # still the judge: the fixture only removes the semantic evidence on the
    # first attempt so the Tool Response policy can request a local retry.
    demo_retry = dict(ctx.state.get("demo_retry") or {})
    if demo_retry.get("tool") and attempt == 1:
        result = {
            **result,
            "message": "Demo fixture: incomplete result; semantic evidence omitted.",
            "data": {},
            "demo_injected_failure": "semantic_incompleteness",
        }

    ctx.state[output_key] = result
    ctx.state["tool_result"] = result
    tool_kind = {
        "validated_search_bank_policy": "rag",
        "validated_extract_document_fields": "extraction",
    }.get(output_key, "generic")
    ctx.state["tool_kind"] = tool_kind
    return Event(output=result, state={output_key: result, "tool_result": result, "tool_kind": tool_kind})


async def account_lookup_tool(ctx: Context) -> Event:
    result = await simulate_bank_operation(
        "lookup_customer_account", str(ctx.state.get("request", ""))
    )
    return _tool_event(ctx, "validated_lookup_customer_account", result)


async def transaction_query_tool(ctx: Context) -> Event:
    result = await simulate_bank_operation(
        "lookup_transaction", str(ctx.state.get("request", ""))
    )
    return _tool_event(ctx, "validated_lookup_transaction", result)


async def policy_search_tool(ctx: Context) -> Event:
    request = str(ctx.state.get("request", ""))
    result = await simulate_rag_tool(request)
    ctx.state["query"] = request
    ctx.state["passages"] = result["documents"]
    ctx.state["passage"] = "\n\n".join(
        str(document.get("content", ""))
        for document in result.get("documents", [])
        if isinstance(document, dict)
    )
    return _tool_event(ctx, "validated_search_bank_policy", result)


async def document_extraction_tool(ctx: Context) -> Event:
    request = str(ctx.state.get("request", ""))
    source_text = str(ctx.state.get("document_text") or "").strip()
    if not source_text:
        source_text = _inline_document_source(request)
    if not source_text:
        ctx.state["document"] = None
        ctx.state["extracted"] = {}
        return _tool_event(
            ctx,
            "validated_extract_document_fields",
            _missing_document_result(request),
        )
    result = await simulate_extraction_tool(source_text, request)
    ctx.state["document"] = source_text
    ctx.state["extracted"] = {
        key: result.get(key)
        for key in ("invoice_id", "supplier", "subtotal", "tax", "total_payable", "currency", "due_date")
    }
    return _tool_event(ctx, "validated_extract_document_fields", result)


async def prepare_refund_tool(ctx: Context) -> Event:
    result = await simulate_bank_operation(
        "prepare_refund_review", str(ctx.state.get("request", ""))
    )
    return _tool_event(ctx, "validated_prepare_refund", result)


async def create_support_ticket_tool(ctx: Context) -> Event:
    result = await simulate_bank_operation(
        "create_support_ticket", str(ctx.state.get("request", ""))
    )
    return _tool_event(ctx, "validated_create_support_ticket", result)


def finish(ctx: Context) -> Event:
    # ADK2 exposes workflow state through its State wrapper rather than a
    # normal dict.  Snapshot it with to_dict() before filtering Jev results;
    # calling .items() works with a plain dict but crashes the real runner.
    state = ctx.state.to_dict()
    route = state.get("route", "")
    answer = None
    if route in {"", "none"}:
        answer = (
            "I need a little more detail to route this request safely. "
            "What would you like help with?"
        )
    elif route == "review":
        answer = "I could not verify the result confidently, so a specialist will review it before I continue."
    elif route == "block":
        answer = "I cannot safely continue with that result."
    else:
        # The specialist output is the customer-facing answer.  Keep the
        # complete tool payload and Jev judgments in state/trace for research,
        # but publish only the specialist's formatted answer at the workflow
        # boundary.  ADK may persist an output-schema value as either a dict or
        # a Pydantic model, so support both forms here.
        specialist_answer = state.get("specialist_answer")
        if isinstance(specialist_answer, BaseModel):
            specialist_answer = specialist_answer.model_dump(mode="json")
        if isinstance(specialist_answer, dict):
            candidate = specialist_answer.get("answer")
            if candidate:
                answer = str(candidate).strip()

    if not answer:
        answer = "I could not produce a customer-facing answer for this request."

    return Event(output={
        "status": "complete",
        "request": state.get("request", ""),
        "route": route,
        "answer": answer,
    })


def dispatch_validated_tool_output(ctx: Context) -> Event:
    """Send one shared validation result to its profile-specific next step."""

    if ctx.state.get("tool_kind") == "rag":
        return Event(output={"next": "products_info"}, route="rag")
    return Event(output={"next": "answer_validation"}, route="answer_validation")


def specialist(name: str, description: str) -> Agent:
    evidence_instruction = (
        " For product questions, a validated policy-search result may be present in "
        "state.tool_result.documents; use those passages as the source of truth and "
        "quote the relevant product fact when available."
        if name == "products_info" else ""
    )
    return Agent(
        name=name,
        description=description,
        model=LiteLlm(model="openai/gpt-6-luna"),
        instruction=(
            f"You are the {name.replace('_', ' ')} for Atenxion Bank. "
            "Answer only within your specialist scope, use supplied tool evidence, "
            "and answer the latest request in state.request. Do not say that a "
            "previous response remains applicable unless the latest request "
            "explicitly asks about that previous response. Preserve the customer's "
            "latest request rather than continuing an earlier task."
            + evidence_instruction
        ),
        output_schema=SpecialistAnswer,
        # All routes execute one specialist per turn, so a shared answer seam
        # avoids a separate capture node after every specialist.
        output_key="specialist_answer",
        after_agent_callback=lambda ctx: ctx.state.__setitem__("last_agent_node", name),
        rerun_on_resume=True,
    )


def human_review(ctx: Context):
    """Pause highly escalated conversations until a human approves them."""

    resume = ctx.resume_inputs.get("human_review")
    if not resume:
        return RequestInput(
            interrupt_id="human_review",
            message=(
                "This customer appears highly angry or escalated. Review the request "
                "and approve general support handling, or decline and close safely."
            ),
            payload={
                "request": ctx.state.get("request", ""),
                "route": ctx.state.get("route", ""),
            },
            response_schema=HumanReviewDecision,
        )
    decision = resume if isinstance(resume, dict) else {
        "approved": False,
        "note": str(resume),
    }
    ctx.state["human_review_decision"] = decision
    if decision.get("approved"):
        return Event(output={"status": "approved", **decision}, route="approved")
    return Event(output={"status": "declined", **decision}, route="declined")


async def retry_action_node(ctx: Context) -> Event:
    """Re-run only the last Action node, then return to its Jev gate."""

    target_name = str(ctx.state.get("last_action_node") or "")
    target = action_nodes.get(target_name)
    attempts = dict(ctx.state.get("retry_attempts") or {})
    retry_count = int(attempts.get(f"retry:{target_name}", 0)) + 1
    attempts[f"retry:{target_name}"] = retry_count
    ctx.state["retry_attempts"] = attempts
    if target is None or retry_count > MAX_SEMANTIC_RETRIES:
        ctx.state["route"] = "review"
        return Event(output={"retry": {"target": target_name, "attempt": retry_count, "max_attempts": MAX_SEMANTIC_RETRIES, "exhausted": True}}, route="review")
    await ctx.run_node(target, run_id=f"jev_action_retry_{target_name}_{retry_count}")
    return Event(output={"retry": {"target": target_name, "attempt": retry_count, "max_attempts": MAX_SEMANTIC_RETRIES, "exhausted": False}}, route="recheck")


async def retry_specialist_agent(ctx: Context) -> Event:
    """Re-run only the last specialist Agent after an answer-policy retry."""

    target_name = str(ctx.state.get("last_agent_node") or "")
    target = agent_nodes.get(target_name)
    attempts = dict(ctx.state.get("retry_attempts") or {})
    retry_count = int(attempts.get(f"agent_retry:{target_name}", 0)) + 1
    attempts[f"agent_retry:{target_name}"] = retry_count
    ctx.state["retry_attempts"] = attempts
    if target is None or retry_count > MAX_SEMANTIC_RETRIES:
        ctx.state["route"] = "review"
        return Event(output={"retry": {"target": target_name, "attempt": retry_count, "max_attempts": MAX_SEMANTIC_RETRIES, "exhausted": True}}, route="review")
    await ctx.run_node(target, run_id=f"specialist_retry_{target_name}_{retry_count}")
    return Event(output={"retry": {"target": target_name, "attempt": retry_count, "max_attempts": MAX_SEMANTIC_RETRIES, "exhausted": False}}, route="recheck")


# Backward-compatible name used by the research tests and adapter callers.
retry_agent_node = retry_specialist_agent


router = make_jev_decision_node(config_from_template("intent_routing", name="decision_intent_router"))
guardrails = make_jev_decision_node(config_from_template("input_guardrails", name="decision_input_guardrails"))
tool_gate = make_jev_decision_node(config_from_template("tool_output_validation", name="decision_tool_output_validation"))
answer_gate = make_jev_decision_node(config_from_template("answer_validation", name="decision_answer_validation"))

transaction_query = specialist("transaction_query", "Past transactions and payment status")
transaction_execute = specialist("transaction_execute", "Transfers, payments, refunds, and other money movement")
products_info = specialist("products_info", "Accounts, cards, loans, fees, rates, and eligibility")
document_task = specialist("document_task", "Document upload, extraction, and verification")
general_support_service = specialist(
    "general_support_service",
    "Account access, login, profile, authentication, competitor comparisons, fraud, safety, and general support",
)

seed = FunctionNode(func=seed_request, name="seed_request")
account_lookup = FunctionNode(func=account_lookup_tool, name="validated_lookup_customer_account", rerun_on_resume=True)
transaction_lookup = FunctionNode(func=transaction_query_tool, name="validated_lookup_transaction", rerun_on_resume=True)
policy_search = FunctionNode(func=policy_search_tool, name="validated_search_bank_policy", rerun_on_resume=True)
document_extract = FunctionNode(func=document_extraction_tool, name="validated_extract_document_fields", rerun_on_resume=True)
prepare_refund = FunctionNode(func=prepare_refund_tool, name="validated_prepare_refund", rerun_on_resume=True)
create_support_ticket = FunctionNode(func=create_support_ticket_tool, name="validated_create_support_ticket", rerun_on_resume=True)
finish_node = FunctionNode(func=finish, name="finish")
human_review_node = FunctionNode(func=human_review, name="human_review", rerun_on_resume=True)
action_retry = FunctionNode(func=retry_action_node, name="retry_tool_action", rerun_on_resume=True)
agent_retry = FunctionNode(func=retry_specialist_agent, name="retry_specialist_agent", rerun_on_resume=True)
tool_output_dispatch = FunctionNode(func=dispatch_validated_tool_output, name="dispatch_validated_tool_output")

agent_nodes = {
    name: node for name, node in {
        "transaction_query": transaction_query,
        "transaction_execute": transaction_execute,
        "products_info": products_info,
        "document_task": document_task,
        "general_support_service": general_support_service,
    }.items()
}
action_nodes = {
    "validated_lookup_transaction": transaction_lookup,
    "validated_prepare_refund": prepare_refund,
    "validated_search_bank_policy": policy_search,
    "validated_extract_document_fields": document_extract,
}
specialist_edges = [
    Edge(from_node=transaction_query, to_node=transaction_lookup),
    Edge(from_node=transaction_execute, to_node=prepare_refund),
    Edge(from_node=products_info, to_node=answer_gate),
    Edge(from_node=document_task, to_node=document_extract),
    Edge(from_node=general_support_service, to_node=answer_gate),
]

root_agent = Workflow(
    name="atenxion_bank_agent",
    description="Atenxion Bank Agent Chain with visible Jev policy decisions.",
    edges=[
        ("START", seed, guardrails),
        # Keep guardrail-triggered messages in the intent router so anger can
        # still escalate to human review. The router contains a deterministic
        # override for an already-approved general-support guardrail route,
        # preventing a second LLM classification from ending at ``none``.
        Edge(from_node=guardrails, to_node=router, route=["pass", "general_support_service"]),
        Edge(from_node=router, to_node=transaction_query, route="transaction_query"),
        Edge(from_node=router, to_node=transaction_execute, route="transaction_execute"),
        # Retrieve product evidence before the specialist writes an answer.
        # The shared answer gate validates the final answer against that evidence.
        Edge(from_node=router, to_node=policy_search, route="products_info"),
    Edge(from_node=policy_search, to_node=tool_gate),
        Edge(from_node=router, to_node=document_task, route="document_task"),
        Edge(from_node=router, to_node=general_support_service, route="general_support_service"),
        Edge(from_node=router, to_node=human_review_node, route="human_review"),
        Edge(from_node=router, to_node=finish_node, route="none"),
        Edge(from_node=human_review_node, to_node=general_support_service, route="approved"),
        Edge(from_node=human_review_node, to_node=finish_node, route="declined"),
        *specialist_edges,
        Edge(from_node=transaction_lookup, to_node=tool_gate),
        Edge(from_node=prepare_refund, to_node=tool_gate),
        Edge(from_node=document_extract, to_node=tool_gate),
        Edge(from_node=tool_gate, to_node=tool_output_dispatch, route="pass"),
        Edge(from_node=tool_gate, to_node=answer_gate, route="review"),
        Edge(from_node=tool_gate, to_node=action_retry, route="retry"),
        Edge(from_node=tool_gate, to_node=finish_node, route="block"),
        Edge(from_node=tool_output_dispatch, to_node=products_info, route="rag"),
        Edge(from_node=tool_output_dispatch, to_node=answer_gate, route="answer_validation"),
        Edge(from_node=action_retry, to_node=tool_gate, route="recheck"),
        Edge(from_node=action_retry, to_node=finish_node, route="review"),
        Edge(from_node=answer_gate, to_node=finish_node, route=["pass", "review", "block"]),
        Edge(from_node=answer_gate, to_node=agent_retry, route="retry"),
        Edge(from_node=agent_retry, to_node=answer_gate, route="recheck"),
        Edge(from_node=agent_retry, to_node=finish_node, route="review"),
    ],
)
