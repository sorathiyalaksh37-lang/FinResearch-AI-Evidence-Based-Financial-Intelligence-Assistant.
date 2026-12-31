"""Shared, validated metadata filter schema for Dense and FTS retrieval (Phase 5, Step 5.3)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

ALLOWED_TICKERS = {"AAPL", "MSFT", "RELIANCE", "TCS"}
ALLOWED_FISCAL_YEARS = {"FY2024", "FY2025", "FY2026"}
ALLOWED_CURRENCIES = {"USD", "INR"}
ALLOWED_STANDARDS = {"U.S. GAAP", "Ind AS"}
ALLOWED_BASES = {"CONSOLIDATED", "STANDALONE", "GENERAL"}
ALLOWED_CHUNK_TYPES = {"narrative", "table", "accounting_note", "ixbrl_fact_group"}
ALLOWED_SOURCE_FORMATS = {"PDF", "HTML_IXBRL"}


def _clean_list(values: list[str], allowed: set[str] | None = None, upper: bool = False) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in values:
        v = raw.strip()
        if not v:
            continue
        if upper:
            v = v.upper()
        if allowed is not None and v not in allowed:
            raise ValueError(f"Unsupported filter value '{v}'; allowed: {sorted(allowed)}")
        if v not in seen:
            seen.add(v)
            out.append(v)
    return out


class SharedMetadataFilter(BaseModel):
    """Unified metadata filter mapped strictly to verified document_chunks columns."""

    ticker_symbols: list[str] = Field(default_factory=list)
    fiscal_years: list[str] = Field(default_factory=list)
    reporting_currencies: list[str] = Field(default_factory=list)
    accounting_standards: list[str] = Field(default_factory=list)
    reporting_bases: list[str] = Field(default_factory=list)
    chunk_types: list[str] = Field(default_factory=list)
    document_ids: list[str] = Field(default_factory=list)
    source_formats: list[str] = Field(default_factory=list)

    @field_validator("ticker_symbols")
    @classmethod
    def _val_tickers(cls, v: list[str]) -> list[str]:
        return _clean_list(v, ALLOWED_TICKERS, upper=True)

    @field_validator("fiscal_years")
    @classmethod
    def _val_fys(cls, v: list[str]) -> list[str]:
        return _clean_list(v, ALLOWED_FISCAL_YEARS, upper=True)

    @field_validator("reporting_currencies")
    @classmethod
    def _val_currencies(cls, v: list[str]) -> list[str]:
        return _clean_list(v, ALLOWED_CURRENCIES, upper=True)

    @field_validator("accounting_standards")
    @classmethod
    def _val_standards(cls, v: list[str]) -> list[str]:
        return _clean_list(v, ALLOWED_STANDARDS, upper=False)

    @field_validator("reporting_bases")
    @classmethod
    def _val_bases(cls, v: list[str]) -> list[str]:
        return _clean_list(v, ALLOWED_BASES, upper=True)

    @field_validator("chunk_types")
    @classmethod
    def _val_chunk_types(cls, v: list[str]) -> list[str]:
        return _clean_list(v, ALLOWED_CHUNK_TYPES, upper=False)

    @field_validator("document_ids")
    @classmethod
    def _val_doc_ids(cls, v: list[str]) -> list[str]:
        return _clean_list(v, None, upper=False)

    @field_validator("source_formats")
    @classmethod
    def _val_formats(cls, v: list[str]) -> list[str]:
        return _clean_list(v, ALLOWED_SOURCE_FORMATS, upper=True)

    def is_empty(self) -> bool:
        return not any([
            self.ticker_symbols,
            self.fiscal_years,
            self.reporting_currencies,
            self.accounting_standards,
            self.reporting_bases,
            self.chunk_types,
            self.document_ids,
            self.source_formats,
        ])


def build_metadata_filter_sql(
    filters: SharedMetadataFilter | None,
    *,
    table_alias: str = "dc",
) -> tuple[str, list[Any]]:
    """Build parameterized SQL WHERE clauses (prefixed with AND) for document_chunks."""
    if filters is None or filters.is_empty():
        return "", []

    clauses: list[str] = []
    params: list[Any] = []
    column_map: list[tuple[str, list[str]]] = [
        ("ticker_symbol", filters.ticker_symbols),
        ("fiscal_year", filters.fiscal_years),
        ("reporting_currency", filters.reporting_currencies),
        ("accounting_standard", filters.accounting_standards),
        ("reporting_basis", filters.reporting_bases),
        ("chunk_type", filters.chunk_types),
        ("document_id", filters.document_ids),
        ("source_format", filters.source_formats),
    ]
    for col, vals in column_map:
        if not vals:
            continue
        if len(vals) == 1:
            clauses.append(f"{table_alias}.{col} = %s")
            params.append(vals[0])
        else:
            clauses.append(f"{table_alias}.{col} = ANY(%s)")
            params.append(vals)

    return " AND " + " AND ".join(clauses), params
