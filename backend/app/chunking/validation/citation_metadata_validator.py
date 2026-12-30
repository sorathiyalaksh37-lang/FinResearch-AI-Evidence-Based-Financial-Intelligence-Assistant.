"""Citation and financial metadata consistency validator."""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.app.schemas.chunk import DocumentChunk
from backend.app.schemas.normalized_document import CitationReferenceType, NormalizedDocument, SourceFormat


@dataclass
class CitationMetadataResult:
    total_chunks: int = 0
    invalid_citations: list[tuple[str, str]] = field(default_factory=list)
    unverifiable_anchors: list[tuple[str, str]] = field(default_factory=list)
    metadata_mismatches: list[tuple[str, str]] = field(default_factory=list)
    scope_conflicts: list[tuple[str, str]] = field(default_factory=list)
    missing_headings: list[str] = field(default_factory=list)


def validate_citations_and_metadata(
    doc: NormalizedDocument,
    chunks: list[DocumentChunk],
) -> CitationMetadataResult:
    """Validate format-native citations and financial metadata against NormalizedDocument."""
    res = CitationMetadataResult(total_chunks=len(chunks))

    expected_period = f"{doc.metadata.reporting_period_start} to {doc.metadata.reporting_period_end}"
    known_anchors: set[str] = set()
    if doc.source_format == SourceFormat.HTML_IXBRL:
        for b in doc.content_blocks:
            if b.source_reference.html_anchor:
                known_anchors.add(b.source_reference.html_anchor)
        for raw_f in doc.ixbrl_facts:
            sr = raw_f.get("source_reference") if isinstance(raw_f, dict) else raw_f.source_reference.model_dump()
            if sr and sr.get("html_anchor"):
                known_anchors.add(sr["html_anchor"])

    for c in chunks:
        # Headings
        if not c.section_title.strip() or not c.section_hierarchy:
            res.missing_headings.append(c.chunk_id)

        # Cross-document & metadata consistency
        if c.document_id != doc.document_id:
            res.metadata_mismatches.append((c.chunk_id, f"document_id {c.document_id} != {doc.document_id}"))
        if c.source_sha256 != doc.metadata.source_sha256:
            res.metadata_mismatches.append((c.chunk_id, "source_sha256 mismatch"))
        if c.company_name != doc.company_name or c.ticker_symbol != doc.ticker_symbol:
            res.metadata_mismatches.append((c.chunk_id, "company/ticker mismatch"))
        if c.fiscal_year != doc.fiscal_year:
            res.metadata_mismatches.append((c.chunk_id, f"fiscal_year {c.fiscal_year} != {doc.fiscal_year}"))
        if c.reporting_period != expected_period:
            res.metadata_mismatches.append((c.chunk_id, "reporting_period mismatch"))
        if c.reporting_currency != doc.metadata.reporting_currency:
            res.metadata_mismatches.append((c.chunk_id, "reporting_currency mismatch"))
        if c.accounting_standard != doc.metadata.accounting_standard:
            res.metadata_mismatches.append((c.chunk_id, "accounting_standard mismatch"))
        if c.source_format != doc.source_format:
            res.metadata_mismatches.append((c.chunk_id, "source_format mismatch"))

        # Reporting scope check: hierarchy[0] should match reporting_basis if set
        if c.section_hierarchy and c.section_hierarchy[0] in ("CONSOLIDATED", "STANDALONE", "GENERAL"):
            if c.section_hierarchy[0] != c.reporting_basis.value:
                res.scope_conflicts.append((c.chunk_id, f"hierarchy[0]={c.section_hierarchy[0]} vs basis={c.reporting_basis.value}"))

        # Citation validation
        if doc.source_format == SourceFormat.PDF:
            max_p = doc.metadata.page_count or 0
            if c.citation_reference_type != CitationReferenceType.PAGE_NUMBER:
                res.invalid_citations.append((c.chunk_id, "PDF chunk missing PAGE_NUMBER type"))
            if c.page_number is None or not (1 <= c.page_number <= max_p):
                res.invalid_citations.append((c.chunk_id, f"Invalid page_number={c.page_number} (max={max_p})"))
            if not c.page_numbers or any(not (1 <= p <= max_p) for p in c.page_numbers):
                res.invalid_citations.append((c.chunk_id, f"Invalid page_numbers={c.page_numbers}"))
            if c.html_anchor is not None or c.sec_accession_number is not None:
                res.invalid_citations.append((c.chunk_id, "PDF chunk has HTML citation fields"))
        else:
            if c.citation_reference_type != CitationReferenceType.SECTION_AND_HTML_ANCHOR:
                res.invalid_citations.append((c.chunk_id, "HTML chunk missing SECTION_AND_HTML_ANCHOR type"))
            if c.page_number is not None or c.page_numbers:
                res.invalid_citations.append((c.chunk_id, "HTML chunk has non-null PDF page numbers"))
            if c.sec_accession_number != doc.metadata.sec_accession_number:
                res.invalid_citations.append((c.chunk_id, "sec_accession_number mismatch"))
            if not c.html_anchor:
                res.invalid_citations.append((c.chunk_id, "Missing html_anchor"))
            elif c.html_anchor not in known_anchors:
                res.unverifiable_anchors.append((c.chunk_id, c.html_anchor))

    return res
