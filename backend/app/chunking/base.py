"""Shared constants, sentence splitting, and metadata helpers for Step 4.2 chunkers."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from backend.app.schemas.chunk import ChunkType, DocumentChunk
from backend.app.schemas.normalized_document import (
    CitationReferenceType,
    ContentBlock,
    NormalizedDocument,
    SourceFormat,
    StatementScope,
)

TARGET_MIN_TOKENS = 300
TARGET_MAX_TOKENS = 380
HARD_MAX_TOKENS = 450
MIN_NARRATIVE_TOKENS = 40
NARRATIVE_OVERLAP_TOKENS = 50
TABLE_MAX_TOKENS = 420
IXBRL_MAX_FACTS = 12
IXBRL_MAX_TOKENS = 350

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[\"'])")


@dataclass
class UnchunkableRecord:
    """Diagnostic record for content that cannot be safely represented within chunk limits."""

    document_id: str
    record_id: str
    record_type: str
    reason: str
    token_count: int | None = None


@dataclass
class ChunkerDraft:
    """Intermediate chunk payload produced by a strategy prior to final indexing and ID assignment."""

    chunk_type: ChunkType
    content: str
    token_count: int
    section_title: str
    section_hierarchy: list[str]
    reporting_basis: StatementScope
    page_number: int | None = None
    page_numbers: list[int] = field(default_factory=list)
    html_anchor: str | None = None
    table_id: str | None = None
    ixbrl_fact_ids: list[str] = field(default_factory=list)
    source_block_ids: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


def split_sentences(text: str) -> list[str]:
    """Split text into sentences without breaking decimal numbers or abbreviations unnecessarily."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    parts = [p.strip() for p in SENTENCE_SPLIT_RE.split(cleaned) if p.strip()]
    return parts if parts else [cleaned]


def make_context_header(
    doc: NormalizedDocument,
    scope: StatementScope,
    section_title: str,
) -> str:
    """Build lightweight grounding header prepended to chunks."""
    return f"[{doc.company_name} | {doc.fiscal_year} | {scope.value} | {section_title}]"


def citation_fields_from_block(
    doc: NormalizedDocument,
    blocks: list[ContentBlock],
) -> tuple[int | None, list[int], str | None]:
    """Extract format-native citation fields from one or more source ContentBlocks."""
    if doc.source_format == SourceFormat.PDF:
        pages = sorted({b.source_reference.page_number for b in blocks if b.source_reference.page_number is not None})
        first_page = pages[0] if pages else None
        return first_page, pages, None
    first_anchor = next(
        (b.source_reference.html_anchor for b in blocks if b.source_reference.html_anchor),
        "#document_body",
    )
    return None, [], first_anchor


def finalize_drafts(doc: NormalizedDocument, drafts: list[ChunkerDraft]) -> list[DocumentChunk]:
    """Convert ordered ChunkerDrafts into validated DocumentChunk objects with deterministic IDs."""
    from backend.app.chunking.chunk_ids import build_chunk_id, compute_content_hash

    reporting_period = f"{doc.metadata.reporting_period_start} to {doc.metadata.reporting_period_end}"
    cit_type = (
        CitationReferenceType.PAGE_NUMBER
        if doc.source_format == SourceFormat.PDF
        else CitationReferenceType.SECTION_AND_HTML_ANCHOR
    )
    sec_acc = doc.metadata.sec_accession_number if doc.source_format == SourceFormat.HTML_IXBRL else None

    chunks: list[DocumentChunk] = []
    for idx, d in enumerate(drafts):
        page_or_anchor = str(d.page_number) if doc.source_format == SourceFormat.PDF else (d.html_anchor or "")
        cid = build_chunk_id(
            document_id=doc.document_id,
            chunk_type=d.chunk_type.value,
            chunk_index=idx,
            source_sha256=doc.metadata.source_sha256,
            page_or_anchor=page_or_anchor,
            content=d.content,
        )
        chunks.append(
            DocumentChunk(
                chunk_id=cid,
                document_id=doc.document_id,
                source_sha256=doc.metadata.source_sha256,
                content_hash=compute_content_hash(d.content),
                company_name=doc.company_name,
                ticker_symbol=doc.ticker_symbol,
                fiscal_year=doc.fiscal_year,
                chunk_type=d.chunk_type,
                chunk_index=idx,
                content=d.content,
                token_count=d.token_count,
                section_title=d.section_title,
                section_hierarchy=d.section_hierarchy,
                reporting_period=reporting_period,
                reporting_currency=doc.metadata.reporting_currency,
                accounting_standard=doc.metadata.accounting_standard,
                reporting_basis=d.reporting_basis,
                source_format=doc.source_format,
                citation_reference_type=cit_type,
                page_number=d.page_number if doc.source_format == SourceFormat.PDF else None,
                page_numbers=d.page_numbers if doc.source_format == SourceFormat.PDF else [],
                html_anchor=d.html_anchor if doc.source_format == SourceFormat.HTML_IXBRL else None,
                sec_accession_number=sec_acc,
                table_id=d.table_id,
                ixbrl_fact_ids=d.ixbrl_fact_ids,
                source_block_ids=d.source_block_ids,
                metadata=d.metadata,
            )
        )
    return chunks
