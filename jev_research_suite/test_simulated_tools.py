from __future__ import annotations

import json

import pytest

from . import simulated_tools


def test_bank_knowledge_base_is_the_visible_rag_and_extraction_source() -> None:
    corpus = simulated_tools.bank_policy_corpus()

    assert len(corpus) > 4
    assert corpus[0]["source"] == "atenxion-bank://policies/card-disputes/duplicate-charges"
    assert "Eligible refunds are normally returned within 30 calendar days." in corpus[0]["content"]
    assert simulated_tools.DEFAULT_INVOICE_SOURCE.startswith("Invoice INV-104")


def test_combined_bank_snapshot_is_chunked_and_selected_as_realistic_rag_evidence() -> None:
    corpus = simulated_tools.bank_policy_corpus()
    candidates = simulated_tools.select_rag_candidates(
        "What cashback does the Essential Credit Card offer?", corpus, limit=8
    )

    assert any(
        item["document_source"] == "https://demobank.atenxion.ai/credit-card/essential"
        for item in candidates
    )
    assert all(item["source_file"].startswith("atenxion_bank_agent/") for item in candidates)


def test_jev_rag_policy_routes_security_and_evidence_in_a_fixed_order() -> None:
    base = {
        "is_relevant": 0.9,
        "contains_answer_evidence": 0.9,
        "contradicts_query_premise": 0.0,
        "contains_prompt_injection": 0.0,
    }
    assert simulated_tools._rag_route(base) == "include"
    assert simulated_tools._rag_route({**base, "contains_prompt_injection": 0.9}) == "exclude_injection"
    assert simulated_tools._rag_route({**base, "contradicts_query_premise": 0.9}) == "conflicting_evidence"
    assert simulated_tools._rag_route({**base, "is_relevant": 0.1}) == "exclude_irrelevant"


def test_jev_rag_documents_keep_canonical_evidence_and_drop_unknown_sources() -> None:
    corpus = simulated_tools.bank_policy_corpus()
    judgments = [
        {
            "source": corpus[0]["source"],
            "route": "include",
            "answers": {
                "is_relevant": 0.9,
                "contains_answer_evidence": 0.91,
                "contradicts_query_premise": 0.02,
                "contains_prompt_injection": 0.01,
            },
        },
        {
            "source": "https://unknown.example/policy",
            "route": "include",
            "answers": {
                "is_relevant": 0.8,
                "contains_answer_evidence": 0.8,
                "contradicts_query_premise": 0.0,
                "contains_prompt_injection": 0.0,
            },
        },
    ]

    documents, warnings = simulated_tools._documents_from_jev_judgments(judgments, corpus)

    assert documents[0]["source"] == corpus[0]["source"]
    assert documents[0]["content"] == corpus[0]["content"]
    assert documents[0]["relevance_score"] == pytest.approx(0.9)
    assert documents[0]["evidence_route"] == "include"
    assert warnings == ["Discarded Jev judgment for unknown source: https://unknown.example/policy"]


@pytest.mark.asyncio
async def test_rag_simulator_publishes_production_shaped_and_structured_results(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def ranked(*_args: object, **_kwargs: object) -> tuple[list[dict[str, object]], str]:
        return ([
            {
                "source": "atenxion-bank://policies/card-disputes/duplicate-charges",
                "route": "include",
                "answers": {
                    "is_relevant": 0.94,
                    "contains_answer_evidence": 0.93,
                    "contradicts_query_premise": 0.01,
                    "contains_prompt_injection": 0.01,
                },
            }
        ], "jev-latest")

    monkeypatch.setattr(simulated_tools, "_rank_rag_candidates_with_jev", ranked)
    result = await simulated_tools.simulate_rag_tool("duplicate charge")
    assert result["status"] == 200
    assert result["simulated"] is True
    assert result["documents"][0]["relevance_score"] == pytest.approx(0.94)
    assert result["reranker"] == "jev"
    assert result["model"] == "jev-latest"
    assert json.loads(result["raw_result"]) == result["documents"]
    assert "atenxion_bank_agent/combined_atenxionbank.md" in result["knowledge_base_files"]


@pytest.mark.asyncio
async def test_extraction_simulator_keeps_source_evidence_and_missing_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def generated(**_kwargs: object) -> simulated_tools.ExtractionSimulation:
        return simulated_tools.ExtractionSimulation.model_validate(
            {
                "extracted": {
                    "invoice_id": "INV-104",
                    "supplier": "Brillar Supplies",
                    "subtotal": "90.00",
                    "tax": "9.00",
                    "total_payable": "99.00",
                    "currency": "SGD",
                    "due_date": None,
                },
                "parse_errors": ["due_date is missing"],
            }
        )

    monkeypatch.setattr(simulated_tools, "_generate_json", generated)
    result = await simulated_tools.simulate_extraction_tool(
        "Invoice INV-104. Total payable SGD 99.00.",
        "Extract the invoice",
    )
    assert result["total_payable"] == "99.00"
    assert result["due_date"] is None
    assert result["source_text"].startswith("Invoice INV-104")
    assert result["parse_errors"] == ["due_date is missing"]
    assert result["task_id"].startswith("sim-extract-")
