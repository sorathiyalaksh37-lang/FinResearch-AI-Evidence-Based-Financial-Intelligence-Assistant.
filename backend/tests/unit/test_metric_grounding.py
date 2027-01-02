"""Unit tests for deterministic SQL metric grounding & response merging."""

from __future__ import annotations

import json
from decimal import Decimal

from backend.app.answer_generation import (
    AnswerGenerationStatus,
    FinancialAnswerRequest,
    generate_financial_answer,
    select_authoritative_sql_metrics,
)
from backend.app.llm import LLMClient, LLMCompletionStatus, LLMModelInfo, LLMRequest, LLMResponse, LLMUsage
from backend.app.prompts import AnswerConfidence
from backend.app.retrieval.financial_metric_retrieval import (
    FinancialMetricQuery,
    FinancialMetricRecord,
    FinancialMetricRetrievalResponse,
    FinancialMetricRetrievalStatus,
)
from backend.app.retrieval.hybrid_rrf import FusedCandidate, HybridSearchResponse, RRFConfigSummary
from backend.app.retrieval.metadata_filter import SharedMetadataFilter
from backend.app.retrieval.query_preprocessor import preprocess_query
from backend.app.schemas.citation import CitationVerificationStatus
from backend.app.schemas.context import CitationReference, FinancialMetricEvidence, FinancialScope


class _StubLLM(LLMClient):
    def __init__(self, payload: dict) -> None:
        self._payload = json.dumps(payload)

    @property
    def provider_name(self) -> str:
        return "ollama"

    def model_info(self) -> LLMModelInfo:
        return LLMModelInfo(provider="ollama", model="qwen2.5:3b-instruct", api_interface="ollama.POST /api/chat")

    def generate(self, request: LLMRequest) -> LLMResponse:
        return LLMResponse(
            text=self._payload,
            model="qwen2.5:3b-instruct",
            provider="ollama",
            usage=LLMUsage(input_tokens=100, output_tokens=20, total_tokens=120),
            status=LLMCompletionStatus.COMPLETED,
            finish_reason="stop",
            latency_ms=10.0,
            attempts=1,
        )


def _metric_rec(
    mid: int = 1,
    *,
    ticker: str = "AAPL",
    company: str = "Apple Inc.",
    fy: str = "FY2025",
    metric_code: str = "REVENUE",
    val: Decimal = Decimal("416161000000.000000"),
    currency: str = "USD",
    basis: str = "CONSOLIDATED",
) -> FinancialMetricRecord:
    return FinancialMetricRecord(
        metric_id=mid,
        document_id=f"{ticker.lower()}-10k-{fy.lower()}",
        ticker_symbol=ticker,
        company_name=company,
        metric_code=metric_code,
        metric_name="Total Revenue",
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
        source_fact_identifier=f"f-{mid}",
        validation_status="VERIFIED",
    )


def _empty_hybrid(q: str, database_url: str | None = None) -> HybridSearchResponse:
    return HybridSearchResponse(
        original_query=q,
        preprocessed_query=preprocess_query(q),
        metadata_filters=SharedMetadataFilter(),
        dense_status="OK",
        fts_status="OK",
        dense_candidate_count=0,
        fts_candidate_count=0,
        unique_candidate_count=0,
        final_candidate_count=0,
        rrf_config=RRFConfigSummary(k=20, dense_weight=1.0, fts_weight=1.0, dense_top_k=40, fts_top_k=40, final_top_k=25),
        dense_latency_ms=1.0,
        fts_latency_ms=1.0,
        fusion_latency_ms=0.1,
        total_latency_ms=2.1,
        candidates=[],
    )


def _metric_fn(records: list[FinancialMetricRecord], status: FinancialMetricRetrievalStatus = FinancialMetricRetrievalStatus.FOUND):
    def _fn(q: str, database_url: str | None = None) -> FinancialMetricRetrievalResponse:
        return FinancialMetricRetrievalResponse(status=status, applied_query=FinancialMetricQuery(), record_count=len(records), records=records)
    return _fn


def test_sql_metric_populates_when_llm_returns_empty_and_insufficient() -> None:
    # Reproduces the exact qwen2.5:3b-instruct failure mode
    llm = _StubLLM({
        "answer_text": "Apple recognizes revenue upon transfer of control.",
        "key_findings": [],
        "evidence_references": [],
        "calculations": [],
        "limitations": [],
        "warnings": [],
        "confidence": "insufficient_evidence",
    })
    resp = generate_financial_answer(
        FinancialAnswerRequest(question="What was Apple's revenue in FY2025?"),
        llm_client=llm,
        hybrid_fn=_empty_hybrid,
        metric_fn=_metric_fn([_metric_rec(1)]),
    )
    assert resp.status == AnswerGenerationStatus.SUCCESS
    assert resp.answer is not None
    assert resp.answer.confidence == AnswerConfidence.HIGH
    assert "416161000000.000000 USD" in resp.answer.key_findings[0]
    assert resp.answer.evidence_references[0].evidence_id == "EVID-M001"
    assert resp.citation_verification is not None
    assert resp.citation_verification.overall_status == CitationVerificationStatus.VERIFIED
    assert resp.answer.evidence_references[0].is_verified is True


def test_authoritative_sql_not_overridden_by_wrong_llm_number() -> None:
    llm = _StubLLM({
        "answer_text": "Apple revenue was 999999 USD [EVID-M001].",
        "key_findings": [],
        "evidence_references": [{"evidence_id": "EVID-M001", "claim_summary": "Apple FY2025 revenue"}],
        "confidence": "high",
    })
    resp = generate_financial_answer(
        FinancialAnswerRequest(question="What was Apple's revenue in FY2025?"),
        llm_client=llm,
        hybrid_fn=_empty_hybrid,
        metric_fn=_metric_fn([_metric_rec(1, val=Decimal("416161000000"))]),
    )
    assert resp.answer is not None
    assert "416161000000" in resp.answer.key_findings[0]
    assert resp.answer.answer_text.startswith("Apple Inc. (AAPL) reported Total Revenue of 416161000000 USD")


def test_conflicting_sql_records_never_silently_selected() -> None:
    llm = _StubLLM({
        "answer_text": "Conflicting values.",
        "key_findings": [],
        "evidence_references": [],
        "confidence": "low",
    })
    resp = generate_financial_answer(
        FinancialAnswerRequest(question="What was Apple's revenue in FY2025?"),
        llm_client=llm,
        hybrid_fn=_empty_hybrid,
        metric_fn=_metric_fn([
            _metric_rec(1, val=Decimal("416000000000")),
            _metric_rec(2, val=Decimal("420000000000")),
        ]),
    )
    assert resp.answer is not None
    assert resp.answer.confidence == AnswerConfidence.INSUFFICIENT_EVIDENCE
    assert any("SQL_METRIC_CONFLICT_UNRESOLVED" in w for w in resp.warnings)


def test_scope_filtering_rejects_wrong_fy_currency_and_basis() -> None:
    pq = preprocess_query("What was Apple's standalone USD revenue in FY2025?")
    wrong_fy = FinancialMetricEvidence(
        evidence_id="EVID-M001",
        scope=FinancialScope(company_name="Apple Inc.", ticker_symbol="AAPL", fiscal_year="FY2024", reporting_basis="STANDALONE", reporting_currency="USD"),
        citation=CitationReference(document_id="d1", citation_reference_type="SECTION_AND_HTML_ANCHOR", metric_id=1),
        priority_rank=1, token_count=50, metric_id=1, metric_code="REVENUE", metric_name="Revenue",
        raw_value="100", normalized_value=Decimal("100"), scale_multiplier=Decimal("1"),
        currency="USD", unit="USD", period_type="DURATION", validation_status="VERIFIED",
    )
    wrong_basis = wrong_fy.model_copy(deep=True)
    wrong_basis.scope.fiscal_year = "FY2025"
    wrong_basis.scope.reporting_basis = "CONSOLIDATED"

    summary = select_authoritative_sql_metrics(preprocessed_query=pq, metric_items=[wrong_fy, wrong_basis])
    assert summary.matched_metrics == []


def test_unknown_evidence_id_from_llm_remains_flagged() -> None:
    llm = _StubLLM({
        "answer_text": "Apple revenue [EVID-M999].",
        "key_findings": ["Hallucinated ref [EVID-M999]."],
        "evidence_references": [{"evidence_id": "EVID-M999", "claim_summary": "Fake"}],
        "confidence": "medium",
    })
    resp = generate_financial_answer(
        FinancialAnswerRequest(question="What was Apple's revenue in FY2025?"),
        llm_client=llm,
        hybrid_fn=_empty_hybrid,
        metric_fn=_metric_fn([_metric_rec(1)]),
    )
    assert resp.citation_verification is not None
    assert resp.citation_verification.unverified_count == 1
    assert any(w.code == "UNKNOWN_EVIDENCE_ID" for w in resp.citation_verification.warnings)
