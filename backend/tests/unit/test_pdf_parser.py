"""Unit and integration tests for Pipeline A (PDF) ingestion and normalized schema."""

from __future__ import annotations

import csv
from pathlib import Path

import pymupdf
import pytest
from pydantic import ValidationError

from backend.app.ingestion.pdf_parser import _bbox_overlap_ratio, detect_statement_scope, parse_pdf_document
from backend.app.ingestion.pdf_pipeline import (
    is_already_processed,
    run_pdf_pipeline,
    write_normalized_atomically,
)
from backend.app.ingestion.pdf_validator import PDFValidationError, compute_sha256, validate_pdf_file
from backend.app.schemas.normalized_document import (
    CitationReferenceType,
    ContentBlock,
    ContentType,
    ExtractionStatus,
    NormalizedDocument,
    SourceReference,
    StatementScope,
)


def _create_sample_pdf(pdf_path: Path) -> None:
    """Create a 4-page synthetic PDF with narrative text, an empty page, a table, and scope headings."""
    doc = pymupdf.open()

    # Page 1: General narrative
    p1 = doc.new_page()
    p1.insert_text((72, 72), "Management Discussion and Analysis\nRevenue grew strongly across segments.")

    # Page 2: Empty page
    doc.new_page()

    # Page 3: Consolidated Financial Statements with a bordered table + surrounding narrative
    p3 = doc.new_page()
    p3.insert_text((72, 60), "Consolidated Balance Sheet\nAs at March 31, 2025")
    # Draw bordered 2x3 table
    x0, y0, col_w, row_h = 72, 110, 140, 24
    table_rows = [
        ["Particulars", "FY2025", "FY2024"],
        ["Total Assets", "1,250", "1,100"],
        ["Total Equity", "800", "720"],
    ]
    for r_i, row in enumerate(table_rows):
        for c_i, val in enumerate(row):
            rect = pymupdf.Rect(x0 + c_i * col_w, y0 + r_i * row_h, x0 + (c_i + 1) * col_w, y0 + (r_i + 1) * row_h)
            p3.draw_rect(rect, color=(0, 0, 0), width=1)
            p3.insert_text((rect.x0 + 6, rect.y0 + 16), val)
    p3.insert_text((72, 230), "See accompanying notes to the consolidated financial statements.")

    # Page 4: Standalone Financial Statements
    p4 = doc.new_page()
    p4.insert_text((72, 72), "Standalone Statement of Profit and Loss\nStandalone net profit was 500.")

    doc.save(str(pdf_path))
    doc.close()


def _make_registry_row(pdf_path: Path, page_count: int = 4) -> dict[str, str]:
    return {
        "document_id": "test-company-ar-fy2025",
        "company_name": "Test Company Ltd",
        "ticker_symbol": "TEST",
        "country": "India",
        "industry": "Technology",
        "document_type": "Annual Report",
        "fiscal_year": "FY2025",
        "reporting_period_start": "2024-04-01",
        "reporting_period_end": "2025-03-31",
        "publication_date": "",
        "reporting_currency": "INR",
        "accounting_standard": "Ind AS",
        "reporting_basis": "BOTH",
        "file_name": pdf_path.name,
        "local_file_path": str(pdf_path),
        "file_format": "PDF",
        "source_name": "Test IR",
        "source_url": "https://example.com/test.pdf",
        "SEC_accession_number": "",
        "page_count": str(page_count),
        "file_size_bytes": str(pdf_path.stat().st_size),
        "sha256_checksum": compute_sha256(pdf_path),
        "document_status": "VALIDATED",
        "citation_reference_type": "PAGE_NUMBER",
        "source_document_language": "en",
        "extraction_status": "NOT_STARTED",
        "validation_status": "valid_pdf",
        "notes": "",
    }


def test_pdf_loading_text_pages_tables_dedup_and_scope(tmp_path: Path) -> None:
    pdf_path = tmp_path / "sample.pdf"
    _create_sample_pdf(pdf_path)
    row = _make_registry_row(pdf_path)

    doc = parse_pdf_document(row)

    assert doc.document_id == "test-company-ar-fy2025"
    assert doc.extraction_status == ExtractionStatus.COMPLETED_WITH_WARNINGS
    assert doc.metadata.page_count == 4
    assert len(doc.page_summaries) == 4

    # Page 2 must be flagged empty
    assert doc.page_summaries[1].page_number == 2
    assert doc.page_summaries[1].is_empty_page is True
    assert any("Page 2: empty" in w for w in doc.extraction_warnings)

    # Page 3 must extract the bordered table and deduplicate overlapping text blocks
    p3_tables = [b for b in doc.content_blocks if b.source_reference.page_number == 3 and b.content_type == ContentType.TABLE]
    assert len(p3_tables) == 1
    assert p3_tables[0].table_data is not None
    assert p3_tables[0].table_data.row_count == 2
    assert p3_tables[0].table_data.col_count == 3
    assert doc.page_summaries[2].deduplicated_block_count >= 1

    # Surrounding narrative on page 3 must be preserved
    p3_text = " ".join(b.text for b in doc.content_blocks if b.source_reference.page_number == 3 and b.content_type == ContentType.TEXT_BLOCK)
    assert "See accompanying notes" in p3_text

    # Statement scope tagging across pages
    assert doc.page_summaries[0].statement_scope == StatementScope.GENERAL
    assert doc.page_summaries[2].statement_scope == StatementScope.CONSOLIDATED
    assert doc.page_summaries[3].statement_scope == StatementScope.STANDALONE

    # Citation validation on every block
    for blk in doc.content_blocks:
        assert blk.source_reference.citation_reference_type == CitationReferenceType.PAGE_NUMBER
        assert blk.source_reference.page_number is not None
        assert 1 <= blk.source_reference.page_number <= 4


def test_invalid_pdf_handling(tmp_path: Path) -> None:
    # Missing file
    with pytest.raises(PDFValidationError):
        validate_pdf_file(tmp_path / "missing.pdf")

    # Non-PDF signature
    bad_file = tmp_path / "not_a_pdf.pdf"
    bad_file.write_text("hello world", encoding="utf-8")
    with pytest.raises(PDFValidationError, match="Invalid PDF signature"):
        validate_pdf_file(bad_file)

    # SHA-256 mismatch
    pdf_path = tmp_path / "valid.pdf"
    _create_sample_pdf(pdf_path)
    with pytest.raises(PDFValidationError, match="SHA-256 mismatch"):
        validate_pdf_file(pdf_path, expected_sha256="0" * 64)

    # Encrypted PDF
    enc_path = tmp_path / "encrypted.pdf"
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((72, 72), "Secret")
    d.save(str(enc_path), encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="user")
    d.close()
    with pytest.raises(PDFValidationError, match="encrypted"):
        validate_pdf_file(enc_path)


def test_pydantic_citation_validation() -> None:
    with pytest.raises(ValidationError):
        SourceReference(
            document_id="doc1",
            citation_reference_type=CitationReferenceType.PAGE_NUMBER,
            page_number=None,
        )
    with pytest.raises(ValidationError):
        SourceReference(
            document_id="doc1",
            citation_reference_type=CitationReferenceType.SECTION_AND_HTML_ANCHOR,
            page_number=5,
            html_anchor="#item7",
        )


def test_idempotency_and_atomic_output(tmp_path: Path) -> None:
    pdf_path = tmp_path / "sample.pdf"
    _create_sample_pdf(pdf_path)
    row = _make_registry_row(pdf_path)

    reg_path = tmp_path / "registry.csv"
    with reg_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(row.keys()))
        writer.writeheader()
        writer.writerow(row)

    out_dir = tmp_path / "normalized"
    res1 = run_pdf_pipeline(registry_path=reg_path, output_dir=out_dir, force=False)
    assert res1[0]["status"] == ExtractionStatus.COMPLETED_WITH_WARNINGS.value

    out_file = out_dir / "test-company-ar-fy2025.json"
    assert out_file.exists()
    assert not out_file.with_suffix(".json.tmp").exists()
    assert is_already_processed(out_file, row["sha256_checksum"]) is True

    # Second run skips idempotently
    res2 = run_pdf_pipeline(registry_path=reg_path, output_dir=out_dir, force=False)
    assert res2[0]["status"] == "SKIPPED_IDEMPOTENT"

    # Force run reprocesses
    res3 = run_pdf_pipeline(registry_path=reg_path, output_dir=out_dir, force=True)
    assert res3[0]["status"] == ExtractionStatus.COMPLETED_WITH_WARNINGS.value

    # Atomic write preserves valid JSON
    loaded = NormalizedDocument.model_validate_json(out_file.read_text(encoding="utf-8"))
    write_normalized_atomically(loaded, out_file)
    assert out_file.exists()


@pytest.mark.parametrize(
    "text,prev_scope,expected_scope",
    [
        ("Table of Contents\nConsolidated Financial Statements ... 93\nStandalone Financial Statements ... 160", StatementScope.GENERAL, StatementScope.GENERAL),
        ("Management Discussion and Analysis\nRefer to Standalone Financial Statements for parent metrics.", StatementScope.STANDALONE, StatementScope.GENERAL),
        ("Consolidated Balance Sheet as at March 31, 2025", StatementScope.GENERAL, StatementScope.CONSOLIDATED),
        ("Standalone Statement of Profit and Loss", StatementScope.CONSOLIDATED, StatementScope.STANDALONE),
        ("Note 14: Revenue from Operations (continued)", StatementScope.CONSOLIDATED, StatementScope.CONSOLIDATED),
        ("Corporate Governance Report", StatementScope.CONSOLIDATED, StatementScope.GENERAL),
    ],
)
def test_statement_scope_classification(text: str, prev_scope: StatementScope, expected_scope: StatementScope) -> None:
    scope, _ = detect_statement_scope(text, prev_scope)
    assert scope == expected_scope


@pytest.mark.parametrize(
    "block_bbox,table_bbox,expected_ge_half",
    [
        ((80, 120, 200, 140), (72, 110, 492, 182), True),   # Fully inside table
        ((50, 120, 150, 140), (72, 110, 492, 182), True),   # 78% inside table
        ((72, 220, 350, 245), (72, 110, 492, 182), False),  # Explanatory text below table
        ((72, 55, 300, 80), (72, 110, 492, 182), False),    # Header text above table
    ],
)
def test_bbox_overlap_deduplication_threshold(
    block_bbox: tuple[float, float, float, float],
    table_bbox: tuple[float, float, float, float],
    expected_ge_half: bool,
) -> None:
    ratio = _bbox_overlap_ratio(block_bbox, table_bbox)
    assert (ratio >= 0.50) is expected_ge_half


def test_warning_generation_on_table_and_page_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pdf_path = tmp_path / "sample.pdf"
    _create_sample_pdf(pdf_path)
    row = _make_registry_row(pdf_path)

    # Simulate table extraction failure and page text failure on pdfplumber/pymupdf
    import pdfplumber.page

    def broken_find_tables(self, *args, **kwargs):
        raise RuntimeError("Simulated pdfplumber table error")

    monkeypatch.setattr(pdfplumber.page.Page, "find_tables", broken_find_tables)

    doc = parse_pdf_document(row)
    assert doc.extraction_status == ExtractionStatus.COMPLETED_WITH_WARNINGS
    assert any("table extraction warning" in w for w in doc.extraction_warnings)
    assert any("empty or image-only page" in w for w in doc.extraction_warnings)


def test_content_block_requires_table_data_for_table_type() -> None:
    with pytest.raises(ValidationError):
        ContentBlock(
            block_id="b1",
            content_type=ContentType.TABLE,
            text="Revenue | 100",
            table_data=None,
            source_reference=SourceReference(
                document_id="doc1",
                citation_reference_type=CitationReferenceType.PAGE_NUMBER,
                page_number=1,
            ),
        )
