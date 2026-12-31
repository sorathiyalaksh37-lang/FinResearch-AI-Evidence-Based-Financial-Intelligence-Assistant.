"""PostgreSQL Full-Text Search (FTS) keyword retrieval (Phase 5, Step 5.2)."""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

from pydantic import BaseModel, Field

from backend.app.core.config import get_settings
from backend.app.db.session import get_pooled_connection
from backend.app.retrieval.metadata_filter import SharedMetadataFilter, build_metadata_filter_sql

CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
ALNUM_RE = re.compile(r"[A-Za-z0-9]")


class FTSSearchError(ValueError):
    """Raised when FTS parameters (e.g., top_k) are invalid."""


class FTSSearchFilters(BaseModel):
    """Optional single-value metadata filters mapped to verified document_chunks columns."""

    ticker_symbol: str | None = None
    fiscal_year: str | None = None
    reporting_currency: str | None = None
    accounting_standard: str | None = None
    reporting_basis: str | None = None
    chunk_type: str | None = None
    document_id: str | None = None

    def to_shared_filter(self) -> SharedMetadataFilter:
        return SharedMetadataFilter(
            ticker_symbols=[self.ticker_symbol] if self.ticker_symbol and self.ticker_symbol.strip() else [],
            fiscal_years=[self.fiscal_year] if self.fiscal_year and self.fiscal_year.strip() else [],
            reporting_currencies=[self.reporting_currency] if self.reporting_currency and self.reporting_currency.strip() else [],
            accounting_standards=[self.accounting_standard] if self.accounting_standard and self.accounting_standard.strip() else [],
            reporting_bases=[self.reporting_basis] if self.reporting_basis and self.reporting_basis.strip() else [],
            chunk_types=[self.chunk_type] if self.chunk_type and self.chunk_type.strip() else [],
            document_ids=[self.document_id] if self.document_id and self.document_id.strip() else [],
        )


class FTSSearchResult(BaseModel):
    """Structured FTS result preserving full financial metadata and citations."""

    chunk_id: str
    document_id: str
    fts_rank: float = Field(..., ge=0.0)
    content: str
    section_title: str
    ticker_symbol: str
    fiscal_year: str
    reporting_currency: str
    accounting_standard: str
    reporting_basis: str
    chunk_type: str
    reporting_period: str
    company_name: str
    citation_reference_type: str
    page_number: int | None = None
    page_numbers: list[int] = Field(default_factory=list)
    html_anchor: str | None = None
    sec_accession_number: str | None = None
    table_id: str | None = None


def normalize_fts_query(query_text: str | None, *, max_length: int | None = None) -> str | None:
    """Sanitize and validate a user query for websearch_to_tsquery.

    Returns None for empty, whitespace-only, punctuation-only, or oversized queries
    so callers return a controlled empty result instead of an unrestricted scan.
    """
    if not isinstance(query_text, str):
        return None
    limit = max_length if max_length is not None else get_settings().fts_max_query_length
    cleaned = CONTROL_CHARS_RE.sub(" ", query_text).strip()
    if not cleaned or len(cleaned) > limit:
        return None
    if not ALNUM_RE.search(cleaned):
        return None
    return cleaned


def _build_filter_sql(filters: FTSSearchFilters | None) -> tuple[str, list[Any]]:
    if filters is None:
        return "", []
    clauses: list[str] = []
    params: list[Any] = []
    mapping = [
        ("dc.ticker_symbol", filters.ticker_symbol),
        ("dc.fiscal_year", filters.fiscal_year),
        ("dc.reporting_currency", filters.reporting_currency),
        ("dc.accounting_standard", filters.accounting_standard),
        ("dc.reporting_basis", filters.reporting_basis),
        ("dc.chunk_type", filters.chunk_type),
        ("dc.document_id", filters.document_id),
    ]
    for col, val in mapping:
        if val is not None and val.strip():
            clauses.append(f"{col} = %s")
            params.append(val.strip())
    if not clauses:
        return "", []
    return " AND " + " AND ".join(clauses), params


def search_fts(
    query_text: str,
    *,
    filters: FTSSearchFilters | SharedMetadataFilter | None = None,
    top_k: int | None = None,
    database_url: str | None = None,
) -> list[FTSSearchResult]:
    """Execute parameterized PostgreSQL FTS using websearch_to_tsquery and ts_rank_cd."""
    settings = get_settings()
    k = settings.fts_top_k if top_k is None else top_k
    if k < 1 or k > settings.fts_max_top_k:
        raise FTSSearchError(f"top_k must be between 1 and {settings.fts_max_top_k}")

    normalized = normalize_fts_query(query_text, max_length=settings.fts_max_query_length)
    if normalized is None:
        return []

    if isinstance(filters, FTSSearchFilters):
        shared = filters.to_shared_filter()
    else:
        shared = filters
    filter_sql, filter_params = build_metadata_filter_sql(shared, table_alias="dc")
    ts_cfg = settings.fts_text_search_config

    sql = f"""
        WITH q AS (
            SELECT websearch_to_tsquery(%s::regconfig, %s) AS tsq
        )
        SELECT
            dc.chunk_id,
            dc.document_id,
            ts_rank_cd(dc.search_tsv, q.tsq, 32) AS fts_rank,
            dc.content,
            dc.section_title,
            dc.ticker_symbol,
            dc.fiscal_year,
            dc.reporting_currency,
            dc.accounting_standard,
            dc.reporting_basis,
            dc.chunk_type,
            dc.reporting_period,
            dc.company_name,
            dc.citation_reference_type,
            dc.page_number,
            dc.page_numbers,
            dc.html_anchor,
            dc.sec_accession_number,
            dc.table_id
        FROM document_chunks dc
        CROSS JOIN q
        WHERE q.tsq <> ''::tsquery
          AND dc.search_tsv @@ q.tsq
          {filter_sql}
        ORDER BY fts_rank DESC, dc.chunk_id ASC
        LIMIT %s
    """
    params: list[Any] = [ts_cfg, normalized, *filter_params, k]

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

    results: list[FTSSearchResult] = []
    for r in rows:
        results.append(
            FTSSearchResult(
                chunk_id=r[0],
                document_id=r[1],
                fts_rank=round(float(r[2]), 6),
                content=r[3],
                section_title=r[4],
                ticker_symbol=r[5],
                fiscal_year=r[6],
                reporting_currency=r[7],
                accounting_standard=r[8],
                reporting_basis=r[9],
                chunk_type=r[10],
                reporting_period=r[11],
                company_name=r[12],
                citation_reference_type=r[13],
                page_number=r[14],
                page_numbers=list(r[15] or []),
                html_anchor=r[16],
                sec_accession_number=r[17],
                table_id=r[18],
            )
        )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="FinResearch AI PostgreSQL FTS search.")
    parser.add_argument("query", help="Keyword / websearch query")
    parser.add_argument("--ticker", default=None)
    parser.add_argument("--fiscal-year", default=None)
    parser.add_argument("--currency", default=None)
    parser.add_argument("--accounting-standard", default=None)
    parser.add_argument("--reporting-basis", default=None)
    parser.add_argument("--chunk-type", default=None)
    parser.add_argument("--document-id", default=None)
    parser.add_argument("--top-k", type=int, default=None)
    parser.add_argument("--database-url", default=None)
    args = parser.parse_args()

    filters = FTSSearchFilters(
        ticker_symbol=args.ticker,
        fiscal_year=args.fiscal_year,
        reporting_currency=args.currency,
        accounting_standard=args.accounting_standard,
        reporting_basis=args.reporting_basis,
        chunk_type=args.chunk_type,
        document_id=args.document_id,
    )
    hits = search_fts(args.query, filters=filters, top_k=args.top_k, database_url=args.database_url)
    print(json.dumps([h.model_dump() for h in hits], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
