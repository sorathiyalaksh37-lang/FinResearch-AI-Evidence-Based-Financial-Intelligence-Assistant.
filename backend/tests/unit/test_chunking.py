"""Unit and integration tests for Phase 4, Step 4.2 financial-aware chunking."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.app.chunking.ixbrl_chunker import chunk_ixbrl_facts
from backend.app.chunking.narrative_chunker import chunk_narrative_blocks
from backend.app.chunking.note_chunker import chunk_accounting_notes
from backend.app.chunking.run_chunking import chunk_normalized_document, run_chunking_pipeline
from backend.app.chunking.table_chunker import chunk_table_block
from backend.app.chunking.tokenizer import BGETokenizer, TokenizerLoadError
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
def bge_tokenizer() -> BGETokenizer:
    return BGETokenizer()


def _make_pdf_doc(blocks: list[ContentBlock], doc_id: str = "test-pdf-fy2025") -> NormalizedDocument:
    return NormalizedDocument(
        document_id=doc_id,
        company_name="Test India Ltd",
        ticker_symbol="TESTIN",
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
            source_name="Test IR",
            source_url="https://example.com/test.pdf",
            source_sha256="a" * 64,
            page_count=10,
            file_size_bytes=1024,
        ),
        content_blocks=blocks,
    )


def _make_html_doc(blocks: list[ContentBlock], facts: list[dict], doc_id: str = "test-us-fy2025") -> NormalizedDocument:
    return NormalizedDocument(
        document_id=doc_id,
        company_name="Test US Corp",
        ticker_symbol="TESTUS",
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
            source_name="SEC EDGAR",
            source_url="https://www.sec.gov/test.htm",
            source_sha256="b" * 64,
            sec_accession_number="0000320193-25-000079",
            page_count=None,
            file_size_bytes=2048,
        ),
        content_blocks=blocks,
        ixbrl_facts=facts,
    )


def test_tokenizer_error_on_invalid_model() -> None:
    bad_tok = BGETokenizer(model_name="nonexistent/invalid-bge-model-xyz")
    with pytest.raises(TokenizerLoadError):
        bad_tok.count_tokens("test")


def test_narrative_merging_boundaries_oversized_split_and_overlap(bge_tokenizer: BGETokenizer) -> None:
    ref1 = SourceReference(document_id="test-pdf-fy2025", citation_reference_type=CitationReferenceType.PAGE_NUMBER, page_number=1)
    ref2 = SourceReference(document_id="test-pdf-fy2025", citation_reference_type=CitationReferenceType.PAGE_NUMBER, page_number=2)
    ref3 = SourceReference(document_id="test-pdf-fy2025", citation_reference_type=CitationReferenceType.PAGE_NUMBER, page_number=3)

    long_para = " ".join([f"Sentence number {i} explains revenue growth across international markets." for i in range(60)])
    blocks = [
        ContentBlock(block_id="b1", content_type=ContentType.TEXT_BLOCK, section_title="MD&A", statement_scope=StatementScope.GENERAL, text="Short intro line one.", source_reference=ref1),
        ContentBlock(block_id="b2", content_type=ContentType.TEXT_BLOCK, section_title="MD&A", statement_scope=StatementScope.GENERAL, text="Short intro line two.", source_reference=ref2),
        ContentBlock(block_id="b3", content_type=ContentType.TEXT_BLOCK, section_title="Risk Factors", statement_scope=StatementScope.GENERAL, text=long_para, source_reference=ref3),
        ContentBlock(block_id="b4", content_type=ContentType.TEXT_BLOCK, section_title="Risk Factors", statement_scope=StatementScope.CONSOLIDATED, text="Consolidated risk disclosure.", source_reference=ref3),
    ]
    doc = _make_pdf_doc(blocks)
    drafts, unchunkable = chunk_narrative_blocks(doc, blocks, bge_tokenizer)
    assert not unchunkable
    # b1 + b2 merged across pages 1-2; b3 split into multiple chunks; b4 kept separate by scope
    assert drafts[0].page_numbers == [1, 2]
    assert drafts[0].section_title == "MD&A"
    assert drafts[-1].reporting_basis == StatementScope.CONSOLIDATED
    assert all(d.token_count <= 450 for d in drafts)

    # Verify sentence-aligned overlap between split chunks of b3
    risk_chunks = [d for d in drafts if d.section_title == "Risk Factors" and d.reporting_basis == StatementScope.GENERAL]
    assert len(risk_chunks) >= 2
    # Last sentence of first risk chunk should appear in second risk chunk
    last_sent = risk_chunks[0].content.splitlines()[-1].split(". ")[-1]
    assert last_sent in risk_chunks[1].content


def test_table_header_repetition_and_row_preservation(bge_tokenizer: BGETokenizer) -> None:
    ref = SourceReference(document_id="test-pdf-fy2025", citation_reference_type=CitationReferenceType.PAGE_NUMBER, page_number=5)
    rows = [[f"Line Item {i} Revenue Segment", f"{1000 + i}", f"{900 + i}"] for i in range(40)]
    tbl = TableData(headers=[["Particulars", "FY2025", "FY2024"]], rows=rows, row_count=40, col_count=3, table_index_on_page=0, caption="Consolidated Revenue")
    blk = ContentBlock(block_id="tbl_rev_1", content_type=ContentType.TABLE, section_title="Income Statement", statement_scope=StatementScope.CONSOLIDATED, text="table", table_data=tbl, source_reference=ref)
    doc = _make_pdf_doc([blk])

    drafts, unchunkable = chunk_table_block(doc, blk, bge_tokenizer)
    assert not unchunkable
    assert len(drafts) >= 2
    for d in drafts:
        assert d.token_count <= 450
        assert d.table_id == "tbl_rev_1"
        assert "Particulars | FY2025 | FY2024" in d.content
        assert "Caption: Consolidated Revenue" in d.content
        assert d.reporting_basis == StatementScope.CONSOLIDATED


def test_ixbrl_context_dimension_limits_and_dedup(bge_tokenizer: BGETokenizer) -> None:
    facts = []
    # 15 facts in ctx_a (should split into 12 + 3), 1 duplicate fact_id, 1 fact in ctx_b with dimensions, 1 nil fact
    for i in range(15):
        facts.append({
            "fact_id": f"f_a_{i}",
            "ixbrl_type": "ix:nonFraction",
            "concept_name": f"us-gaap:Metric{i}",
            "raw_value": str(100 + i),
            "numeric_value": float(100 + i) * 1e6,
            "is_nil": False,
            "unit_measure": "iso4217:USD",
            "scale": 6,
            "context_ref": "ctx_a",
            "entity_identifier": "0000320193",
            "period_type": "duration",
            "period_start": "2024-10-01",
            "period_end": "2025-09-30",
            "dimensions": {},
            "source_reference": {"document_id": "test-us-fy2025", "citation_reference_type": "SECTION_AND_HTML_ANCHOR", "page_number": None, "html_anchor": "#f1", "sec_accession_number": "0000320193-25-000079"},
        })
    # Duplicate fact_id
    facts.append(dict(facts[0]))
    # Dimensional + nil fact in separate context
    facts.append({
        "fact_id": "f_b_nil",
        "ixbrl_type": "ix:nonFraction",
        "concept_name": "us-gaap:SegmentAssets",
        "raw_value": "—",
        "numeric_value": None,
        "is_nil": True,
        "unit_measure": "iso4217:USD",
        "context_ref": "ctx_b",
        "entity_identifier": "0000320193",
        "period_type": "instant",
        "instant_date": "2025-09-30",
        "dimensions": {"srt:ProductOrServiceAxis": "aapl:IPhoneMember"},
        "source_reference": {"document_id": "test-us-fy2025", "citation_reference_type": "SECTION_AND_HTML_ANCHOR", "page_number": None, "html_anchor": "#f2", "sec_accession_number": "0000320193-25-000079"},
    })

    doc = _make_html_doc([], facts)
    drafts, unchunkable = chunk_ixbrl_facts(doc, bge_tokenizer)
    assert not unchunkable
    # Enforces both <= 12 facts and <= 350 tokens, and deduplicates duplicate fact_id (15 + 1 = 16 total)
    assert sum(len(d.ixbrl_fact_ids) for d in drafts) == 16
    assert all(1 <= len(d.ixbrl_fact_ids) <= 12 and d.token_count <= 350 for d in drafts)
    ctx_b_draft = drafts[-1]
    assert ctx_b_draft.ixbrl_fact_ids == ["f_b_nil"]
    assert "aapl:IPhoneMember" in ctx_b_draft.content
    assert "NIL" in ctx_b_draft.content


def test_accounting_note_hierarchy_and_isolation(bge_tokenizer: BGETokenizer) -> None:
    ref = SourceReference(document_id="test-pdf-fy2025", citation_reference_type=CitationReferenceType.PAGE_NUMBER, page_number=8)
    tbl = TableData(headers=[["Lease Type", "Amount"]], rows=[["Office", "120"]], row_count=1, col_count=2, table_index_on_page=0)
    blocks = [
        ContentBlock(block_id="n1_p1", content_type=ContentType.TEXT_BLOCK, section_title="Notes to Financial Statements", statement_scope=StatementScope.CONSOLIDATED, text="Note 14: Leases\nThe company leases office facilities.", source_reference=ref),
        ContentBlock(block_id="n1_t1", content_type=ContentType.TABLE, section_title="Notes to Financial Statements", statement_scope=StatementScope.CONSOLIDATED, text="Office | 120", table_data=tbl, source_reference=ref),
        ContentBlock(block_id="n2_p1", content_type=ContentType.TEXT_BLOCK, section_title="Notes to Financial Statements", statement_scope=StatementScope.CONSOLIDATED, text="Note 15: Commitments\nCapital commitments are 500 crore.", source_reference=ref),
    ]
    doc = _make_pdf_doc(blocks)
    drafts, _ = chunk_accounting_notes(doc, blocks, bge_tokenizer)
    assert len(drafts) == 2  # Note 14 + small table combined; Note 15 separate
    assert drafts[0].metadata["note_number"] == "14"
    assert drafts[0].table_id == "n1_t1"
    assert drafts[1].metadata["note_number"] == "15"


def test_document_chunk_schema_validation_and_unknown_basis() -> None:
    # Empty content rejected
    with pytest.raises(ValidationError):
        DocumentChunk(
            chunk_id="c1", document_id="d1", source_sha256="a" * 64, content_hash="b" * 64,
            company_name="C", ticker_symbol="T", fiscal_year="FY25", chunk_type=ChunkType.NARRATIVE,
            chunk_index=0, content="   ", token_count=1, section_title="S",
            reporting_period="2024-2025", reporting_currency="INR", accounting_standard="Ind AS",
            reporting_basis=StatementScope.GENERAL, source_format=SourceFormat.PDF,
            citation_reference_type=CitationReferenceType.PAGE_NUMBER, page_number=1, page_numbers=[1],
        )

    # HTML chunk with page_number rejected
    with pytest.raises(ValidationError):
        DocumentChunk(
            chunk_id="c2", document_id="d2", source_sha256="a" * 64, content_hash="b" * 64,
            company_name="C", ticker_symbol="T", fiscal_year="FY25", chunk_type=ChunkType.NARRATIVE,
            chunk_index=0, content="valid text", token_count=5, section_title="S",
            reporting_period="2024-2025", reporting_currency="USD", accounting_standard="U.S. GAAP",
            reporting_basis=StatementScope.GENERAL, source_format=SourceFormat.HTML_IXBRL,
            citation_reference_type=CitationReferenceType.SECTION_AND_HTML_ANCHOR,
            page_number=1, html_anchor="#a1", sec_accession_number="0000320193-25-000079",
        )


def test_deterministic_ids_and_idempotent_pipeline(tmp_path: Path, bge_tokenizer: BGETokenizer) -> None:
    ref = SourceReference(document_id="test-pdf-fy2025", citation_reference_type=CitationReferenceType.PAGE_NUMBER, page_number=1)
    blk = ContentBlock(block_id="b1", content_type=ContentType.TEXT_BLOCK, section_title="Overview", statement_scope=StatementScope.GENERAL, text="Company overview text.", source_reference=ref)
    doc = _make_pdf_doc([blk])

    norm_dir = tmp_path / "normalized"
    norm_dir.mkdir()
    (norm_dir / "test-pdf-fy2025.json").write_text(doc.model_dump_json(), encoding="utf-8")
    chunks_dir = tmp_path / "chunks"

    res1 = run_chunking_pipeline(normalized_dir=norm_dir, output_dir=chunks_dir, tokenizer=bge_tokenizer)
    assert res1["summary"]["completed"] == 1
    c1 = [DocumentChunk.model_validate_json(ln) for ln in (chunks_dir / "test-pdf-fy2025.jsonl").read_text().splitlines() if ln.strip()]

    res2 = run_chunking_pipeline(normalized_dir=norm_dir, output_dir=chunks_dir, tokenizer=bge_tokenizer)
    assert res2["summary"]["skipped"] == 1

    res3 = run_chunking_pipeline(normalized_dir=norm_dir, output_dir=chunks_dir, force=True, tokenizer=bge_tokenizer)
    assert res3["summary"]["completed"] == 1
    c3 = [DocumentChunk.model_validate_json(ln) for ln in (chunks_dir / "test-pdf-fy2025.jsonl").read_text().splitlines() if ln.strip()]
    assert [x.chunk_id for x in c1] == [x.chunk_id for x in c3]


def test_oversized_ixbrl_nonnumeric_fact_splitting(bge_tokenizer: BGETokenizer) -> None:
    long_note = " ".join(
        [f"Accounting policy sentence {i} describes revenue recognition timing and obligations." for i in range(60)]
    )
    facts = [
        {
            "fact_id": "f_long_note",
            "ixbrl_type": "ix:nonNumeric",
            "concept_name": "us-gaap:RevenueRecognitionPolicyTextBlock",
            "raw_value": long_note,
            "numeric_value": None,
            "is_nil": False,
            "unit_measure": None,
            "context_ref": "ctx_dur",
            "entity_identifier": "0000320193",
            "period_type": "duration",
            "period_start": "2024-10-01",
            "period_end": "2025-09-30",
            "dimensions": {"us-gaap:SegmentAxis": "aapl:AmericasMember"},
            "source_reference": {
                "document_id": "test-us-fy2025",
                "citation_reference_type": "SECTION_AND_HTML_ANCHOR",
                "page_number": None,
                "html_anchor": "#f_long_note",
                "sec_accession_number": "0000320193-25-000079",
            },
        }
    ]
    doc = _make_html_doc([], facts)
    drafts, unchunkable = chunk_ixbrl_facts(doc, bge_tokenizer)
    assert not unchunkable
    assert len(drafts) >= 2
    for d in drafts:
        assert d.token_count <= 450
        assert d.ixbrl_fact_ids == ["f_long_note"]
        assert d.html_anchor == "#f_long_note"
        assert d.metadata["context_ref"] == "ctx_dur"
        assert "aapl:AmericasMember" in d.content
    # Verify all sentences from long_note are covered across sub-parts
    combined = " ".join(d.content for d in drafts)
    assert "Accounting policy sentence 0" in combined
    assert "Accounting policy sentence 59" in combined


def test_wide_table_column_group_and_long_cell_fallbacks(bge_tokenizer: BGETokenizer) -> None:
    ref = SourceReference(document_id="test-pdf-fy2025", citation_reference_type=CitationReferenceType.PAGE_NUMBER, page_number=12)

    # 1. Wide 45-column table row (> 420 tokens)
    headers = [["Entity Name"] + [f"MetricCol{i}Value" for i in range(1, 45)]]
    row = ["Subsidiary Alpha Ltd"] + [f"{1000 + i}.50" for i in range(1, 45)]
    wide_tbl = TableData(headers=headers, rows=[row], row_count=1, col_count=45, table_index_on_page=0, caption="Subsidiary Matrix")
    wide_blk = ContentBlock(
        block_id="tbl_wide", content_type=ContentType.TABLE, section_title="Subsidiaries",
        statement_scope=StatementScope.CONSOLIDATED, text="wide", table_data=wide_tbl, source_reference=ref,
    )

    # 2. Header-only narrative box > 450 tokens
    long_hdr = " ".join([f"Narrative box sentence {i} explains corporate strategy." for i in range(55)])
    hdr_tbl = TableData(headers=[["Topic", long_hdr]], rows=[], row_count=0, col_count=2, table_index_on_page=1)
    hdr_blk = ContentBlock(
        block_id="tbl_hdr_only", content_type=ContentType.TABLE, section_title="Overview",
        statement_scope=StatementScope.GENERAL, text="hdr", table_data=hdr_tbl, source_reference=ref,
    )

    doc = _make_pdf_doc([wide_blk, hdr_blk])
    d_wide, u_wide = chunk_table_block(doc, wide_blk, bge_tokenizer)
    assert not u_wide
    assert len(d_wide) >= 2
    for d in d_wide:
        assert d.token_count <= 450
        assert "Subsidiary Alpha Ltd" in d.content  # row label repeated in every column group
        assert d.table_id == "tbl_wide"
        assert d.reporting_basis == StatementScope.CONSOLIDATED

    d_hdr, u_hdr = chunk_table_block(doc, hdr_blk, bge_tokenizer)
    assert not u_hdr
    assert len(d_hdr) >= 2
    assert all(d.token_count <= 450 and d.table_id == "tbl_hdr_only" for d in d_hdr)
    combined_hdr = " ".join(d.content for d in d_hdr)
    assert "Narrative box sentence 0" in combined_hdr
    assert "Narrative box sentence 54" in combined_hdr
