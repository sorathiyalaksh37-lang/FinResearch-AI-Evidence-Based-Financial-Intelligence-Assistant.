"""Deterministic evidence normalization and deduplication (Phase 6, Step 6.2)."""

from __future__ import annotations

from typing import Sequence

from backend.app.retrieval.cross_encoder_reranker import RerankedCandidate, RerankingResponse
from backend.app.retrieval.financial_metric_retrieval import (
    FinancialMetricRecord,
    FinancialMetricRetrievalResponse,
)
from backend.app.retrieval.hybrid_rrf import FusedCandidate, HybridSearchResponse
from backend.app.schemas.context import (
    CitationReference,
    ContextBuildWarning,
    ContextExclusionRecord,
    ContextWarningCode,
    EvidenceType,
    FinancialMetricEvidence,
    FinancialScope,
    NarrativeEvidence,
)


def _metric_provenance_key(rec: FinancialMetricRecord) -> tuple[str, str | None, str | None, str, str, str, str]:
    return (
        rec.document_id,
        rec.source_fact_identifier,
        rec.source_table_id,
        rec.metric_code,
        rec.fiscal_year,
        rec.reporting_basis,
        rec.currency,
    )


def _citation_type_for_metric(rec: FinancialMetricRecord) -> str:
    if rec.source_html_anchor or rec.accession_number:
        return "SECTION_AND_HTML_ANCHOR"
    if rec.source_page_number is not None:
        return "PAGE_NUMBER"
    return f"SQL_METRIC_{rec.source_format}"


def _narrative_score_key(item: NarrativeEvidence) -> tuple[float, float]:
    rerank = item.reranker_score if item.reranker_score is not None else float("-inf")
    rrf = item.rrf_score if item.rrf_score is not None else float("-inf")
    return (rerank, rrf)


def normalize_and_deduplicate_narrative(
    *,
    hybrid_response: HybridSearchResponse | None,
    rerank_response: RerankingResponse | None,
) -> tuple[list[NarrativeEvidence], list[ContextExclusionRecord], list[ContextBuildWarning]]:
    """Normalize and deduplicate chunk candidates deterministically by chunk_id."""
    raw_candidates: Sequence[FusedCandidate | RerankedCandidate] = []
    if rerank_response is not None and rerank_response.candidates:
        raw_candidates = rerank_response.candidates
    elif hybrid_response is not None:
        raw_candidates = hybrid_response.candidates

    dedup_map: dict[str, NarrativeEvidence] = {}
    exclusions: list[ContextExclusionRecord] = []
    warnings: list[ContextBuildWarning] = []

    for idx, cand in enumerate(raw_candidates, start=1):
        if not cand.chunk_id or not cand.document_id or not cand.content.strip():
            exclusions.append(
                ContextExclusionRecord(
                    source_id=cand.chunk_id or f"unknown_chunk_{idx}",
                    evidence_type=EvidenceType.NARRATIVE_CHUNK,
                    reason="INVALID_METADATA",
                    token_count=0,
                    company_name=cand.company_name or None,
                    fiscal_year=cand.fiscal_year or None,
                )
            )
            warnings.append(
                ContextBuildWarning(
                    code=ContextWarningCode.INVALID_METADATA,
                    message=f"Excluded chunk '{cand.chunk_id}' due to empty content or missing identifiers.",
                )
            )
            continue

        if isinstance(cand, RerankedCandidate):
            rrf_score = cand.original_rrf_score
            reranker_score = cand.reranker_score
        else:
            rrf_score = cand.rrf_score
            reranker_score = None

        item = NarrativeEvidence(
            evidence_id=f"TEMP-C-{cand.chunk_id}",
            scope=FinancialScope(
                company_name=cand.company_name,
                ticker_symbol=cand.ticker_symbol,
                fiscal_year=cand.fiscal_year,
                reporting_basis=cand.reporting_basis,
                reporting_period=cand.reporting_period,
                reporting_currency=cand.reporting_currency,
                accounting_standard=cand.accounting_standard,
            ),
            citation=CitationReference(
                document_id=cand.document_id,
                citation_reference_type=cand.citation_reference_type,
                page_number=cand.page_number,
                page_numbers=list(cand.page_numbers or []),
                html_anchor=cand.html_anchor,
                sec_accession_number=cand.sec_accession_number,
                table_id=cand.table_id,
            ),
            priority_rank=idx,
            token_count=0,
            chunk_id=cand.chunk_id,
            chunk_type=cand.chunk_type,
            section_title=cand.section_title,
            content=cand.content,
            rrf_score=rrf_score,
            reranker_score=reranker_score,
            dense_rank=cand.dense_rank,
            fts_rank=cand.fts_rank,
        )

        existing = dedup_map.get(cand.chunk_id)
        if existing is None:
            dedup_map[cand.chunk_id] = item
        else:
            if _narrative_score_key(item) > _narrative_score_key(existing):
                exclusions.append(
                    ContextExclusionRecord(
                        source_id=existing.chunk_id,
                        evidence_type=EvidenceType.NARRATIVE_CHUNK,
                        reason="DUPLICATE",
                        token_count=0,
                        company_name=existing.scope.company_name,
                        fiscal_year=existing.scope.fiscal_year,
                    )
                )
                dedup_map[cand.chunk_id] = item
            else:
                exclusions.append(
                    ContextExclusionRecord(
                        source_id=item.chunk_id,
                        evidence_type=EvidenceType.NARRATIVE_CHUNK,
                        reason="DUPLICATE",
                        token_count=0,
                        company_name=item.scope.company_name,
                        fiscal_year=item.scope.fiscal_year,
                    )
                )

    return list(dedup_map.values()), exclusions, warnings


def normalize_and_deduplicate_metrics(
    *,
    metric_response: FinancialMetricRetrievalResponse | None,
) -> tuple[list[FinancialMetricEvidence], list[ContextExclusionRecord], list[ContextBuildWarning]]:
    """Normalize and deduplicate SQL metric records without merging distinct provenance."""
    if metric_response is None:
        return [], [], []

    seen_metric_ids: set[int] = set()
    seen_provenance: set[tuple[str, str | None, str | None, str, str, str, str]] = set()
    items: list[FinancialMetricEvidence] = []
    exclusions: list[ContextExclusionRecord] = []
    warnings: list[ContextBuildWarning] = []

    for idx, rec in enumerate(metric_response.records, start=1):
        prov_key = _metric_provenance_key(rec)
        if rec.metric_id in seen_metric_ids or (
            (rec.source_fact_identifier is not None or rec.source_table_id is not None)
            and prov_key in seen_provenance
        ):
            exclusions.append(
                ContextExclusionRecord(
                    source_id=str(rec.metric_id),
                    evidence_type=EvidenceType.SQL_METRIC,
                    reason="DUPLICATE",
                    token_count=0,
                    company_name=rec.company_name,
                    fiscal_year=rec.fiscal_year,
                )
            )
            continue

        seen_metric_ids.add(rec.metric_id)
        if rec.source_fact_identifier is not None or rec.source_table_id is not None:
            seen_provenance.add(prov_key)

        items.append(
            FinancialMetricEvidence(
                evidence_id=f"TEMP-M-{rec.metric_id}",
                scope=FinancialScope(
                    company_name=rec.company_name,
                    ticker_symbol=rec.ticker_symbol,
                    fiscal_year=rec.fiscal_year,
                    reporting_basis=rec.reporting_basis,
                    reporting_period=rec.fiscal_year,
                    reporting_currency=rec.currency,
                    accounting_standard=rec.accounting_standard,
                ),
                citation=CitationReference(
                    document_id=rec.document_id,
                    citation_reference_type=_citation_type_for_metric(rec),
                    page_number=rec.source_page_number,
                    page_numbers=[rec.source_page_number] if rec.source_page_number is not None else [],
                    html_anchor=rec.source_html_anchor,
                    sec_accession_number=rec.accession_number,
                    table_id=rec.source_table_id,
                    source_fact_identifier=rec.source_fact_identifier,
                    metric_id=rec.metric_id,
                ),
                priority_rank=idx,
                token_count=0,
                metric_id=rec.metric_id,
                metric_code=rec.metric_code,
                metric_name=rec.metric_name,
                raw_value=rec.raw_value,
                normalized_value=rec.normalized_value,
                scale_multiplier=rec.scale_multiplier,
                currency=rec.currency,
                unit=rec.unit,
                period_type=rec.period_type,
                period_start=rec.period_start,
                period_end=rec.period_end,
                validation_status=rec.validation_status,
                is_restated=rec.is_restated,
            )
        )

    return items, exclusions, warnings
