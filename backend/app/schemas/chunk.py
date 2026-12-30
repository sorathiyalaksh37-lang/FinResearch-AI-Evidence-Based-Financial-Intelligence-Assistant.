"""Pydantic schemas for financial-aware DocumentChunk outputs (Phase 4, Step 4.2)."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, model_validator

from backend.app.schemas.normalized_document import (
    CitationReferenceType,
    SourceFormat,
    StatementScope,
)

HARD_MAX_CHUNK_TOKENS = 450


class ChunkType(str, Enum):
    NARRATIVE = "narrative"
    TABLE = "table"
    IXBRL_FACT_GROUP = "ixbrl_fact_group"
    ACCOUNTING_NOTE = "accounting_note"


class DocumentChunk(BaseModel):
    """Unified chunk model emitted by all four financial-aware chunkers."""

    chunk_id: str = Field(..., min_length=1)
    document_id: str = Field(..., min_length=1)
    source_sha256: str = Field(..., min_length=64, max_length=64)
    content_hash: str = Field(..., min_length=64, max_length=64)
    company_name: str = Field(..., min_length=1)
    ticker_symbol: str = Field(..., min_length=1)
    fiscal_year: str = Field(..., min_length=1)
    chunk_type: ChunkType
    chunk_index: int = Field(..., ge=0)
    content: str = Field(..., min_length=1)
    token_count: int = Field(..., ge=1, le=HARD_MAX_CHUNK_TOKENS)
    section_title: str = Field(..., min_length=1)
    section_hierarchy: list[str] = Field(default_factory=list)
    reporting_period: str = Field(..., min_length=1)
    reporting_currency: str = Field(..., min_length=1)
    accounting_standard: str = Field(..., min_length=1)
    reporting_basis: StatementScope
    source_format: SourceFormat
    citation_reference_type: CitationReferenceType
    page_number: int | None = Field(default=None, ge=1)
    page_numbers: list[int] = Field(default_factory=list)
    html_anchor: str | None = Field(default=None)
    sec_accession_number: str | None = Field(default=None)
    table_id: str | None = Field(default=None)
    ixbrl_fact_ids: list[str] = Field(default_factory=list)
    source_block_ids: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_chunk_invariants(self) -> "DocumentChunk":
        if not self.content.strip():
            raise ValueError("Chunk content must not be empty or whitespace-only")

        if self.source_format == SourceFormat.PDF:
            if self.citation_reference_type != CitationReferenceType.PAGE_NUMBER:
                raise ValueError("PDF chunks must use PAGE_NUMBER citation_reference_type")
            if self.page_number is None:
                raise ValueError("PDF chunks must include page_number")
            if not self.page_numbers:
                raise ValueError("PDF chunks must include non-empty page_numbers")
            if self.html_anchor is not None or self.sec_accession_number is not None:
                raise ValueError("PDF chunks must not have html_anchor or sec_accession_number")
        elif self.source_format == SourceFormat.HTML_IXBRL:
            if self.citation_reference_type != CitationReferenceType.SECTION_AND_HTML_ANCHOR:
                raise ValueError("HTML_IXBRL chunks must use SECTION_AND_HTML_ANCHOR citation_reference_type")
            if not self.html_anchor:
                raise ValueError("HTML_IXBRL chunks must include html_anchor")
            if not self.sec_accession_number:
                raise ValueError("HTML_IXBRL chunks must include sec_accession_number")
            if self.page_number is not None or self.page_numbers:
                raise ValueError("HTML_IXBRL chunks must have page_number=None and empty page_numbers")

        if self.chunk_type == ChunkType.TABLE and not self.table_id:
            raise ValueError("TABLE chunks must include table_id")
        if self.chunk_type == ChunkType.IXBRL_FACT_GROUP and not self.ixbrl_fact_ids:
            raise ValueError("IXBRL_FACT_GROUP chunks must include ixbrl_fact_ids")

        return self
