"""Unit tests for Phase 4, Step 4.3 chunk quality validation modules."""

from __future__ import annotations

import pytest

from backend.app.chunking.tokenizer import BGETokenizer
from backend.app.chunking.validation.citation_metadata_validator import validate_citations_and_metadata
from backend.app.chunking.validation.coverage_validator import validate_document_coverage
from backend.app.chunking.validation.duplicate_validator import detect_duplicates
from backend.app.chunking.validation.token_validator import validate_chunk_tokens
from backend.app.schemas.chunk import ChunkType, DocumentChunk
from backend.app.schemas.normalized_document import (
    CitationReferenceType,
    ContentBlock,
    ContentType,
    DocumentMetadata,
    ExtractionStatus,
    NormalizedDocument,
    SourceFormat,
    SourceReference,
    StatementScope,
    TableData,
)


@pytest.fixture(scope="module")
def bge_tok() -> BGETokenizer:
    return BGETokenizer()


def _pdf_norm(blocks: list[ContentBlock]) -> NormalizedDocument:
    return NormalizedDocument(
        document_id="doc-pdf-1",
        company_name="India Co",
        ticker_symbol="IND",
        fiscal_year="FY2025",
        source_format=SourceFormat.PDF,
        extraction_status=ExtractionStatus.COMPLETED,
        metadata=DocumentMetadata(
            country="India",
            industry="IT",
            document_type="Annual Report",
            accounting_standard="Ind AS",
            reporting_currency="INR",
            reporting_basis="BOTH",
            reporting_period_start="2024-04-01",
            reporting_period_end="2025-03-31",
            source_name="IR",
            source_url="https://example.com/a.pdf",
            source_sha256="a" * 64,
            page_count=5,
            file_size_bytes=1000,
        ),
        content_blocks=blocks,
    )


def _html_norm(blocks: list[ContentBlock], facts: list[dict]) -> NormalizedDocument:
    return NormalizedDocument(
        document_id="doc-html-1",
        company_name="US Co",
        ticker_symbol="USC",
        fiscal_year="FY2025",
        source_format=SourceFormat.HTML_IXBRL,
        extraction_status=ExtractionStatus.COMPLETED,
        metadata=DocumentMetadata(
            country="United States",
            industry="Tech",
            document_type="10-K",
            accounting_standard="U.S. GAAP",
            reporting_currency="USD",
            reporting_basis="CONSOLIDATED",
            reporting_period_start="2024-10-01",
            reporting_period_end="2025-09-30",
            source_name="SEC",
            source_url="https://sec.gov/a.htm",
            source_sha256="b" * 64,
            sec_accession_number="0000320193-25-000079",
            page_count=None,
            file_size_bytes=2000,
        ),
        content_blocks=blocks,
        ixbrl_facts=facts,
    )


def _make_chunk(**overrides) -> DocumentChunk:
    base = {
        "chunk_id": "c1",
        "document_id": "doc-pdf-1",
        "source_sha256": "a" * 64,
        "content_hash": "c" * 64,
        "company_name": "India Co",
        "ticker_symbol": "IND",
        "fiscal_year": "FY2025",
        "chunk_type": ChunkType.NARRATIVE,
        "chunk_index": 0,
        "content": "[India Co | FY2025 | GENERAL | MD&A]\nRevenue grew by 12 percent.",
        "token_count": 18,
        "section_title": "MD&A",
        "section_hierarchy": ["GENERAL", "MD&A"],
        "reporting_period": "2024-04-01 to 2025-03-31",
        "reporting_currency": "INR",
        "accounting_standard": "Ind AS",
        "reporting_basis": StatementScope.GENERAL,
        "source_format": SourceFormat.PDF,
        "citation_reference_type": CitationReferenceType.PAGE_NUMBER,
        "page_number": 1,
        "page_numbers": [1],
        "source_block_ids": ["b1"],
    }
    base.update(overrides)
    return DocumentChunk.model_construct(**base)


def test_token_limit_violations_and_mismatch(bge_tok: BGETokenizer) -> None:
    c_short = _make_chunk(chunk_id="c_short", content="[H]\nShort.", token_count=99)  # stored != actual
    c_empty = _make_chunk(chunk_id="c_empty", content="   ", token_count=1)
    c_over = _make_chunk(
        chunk_id="c_over",
        chunk_type=ChunkType.IXBRL_FACT_GROUP,
        content="[H]\n" + ("word " * 360),
        token_count=365,
        ixbrl_fact_ids=["f1"],
    )
    res = validate_chunk_tokens([c_short, c_empty, c_over], tokenizer=bge_tok)
    assert "c_empty" in res.empty_chunks
    assert len(res.token_count_mismatches) >= 1
    assert any(cid == "c_over" for cid, _ in res.ixbrl_over_350)
    assert any(cid == "c_short" for cid, _ in res.short_narrative_under_40)


def test_coverage_missing_blocks_tables_cells_ixbrl_and_notes() -> None:
    ref = SourceReference(document_id="doc-pdf-1", citation_reference_type=CitationReferenceType.PAGE_NUMBER, page_number=1)
    tbl = TableData(headers=[["Item", "FY25"]], rows=[["Revenue", "500"], ["Profit", "120"]], row_count=2, col_count=2, table_index_on_page=0)
    b1 = ContentBlock(block_id="b1", content_type=ContentType.TEXT_BLOCK, section_title="MD&A", text="Present text.", source_reference=ref)
    b2 = ContentBlock(block_id="b2", content_type=ContentType.TEXT_BLOCK, section_title="MD&A", text="Missing text.", source_reference=ref)
    t1 = ContentBlock(block_id="t1", content_type=ContentType.TABLE, section_title="P&L", text="tbl", table_data=tbl, source_reference=ref)
    norm = _pdf_norm([b1, b2, t1])

    c1 = _make_chunk(chunk_id="c1", source_block_ids=["b1"])
    c_tbl = _make_chunk(
        chunk_id="c_tbl", chunk_type=ChunkType.TABLE, table_id="t1", source_block_ids=["t1"],
        content="[India Co | FY2025 | GENERAL]\nItem | FY25\nRevenue | 500",  # missing Profit | 120
    )
    c_note_bad = _make_chunk(
        chunk_id="c_note", chunk_type=ChunkType.ACCOUNTING_NOTE, section_title="", section_hierarchy=[],
    )
    cov = validate_document_coverage(norm, [c1, c_tbl, c_note_bad])
    assert cov.missing_text_blocks == ["b2"]
    assert cov.covered_tables == 1
    assert len(cov.tables_with_missing_cells) == 1
    assert "c_note" in cov.note_chunks_missing_hierarchy

    # iXBRL missing fact & missing context + legitimate nil fact
    href = {"document_id": "doc-html-1", "citation_reference_type": "SECTION_AND_HTML_ANCHOR", "page_number": None, "html_anchor": "#f1", "sec_accession_number": "0000320193-25-000079"}
    facts = [
        {"fact_id": "f1", "ixbrl_type": "ix:nonFraction", "concept_name": "c1", "raw_value": "—", "numeric_value": None, "is_nil": True, "context_ref": "ctx1", "period_type": "instant", "source_reference": href},
        {"fact_id": "f2", "ixbrl_type": "ix:nonFraction", "concept_name": "c2", "raw_value": "10", "numeric_value": 10.0, "is_nil": False, "context_ref": "ctx1", "period_type": "instant", "source_reference": href},
    ]
    hnorm = _html_norm([], facts)
    cf = _make_chunk(
        chunk_id="cf1", document_id="doc-html-1", chunk_type=ChunkType.IXBRL_FACT_GROUP,
        ixbrl_fact_ids=["f1"], metadata={}, source_format=SourceFormat.HTML_IXBRL,
        citation_reference_type=CitationReferenceType.SECTION_AND_HTML_ANCHOR,
        page_number=None, page_numbers=[], html_anchor="#f1", sec_accession_number="0000320193-25-000079",
    )
    hcov = validate_document_coverage(hnorm, [cf])
    assert hcov.missing_ixbrl_facts == ["f2"]
    assert hcov.ixbrl_missing_context_chunks == ["cf1"]


def test_duplicate_and_near_duplicate_classification() -> None:
    s_shared = " ".join(f"word{i}" for i in range(15))
    c1 = _make_chunk(chunk_id="c1", chunk_index=0, content=f"[H]\n{s_shared} alpha beta")
    c2 = _make_chunk(chunk_id="c2", chunk_index=1, content=f"[H]\n{s_shared} alpha beta")  # exact dup
    c3 = _make_chunk(chunk_id="c3", chunk_index=2, content=f"[H]\n{s_shared} gamma")       # intentional overlap
    res = detect_duplicates([c1, c2, c3], near_dup_threshold=0.75)
    assert ["c1", "c2"] in res.exact_duplicate_groups
    assert any(r == "intentional_narrative_overlap" for _, _, _, r in res.near_duplicate_pairs)


def test_citations_metadata_and_scope_conflicts() -> None:
    ref = SourceReference(document_id="doc-pdf-1", citation_reference_type=CitationReferenceType.PAGE_NUMBER, page_number=1)
    norm = _pdf_norm([ContentBlock(block_id="b1", content_type=ContentType.TEXT_BLOCK, text="x", source_reference=ref)])

    c_bad_page = _make_chunk(chunk_id="c_pg", page_number=99, page_numbers=[99])
    c_bad_meta = _make_chunk(chunk_id="c_meta", fiscal_year="FY2020", section_hierarchy=["STANDALONE", "MD&A"], reporting_basis=StatementScope.CONSOLIDATED)
    res_pdf = validate_citations_and_metadata(norm, [c_bad_page, c_bad_meta])
    assert any(cid == "c_pg" for cid, _ in res_pdf.invalid_citations)
    assert any(cid == "c_meta" for cid, _ in res_pdf.metadata_mismatches)
    assert any(cid == "c_meta" for cid, _ in res_pdf.scope_conflicts)

    href = SourceReference(document_id="doc-html-1", citation_reference_type=CitationReferenceType.SECTION_AND_HTML_ANCHOR, html_anchor="#known", sec_accession_number="0000320193-25-000079")
    hnorm = _html_norm([ContentBlock(block_id="hb1", content_type=ContentType.TEXT_BLOCK, text="x", source_reference=href)], [])
    c_unver = _make_chunk(
        chunk_id="c_unv", document_id="doc-html-1", source_sha256="b" * 64,
        company_name="US Co", ticker_symbol="USC", reporting_period="2024-10-01 to 2025-09-30",
        reporting_currency="USD", accounting_standard="U.S. GAAP",
        source_format=SourceFormat.HTML_IXBRL, citation_reference_type=CitationReferenceType.SECTION_AND_HTML_ANCHOR,
        page_number=None, page_numbers=[], html_anchor="#missing_anchor", sec_accession_number="0000320193-25-000079",
    )
    res_html = validate_citations_and_metadata(hnorm, [c_unver])
    assert res_html.unverifiable_anchors == [("c_unv", "#missing_anchor")]


def test_split_cell_reconstruction_and_header_preservation(bge_tok: BGETokenizer) -> None:
    """Verify part-ordered split-cell reconstruction and full original header preservation."""
    import re
    from backend.app.chunking.table_chunker import chunk_table_block

    ref = SourceReference(document_id="doc-pdf-1", citation_reference_type=CitationReferenceType.PAGE_NUMBER, page_number=41)
    long_cell = " ".join([f"Login step {i} explains shareholder verification." for i in range(55)])
    tbl = TableData(
        headers=[["Type of shareholders", "Login Method"]],
        rows=[["Individual Shareholders holding securities in dematerialized mode with NSDL", long_cell]],
        row_count=1,
        col_count=2,
        table_index_on_page=0,
    )
    blk = ContentBlock(
        block_id="tcs_p0041_t000",
        content_type=ContentType.TABLE,
        section_title="Shareholder Login",
        statement_scope=StatementScope.GENERAL,
        text="tbl",
        table_data=tbl,
        source_reference=ref,
    )
    norm = _pdf_norm([blk])
    drafts, unc = chunk_table_block(norm, blk, bge_tok)
    assert not unc

    # Col 1 split cell must reconstruct byte-for-byte in 1..N order
    col1_drafts = sorted([d for d in drafts if d.metadata.get("col_index") == 1], key=lambda d: d.metadata["table_part"])
    assert len(col1_drafts) >= 2
    assert [d.metadata["table_part"] for d in col1_drafts] == list(range(1, len(col1_drafts) + 1))
    reconstructed = re.sub(
        r"\s+", " ",
        " ".join(" ".join(d.content.splitlines()[3:]).strip() for d in col1_drafts),
    ).strip()
    assert reconstructed == re.sub(r"\s+", " ", long_cell).strip()

    chunks = [
        _make_chunk(
            chunk_id=f"c_{i}",
            chunk_type=ChunkType.TABLE,
            table_id="tcs_p0041_t000",
            source_block_ids=["tcs_p0041_t000"],
            content=d.content,
            token_count=d.token_count,
            page_number=41,
            page_numbers=[41],
            metadata=d.metadata,
        )
        for i, d in enumerate(drafts)
    ]
    cov = validate_document_coverage(norm, chunks)
    # Both "Type of shareholders" and "Login Method" are now preserved; zero missing headers or cells
    assert cov.tables_with_missing_headers == []
    assert cov.tables_with_missing_cells == []


def test_long_col0_and_zero_overlap_unpunctuated_cell_remediation(bge_tok: BGETokenizer) -> None:
    """Regression tests for col 0 truncation (>120 chars) and zero-overlap >2-part unpunctuated cells."""
    import re
    from backend.app.chunking.narrative_chunker import _split_long_sentence_by_tokens
    from backend.app.chunking.table_chunker import chunk_table_block

    ref = SourceReference(document_id="doc-pdf-1", citation_reference_type=CitationReferenceType.PAGE_NUMBER, page_number=30)

    # 1. Long 2-column row with long col 0 (>1200 chars, reproducing tcs-ar-fy2026_p0030/p0158/p0240/p0330)
    long_col0 = " ".join([f"Fixed price contract accounting obligation clause {i}" for i in range(110)])
    tbl_col0 = TableData(
        headers=[["Key Audit Matter Description", "Auditor Response"]],
        rows=[[long_col0, "Performed walkthrough and substantive testing of revenue controls."]],
        row_count=1,
        col_count=2,
        table_index_on_page=0,
    )
    blk_col0 = ContentBlock(
        block_id="tbl_long_col0", content_type=ContentType.TABLE, section_title="Audit",
        statement_scope=StatementScope.CONSOLIDATED, text="tbl", table_data=tbl_col0, source_reference=ref,
    )
    norm_col0 = _pdf_norm([blk_col0])
    d_col0, u_col0 = chunk_table_block(norm_col0, blk_col0, bge_tok)
    assert not u_col0
    col0_parts = sorted([d for d in d_col0 if d.metadata.get("col_index") == 0], key=lambda d: d.metadata["table_part"])
    assert len(col0_parts) >= 2
    recon_col0 = re.sub(r"\s+", " ", " ".join(" ".join(d.content.splitlines()[3:]).strip() for d in col0_parts)).strip()
    assert recon_col0 == re.sub(r"\s+", " ", long_col0).strip()
    assert all(d.table_id == "tbl_long_col0" and d.page_number == 30 and d.token_count <= 450 for d in d_col0)

    # 2. Unpunctuated cell requiring >2 parts with zero overlap (reproducing tcs-ar-fy2024_p0247_t000)
    unpunct_cell = " ".join([f"FY201{i % 10}-201{(i + 1) % 10} term{i}" for i in range(280)])
    tbl_unp = TableData(
        headers=[["Statute", "Period"]],
        rows=[["Income Tax Act", unpunct_cell]],
        row_count=1,
        col_count=2,
        table_index_on_page=1,
    )
    blk_unp = ContentBlock(
        block_id="tbl_unp", content_type=ContentType.TABLE, section_title="Tax",
        statement_scope=StatementScope.CONSOLIDATED, text="tbl", table_data=tbl_unp, source_reference=ref,
    )
    d_unp, u_unp = chunk_table_block(_pdf_norm([blk_unp]), blk_unp, bge_tok)
    assert not u_unp
    col1_parts = sorted([d for d in d_unp if d.metadata.get("col_index") == 1], key=lambda d: d.metadata["table_part"])
    assert len(col1_parts) >= 3
    recon_unp = re.sub(r"\s+", " ", " ".join(" ".join(d.content.splitlines()[3:]).strip() for d in col1_parts)).strip()
    assert recon_unp == re.sub(r"\s+", " ", unpunct_cell).strip()

    # 3. Verify narrative caller still retains intentional 10-token overlap
    narr_parts = _split_long_sentence_by_tokens(unpunct_cell, max_body_tokens=150, tokenizer=bge_tok)
    assert len(narr_parts) >= 3
    assert len(" ".join(narr_parts)) > len(unpunct_cell)

    # 4. Single-column oversized row (reproducing tcs-ar-fy2026_p0330_t000)
    one_col_tbl = TableData(
        headers=[["Login Method"]],
        rows=[[long_col0]],
        row_count=1,
        col_count=1,
        table_index_on_page=2,
    )
    one_col_blk = ContentBlock(
        block_id="tbl_1col", content_type=ContentType.TABLE, section_title="Gov",
        statement_scope=StatementScope.GENERAL, text="tbl", table_data=one_col_tbl, source_reference=ref,
    )
    d_1col, u_1col = chunk_table_block(_pdf_norm([one_col_blk]), one_col_blk, bge_tok)
    assert not u_1col
    assert len(d_1col) >= 2
    recon_1col = re.sub(r"\s+", " ", " ".join(" ".join(d.content.splitlines()[3:]).strip() for d in d_1col)).strip()
    assert recon_1col == re.sub(r"\s+", " ", long_col0).strip()
