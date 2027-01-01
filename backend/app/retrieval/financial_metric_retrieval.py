"""Parameterized SQL financial metric retrieval layer (Phase 5, Step 5.6)."""

from __future__ import annotations

import argparse
import json
import time
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from backend.app.core.config import get_settings
from backend.app.db.session import get_pooled_connection
from backend.app.retrieval.financial_metric_registry import CANONICAL_METRICS
from backend.app.retrieval.query_preprocessor import PreprocessedQuery, preprocess_query


class FinancialMetricRetrievalStatus(str, Enum):
    FOUND = "FOUND"
    NOT_FOUND = "NOT_FOUND"
    UNSUPPORTED_METRIC = "UNSUPPORTED_METRIC"
    AMBIGUOUS_QUERY = "AMBIGUOUS_QUERY"
    CONFLICT_DETECTED = "CONFLICT_DETECTED"
    DB_ERROR = "DB_ERROR"


class FinancialMetricQuery(BaseModel):
    """Typed filter specification for SQL financial_metrics lookup."""

    ticker_symbols: list[str] = Field(default_factory=list)
    metric_codes: list[str] = Field(default_factory=list)
    fiscal_years: list[str] = Field(default_factory=list)
    reporting_bases: list[str] = Field(default_factory=list)
    accounting_standards: list[str] = Field(default_factory=list)
    currencies: list[str] = Field(default_factory=list)
    document_ids: list[str] = Field(default_factory=list)
    period_start: date | None = None
    period_end: date | None = None
    period_type: str | None = None
    only_verified: bool = True
    prefer_primary_filing: bool = True
    limit: int = Field(default=50, ge=1, le=500)


class FinancialMetricRecord(BaseModel):
    """Verified structured financial metric record preserving exact Decimal precision & citations."""

    metric_id: int
    document_id: str
    ticker_symbol: str
    company_name: str
    metric_code: str
    metric_name: str
    source_concept: str
    raw_value: str
    normalized_value: Decimal
    currency: str
    unit: str
    scale_multiplier: Decimal
    fiscal_year: str
    period_start: date | None = None
    period_end: date | None = None
    period_type: str
    reporting_basis: str
    accounting_standard: str
    source_format: str
    source_table_id: str | None = None
    source_page_number: int | None = None
    source_html_anchor: str | None = None
    accession_number: str | None = None
    source_fact_identifier: str | None = None
    validation_status: str
    is_restated: bool = False


class FinancialMetricRetrievalResponse(BaseModel):
    """Structured response from SQL financial metric retrieval."""

    status: FinancialMetricRetrievalStatus
    original_query: str | None = None
    applied_query: FinancialMetricQuery
    applied_reporting_basis_policy: str = "explicit_or_unspecified"
    warnings: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    record_count: int = 0
    query_latency_ms: float = 0.0
    records: list[FinancialMetricRecord] = Field(default_factory=list)


def _detect_value_conflicts(records: list[FinancialMetricRecord]) -> list[str]:
    """Detect distinct conflicting values for the same (ticker, metric, fy, basis, currency)."""
    grouped: dict[tuple[str, str, str, str, str], set[Decimal]] = {}
    for r in records:
        key = (r.ticker_symbol, r.metric_code, r.fiscal_year, r.reporting_basis, r.currency)
        grouped.setdefault(key, set()).add(r.normalized_value)
    conflicts: list[str] = []
    for key, vals in sorted(grouped.items()):
        if len(vals) > 1:
            conflicts.append(
                f"Conflicting values for {key}: {sorted(str(v) for v in vals)}"
            )
    return conflicts


def retrieve_financial_metrics(
    query: FinancialMetricQuery,
    *,
    original_query: str | None = None,
    applied_basis_policy: str = "explicit_or_unspecified",
    database_url: str | None = None,
) -> FinancialMetricRetrievalResponse:
    """Execute parameterized SQL lookup against financial_metrics."""
    t0 = time.perf_counter()
    settings = get_settings()

    unsupported = [m for m in query.metric_codes if m not in CANONICAL_METRICS]
    if unsupported:
        return FinancialMetricRetrievalResponse(
            status=FinancialMetricRetrievalStatus.UNSUPPORTED_METRIC,
            original_query=original_query,
            applied_query=query,
            applied_reporting_basis_policy=applied_basis_policy,
            warnings=[f"Unsupported metric code(s): {', '.join(unsupported)}"],
            query_latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        )

    clauses: list[str] = ["is_nil = FALSE", "normalized_value IS NOT NULL"]
    params: list[Any] = []

    if query.only_verified:
        clauses.append("validation_status = 'VERIFIED'")

    list_filters = [
        ("ticker_symbol", query.ticker_symbols),
        ("metric_code", query.metric_codes),
        ("fiscal_year", query.fiscal_years),
        ("reporting_basis", query.reporting_bases),
        ("accounting_standard", query.accounting_standards),
        ("currency", query.currencies),
        ("document_id", query.document_ids),
    ]
    for col, vals in list_filters:
        if len(vals) == 1:
            clauses.append(f"{col} = %s")
            params.append(vals[0])
        elif len(vals) > 1:
            clauses.append(f"{col} = ANY(%s)")
            params.append(vals)

    if query.period_start is not None:
        clauses.append("period_start = %s")
        params.append(query.period_start)
    if query.period_end is not None:
        clauses.append("period_end = %s")
        params.append(query.period_end)
    if query.period_type is not None:
        clauses.append("period_type = %s")
        params.append(query.period_type)

    where_sql = " AND ".join(clauses)
    sql = f"""
        SELECT
            metric_id, document_id, ticker_symbol, company_name,
            metric_code, metric_name, source_concept, raw_value, normalized_value,
            currency, unit, scale_multiplier, fiscal_year,
            period_start, period_end, period_type, reporting_basis,
            accounting_standard, source_format, source_table_id,
            source_page_number, source_html_anchor, accession_number,
            source_fact_identifier, validation_status, is_restated
        FROM financial_metrics
        WHERE {where_sql}
        ORDER BY ticker_symbol ASC, metric_code ASC, fiscal_year ASC,
                 reporting_basis ASC, is_restated ASC, document_id DESC, metric_id ASC
        LIMIT %s
    """
    params.append(query.limit)

    try:
        with get_pooled_connection(database_url) as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SET LOCAL statement_timeout = %s;", (settings.fts_query_timeout_ms,))
                    cur.execute(sql, params)
                    rows = cur.fetchall()
                conn.commit()
            except Exception:
                conn.rollback()
                raise
    except Exception as exc:
        return FinancialMetricRetrievalResponse(
            status=FinancialMetricRetrievalStatus.DB_ERROR,
            original_query=original_query,
            applied_query=query,
            applied_reporting_basis_policy=applied_basis_policy,
            warnings=[f"Database query error: {exc}"],
            query_latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        )

    all_records = [
        FinancialMetricRecord(
            metric_id=r[0],
            document_id=r[1],
            ticker_symbol=r[2],
            company_name=r[3],
            metric_code=r[4],
            metric_name=r[5],
            source_concept=r[6],
            raw_value=r[7],
            normalized_value=r[8],
            currency=r[9],
            unit=r[10],
            scale_multiplier=r[11],
            fiscal_year=r[12],
            period_start=r[13],
            period_end=r[14],
            period_type=r[15],
            reporting_basis=r[16],
            accounting_standard=r[17],
            source_format=r[18],
            source_table_id=r[19],
            source_page_number=r[20],
            source_html_anchor=r[21],
            accession_number=r[22],
            source_fact_identifier=r[23],
            validation_status=r[24],
            is_restated=bool(r[25]),
        )
        for r in rows
    ]

    conflicts = _detect_value_conflicts(all_records)
    if conflicts:
        return FinancialMetricRetrievalResponse(
            status=FinancialMetricRetrievalStatus.CONFLICT_DETECTED,
            original_query=original_query,
            applied_query=query,
            applied_reporting_basis_policy=applied_basis_policy,
            conflicts=conflicts,
            record_count=len(all_records),
            query_latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            records=all_records,
        )

    # Deduplicate identical comparative filings when prefer_primary_filing=True
    final_records = all_records
    if query.prefer_primary_filing and all_records:
        seen_keys: set[tuple[str, str, str, str, str]] = set()
        deduped: list[FinancialMetricRecord] = []
        for rec in all_records:
            k = (rec.ticker_symbol, rec.metric_code, rec.fiscal_year, rec.reporting_basis, rec.currency)
            if k not in seen_keys:
                seen_keys.add(k)
                deduped.append(rec)
        final_records = deduped

    status = (
        FinancialMetricRetrievalStatus.FOUND
        if final_records
        else FinancialMetricRetrievalStatus.NOT_FOUND
    )
    return FinancialMetricRetrievalResponse(
        status=status,
        original_query=original_query,
        applied_query=query,
        applied_reporting_basis_policy=applied_basis_policy,
        record_count=len(final_records),
        query_latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        records=final_records,
    )


def retrieve_metrics_for_query(
    query_text: str,
    *,
    database_url: str | None = None,
) -> FinancialMetricRetrievalResponse:
    """Preprocess natural-language query via Step 5.3 and retrieve structured SQL metrics."""
    pq: PreprocessedQuery = preprocess_query(query_text)
    if not pq.is_valid or not pq.extracted_tickers:
        warnings = list(pq.validation_errors) + list(pq.ambiguity_flags)
        if not pq.extracted_tickers and not warnings:
            warnings.append("No target company specified for structured metric lookup")
        return FinancialMetricRetrievalResponse(
            status=FinancialMetricRetrievalStatus.AMBIGUOUS_QUERY,
            original_query=pq.original_query,
            applied_query=FinancialMetricQuery(),
            warnings=warnings,
        )

    # Map query_preprocessor metric codes to canonical registry
    mapped_codes = [m for m in pq.financial_metrics if m in CANONICAL_METRICS]
    if not mapped_codes:
        return FinancialMetricRetrievalResponse(
            status=FinancialMetricRetrievalStatus.UNSUPPORTED_METRIC,
            original_query=pq.original_query,
            applied_query=FinancialMetricQuery(
                ticker_symbols=pq.extracted_tickers,
                fiscal_years=pq.fiscal_years,
            ),
            warnings=[
                f"No supported canonical SQL metric matched in query (extracted={pq.financial_metrics})"
            ],
        )

    # Reporting basis policy: explicit if requested; default CONSOLIDATED for comparisons
    if pq.reporting_basis:
        bases = [pq.reporting_basis]
        policy = "explicit"
    elif pq.comparison_requested or len(pq.extracted_tickers) > 1 or any(t in ("RELIANCE", "TCS") for t in pq.extracted_tickers):
        bases = ["CONSOLIDATED"]
        policy = "default_consolidated_for_company_comparison"
    else:
        bases = ["CONSOLIDATED"]
        policy = "default_consolidated"

    q = FinancialMetricQuery(
        ticker_symbols=pq.extracted_tickers,
        metric_codes=mapped_codes,
        fiscal_years=pq.fiscal_years,
        reporting_bases=bases,
        currencies=[pq.currency] if pq.currency else [],
        accounting_standards=[pq.accounting_standard] if pq.accounting_standard else [],
    )
    resp = retrieve_financial_metrics(
        q,
        original_query=pq.original_query,
        applied_basis_policy=policy,
        database_url=database_url,
    )
    if pq.ambiguity_flags:
        resp.warnings.extend(pq.ambiguity_flags)
    return resp


def main() -> None:
    parser = argparse.ArgumentParser(description="SQL Financial Metric Retrieval CLI.")
    parser.add_argument("query", help="Natural-language financial metric query")
    parser.add_argument("--database-url", default=None)
    args = parser.parse_args()

    res = retrieve_metrics_for_query(args.query, database_url=args.database_url)
    print(json.dumps(res.model_dump(mode="json"), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
