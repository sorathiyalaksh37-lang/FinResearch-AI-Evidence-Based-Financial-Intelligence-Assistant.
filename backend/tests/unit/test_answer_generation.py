"""Unit tests for grounded answer generation service (C. 17-35)."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import pytest

from backend.app.answer_generation import (
    AnswerGenerationStatus,
    FinancialAnswerRequest,
    compute_deterministic_calculations,
    generate_financial_answer,
)
from backend.app.llm import LLMClient, LLMCompletionStatus, LLMModelInfo, LLMRequest, LLMResponse, LLMUsage
from backend.app.retrieval.financial_metric_retrieval import (
    FinancialMetricQuery,
    FinancialMetricRecord,
    FinancialMetricRetrievalResponse,
    FinancialMetricRetrievalStatus,
)
from backend.app.retrieval.hybrid_rrf import FusedCandidate, HybridSearchResponse, RRFConfigSummary
from backend.app.retrieval.metadata_filter import SharedMetadataFilter
from backend.app.retrieval.query_preprocessor import preprocess_query
from backend.app.schemas.context import CitationReference, FinancialMetricEvidence, FinancialScope


class _StubLLMClient(LLMClient):
    def __init__(self, response_text: str | None = None, *, exc: Exception | None = None) -> None:
        self._text = response_text
        self._exc = exc
        self.last_request: LLMRequest | None = None

    @property
    def provider_name(self) -> str:
        return "ollama"

    def model_info(self) -> LLMModelInfo:
        return LLMModelInfo(provider="ollama", model="qwen3.5:4b", api_interface="ollama.POST /api/chat")

    def generate(self, request: LLMRequest) -> LLMResponse:
        self.last_request = request
        if self._exc is not None:
            raise self._exc
        return LLMResponse(
            text=self._text or "{}",
            model="qwen3.5:4b",
            provider="ollama",
            usage=LLMUsage(input_tokens=150, output_tokens=40, total_tokens=190),
            status=LLMCompletionStatus.COMPLETED,
            finish_reason="stop",
            latency_ms=42.0,
            attempts=1,
        )


def _chunk(cid: str, *, ticker: str = "AAPL", company: str = "Apple Inc.", fy: str = "FY2025", currency: str = "USD", basis: str = "CONSOLIDATED", chunk_type: str = "narrative") -> FusedCandidate:
    return FusedCandidate(
        chunk_id=cid,
        document_id=f"{ticker.lower()}-10k-{fy.lower()}",
        content=f"{company} {fy} financial disclosure in {currency}.",
        section_title="Item 7",
        ticker_symbol=ticker,
        fiscal_year=fy,
        reporting_currency=currency,
        accounting_standard="U.S. GAAP" if currency == "USD" else "Ind AS",
        reporting_basis=basis,
        chunk_type=chunk_type,
        reporting_period=fy,
        company_name=company,
        citation_reference_type="SECTION_AND_HTML_ANCHOR",
        html_anchor="sec-1",
        sec_accession_number="0000320193-25-000079",
        best_rank=1,
        rrf_score=0.05,
    )


def _metric(mid: int, *, ticker: str = "AAPL", company: str = "Apple Inc.", fy: str = "FY2025", val: Decimal = Decimal("100"), currency: str = "USD", basis: str = "CONSOLIDATED") -> FinancialMetricRecord:
    return FinancialMetricRecord(
        metric_id=mid,
        document_id=f"{ticker.lower()}-10k-{fy.lower()}",
        ticker_symbol=ticker,
        company_name=company,
        metric_code="REVENUE",
        metric_name="Revenue",
        source_concept="us-gaap:Revenues",
        raw_value=str(val),
        normalized_value=val,
        currency=currency,
        unit=currency,
        scale_multiplier=Decimal("1"),
        fiscal_year=fy,
        period_type="DURATION",
        reporting_basis=basis,
        accounting_standard="U.S. GAAP" if currency == "USD" else "Ind AS",
        source_format="HTML_IXBRL",
        source_html_anchor="stmt",
        accession_number="0000320193-25-000079",
        source_fact_identifier=f"fact-{mid}",
        validation_status="VERIFIED",
    )


def _hybrid_fn(chunks: list[FusedCandidate]):
    def _fn(q: str, database_url: str | None = None) -> HybridSearchResponse:
        pq = preprocess_query(q)
        return HybridSearchResponse(
            original_query=q,
            preprocessed_query=pq,
            metadata_filters=SharedMetadataFilter(),
            dense_status="OK",
            fts_status="OK",
            dense_candidate_count=len(chunks),
            fts_candidate_count=0,
            unique_candidate_count=len(chunks),
            final_candidate_count=len(chunks),
            rrf_config=RRFConfigSummary(k=20, dense_weight=1.0, fts_weight=1.0, dense_top_k=40, fts_top_k=40, final_top_k=25),
            dense_latency_ms=5.0,
            fts_latency_ms=0.0,
            fusion_latency_ms=0.1,
            total_latency_ms=5.1,
            candidates=chunks,
        )

    return _fn


def _metric_fn(records: list[FinancialMetricRecord], status: FinancialMetricRetrievalStatus = FinancialMetricRetrievalStatus.FOUND):
    def _fn(q: str, database_url: str | None = None) -> FinancialMetricRetrievalResponse:
        return FinancialMetricRetrievalResponse(
            status=status,
            applied_query=FinancialMetricQuery(),
            record_count=len(records),
            records=records,
        )

    return _fn


def _valid_answer_json(evid_id: str = "EVID-M001", *, confidence: str = "high") -> str:
    return json.dumps(
        {
            "answer_text": f"Reported figure supported by [{evid_id}].",
            "key_findings": [f"Finding [{evid_id}]."],
            "evidence_references": [{"evidence_id": evid_id, "claim_summary": "Reported value", "is_verified": True}],
            "calculations": [],
            "limitations": [],
            "warnings": [],
            "confidence": confidence,
        }
    )


@pytest.mark.parametrize(
    "question,expected_prompt",
    [
        ("What was Apple's FY2025 revenue?", "financial_metric_qa"),
        ("Compare Apple and Microsoft revenue in FY2025.", "company_comparison"),
        ("Summarize Microsoft's FY2025 annual report performance.", "financial_report_summarization"),
        ("Explain Apple's accounting policy for revenue recognition.", "accounting_explanation"),
        ("What major financial risks does Microsoft disclose in FY2025?", "risk_and_uncertainty_analysis"),
        ("Search filings for cloud strategy.", "general_financial_research"),
    ],
)
def test_17_to_25_intent_prompt_selection_and_validation(question: str, expected_prompt: str) -> None:
    llm = _StubLLMClient(_valid_answer_json("EVID-C001"))
    resp = generate_financial_answer(
        FinancialAnswerRequest(question=question),
        llm_client=llm,
        hybrid_fn=_hybrid_fn([_chunk("c1")]),
        metric_fn=_metric_fn([_metric(1)]),
    )
    assert resp.status == AnswerGenerationStatus.SUCCESS
    assert resp.prompt_name == expected_prompt
    assert resp.prompt_version == "1.0.0"
    assert resp.answer is not None
    assert resp.citation_verification is not None
    assert len(resp.citation_verification.verified_citations) >= 1
    assert resp.citation_verification.overall_status.value in {"VERIFIED", "PARTIALLY_VERIFIED"}
    assert resp.llm_usage is not None and resp.llm_usage.total_tokens == 190


def test_26_invalid_json_fails_cleanly() -> None:
    llm = _StubLLMClient("not valid json")
    resp = generate_financial_answer(
        FinancialAnswerRequest(question="What was Apple's FY2025 revenue?"),
        llm_client=llm,
        hybrid_fn=_hybrid_fn([_chunk("c1")]),
        metric_fn=_metric_fn([_metric(1)]),
    )
    assert resp.status == AnswerGenerationStatus.FAILED
    assert resp.error_message is not None


def test_27_unknown_evidence_id_flagged() -> None:
    llm = _StubLLMClient(_valid_answer_json("EVID-M999"))
    resp = generate_financial_answer(
        FinancialAnswerRequest(question="What was Apple's FY2025 revenue?"),
        llm_client=llm,
        hybrid_fn=_hybrid_fn([_chunk("c1")]),
        metric_fn=_metric_fn([_metric(1)]),
    )
    assert resp.status == AnswerGenerationStatus.SUCCESS
    assert any("UNKNOWN_EVIDENCE_ID_REFERENCED" in w for w in resp.warnings)


def test_28_29_insufficient_evidence_and_retrieval_failure() -> None:
    llm = _StubLLMClient(_valid_answer_json())

    def failing_hybrid(q: str, database_url: str | None = None) -> Any:
        raise RuntimeError("pgvector down")

    resp = generate_financial_answer(
        FinancialAnswerRequest(question="What was Apple's FY2025 revenue?"),
        llm_client=llm,
        hybrid_fn=failing_hybrid,
        metric_fn=_metric_fn([], FinancialMetricRetrievalStatus.NOT_FOUND),
    )
    assert resp.status == AnswerGenerationStatus.INSUFFICIENT_EVIDENCE
    assert resp.answer is not None and resp.answer.confidence.value == "insufficient_evidence"
    assert llm.last_request is None  # LLM must not be called when evidence is empty


def test_30_31_32_33_conflicts_currency_basis_period_warnings() -> None:
    llm = _StubLLMClient(_valid_answer_json("EVID-M001"))
    m_aapl_25 = _metric(1, ticker="AAPL", fy="FY2025", val=Decimal("100"), currency="USD", basis="CONSOLIDATED")
    m_aapl_conflict = _metric(2, ticker="AAPL", fy="FY2025", val=Decimal("105"), currency="USD", basis="CONSOLIDATED")
    m_tcs_24 = _metric(3, ticker="TCS", company="Tata Consultancy Services Limited", fy="FY2024", val=Decimal("200"), currency="INR", basis="STANDALONE")

    resp = generate_financial_answer(
        FinancialAnswerRequest(question="Compare Apple and TCS revenue."),
        llm_client=llm,
        hybrid_fn=_hybrid_fn([]),
        metric_fn=_metric_fn([m_aapl_25, m_aapl_conflict, m_tcs_24]),
    )
    joined_warnings = "\n".join(resp.warnings)
    assert "METRIC_VALUE_CONFLICT" in joined_warnings
    assert "CURRENCY_MISMATCH" in joined_warnings
    assert "REPORTING_BASIS_MIXED" in joined_warnings


def test_34_35_deterministic_calculations_and_evidence_preservation() -> None:
    m24 = FinancialMetricEvidence(
        evidence_id="EVID-M001",
        scope=FinancialScope(company_name="Apple Inc.", ticker_symbol="AAPL", fiscal_year="FY2024", reporting_basis="CONSOLIDATED", reporting_currency="USD"),
        citation=CitationReference(document_id="aapl-10k-fy2024", citation_reference_type="SECTION_AND_HTML_ANCHOR", metric_id=1),
        priority_rank=1,
        token_count=50,
        metric_id=1,
        metric_code="REVENUE",
        metric_name="Revenue",
        raw_value="100",
        normalized_value=Decimal("100"),
        scale_multiplier=Decimal("1"),
        currency="USD",
        unit="USD",
        period_type="DURATION",
        validation_status="VERIFIED",
    )
    m25 = FinancialMetricEvidence(
        evidence_id="EVID-M002",
        scope=FinancialScope(company_name="Apple Inc.", ticker_symbol="AAPL", fiscal_year="FY2025", reporting_basis="CONSOLIDATED", reporting_currency="USD"),
        citation=CitationReference(document_id="aapl-10k-fy2025", citation_reference_type="SECTION_AND_HTML_ANCHOR", metric_id=2),
        priority_rank=2,
        token_count=50,
        metric_id=2,
        metric_code="REVENUE",
        metric_name="Revenue",
        raw_value="125",
        normalized_value=Decimal("125"),
        scale_multiplier=Decimal("1"),
        currency="USD",
        unit="USD",
        period_type="DURATION",
        validation_status="VERIFIED",
    )
    steps, notes = compute_deterministic_calculations([m24, m25])
    assert len(steps) == 2
    assert steps[0].result_value == "25.00"
    assert steps[1].result_value == "25.00%"
    assert steps[0].input_evidence_ids == ["EVID-M001", "EVID-M002"]
    assert notes == []
