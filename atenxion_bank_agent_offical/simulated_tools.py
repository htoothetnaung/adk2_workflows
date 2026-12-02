"""Deterministic, inspectable tool fixtures for the official-node demo."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any


KNOWLEDGE_BASE_PATH = Path(__file__).with_name("knowledge_base.txt")


def _sections() -> list[dict[str, str]]:
    raw = KNOWLEDGE_BASE_PATH.read_text(encoding="utf-8")
    sections: list[dict[str, str]] = []
    for block in raw.split("\n## ")[1:]:
        heading, _, body = block.partition("\n")
        metadata: dict[str, str] = {}
        marker = "Content:\n"
        metadata_text, found, content = body.partition(marker)
        for line in metadata_text.splitlines():
            key, separator, value = line.partition(":")
            if separator:
                metadata[key.strip().lower()] = value.strip()
        sections.append({
            "heading": heading.strip(),
            "source": metadata.get("source", "atenxion://research"),
            "title": metadata.get("title", heading.strip()),
            "content": content.strip() if found else body.strip(),
        })
    return sections


def _documents_for(request: str) -> list[dict[str, str]]:
    lowered = request.lower()
    sections = _sections()
    if "fixed deposit" in lowered or "interest rate" in lowered or "senior savers" in lowered:
        wanted = "Senior Savers Flexi Fixed Deposit"
    elif "refund" in lowered or "duplicate" in lowered:
        wanted = "Duplicate charge refund policy"
    else:
        wanted = "Duplicate charge refund policy"
    return [
        {
            "source": item["source"],
            "title": item["title"],
            "content": item["content"],
            "relevance_score": 0.94 if item["title"] == wanted else 0.12,
            "simulated": True,
        }
        for item in sections
        if item["heading"] == "RAG passage"
    ]


async def simulate_rag_tool(request: str) -> dict[str, Any]:
    documents = sorted(_documents_for(request), key=lambda item: item["relevance_score"], reverse=True)
    return {
        "status": 200,
        "documents": documents,
        "query": request,
        "simulated": True,
    }


async def simulate_bank_operation(operation: str, request: str) -> dict[str, Any]:
    lowered = request.lower()
    if operation == "lookup_customer_account":
        return {"status": 200, "operation": operation, "account_state": "locked", "message": "Account lookup is simulated.", "simulated": True}
    if operation == "lookup_transaction":
        tx_id = re.search(r"\bTX-[A-Z0-9-]+\b", request, re.I)
        return {
            "status": 200,
            "operation": operation,
            "transaction_id": (tx_id.group(0) if tx_id else "TX-104").upper(),
            "transaction_status": "failed",
            "message": "The simulated transfer failed verification.",
            "simulated": True,
        }
    if operation == "prepare_refund_review":
        return {"status": 202, "operation": operation, "review_required": True, "message": "Refund review prepared in the sandbox.", "simulated": True}
    if operation == "create_support_ticket":
        return {"status": 201, "operation": operation, "ticket_id": "SUP-104", "message": "Support ticket created in the sandbox.", "simulated": True}
    return {"status": 200, "operation": operation, "message": f"Simulated operation completed for: {lowered[:80]}", "simulated": True}


async def simulate_extraction_tool(source_text: str, request: str) -> dict[str, Any]:
    def field(label: str) -> str | None:
        match = re.search(rf"{label}\s*[:#-]\s*([^;\n]+)", source_text, re.I)
        return match.group(1).strip() if match else None

    extracted = {
        "invoice_id": field("invoice id"),
        "supplier": field("supplier"),
        "subtotal": field("subtotal"),
        "tax": field("tax"),
        "total_payable": field("total payable"),
        "due_date": field("due date"),
    }
    currency = re.search(r"\b(SGD|USD|EUR|GBP|MMK)\b", source_text, re.I)
    extracted["currency"] = currency.group(1).upper() if currency else None
    errors = [f"missing {key}" for key, value in extracted.items() if key != "currency" and not value]
    return {
        "status": 200 if not errors else 422,
        "operation": "extract_document_fields",
        "extracted": extracted,
        **extracted,
        "parse_errors": errors,
        "source_text": source_text,
        "request": request,
        "simulated": True,
        "retryable": bool(errors),
    }
