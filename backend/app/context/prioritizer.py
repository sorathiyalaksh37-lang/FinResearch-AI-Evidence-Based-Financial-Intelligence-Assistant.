"""Intent-driven deterministic financial evidence prioritization (Phase 6, Step 6.2)."""

from __future__ import annotations

from collections import defaultdict, deque

from backend.app.retrieval.query_preprocessor import PreprocessedQuery, QueryIntent
from backend.app.schemas.context import EvidenceItem, FinancialMetricEvidence, NarrativeEvidence

_METRIC_FIRST_INTENTS = {
    QueryIntent.METRIC_LOOKUP,
    QueryIntent.COMPANY_COMPARISON,
    QueryIntent.YEAR_COMPARISON,
    QueryIntent.MULTI_COMPANY_MULTI_YEAR_COMPARISON,
    QueryIntent.FINANCIAL_STATEMENT_LOOKUP,
}


def _scope_match_score(item: EvidenceItem, pq: PreprocessedQuery) -> int:
    """Higher score means better alignment with requested tickers, years, and basis."""
    score = 0
    if pq.extracted_tickers and item.scope.ticker_symbol in pq.extracted_tickers:
        score += 4
    if pq.fiscal_years and item.scope.fiscal_year in pq.fiscal_years:
        score += 4
    if pq.reporting_basis and item.scope.reporting_basis == pq.reporting_basis:
        score += 2
    elif not pq.reporting_basis and item.scope.reporting_basis == "CONSOLIDATED":
        score += 1
    return score


def _sort_metrics(metrics: list[FinancialMetricEvidence], pq: PreprocessedQuery) -> list[FinancialMetricEvidence]:
    def _key(m: FinancialMetricEvidence) -> tuple[int, int, str, str, str, int]:
        metric_match = 1 if (not pq.financial_metrics or m.metric_code in pq.financial_metrics) else 0
        return (
            -_scope_match_score(m, pq),
            -metric_match,
            m.scope.ticker_symbol,
            m.scope.fiscal_year,
            m.metric_code,
            m.metric_id,
        )

    return sorted(metrics, key=_key)


def _sort_narratives(narratives: list[NarrativeEvidence], pq: PreprocessedQuery) -> list[NarrativeEvidence]:
    intent = pq.query_intent

    def _chunk_type_pref(ct: str) -> int:
        if intent == QueryIntent.ACCOUNTING_POLICY:
            return 2 if ct == "accounting_note" else (1 if ct == "narrative" else 0)
        if intent in {QueryIntent.RISK_DISCLOSURE, QueryIntent.NARRATIVE_RESEARCH}:
            return 2 if ct == "narrative" else (1 if ct == "accounting_note" else 0)
        if intent == QueryIntent.FINANCIAL_STATEMENT_LOOKUP:
            return 2 if ct in {"table", "ixbrl_fact_group"} else 1
        return 0

    def _key(n: NarrativeEvidence) -> tuple[int, int, float, float, str]:
        rerank = n.reranker_score if n.reranker_score is not None else float("-inf")
        rrf = n.rrf_score if n.rrf_score is not None else 0.0
        return (
            -_scope_match_score(n, pq),
            -_chunk_type_pref(n.chunk_type),
            -rerank,
            -rrf,
            n.chunk_id,
        )

    return sorted(narratives, key=_key)


def _round_robin_balance(items: list[EvidenceItem], key_fn) -> list[EvidenceItem]:
    """Interleave items across groups (e.g., ticker or fiscal_year) so one group cannot starve others."""
    buckets: dict[str, deque[EvidenceItem]] = defaultdict(deque)
    order: list[str] = []
    for item in items:
        k = key_fn(item)
        if k not in buckets:
            order.append(k)
        buckets[k].append(item)

    balanced: list[EvidenceItem] = []
    while any(buckets[k] for k in order):
        for k in order:
            if buckets[k]:
                balanced.append(buckets[k].popleft())
    return balanced


def prioritize_evidence(
    *,
    preprocessed_query: PreprocessedQuery,
    metrics: list[FinancialMetricEvidence],
    narratives: list[NarrativeEvidence],
) -> list[EvidenceItem]:
    """Order evidence deterministically by QueryIntent, scope correctness, and comparison balance."""
    sorted_metrics = _sort_metrics(metrics, preprocessed_query)
    sorted_narratives = _sort_narratives(narratives, preprocessed_query)
    intent = preprocessed_query.query_intent

    if intent in {QueryIntent.COMPANY_COMPARISON, QueryIntent.MULTI_COMPANY_MULTI_YEAR_COMPARISON}:
        sorted_metrics = _round_robin_balance(sorted_metrics, lambda x: x.scope.ticker_symbol)  # type: ignore[assignment]
        sorted_narratives = _round_robin_balance(sorted_narratives, lambda x: x.scope.ticker_symbol)  # type: ignore[assignment]
    elif intent == QueryIntent.YEAR_COMPARISON:
        sorted_metrics = _round_robin_balance(sorted_metrics, lambda x: x.scope.fiscal_year)  # type: ignore[assignment]
        sorted_narratives = _round_robin_balance(sorted_narratives, lambda x: x.scope.fiscal_year)  # type: ignore[assignment]

    if intent in _METRIC_FIRST_INTENTS:
        combined: list[EvidenceItem] = [*sorted_metrics, *sorted_narratives]
    else:
        combined = [*sorted_narratives, *sorted_metrics]

    for rank, item in enumerate(combined, start=1):
        item.priority_rank = rank
    return combined
