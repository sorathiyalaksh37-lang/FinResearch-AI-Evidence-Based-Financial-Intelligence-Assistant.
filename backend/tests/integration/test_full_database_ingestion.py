"""Isolated PostgreSQL + pgvector integration tests for Phase 4 Step 4.8 full ingestion."""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import psycopg2
import pytest

from backend.app.core.config import get_settings
from backend.app.db.ingest_all import run_ingestion_pipeline
from backend.app.db.init_db import init_database
from backend.app.db.session import get_connection, transaction

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", get_settings().test_database_url)


def _pg_available(db_url: str) -> bool:
    try:
        conn = psycopg2.connect(db_url, connect_timeout=3)
        conn.close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _pg_available(TEST_DB_URL),
    reason=f"PostgreSQL test database unavailable at {TEST_DB_URL}",
)


@pytest.fixture(autouse=True)
def _reset_test_db():
    init_database(database_url=TEST_DB_URL)
    conn = get_connection(TEST_DB_URL)
    try:
        with transaction(conn):
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE chunk_embeddings, document_chunks RESTART IDENTITY CASCADE;")
    finally:
        conn.close()


def _unit_vec(idx: int) -> np.ndarray:
    v = np.zeros(768, dtype=np.float32)
    v[idx] = 1.0
    return v


def test_full_sql_vector_ingestion_dry_run_idempotency_and_validation(tmp_path: Path) -> None:
    chunks_dir = tmp_path / "chunks"
    emb_dir = tmp_path / "emb"
    chunks_dir.mkdir()
    emb_dir.mkdir()

    c_pdf = {
        "chunk_id": "tcs-ar-fy2025:narrative:00001:111111111111",
        "document_id": "tcs-ar-fy2025",
        "source_sha256": "a" * 64,
        "content_hash": "c" * 64,
        "company_name": "Tata Consultancy Services Limited",
        "ticker_symbol": "TCS",
        "fiscal_year": "FY2025",
        "chunk_type": "narrative",
        "chunk_index": 1,
        "content": "TCS FY2025 consolidated revenue commentary.",
        "token_count": 10,
        "section_title": "MD&A",
        "section_hierarchy": ["MD&A"],
        "reporting_period": "2024-04-01 to 2025-03-31",
        "reporting_currency": "INR",
        "accounting_standard": "Ind AS",
        "reporting_basis": "CONSOLIDATED",
        "source_format": "PDF",
        "citation_reference_type": "PAGE_NUMBER",
        "page_number": 15,
        "page_numbers": [15],
        "html_anchor": None,
        "sec_accession_number": None,
        "table_id": None,
        "ixbrl_fact_ids": [],
        "source_block_ids": ["b1"],
        "metadata": {},
    }
    c_html = {
        "chunk_id": "aapl-10k-fy2025:accounting_note:00002:222222222222",
        "document_id": "aapl-10k-fy2025",
        "source_sha256": "b" * 64,
        "content_hash": "d" * 64,
        "company_name": "Apple Inc.",
        "ticker_symbol": "AAPL",
        "fiscal_year": "FY2025",
        "chunk_type": "accounting_note",
        "chunk_index": 2,
        "content": "Apple Note 7 Income Taxes.",
        "token_count": 8,
        "section_title": "Note 7 – Income Taxes",
        "section_hierarchy": ["Note 7 – Income Taxes"],
        "reporting_period": "2024-09-29 to 2025-09-27",
        "reporting_currency": "USD",
        "accounting_standard": "US GAAP",
        "reporting_basis": "CONSOLIDATED",
        "source_format": "HTML_IXBRL",
        "citation_reference_type": "SECTION_AND_HTML_ANCHOR",
        "page_number": None,
        "page_numbers": [],
        "html_anchor": "#note7",
        "sec_accession_number": "0000320193-25-000079",
        "table_id": None,
        "ixbrl_fact_ids": [],
        "source_block_ids": ["b2"],
        "metadata": {},
    }
    (chunks_dir / "chunks.jsonl").write_text(
        json.dumps(c_pdf) + "\n" + json.dumps(c_html) + "\n", encoding="utf-8"
    )

    vecs = np.vstack([_unit_vec(0), _unit_vec(1)]).astype(np.float32)
    np.save(emb_dir / "vectors.npy", vecs)
    emb_recs = [
        {**c_pdf, "vector_index": 0, "model_name": "BAAI/bge-base-en-v1.5", "model_revision": "rev-1", "embedding_dimension": 768},
        {**c_html, "vector_index": 1, "model_name": "BAAI/bge-base-en-v1.5", "model_revision": "rev-1", "embedding_dimension": 768},
    ]
    (emb_dir / "records.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in emb_recs), encoding="utf-8"
    )
    (emb_dir / "manifest.json").write_text(
        json.dumps({"model_name": "BAAI/bge-base-en-v1.5", "embedding_dimension": 768, "generated_embeddings": 2}),
        encoding="utf-8",
    )

    # 1. Dry-run performs zero DB writes
    dry = run_ingestion_pipeline(
        chunks_dir=str(chunks_dir),
        embeddings_dir=str(emb_dir),
        database_url=TEST_DB_URL,
        batch_size=1,
        dry_run=True,
    )
    assert dry["sql"]["inserted"] == 2
    assert dry["integrity"]["chunks"] == 0
    assert dry["integrity"]["embeddings"] == 0

    # 2. Real ingestion (batch_size=1)
    run1 = run_ingestion_pipeline(
        chunks_dir=str(chunks_dir),
        embeddings_dir=str(emb_dir),
        database_url=TEST_DB_URL,
        batch_size=1,
    )
    assert run1["final_status"] == "SUCCESS"
    assert run1["sql"]["inserted"] == 2
    assert run1["vector"]["inserted"] == 2
    assert run1["integrity"]["chunks"] == 2
    assert run1["integrity"]["embeddings"] == 2

    # 3. Idempotent rerun
    run2 = run_ingestion_pipeline(
        chunks_dir=str(chunks_dir),
        embeddings_dir=str(emb_dir),
        database_url=TEST_DB_URL,
        batch_size=2,
    )
    assert run2["final_status"] == "SUCCESS"
    assert run2["sql"]["inserted"] == 0
    assert run2["sql"]["skipped"] == 2
    assert run2["vector"]["inserted"] == 0
    assert run2["vector"]["skipped"] == 2
