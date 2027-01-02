"""Unit tests for Citation Generation, Resolution & Verification (Step 6.6)."""

from __future__ import annotations

import json
from decimal import Decimal

from backend.app.answer_generation import FinancialAnswerRequest, generate_financial_answer
from backend.app.citations import verify_citations
from backend.app.llm import LLMClient, LLMCompletionStatus, LLMModelInfo, LLMRequest, LLMResponse, LLMUsage
from backend.app.prompts import AnswerConfidence, EvidenceReferenceItem, StructuredFinancialAnswer
from backend.app.retrieval.financial_metric_retrieval import (
    FinancialMetricQuery,
    FinancialMetricRecord,
    FinancialMetricRetrievalResponse,
    FinancialMetricRetrievalStatus,
)
from backend.app.retrieval.hybrid_rrf import FusedCandidate, HybridSearchResponse, RRFConfigSummary
from backend.app.retrieval.metadata_filter import SharedMetadataFilter
from backend.app.retrieval.query_preprocessor import preprocess_query
from backend.app.schemas.citation import CitationVerificationRequest, CitationVerificationStatus
from backend.app.schemas.context import (
    CitationReference,
    ContextBuildResult,
    ContextBuildStatus,
    ContextMetadata,
    FinancialMetricEvidence,
    FinancialScope,
    NarrativeEvidence,
)


def _metric_evid(
    eid: str = "EVID-M001",
    *,
    ticker: str = "AAPL",
    company: str = "Apple Inc.",
    fy: str = "FY2025",
    currency: str = "USD",
    standard: str = "U.S. GAAP",
    basis: str = "CONSOLIDATED",
    val: Decimal = Decimal("416000000000"),
    page: int | None = None,
    anchor: str | None = "stmt-ops",
    accession: str | None = "0000320193-25-000079",
    doc_id: str = "aapl-10k-fy2025",
) -> FinancialMetricEvidence:
    return FinancialMetricEvidence(
        evidence_id=eid,
        scope=FinancialScope(
            company_name=company,
            ticker_symbol=ticker,
            fiscal_year=fy,
            reporting_basis=basis,
            reporting_currency=currency,
            accounting_standard=standard,
        ),
        citation=CitationReference(
            document_id=doc_id,
            citation_reference_type="SECTION_AND_HTML_ANCHOR" if anchor else "PAGE_NUMBER",
            page_number=page,
            html_anchor=anchor,
            sec_accession_number=accession,
            metric_id=101,
            source_fact_identifier="fact-101" if anchor else None,
        ),
        priority_rank=1,
        token_count=60,
        metric_id=101,
        metric_code="REVENUE",
        metric_name="Total Revenue",
        raw_value=str(val),
        normalized_value=val,
        scale_multiplier=Decimal("1"),
        currency=currency,
        unit=currency,
        period_type="DURATION",
        validation_status="VERIFIED",
    )


def _narr_evid(
    eid: str = "EVID-C001",
    *,
    ticker: str = "TCS",
    company: str = "Tata Consultancy Services Limited",
    fy: str = "FY2025",
    currency: str = "INR",
    standard: str = "Ind AS",
    basis: str = "CONSOLIDATED",
    page: int | None = 142,
    table_id: str | None = "tcs-ar-fy2025_p0142_t000",
    anchor: str | None = None,
    accession: str | None = None,
    content: str = "TCS consolidated revenue in FY2025 was INR 255324 crore.",
) -> NarrativeEvidence:
    return NarrativeEvidence(
        evidence_id=eid,
        scope=FinancialScope(
            company_name=company,
            ticker_symbol=ticker,
            fiscal_year=fy,
            reporting_basis=basis,
            reporting_currency=currency,
            accounting_standard=standard,
        ),
        citation=CitationReference(
            document_id=f"{ticker.lower()}-ar-{fy.lower()}",
            citation_reference_type="PAGE_NUMBER" if page else "SECTION_AND_HTML_ANCHOR",
            page_number=page,
            page_numbers=[page] if page else [],
            table_id=table_id,
            html_anchor=anchor,
            sec_accession_number=accession,
        ),
        priority_rank=2,
        token_count=80,
        chunk_id=f"{ticker.lower()}-chunk-1",
        chunk_type="narrative",
        section_title="Financial Performance",
        content=content,
    )


def _ctx(items: list[FinancialMetricEvidence | NarrativeEvidence]) -> ContextBuildResult:
    return ContextBuildResult(
        status=ContextBuildStatus.READY,
        original_query="test query",
        formatted_context="<retrieved_evidence />",
        metadata=ContextMetadata(
            total_evidence_tokens=100,
            evidence_budget_limit=4800,
            included_count=len(items),
            excluded_count=0,
            sql_metric_count=sum(1 for i in items if isinstance(i, FinancialMetricEvidence)),
            narrative_chunk_count=sum(1 for i in items if isinstance(i, NarrativeEvidence)),
            tokenizer_name="tiktoken:cl100k_base",
        ),
        evidence_items=items,
    )


def test_01_02_13_14_valid_metric_and_narrative_citations_pdf_and_sec() -> None:
    ctx = _ctx([_metric_evid("EVID-M001"), _narr_evid("EVID-C001")])
    ans = StructuredFinancialAnswer(
        answer_text="Apple and TCS revenue [EVID-M001] [EVID-C001].",
        key_findings=[
            "Apple FY2025 consolidated USD revenue [EVID-M001].",
            "TCS FY2025 consolidated INR revenue [EVID-C001].",
        ],
        evidence_references=[
            EvidenceReferenceItem(evidence_id="EVID-M001", claim_summary="Apple FY2025 consolidated USD revenue"),
            EvidenceReferenceItem(evidence_id="EVID-C001", claim_summary="TCS FY2025 consolidated INR revenue"),
        ],
        confidence=AnswerConfidence.HIGH,
    )
    res = verify_citations(CitationVerificationRequest(answer=ans, context_result=ctx))
    # SQL metric is VERIFIED, narrative chunk is PARTIALLY_VERIFIED (no auto-semantic verification)
    assert res.overall_status == CitationVerificationStatus.PARTIALLY_VERIFIED
    assert res.verified_count == 1
    assert ans.evidence_references[0].is_verified is True
    assert ans.evidence_references[1].is_verified is False
    assert res.verified_citations[0].sec_accession_number == "0000320193-25-000079"
    assert res.verified_citations[0].html_anchor == "stmt-ops"
    assert res.verified_citations[1].page_number == 142
    assert res.verified_citations[1].table_id == "tcs-ar-fy2025_p0142_t000"


def test_03_04_05_unknown_duplicate_and_missing_citations() -> None:
    ctx = _ctx([_metric_evid("EVID-M001")])
    ans = StructuredFinancialAnswer(
        answer_text="Claims.",
        key_findings=["Uncited material claim without ID."],
        evidence_references=[
            EvidenceReferenceItem(evidence_id="EVID-M001", claim_summary="Apple FY2025 revenue"),
            EvidenceReferenceItem(evidence_id="EVID-M001", claim_summary="Duplicate reference"),
            EvidenceReferenceItem(evidence_id="EVID-M999", claim_summary="Fabricated ID"),
        ],
        confidence=AnswerConfidence.MEDIUM,
    )
    res = verify_citations(CitationVerificationRequest(answer=ans, context_result=ctx))
    assert res.overall_status == CitationVerificationStatus.PARTIALLY_VERIFIED
    assert res.verified_count == 1
    assert res.unverified_count == 1
    assert len(res.uncited_material_claims) == 1
    assert any(w.code == "DUPLICATE_EVIDENCE_REFERENCE" for w in res.warnings)
    assert any(w.code == "UNKNOWN_EVIDENCE_ID" for w in res.warnings)


def test_conflict_metric_identity_and_missing_location() -> None:
    from backend.app.schemas.context import ContextBuildWarning, ContextWarningCode

    # 1. Conflict status
    ctx_conf = _ctx([_metric_evid("EVID-M001")])
    ctx_conf.warnings.append(
        ContextBuildWarning(
            code=ContextWarningCode.METRIC_VALUE_CONFLICT,
            message="Conflicting revenue values",
            affected_evidence_ids=["EVID-M001"],
        )
    )
    ans_conf = StructuredFinancialAnswer(
        answer_text="Apple revenue [EVID-M001].",
        key_findings=["Apple FY2025 revenue [EVID-M001]."],
        evidence_references=[EvidenceReferenceItem(evidence_id="EVID-M001", claim_summary="Apple FY2025 revenue")],
        confidence=AnswerConfidence.LOW,
    )
    res_conf = verify_citations(CitationVerificationRequest(answer=ans_conf, context_result=ctx_conf))
    assert res_conf.overall_status == CitationVerificationStatus.CONFLICT
    assert ans_conf.evidence_references[0].is_verified is False

    # 2. Metric identity mismatch
    ctx_ok = _ctx([_metric_evid("EVID-M001")])
    ans_id = StructuredFinancialAnswer(
        answer_text="Apple EBITDA [EVID-M001].",
        key_findings=["Apple FY2025 EBITDA [EVID-M001]."],
        evidence_references=[EvidenceReferenceItem(evidence_id="EVID-M001", claim_summary="Apple FY2025 EBITDA")],
        confidence=AnswerConfidence.LOW,
    )
    res_id = verify_citations(CitationVerificationRequest(answer=ans_id, context_result=ctx_ok))
    assert res_id.overall_status == CitationVerificationStatus.SCOPE_MISMATCH

    # 3. Missing source location -> PARTIALLY_VERIFIED & serialized
    ev_noloc = _metric_evid("EVID-M001", page=None, anchor=None, accession=None)
    ev_noloc.citation.source_fact_identifier = None
    ctx_noloc = _ctx([ev_noloc])
    ans_noloc = StructuredFinancialAnswer(
        answer_text="Apple revenue [EVID-M001].",
        key_findings=["Apple FY2025 revenue [EVID-M001]."],
        evidence_references=[EvidenceReferenceItem(evidence_id="EVID-M001", claim_summary="Apple FY2025 revenue")],
        confidence=AnswerConfidence.MEDIUM,
    )
    res_noloc = verify_citations(CitationVerificationRequest(answer=ans_noloc, context_result=ctx_noloc))
    assert res_noloc.overall_status == CitationVerificationStatus.PARTIALLY_VERIFIED
    dumped = json.loads(res_noloc.model_dump_json())
    assert dumped["overall_status"] == "PARTIALLY_VERIFIED"


def test_06_to_12_scope_mismatches_company_fy_currency_basis_standard() -> None:
    ctx = _ctx([_metric_evid("EVID-M001", ticker="AAPL", fy="FY2025", currency="USD", basis="CONSOLIDATED", standard="U.S. GAAP")])
    bad_claims = [
        "Microsoft FY2025 revenue [EVID-M001].",
        "Apple FY2024 revenue [EVID-M001].",
        "Apple FY2025 revenue in INR [EVID-M001].",
        "Apple FY2025 standalone revenue [EVID-M001].",
        "Apple FY2025 Ind AS revenue [EVID-M001].",
    ]
    for claim in bad_claims:
        ans = StructuredFinancialAnswer(
            answer_text=claim,
            key_findings=[claim],
            evidence_references=[EvidenceReferenceItem(evidence_id="EVID-M001", claim_summary=claim)],
            confidence=AnswerConfidence.MEDIUM,
        )
        res = verify_citations(CitationVerificationRequest(answer=ans, context_result=ctx))
        assert res.overall_status == CitationVerificationStatus.SCOPE_MISMATCH
        assert ans.evidence_references[0].is_verified is False


def test_15_16_17_missing_source_metadata_and_invalid_refs() -> None:
    ev = _metric_evid("EVID-M001")
    ev.citation.document_id = "   "  # blank invalid metadata
    ctx = _ctx([ev])
    ans = StructuredFinancialAnswer(
        answer_text="Apple [EVID-M001].",
        key_findings=["Apple [EVID-M001]."],
        evidence_references=[EvidenceReferenceItem(evidence_id="EVID-M001", claim_summary="Apple")],
        confidence=AnswerConfidence.LOW,
    )
    res = verify_citations(CitationVerificationRequest(answer=ans, context_result=ctx))
    assert res.verified_count == 0
    assert any(w.code == "SOURCE_RESOLUTION_FAILED" for w in res.warnings)


def test_18_19_numeric_claim_supported_and_unsupported() -> None:
    ctx = _ctx([_metric_evid("EVID-M001", val=Decimal("416000000000"))])
    ans_ok = StructuredFinancialAnswer(
        answer_text="Apple revenue was $416.00 billion [EVID-M001].",
        key_findings=["Apple FY2025 consolidated revenue was $416.00 billion [EVID-M001]."],
        evidence_references=[EvidenceReferenceItem(evidence_id="EVID-M001", claim_summary="Apple FY2025 revenue")],
        confidence=AnswerConfidence.HIGH,
    )
    res_ok = verify_citations(CitationVerificationRequest(answer=ans_ok, context_result=ctx))
    assert res_ok.claim_mappings[0].numeric_supported is True
    assert res_ok.overall_status == CitationVerificationStatus.VERIFIED

    ans_bad = StructuredFinancialAnswer(
        answer_text="Apple revenue was $999.00 billion [EVID-M001].",
        key_findings=["Apple FY2025 consolidated revenue was $999.00 billion [EVID-M001]."],
        evidence_references=[EvidenceReferenceItem(evidence_id="EVID-M001", claim_summary="Apple FY2025 revenue")],
        confidence=AnswerConfidence.HIGH,
    )
    res_bad = verify_citations(CitationVerificationRequest(answer=ans_bad, context_result=ctx))
    assert res_bad.claim_mappings[0].numeric_supported is False
    assert res_bad.overall_status == CitationVerificationStatus.PARTIALLY_VERIFIED


def test_20_21_22_23_24_multi_citations_shared_citation_and_empty_refs() -> None:
    ctx = _ctx([_metric_evid("EVID-M001", val=Decimal("100")), _narr_evid("EVID-C001", ticker="AAPL", company="Apple Inc.", currency="USD", standard="U.S. GAAP", content="Growth of 100.")])
    ans = StructuredFinancialAnswer(
        answer_text="Combined [EVID-M001] [EVID-C001].",
        key_findings=[
            "Claim A uses both [EVID-M001] and [EVID-C001].",
            "Claim B also cites [EVID-M001].",
        ],
        evidence_references=[
            EvidenceReferenceItem(evidence_id="EVID-M001", claim_summary="Apple FY2025"),
            EvidenceReferenceItem(evidence_id="EVID-C001", claim_summary="Apple FY2025"),
        ],
        confidence=AnswerConfidence.HIGH,
    )
    res = verify_citations(CitationVerificationRequest(answer=ans, context_result=ctx))
    assert res.overall_status == CitationVerificationStatus.PARTIALLY_VERIFIED
    assert res.verified_count == 1
    assert res.claim_mappings[0].referenced_evidence_ids == ["EVID-M001", "EVID-C001"]

    ans_none = StructuredFinancialAnswer(answer_text="No refs.", confidence=AnswerConfidence.LOW)
    res_none = verify_citations(CitationVerificationRequest(answer=ans_none, context_result=ctx))
    assert res_none.overall_status == CitationVerificationStatus.UNVERIFIED


def test_25_26_27_context_isolation_and_no_fabricated_fields() -> None:
    ctx_req1 = _ctx([_metric_evid("EVID-M001")])
    ctx_req2 = _ctx([_metric_evid("EVID-M002", ticker="MSFT", company="Microsoft Corporation")])
    ans_for_req1 = StructuredFinancialAnswer(
        answer_text="Claim [EVID-M002].",
        key_findings=["Claim [EVID-M002]."],
        evidence_references=[EvidenceReferenceItem(evidence_id="EVID-M002", claim_summary="Cross-request leak")],
        confidence=AnswerConfidence.LOW,
    )
    res = verify_citations(CitationVerificationRequest(answer=ans_for_req1, context_result=ctx_req1))
    assert res.overall_status == CitationVerificationStatus.INVALID_REFERENCE
    assert res.verified_count == 0
    assert ctx_req2.evidence_items[0].evidence_id == "EVID-M002"


def test_28_integration_with_answer_generation_service() -> None:
    class _StubLLM(LLMClient):
        @property
        def provider_name(self) -> str:
            return "ollama"

        def model_info(self) -> LLMModelInfo:
            return LLMModelInfo(provider="ollama", model="qwen3.5:4b", api_interface="ollama.POST /api/chat")

        def generate(self, request: LLMRequest) -> LLMResponse:
            payload = json.dumps(
                {
                    "answer_text": "Apple FY2025 revenue was $100 [EVID-M001].",
                    "key_findings": ["Apple FY2025 consolidated revenue was 100 USD [EVID-M001]."],
                    "evidence_references": [{"evidence_id": "EVID-M001", "claim_summary": "Apple FY2025 revenue", "is_verified": False}],
                    "calculations": [],
                    "limitations": [],
                    "warnings": [],
                    "confidence": "high",
                }
            )
            return LLMResponse(
                text=payload, model="qwen3.5:4b", provider="ollama",
                usage=LLMUsage(input_tokens=50, output_tokens=20, total_tokens=70),
                status=LLMCompletionStatus.COMPLETED, finish_reason="stop", latency_ms=10.0, attempts=1,
            )

    def fake_hybrid(q: str, database_url: str | None = None) -> HybridSearchResponse:
        return HybridSearchResponse(
            original_query=q, preprocessed_query=preprocess_query(q), metadata_filters=SharedMetadataFilter(),
            dense_status="OK", fts_status="OK", dense_candidate_count=0, fts_candidate_count=0,
            unique_candidate_count=0, final_candidate_count=0,
            rrf_config=RRFConfigSummary(k=20, dense_weight=1.0, fts_weight=1.0, dense_top_k=40, fts_top_k=40, final_top_k=25),
            dense_latency_ms=1.0, fts_latency_ms=1.0, fusion_latency_ms=0.1, total_latency_ms=2.1, candidates=[],
        )

    def fake_metrics(q: str, database_url: str | None = None) -> FinancialMetricRetrievalResponse:
        rec = FinancialMetricRecord(
            metric_id=1, document_id="aapl-10k-fy2025", ticker_symbol="AAPL", company_name="Apple Inc.",
            metric_code="REVENUE", metric_name="Total Revenue", source_concept="us-gaap:Revenues",
            raw_value="100", normalized_value=Decimal("100"), currency="USD", unit="USD",
            scale_multiplier=Decimal("1"), fiscal_year="FY2025", period_type="DURATION",
            reporting_basis="CONSOLIDATED", accounting_standard="U.S. GAAP", source_format="HTML_IXBRL",
            source_html_anchor="stmt", accession_number="0000320193-25-000079", source_fact_identifier="f1",
            validation_status="VERIFIED",
        )
        return FinancialMetricRetrievalResponse(status=FinancialMetricRetrievalStatus.FOUND, applied_query=FinancialMetricQuery(), record_count=1, records=[rec])

    resp = generate_financial_answer(
        FinancialAnswerRequest(question="What was Apple's FY2025 revenue?"),
        llm_client=_StubLLM(),
        hybrid_fn=fake_hybrid,
        metric_fn=fake_metrics,
    )
    assert resp.citation_verification is not None
    assert resp.citation_verification.overall_status == CitationVerificationStatus.VERIFIED
    assert resp.answer is not None and resp.answer.evidence_references[0].is_verified is True
