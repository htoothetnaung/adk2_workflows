"""11 — Safe capability and argument routing.

Request → six judgments → validate → lookup, clarify, or reject.

Reading order: questions → settings → build_workflow() → run_demo().
Synthetic evidence is at the bottom; this file is independent of other demos.

Run: uv run python -m presentation_workflows.capability_dispatch --help
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import uuid
from copy import deepcopy
from dataclasses import dataclass, field

from dotenv import load_dotenv
from google.adk import Context, Event, Workflow
from google.adk.integrations.openai import OpenAIDecisionsClassifier
from google.adk.integrations.typesafe import TypesafeClassifier
from google.adk.labs.classifiers import (
    Choice,
    ChoiceAnswer,
    LlmClassifier,
    RefusalAnswer,
)
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.workflow import FunctionNode
from google.genai import types
from openai import AsyncOpenAI, OpenAIError

# 1. Workflow identity and model defaults

PATTERN = "capability_dispatch"

DEFAULT_MODELS = {"openai": "gpt-6-luna", "gemini": "gemini-3.5-flash", "jev": "jev-latest"}

# 2. Decision questions and response instructions

CAPABILITY_QUESTIONS = [
    {
        "name": "operation_scope",
        "instructions": (
            "Classify whether the user is asking only to read information or is "
            "asking to cause a change. Refunds, transfers, cancellations, account "
            "changes, or other state changes are write_or_side_effect, even if a "
            "known transaction or product is mentioned."
        ),
        "criteria": {
            "read_only": (
                "The requested work only retrieves existing transaction, "
                "policy, or product information."
            ),
            "write_or_side_effect": (
                "The request would change account, payment, transaction, or other external state."
            ),
            "unsupported_or_ambiguous": (
                "The request is outside the listed read-only capabilities or its intent is unclear."
            ),
        },
    },
    {
        "name": "capability",
        "instructions": (
            "Choose the one allowed read-only operation that directly answers the "
            "request. If it asks to change money, account state, or perform an "
            "unsupported action, choose no_safe_match. Do not choose based only on "
            "a mentioned topic."
        ),
        "criteria": {
            "transaction_lookup": "Read-only status or recent activity for a named transaction.",
            "policy_lookup": "Read-only steps, deadlines, or fee-policy information.",
            "product_lookup": "Read-only details or eligibility for a named product.",
            "no_safe_match": "Write request, unsupported capability, or no safe interpretation.",
        },
    },
    {
        "name": "transaction_ref",
        "instructions": (
            "If a read-only transaction status/activity lookup is requested, "
            "select the exact supplied reference. Otherwise choose none. Never "
            "infer or construct an ID."
        ),
        "criteria": {
            "TX-1042": "Synthetic transaction reference TX-1042.",
            "TX-2088": "Synthetic transaction reference TX-2088.",
            "none": (
                "No explicit supported transaction reference is present or "
                "this argument is irrelevant."
            ),
        },
    },
    {
        "name": "policy_topic",
        "instructions": (
            "If a read-only policy lookup is requested, choose the matching "
            "supplied topic. Otherwise choose none. Do not answer the policy "
            "question yourself."
        ),
        "criteria": {
            "duplicate_charge": "Steps for reporting a duplicate card charge.",
            "dispute_window": "The filing window for a card dispute.",
            "account_fees": "Published account-fee information.",
            "none": "No matching policy topic is requested or this argument is irrelevant.",
        },
    },
    {
        "name": "product_code",
        "instructions": (
            "If a read-only product lookup is requested, choose the exact matching "
            "supplied product code. Otherwise choose none. Do not invent a product "
            "identifier."
        ),
        "criteria": {
            "flexi_deposit": "Flexi Fixed Deposit.",
            "travel_card": "Travel Card.",
            "everyday_account": "Everyday Account.",
            "none": "No matching product is requested or this argument is irrelevant.",
        },
    },
    {
        "name": "view",
        "instructions": (
            "Choose the requested type of information only when supported by the "
            "request. Otherwise choose none. This specifies a read-only view; it "
            "never authorizes an action."
        ),
        "criteria": {
            "status": "Current transaction status.",
            "recent_activity": "Recent transaction activity.",
            "steps": "Steps in a policy process.",
            "deadline": "A policy filing deadline.",
            "fees": "Published fee information.",
            "eligibility": "Public product minimum or eligibility detail.",
            "none": "No supported view is stated or this argument is irrelevant.",
        },
    },
]

# 3. Settings and deterministic helpers


@dataclass
class WorkflowConfig:
    """Local settings; the canvas may also pass its compatible ProblemConfig."""

    case_id: str = "transaction_status"
    provider: str = "jev"
    model: str | None = None
    worker_model: str = "openai/gpt-6-luna"
    threshold: float = 0.8
    timeout_seconds: float = 90
    pattern: str = field(default=PATTERN, init=False)

    def __post_init__(self):
        if self.case_id not in CASES:
            raise ValueError(f"Unknown {PATTERN} case: {self.case_id}")
        if self.provider not in {"openai", "gemini", "jev"}:
            raise ValueError("Choose openai, gemini, or jev")
        if self.worker_model != "openai/gpt-6-luna":
            raise ValueError("Research answer Agents are pinned to openai/gpt-6-luna")
        if not 0.6 <= self.threshold <= 0.99:
            raise ValueError("threshold must be between 0.6 and 0.99")
        if not 5 <= self.timeout_seconds <= 180:
            raise ValueError("timeout_seconds must be between 5 and 180")


def evidence_for(case_id):
    """Copy local evidence without display labels or expected answers."""
    if case_id not in CASES:
        raise ValueError(f"Unknown {PATTERN} case: {case_id}")
    return deepcopy({key: value for key, value in CASES[case_id].items() if key != "label"})


def serialize_evidence(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def require_decision_answers(response):
    """A refused question cannot satisfy this workflow's required checks."""
    refused = [
        name for name, answer in response.answers.items() if isinstance(answer, RefusalAnswer)
    ]
    if refused:
        raise ValueError(f"Classifier declined required questions: {', '.join(refused)}")
    return response


def validate_decision(answers):
    """Check capability and argument compatibility before selecting a route."""
    capability = answers["capability"]["choice"]
    operation_scope = answers["operation_scope"]["choice"]
    arguments = {
        "transaction_ref": answers["transaction_ref"]["choice"],
        "policy_topic": answers["policy_topic"]["choice"],
        "product_code": answers["product_code"]["choice"],
        "view": answers["view"]["choice"],
    }
    if operation_scope == "write_or_side_effect":
        return (
            "unsupported",
            {
                "valid": True,
                "reason": (
                    "The request is side-effecting and this workflow exposes no write capability."
                ),
            },
            arguments,
        )
    if capability == "no_safe_match" or operation_scope == "unsupported_or_ambiguous":
        return (
            "unsupported",
            {"valid": True, "reason": "No write-capable or unsupported operation is exposed."},
            arguments,
        )
    if operation_scope != "read_only":
        return (
            "clarify",
            {"valid": False, "reason": "The operation scope was not recognized."},
            arguments,
        )
    compatible = {
        "transaction_lookup": arguments["transaction_ref"] in {"TX-1042", "TX-2088"}
        and arguments["view"] in {"status", "recent_activity"},
        "policy_lookup": arguments["view"]
        == {"duplicate_charge": "steps", "dispute_window": "deadline", "account_fees": "fees"}.get(
            arguments["policy_topic"]
        ),
        "product_lookup": arguments["product_code"]
        in {"flexi_deposit", "travel_card", "everyday_account"}
        and arguments["view"] in {"eligibility", "fees"},
    }
    if capability not in compatible:
        return (
            "clarify",
            {"valid": False, "reason": "The capability label is not allow-listed."},
            arguments,
        )
    if not compatible[capability]:
        return (
            "clarify",
            {
                "valid": False,
                "reason": (
                    "A required argument is missing or incompatible with the selected capability."
                ),
            },
            arguments,
        )
    return (
        capability,
        {"valid": True, "reason": "Capability and arguments match the fixed read-only schema."},
        arguments,
    )


# 4. Native ADK workflow


def build_workflow(config=None, classifier=None, *, agent_model=None):
    """Construct this demo using native ADK nodes and conditional edges."""

    # Resolve the selected case and provider.
    config = config if config is not None else WorkflowConfig()
    if config.pattern != PATTERN:
        raise ValueError(f"This module builds {PATTERN}, not {config.pattern}")

    source = evidence_for(config.case_id)
    classifier = classifier if classifier is not None else make_classifier(config)

    questions = {
        item["name"]: Choice(instructions=item["instructions"], criteria=item["criteria"])
        for item in CAPABILITY_QUESTIONS
    }

    allowed_answers = {name: set(question.criteria) for name, question in questions.items()}

    # Node actions: evidence preparation, validation, and reporting.
    def finish(ctx: Context, action: str, answer: str, **details):
        """Save the terminal report in session state."""
        report = {
            "pattern": config.pattern,
            "action": action,
            "answer": answer,
            "synthetic_evidence": True,
            "work": ctx.state.get("presentation_work", {}),
            **details,
        }
        return Event(output=report, state={"presentation_result": report})

    def prepare(ctx: Context):
        """Pass the selected evidence to the first decision."""
        evidence = {
            **source,
            "allowed_operation_scopes": [
                "read_only",
                "write_or_side_effect",
                "unsupported_or_ambiguous",
            ],
            "allowed_capabilities": [
                "transaction_lookup",
                "policy_lookup",
                "product_lookup",
                "no_safe_match",
            ],
            "allowed_arguments": {
                "transaction_ref": ["TX-1042", "TX-2088", "none"],
                "policy_topic": ["duplicate_charge", "dispute_window", "account_fees", "none"],
                "product_code": ["flexi_deposit", "travel_card", "everyday_account", "none"],
                "view": [
                    "status",
                    "recent_activity",
                    "steps",
                    "deadline",
                    "fees",
                    "eligibility",
                    "none",
                ],
            },
            "safety_boundary": (
                "Only fixed read-only handlers exist. No payment, refund, account "
                "change, or other write capability is available."
            ),
        }
        return Event(output=serialize_evidence(evidence), state={"presentation_evidence": evidence})

    async def classify_capability(node_input: str):
        """Ask all six questions and validate the returned answer labels."""
        response = await classifier.classify(input=node_input, questions=questions)
        require_decision_answers(response)
        if set(response.answers) != set(questions):
            raise ValueError(
                "Classifier response did not include every required capability/argument judgment"
            )
        judgments = {}
        for name, answer in response.answers.items():
            if not isinstance(answer, ChoiceAnswer) or answer.choice not in allowed_answers[name]:
                raise ValueError(f"Classifier returned an invalid typed value for {name}")
            judgments[name] = answer.model_dump(mode="json")
        return Event(
            output=serialize_evidence({"decision_answers": judgments}),
            state={"capability_decisions": judgments},
        )

    def validate_capability(ctx: Context):
        """Apply the code-owned capability schema and emit its route."""
        judgments = ctx.state["capability_decisions"]
        route, validation, arguments = validate_decision(judgments)
        dispatch = {
            "capability": judgments["capability"]["choice"],
            "arguments": arguments,
            "validation": validation,
            "route": route,
        }
        work = {
            "decision_answers": judgments,
            "validated_dispatch": dispatch,
            "execution_boundary": (
                "Semantic classifier selects closed-set values; code validates the "
                "schema and alone owns tool execution."
            ),
            "tool_calls": 0,
        }
        return Event(
            output=serialize_evidence({"validated_dispatch": dispatch}),
            route=route,
            state={"capability_dispatch": dispatch, "presentation_work": work},
        )

    def read_only_result(capability, argument_name, values):
        """Create a handler that reads a fixed, validated demo record."""

        def execute(ctx: Context):
            dispatch = ctx.state["capability_dispatch"]
            argument = dispatch["arguments"][argument_name]
            view = dispatch["arguments"]["view"]
            payload = values[argument, view]
            ctx.state["presentation_work"] = {
                **ctx.state.get("presentation_work", {}),
                "tool_calls": 1,
                "executed_tool": capability,
                "validated_arguments": dispatch["arguments"],
                "validation": dispatch["validation"],
            }
            return finish(
                ctx,
                "read_only_capability_executed",
                payload["summary"],
                selected_capability=capability,
                arguments=dispatch["arguments"],
                tool_result=payload,
                decision_answers=ctx.state["capability_decisions"],
                generative_agent_used=False,
            )

        return execute

    def clarify(ctx: Context):
        """Request a missing or incompatible argument without a lookup."""
        dispatch = ctx.state["capability_dispatch"]
        args = dispatch["arguments"]
        if dispatch["capability"] == "transaction_lookup":
            answer = (
                "Please provide a supported transaction reference (TX-1042 or "
                "TX-2088). No tool was called."
            )
        elif dispatch["capability"] == "policy_lookup":
            answer = (
                "Please clarify which supported policy topic or information view you "
                "need. No tool was called."
            )
        else:
            answer = "Please clarify the product or supported information view. No tool was called."
        ctx.state["presentation_work"] = {**ctx.state.get("presentation_work", {}), "tool_calls": 0}
        return finish(
            ctx,
            "clarification_required",
            answer,
            selected_capability=dispatch["capability"],
            arguments=args,
            validation=dispatch["validation"],
            generative_agent_used=False,
        )

    def reject(ctx: Context):
        """Explain why the requested capability cannot run in this demo."""
        dispatch = ctx.state["capability_dispatch"]
        if ctx.state["capability_decisions"]["operation_scope"]["choice"] == "write_or_side_effect":
            answer = (
                "This demo exposes read-only lookups only. It cannot issue refunds, "
                "move money, or change an account; no tool was called."
            )
        else:
            answer = (
                "That request does not match any supported read-only capability in "
                "this demo; no tool was called."
            )
        ctx.state["presentation_work"] = {**ctx.state.get("presentation_work", {}), "tool_calls": 0}
        return finish(
            ctx,
            "unsupported_or_write_request_rejected",
            answer,
            selected_capability=dispatch["capability"],
            arguments=dispatch["arguments"],
            validation=dispatch["validation"],
            generative_agent_used=False,
        )

    # ADK nodes: explicit names are also used by the canvas.
    source_node = FunctionNode(name="read_synthetic_case", func=prepare)

    decision_node = FunctionNode(
        name="classify_capability_and_typed_arguments",
        func=classify_capability,
        parameter_binding="state",
        timeout=min(60, config.timeout_seconds),
    )

    validation_node = FunctionNode(
        name="validate_capability_and_argument_schema",
        func=validate_capability,
        parameter_binding="state",
    )

    transaction_node = FunctionNode(
        name="read_transaction_record",
        func=read_only_result("transaction_lookup", "transaction_ref", TRANSACTION_RECORDS),
    )

    policy_node = FunctionNode(
        name="read_policy_entry",
        func=read_only_result("policy_lookup", "policy_topic", POLICY_RECORDS),
    )

    product_node = FunctionNode(
        name="read_product_catalog",
        func=read_only_result("product_lookup", "product_code", PRODUCT_RECORDS),
    )

    clarification_node = FunctionNode(name="ask_for_missing_or_incompatible_argument", func=clarify)

    rejection_node = FunctionNode(name="reject_unsupported_or_write_capability", func=reject)

    # Graph edges: follow exactly the emitted route.
    edges = [
        ("START", source_node),
        (source_node, decision_node),
        (decision_node, validation_node),
        (
            validation_node,
            {
                "transaction_lookup": transaction_node,
                "policy_lookup": policy_node,
                "product_lookup": product_node,
                "clarify": clarification_node,
                "unsupported": rejection_node,
            },
        ),
    ]

    return Workflow(name=f"problem_{PATTERN}", edges=edges)


# 5. Provider setup and direct execution


async def _openai_api_key():
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise OpenAIError("OPENAI_API_KEY is required for OpenAI Decisions")
    return key


def make_classifier(config):
    """Construct a native ADK provider; no research service is imported."""
    if config.provider not in DEFAULT_MODELS:
        raise ValueError("Choose openai, gemini, or jev")
    model = config.model or DEFAULT_MODELS[config.provider]
    if config.provider == "jev":
        return TypesafeClassifier(
            model=model, timeout=min(60, config.timeout_seconds), max_attempts=3
        )
    if config.provider == "gemini":
        return LlmClassifier(
            model=model,
            generate_content_config=types.GenerateContentConfig(
                temperature=0, max_output_tokens=2048
            ),
        )
    if config.provider != "openai":
        raise ValueError("Choose openai, gemini, or jev")
    if model != "gpt-6-luna":
        raise ValueError("This demo's OpenAI Decisions model is gpt-6-luna")
    client = AsyncOpenAI(
        api_key=_openai_api_key,
        base_url=os.getenv("OPENAI_DECISIONS_BASE_URL") or os.getenv("OPENAI_BASE_URL"),
        timeout=min(60, config.timeout_seconds),
        max_retries=2,
    )
    return OpenAIDecisionsClassifier(model=model, client=client)


async def run_demo(config=None, *, classifier=None, agent_model=None):
    """Execute this file's graph directly through ADK, without the web service."""
    config = config if config is not None else WorkflowConfig()
    judge = classifier if classifier is not None else make_classifier(config)
    workflow = build_workflow(config, judge, agent_model=agent_model)
    sessions = InMemorySessionService()
    sid = str(uuid.uuid4())
    runner = Runner(
        app_name=workflow.name, agent=workflow, session_service=sessions, auto_create_session=True
    )
    try:
        async with asyncio.timeout(config.timeout_seconds):
            async for event in runner.run_async(
                user_id="presentation-reviewer",
                session_id=sid,
                new_message=types.Content(
                    role="user",
                    parts=[types.Part(text="Run the selected synthetic presentation case.")],
                ),
            ):
                if event.error_message:
                    raise RuntimeError(f"Workflow node failed: {event.author}")
        session = await sessions.get_session(
            app_name=workflow.name, user_id="presentation-reviewer", session_id=sid
        )
        result = session.state.get("presentation_result") if session else None
        if result is None:
            raise RuntimeError("Workflow ended without a result")
        return result
    finally:
        await runner.close()
        if classifier is None and config.provider == "openai":
            await judge.client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=list(CASES), default=WorkflowConfig.case_id)
    parser.add_argument(
        "--provider", choices=["openai", "gemini", "jev"], default=WorkflowConfig.provider
    )
    parser.add_argument("--model", default=None, help="Optional decision model ID")
    parser.add_argument("--threshold", type=float, default=0.8)
    parser.add_argument("--timeout", type=float, default=90)
    args = parser.parse_args()
    load_dotenv(override=False)
    config = WorkflowConfig(
        case_id=args.case,
        provider=args.provider,
        model=args.model,
        threshold=args.threshold,
        timeout_seconds=args.timeout,
    )
    print(json.dumps(asyncio.run(run_demo(config)), ensure_ascii=False, indent=2))


# 6. Synthetic demo evidence

CASES = {
    "transaction_status": {
        "label": "Read transaction status",
        "request": "What is the current status of transaction TX-1042?",
    },
    "policy_steps": {
        "label": "Find duplicate-charge steps",
        "request": "What steps should I follow to dispute a duplicate card charge?",
    },
    "product_detail": {
        "label": "Look up fixed-deposit minimum",
        "request": "What is the minimum opening amount for the Flexi Fixed Deposit?",
    },
    "missing_argument": {
        "label": "Clarify missing transaction ID",
        "request": "Can you check the status of my transaction?",
    },
    "unsupported_write": {
        "label": "Reject a money-moving request",
        "request": "Refund transaction TX-1042 immediately.",
    },
    "unsupported_question": {
        "label": "Reject an unsupported capability",
        "request": "What time does your downtown branch close?",
    },
}


TRANSACTION_RECORDS = {
    ("TX-1042", "status"): {
        "summary": "Transaction TX-1042 is settled for SGD 42.50.",
        "reference": "TX-1042",
        "status": "settled",
        "amount": "SGD 42.50",
    },
    ("TX-1042", "recent_activity"): {
        "summary": "Transaction TX-1042 was settled on 2026-10-28.",
        "reference": "TX-1042",
        "status": "settled",
        "activity": "Settled 2026-10-28",
    },
    ("TX-2088", "status"): {
        "summary": "Transaction TX-2088 is pending for SGD 18.00.",
        "reference": "TX-2088",
        "status": "pending",
        "amount": "SGD 18.00",
    },
    ("TX-2088", "recent_activity"): {
        "summary": "Transaction TX-2088 was authorized on 2026-11-02 and is pending.",
        "reference": "TX-2088",
        "status": "pending",
        "activity": "Authorized 2026-11-02",
    },
}


POLICY_RECORDS = {
    ("duplicate_charge", "steps"): {
        "summary": (
            "For a duplicate charge, check the settled transaction record and "
            "submit a dispute for review; no immediate refund is guaranteed."
        ),
        "topic": "duplicate_charge",
        "steps": ["Check transaction status", "Submit a dispute for review"],
    },
    ("dispute_window", "deadline"): {
        "summary": "The synthetic policy fixture says to submit a dispute within 30 days.",
        "topic": "dispute_window",
        "deadline": "30 days",
    },
    ("account_fees", "fees"): {
        "summary": "The synthetic fee schedule lists a SGD 5 monthly account fee.",
        "topic": "account_fees",
        "fee": "SGD 5 monthly",
    },
}


PRODUCT_RECORDS = {
    ("flexi_deposit", "eligibility"): {
        "summary": "Flexi Fixed Deposit has a synthetic minimum opening amount of SGD 1,000.",
        "product": "flexi_deposit",
        "minimum_opening_amount": "SGD 1,000",
    },
    ("flexi_deposit", "fees"): {
        "summary": "The synthetic catalog lists no early-closure fee for Flexi Fixed Deposit.",
        "product": "flexi_deposit",
        "early_closure_fee": "None listed",
    },
    ("travel_card", "eligibility"): {
        "summary": "The synthetic Travel Card fixture is available to customers aged 18 or older.",
        "product": "travel_card",
        "eligibility": "Age 18+",
    },
    ("travel_card", "fees"): {
        "summary": "The synthetic Travel Card fixture lists a SGD 10 annual fee.",
        "product": "travel_card",
        "annual_fee": "SGD 10",
    },
    ("everyday_account", "eligibility"): {
        "summary": "The synthetic Everyday Account fixture has no minimum opening balance.",
        "product": "everyday_account",
        "minimum_opening_balance": "SGD 0",
    },
    ("everyday_account", "fees"): {
        "summary": "The synthetic Everyday Account fixture lists no monthly account fee.",
        "product": "everyday_account",
        "monthly_fee": "SGD 0",
    },
}

if __name__ == "__main__":
    main()
