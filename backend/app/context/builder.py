"""Main deterministic RAG Context Builder entry point (Phase 6, Step 6.2)."""

from __future__ import annotations

import time

from backend.app.context.normalizer import (
    normalize_and_deduplicate_metrics,
    normalize_and_deduplicate_narrative,
)
from backend.app.context.prioritizer import prioritize_evidence
from backend.app.context.renderer import allocate_and_render_context
from backend.app.context.token_counter import TokenCounter, get_token_counter
from backend.app.context.validator import validate_financial_scope_and_retrieval
from backend.app.schemas.context import (
    ContextBuildRequest,
    ContextBuildResult,
    ContextBuildStatus,
    ContextBuildWarning,
    ContextMetadata,
    ContextWarningCode,
    FinancialMetricEvidence,
    NarrativeEvidence,
)


def _validate_context_result(result: ContextBuildResult) -> None:
    """Final invariant checks on ContextBuildResult before returning to caller."""
    ids = [item.evidence_id for item in result.evidence_items]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate evidence_id detected in ContextBuildResult")
    for item in result.evidence_items:
        if not item.citation.document_id or not item.citation.citation_reference_type:
            raise ValueError(f"Missing citation provenance on {item.evidence_id}")
    if result.metadata.total_evidence_tokens > result.metadata.evidence_budget_limit:
        raise ValueError(
            f"Context token budget exceeded: {result.metadata.total_evidence_tokens} > "
            f"{result.metadata.evidence_budget_limit}"
        )


def build_context(
    request: ContextBuildRequest,
    *,
    token_counter: TokenCounter | None = None,
) -> ContextBuildResult:
    """Build a validated, citation-preserving, token-budgeted RAG context."""
    t0 = time.perf_counter()
    counter = token_counter or get_token_counter()
    pq = request.preprocessed_query

    # 1 & 2. Normalize & deduplicate
    narratives, narr_exclusions, narr_warnings = normalize_and_deduplicate_narrative(
        hybrid_response=request.hybrid_response,
        rerank_response=request.rerank_response,
    )
    metrics, metric_exclusions, metric_warnings = normalize_and_deduplicate_metrics(
        metric_response=request.metric_response,
    )

    # Assign preliminary stable IDs so scope validation can reference them accurately
    for idx, m in enumerate(metrics, start=1):
        m.evidence_id = f"EVID-M{idx:03d}"
    for idx, n in enumerate(narratives, start=1):
        n.evidence_id = f"EVID-C{idx:03d}"

    # 3. Scope, conflict & retrieval-failure validation
    scope_warnings, partial_failure = validate_financial_scope_and_retrieval(
        preprocessed_query=pq,
        hybrid_response=request.hybrid_response,
        rerank_response=request.rerank_response,
        metric_response=request.metric_response,
        metrics=metrics,
        narratives=narratives,
    )

    # 4. Intent-driven prioritization
    ordered = prioritize_evidence(
        preprocessed_query=pq,
        metrics=metrics,
        narratives=narratives,
    )

    # 5 & 6. Token-budget allocation & safe XML rendering
    formatted_context, included, budget_exclusions, budget_warnings, total_tokens = allocate_and_render_context(
        ordered_items=ordered,
        budget=request.budget_config,
        token_counter=counter,
    )

    all_warnings: list[ContextBuildWarning] = [
        *narr_warnings,
        *metric_warnings,
        *scope_warnings,
        *budget_warnings,
    ]
    if counter.is_fallback:
        all_warnings.append(
            ContextBuildWarning(
                code=ContextWarningCode.TOKENIZER_FALLBACK,
                message=f"Using conservative fallback token estimator ({counter.tokenizer_name}).",
            )
        )

    all_exclusions = [*narr_exclusions, *metric_exclusions, *budget_exclusions]

    if not included:
        status = ContextBuildStatus.NO_EVIDENCE
    elif partial_failure:
        status = ContextBuildStatus.PARTIAL_EVIDENCE
    elif any(w.code in {ContextWarningCode.MISSING_SQL_METRIC, ContextWarningCode.UNRESOLVED_COMPANY} for w in all_warnings):
        status = ContextBuildStatus.PARTIAL_EVIDENCE
    else:
        status = ContextBuildStatus.READY

    sql_count = sum(1 for item in included if isinstance(item, FinancialMetricEvidence))
    narr_count = sum(1 for item in included if isinstance(item, NarrativeEvidence))

    metadata = ContextMetadata(
        total_evidence_tokens=total_tokens,
        evidence_budget_limit=request.budget_config.evidence_token_budget,
        included_count=len(included),
        excluded_count=len(all_exclusions),
        sql_metric_count=sql_count,
        narrative_chunk_count=narr_count,
        companies_represented=sorted({item.scope.ticker_symbol for item in included}),
        fiscal_years_represented=sorted({item.scope.fiscal_year for item in included}),
        currencies_represented=sorted(
            {item.scope.reporting_currency for item in included if item.scope.reporting_currency}
        ),
        reporting_bases_represented=sorted({item.scope.reporting_basis for item in included}),
        accounting_standards_represented=sorted(
            {item.scope.accounting_standard for item in included if item.scope.accounting_standard}
        ),
        tokenizer_name=counter.tokenizer_name,
        intent=pq.query_intent,
    )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    result = ContextBuildResult(
        status=status,
        original_query=pq.original_query,
        formatted_context=formatted_context,
        metadata=metadata,
        evidence_items=included,
        exclusions=all_exclusions,
        warnings=all_warnings,
        build_latency_ms=elapsed_ms,
    )
    _validate_context_result(result)
    return result
