"""Unit tests for Phase 4 Step 4.8 SQL chunk ingestion."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from backend.app.db.sql_ingestion import ingest_sql_chunks, load_and_validate_chunk_files


def _valid_chunk(cid: str = "aapl-10k-fy2024:narrative:00000:111111111111", content_hash: str = "b" * 64) -> dict:
    return {
        "chunk_id": cid,
        "document_id": "aapl-10k-fy2024",
        "source_sha256": "a" * 64,
        "content_hash": content_hash,
        "company_name": "Apple Inc.",
        "ticker_symbol": "AAPL",
        "fiscal_year": "FY2024",
        "chunk_type": "narrative",
        "chunk_index": 0,
        "content": "Apple Inc. consolidated net sales.",
        "token_count": 10,
        "section_title": "Item 7. MD&A",
        "section_hierarchy": ["Item 7. MD&A"],
        "reporting_period": "2023-10-01 to 2024-09-28",
        "reporting_currency": "USD",
        "accounting_standard": "US GAAP",
        "reporting_basis": "CONSOLIDATED",
        "source_format": "HTML_IXBRL",
        "citation_reference_type": "SECTION_AND_HTML_ANCHOR",
        "page_number": None,
        "page_numbers": [],
        "html_anchor": "#dom_block_1",
        "sec_accession_number": "0000320193-24-000123",
        "table_id": None,
        "ixbrl_fact_ids": [],
        "source_block_ids": ["b1"],
        "metadata": {},
    }


def test_chunk_validation_and_duplicate_id_detection(tmp_path: Path) -> None:
    c1 = _valid_chunk("cid-1")
    bad = {"chunk_id": "cid-bad", "company_name": ""}  # missing required fields
    (tmp_path / "doc.jsonl").write_text(
        json.dumps(c1) + "\n" + json.dumps(c1) + "\n" + json.dumps(bad) + "\n",
        encoding="utf-8",
    )
    chunks, failed = load_and_validate_chunk_files(str(tmp_path))
    assert len(chunks) == 1
    assert len(failed) == 2


def test_dry_run_and_stale_embedding_guard(tmp_path: Path) -> None:
    c1 = _valid_chunk("cid-1", content_hash="c" * 64)
    (tmp_path / "doc.jsonl").write_text(json.dumps(c1) + "\n", encoding="utf-8")

    mock_cur = MagicMock()
    # Existing chunk has different content_hash AND has_emb=True -> triggers stale guard
    mock_cur.fetchall.return_value = [("cid-1", "old_hash" + "0" * 56, True)]
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur

    with patch("backend.app.db.sql_ingestion.managed_connection") as mc:
        mc.return_value.__enter__.return_value = mock_conn
        res = ingest_sql_chunks(chunks_dir=str(tmp_path), dry_run=True)

    assert res["dry_run"] is True
    assert res["batches_committed"] == 0
    assert res["failed"] == 1
    assert "Stale embedding guard" in res["failed_records"][0]["reason"]
