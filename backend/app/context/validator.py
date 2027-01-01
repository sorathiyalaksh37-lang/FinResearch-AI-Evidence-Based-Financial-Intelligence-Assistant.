"""Financial scope, conflict, and retrieval-failure validation (Phase 6, Step 6.2)."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from backend.app.retrieval.cross_encoder_reranker import RerankingResponse, RerankingStatus
from backend.app.retrieval.financial_metric_retrieval import (
    FinancialMetricRetrievalResponse,
    FinancialMetricRetrievalStatus,
)
from backend.app.retrieval.hybrid_rrf import HybridSearchResponse
from backend.app.retrieval.query_preprocessor import PreprocessedQuery, QueryIntent
from backend.app.schemas.context import (
    ContextBuildWarning,
    ContextWarningCode,
    FinancialMetricEvidence,
    NarrativeEvidence,
)


def validate_financial_scope_and_retrieval(
    *,
    preprocessed_query: PreprocessedQuery,
    hybrid_response: HybridSearchResponse | None,
    rerank_response: RerankingResponse | None,
    metric_response: FinancialMetricRetrievalResponse | None,
    metrics: list[FinancialMetricEvidence],
    narratives: list[NarrativeEvidence],
) -> tuple[list[ContextBuildWarning], bool]:
    """Validate financial comparability, metric conflicts, and partial retrieval failures.

    Returns (warnings, has_partial_retrieval_failure).
    """
    warnings: list[ContextBuildWarning] = []
    partial_failure = False

    if preprocessed_query.unresolved_companies:
        warnings.append(
            ContextBuildWarning(
                code=ContextWarningCode.UNRESOLVED_COMPANY,
                message=(
                    "Query mentions unsupported or unresolved companies: "
                    + ", ".join(preprocessed_query.unresolved_companies)
                ),
                details={"unresolved_companies": list(preprocessed_query.unresolved_companies)},
            )
        )

    if (
        preprocessed_query.query_intent
        in {QueryIntent.METRIC_LOOKUP, QueryIntent.YEAR_COMPARISON, QueryIntent.COMPANY_COMPARISON}
        and not preprocessed_query.fiscal_years
        and not (metrics or narratives)
    ):
        warnings.append(
            ContextBuildWarning(
                code=ContextWarningCode.MISSING_FISCAL_YEAR,
                message="No fiscal year specified in query and no matching evidence was retrieved.",
            )
        )

    # Check partial retrieval failures
    if hybrid_response is not None:
        if hybrid_response.dense_status != "OK" or hybrid_response.fts_status != "OK":
            partial_failure = True
            warnings.append(
                ContextBuildWarning(
                    code=ContextWarningCode.PARTIAL_RETRIEVAL_FAILURE,
                    message=(
                        f"Hybrid retrieval reported non-OK path status: "
                        f"dense={hybrid_response.dense_status}, fts={hybrid_response.fts_status}."
                    ),
                    details={
                        "dense_status": hybrid_response.dense_status,
                        "fts_status": hybrid_response.fts_status,
                    },
                )
            )
    if rerank_response is not None and rerank_response.status in {
        RerankingStatus.FALLBACK_RRF_ORDER,
        RerankingStatus.FAILED,
    }:
        partial_failure = True
        warnings.append(
            ContextBuildWarning(
                code=ContextWarningCode.PARTIAL_RETRIEVAL_FAILURE,
                message=f"Cross-encoder reranking status={rerank_response.status.value}.",
            )
        )
    if metric_response is not None:
        if metric_response.status == FinancialMetricRetrievalStatus.DB_ERROR:
            partial_failure = True
            warnings.append(
                ContextBuildWarning(
                    code=ContextWarningCode.PARTIAL_RETRIEVAL_FAILURE,
                    message="SQL financial metric retrieval encountered DB_ERROR.",
                    details={"warnings": list(metric_response.warnings)},
                )
            )
        elif (
            metric_response.status == FinancialMetricRetrievalStatus.NOT_FOUND
            and preprocessed_query.financial_metrics
        ):
            warnings.append(
                ContextBuildWarning(
                    code=ContextWarningCode.MISSING_SQL_METRIC,
                    message="Requested financial metric(s) not found in structured SQL table.",
                    details={"requested_metrics": list(preprocessed_query.financial_metrics)},
                )
            )

    if not metrics and not narratives:
        warnings.append(
            ContextBuildWarning(
                code=ContextWarningCode.EMPTY_RETRIEVAL,
                message="No SQL metrics or narrative chunks were retrieved for this query.",
            )
        )
        return warnings, partial_failure

    if not narratives:
        warnings.append(
            ContextBuildWarning(
                code=ContextWarningCode.NO_NARRATIVE_EVIDENCE,
                message="No narrative document chunks are available; context contains SQL metrics only.",
            )
        )

    all_items = [*metrics, *narratives]
    bases = sorted({item.scope.reporting_basis for item in all_items if item.scope.reporting_basis})
    currencies = sorted({item.scope.reporting_currency for item in all_items if item.scope.reporting_currency})
    standards = sorted({item.scope.accounting_standard for item in all_items if item.scope.accounting_standard})

    if len(bases) > 1:
        warnings.append(
            ContextBuildWarning(
                code=ContextWarningCode.REPORTING_BASIS_MIXED,
                message=f"Evidence mixes reporting bases ({', '.join(bases)}); keep figures isolated.",
                details={"reporting_bases": bases},
            )
        )
    if len(currencies) > 1:
        warnings.append(
            ContextBuildWarning(
                code=ContextWarningCode.CURRENCY_MISMATCH,
                message=f"Evidence spans multiple currencies ({', '.join(currencies)}); do not sum or compare directly.",
                details={"currencies": currencies},
            )
        )
    if len(standards) > 1:
        warnings.append(
            ContextBuildWarning(
                code=ContextWarningCode.ACCOUNTING_STANDARD_MISMATCH,
                message=f"Evidence spans multiple accounting standards ({', '.join(standards)}).",
                details={"accounting_standards": standards},
            )
        )

    # Detect metric value conflicts for identical (ticker, metric_code, fy, basis, currency)
    grouped: dict[tuple[str, str, str, str, str], dict[Decimal, list[str]]] = defaultdict(lambda: defaultdict(list))
    for m in metrics:
        key = (
            m.scope.ticker_symbol,
            m.metric_code,
            m.scope.fiscal_year,
            m.scope.reporting_basis,
            m.currency,
        )
        grouped[key][m.normalized_value].append(m.evidence_id)

    for key, val_map in sorted(grouped.items()):
        if len(val_map) > 1:
            affected = [eid for eids in val_map.values() for eid in eids]
            warnings.append(
                ContextBuildWarning(
                    code=ContextWarningCode.METRIC_VALUE_CONFLICT,
                    message=(
                        f"Conflicting values detected for {key[0]} {key[1]} ({key[2]}, {key[3]}, {key[4]})."
                    ),
                    affected_evidence_ids=affected,
                    details={"scope_key": list(key), "distinct_values": [str(v) for v in val_map]},
                )
            )

    return warnings, partial_failure
