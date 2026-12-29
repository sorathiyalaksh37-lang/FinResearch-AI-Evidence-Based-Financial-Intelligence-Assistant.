"""Pydantic schemas for FinResearch AI's Common Normalized Document representation."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, model_validator


class SourceFormat(str, Enum):
    PDF = "PDF"
    HTML_IXBRL = "HTML_IXBRL"


class ExtractionStatus(str, Enum):
    COMPLETED = "COMPLETED"
    COMPLETED_WITH_WARNINGS = "COMPLETED_WITH_WARNINGS"
    FAILED = "FAILED"


class ContentType(str, Enum):
    TEXT_BLOCK = "text_block"
    TABLE = "table"


class StatementScope(str, Enum):
    CONSOLIDATED = "CONSOLIDATED"
    STANDALONE = "STANDALONE"
    GENERAL = "GENERAL"


class CitationReferenceType(str, Enum):
    PAGE_NUMBER = "PAGE_NUMBER"
    SECTION_AND_HTML_ANCHOR = "SECTION_AND_HTML_ANCHOR"


class SourceReference(BaseModel):
    """Citation reference preserved for every extracted text block and table."""

    document_id: str = Field(..., min_length=1)
    citation_reference_type: CitationReferenceType
    page_number: int | None = Field(default=None, ge=1)
    html_anchor: str | None = Field(default=None)
    sec_accession_number: str | None = Field(default=None)

    @model_validator(mode="after")
    def validate_citation_fields(self) -> "SourceReference":
        if self.citation_reference_type == CitationReferenceType.PAGE_NUMBER:
            if self.page_number is None:
                raise ValueError("page_number is required when citation_reference_type is PAGE_NUMBER")
            if self.html_anchor is not None:
                raise ValueError("html_anchor must be None for PAGE_NUMBER citations")
        elif self.citation_reference_type == CitationReferenceType.SECTION_AND_HTML_ANCHOR:
            if not self.html_anchor:
                raise ValueError("html_anchor is required for SECTION_AND_HTML_ANCHOR citations")
            if self.page_number is not None:
                raise ValueError("page_number must be None for SECTION_AND_HTML_ANCHOR citations")
        return self


class TableData(BaseModel):
    """Structured financial table extracted from PDF or HTML."""

    headers: list[list[str]] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    row_count: int = Field(..., ge=0)
    col_count: int = Field(..., ge=0)
    table_index_on_page: int = Field(default=0, ge=0)
    bbox: tuple[float, float, float, float] | None = Field(default=None)
    caption: str | None = Field(default=None)


class IXBRLFact(BaseModel):
    """Structured inline XBRL fact with resolved context and unit metadata."""

    fact_id: str = Field(..., min_length=1)
    ixbrl_type: str
    concept_name: str
    raw_value: str
    numeric_value: float | None = None
    is_nil: bool = False
    unit_ref: str | None = None
    unit_measure: str | None = None
    scale: int | None = None
    sign: str | None = None
    decimals: str | None = None
    format: str | None = None
    context_ref: str | None = None
    entity_identifier: str | None = None
    period_type: str | None = None
    period_start: str | None = None
    period_end: str | None = None
    instant_date: str | None = None
    dimensions: dict[str, str] = Field(default_factory=dict)
    section_title: str = Field(default="Document Body")
    source_reference: SourceReference


class ContentBlock(BaseModel):
    """Unified unit of extracted narrative text or structured table."""

    block_id: str = Field(..., min_length=1)
    content_type: ContentType
    section_title: str = Field(default="Document Body")
    section_hierarchy: list[str] = Field(default_factory=list)
    statement_scope: StatementScope = Field(default=StatementScope.GENERAL)
    text: str = Field(default="")
    table_data: TableData | None = Field(default=None)
    source_reference: SourceReference

    @model_validator(mode="after")
    def validate_table_payload(self) -> "ContentBlock":
        if self.content_type == ContentType.TABLE and self.table_data is None:
            raise ValueError("table_data is required when content_type is table")
        return self


class DocumentMetadata(BaseModel):
    """Normalized document-level metadata aligned with financial_document_registry.csv."""

    country: str
    industry: str
    document_type: str
    accounting_standard: str
    reporting_currency: str
    reporting_basis: str
    reporting_period_start: str
    reporting_period_end: str
    publication_date: str | None = None
    source_name: str
    source_url: str
    source_sha256: str = Field(..., min_length=64, max_length=64)
    sec_accession_number: str | None = None
    page_count: int | None = Field(default=None, ge=1)
    file_size_bytes: int = Field(..., ge=1)
    pdf_metadata: dict[str, Any] = Field(default_factory=dict)


class PageSummary(BaseModel):
    """Per-page extraction diagnostics for PDF documents."""

    page_number: int = Field(..., ge=1)
    char_count: int = Field(..., ge=0)
    is_empty_page: bool = False
    is_nearly_empty_page: bool = False
    text_block_count: int = Field(default=0, ge=0)
    table_count: int = Field(default=0, ge=0)
    deduplicated_block_count: int = Field(default=0, ge=0)
    statement_scope: StatementScope = Field(default=StatementScope.GENERAL)


class NormalizedDocument(BaseModel):
    """Top-level normalized document emitted by Pipeline A and Pipeline B."""

    document_id: str = Field(..., min_length=1)
    company_name: str
    ticker_symbol: str
    fiscal_year: str
    source_format: SourceFormat
    extraction_status: ExtractionStatus
    metadata: DocumentMetadata
    content_blocks: list[ContentBlock] = Field(default_factory=list)
    page_summaries: list[PageSummary] = Field(default_factory=list)
    ixbrl_facts: list[IXBRLFact | dict[str, Any]] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)
