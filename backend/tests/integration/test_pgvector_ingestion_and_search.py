"""Real PostgreSQL + pgvector integration tests for Phase 4 Step 4.5."""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import psycopg2
import pytest

from backend.app.core.config import get_settings
from backend.app.db.ingest_embeddings import ingest_production_embeddings
from backend.app.db.init_db import init_database
from backend.app.db.session import get_connection, transaction
from backend.app.retrieval.vector_search import search_by_vector


def _pg_available(db_url: str) -> bool:
    try:
        conn = psycopg2.connect(db_url)
        conn.close()
        return True
    except Exception:
        return False


TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", get_settings().test_database_url)
pytestmark = pytest.mark.skipif(
    not _pg_available(TEST_DB_URL),
    reason=f"PostgreSQL test database unavailable at {TEST_DB_URL}",
)


@pytest.fixture(autouse=True)
def _reset_test_tables():
    init_database(database_url=TEST_DB_URL)
    conn = get_connection(TEST_DB_URL)
    try:
        with transaction(conn):
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE chunk_embeddings, document_chunks RESTART IDENTITY CASCADE;")
    finally:
        conn.close()


def _unit_vec(seed_idx: int) -> np.ndarray:
    v = np.zeros(768, dtype=np.float32)
    v[seed_idx] = 1.0
    return v


def test_pgvector_schema_ingestion_idempotency_rollback_and_search(tmp_path: Path) -> None:
    emb_dir = tmp_path / "emb"
    emb_dir.mkdir()

    vecs = np.vstack([_unit_vec(0), _unit_vec(1)]).astype(np.float32)
    np.save(emb_dir / "vectors.npy", vecs)

    rec_pdf = {
        "chunk_id": "tcs-ar-fy2025:narrative:00001:aaa111bbb222",
        "document_id": "tcs-ar-fy2025",
        "source_sha256": "a" * 64,
        "content_hash": "c" * 64,
        "company_name": "Tata Consultancy Services Limited",
        "ticker_symbol": "TCS",
        "fiscal_year": "FY2025",
        "chunk_type": "narrative",
        "chunk_index": 1,
        "content": "TCS consolidated revenue grew in FY2025.",
        "token_count": 10,
        "section_title": "Management Discussion and Analysis",
        "section_hierarchy": ["MD&A"],
        "reporting_period": "2024-04-01 to 2025-03-31",
        "reporting_currency": "INR",
        "accounting_standard": "Ind AS",
        "reporting_basis": "CONSOLIDATED",
        "source_format": "PDF",
        "citation_reference_type": "PAGE_NUMBER",
        "page_number": 42,
        "page_numbers": [42],
        "html_anchor": None,
        "sec_accession_number": None,
        "table_id": None,
        "ixbrl_fact_ids": [],
        "source_block_ids": ["p42_b1"],
        "metadata": {},
        "vector_index": 0,
        "model_name": "BAAI/bge-base-en-v1.5",
        "model_revision": "rev-1",
        "embedding_dimension": 768,
    }
    rec_html = {
        "chunk_id": "aapl-10k-fy2025:accounting_note:00002:ddd333eee444",
        "document_id": "aapl-10k-fy2025",
        "source_sha256": "b" * 64,
        "content_hash": "d" * 64,
        "company_name": "Apple Inc.",
        "ticker_symbol": "AAPL",
        "fiscal_year": "FY2025",
        "chunk_type": "accounting_note",
        "chunk_index": 2,
        "content": "Note 7 Income Taxes effective tax rate details.",
        "token_count": 12,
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
        "vector_index": 1,
        "model_name": "BAAI/bge-base-en-v1.5",
        "model_revision": "rev-1",
        "embedding_dimension": 768,
    }
    (emb_dir / "records.jsonl").write_text(
        json.dumps(rec_pdf) + "\n" + json.dumps(rec_html) + "\n", encoding="utf-8"
    )

    # Empty search before ingestion
    assert search_by_vector(_unit_vec(0), top_k=5, database_url=TEST_DB_URL) == []

    # First ingestion
    res1 = ingest_production_embeddings(embeddings_dir=str(emb_dir), database_url=TEST_DB_URL, batch_size=1)
    assert res1["inserted"] == 2
    assert res1["updated"] == 0
    assert res1["skipped"] == 0
    assert res1["failed"] == 0

    # Idempotent re-ingestion
    res2 = ingest_production_embeddings(embeddings_dir=str(emb_dir), database_url=TEST_DB_URL, batch_size=2)
    assert res2["inserted"] == 0
    assert res2["updated"] == 0
    assert res2["skipped"] == 2
    assert res2["failed"] == 0

    # Verify vector search ordering & citations
    hits = search_by_vector(_unit_vec(1), top_k=2, database_url=TEST_DB_URL)
    assert len(hits) == 2
    assert hits[0]["chunk_id"] == rec_html["chunk_id"]
    assert hits[0]["similarity_score"] == pytest.approx(1.0, abs=1e-5)
    assert hits[0]["page_number"] is None
    assert hits[0]["html_anchor"] == "#note7"
    assert hits[0]["sec_accession_number"] == "0000320193-25-000079"
    assert hits[1]["chunk_id"] == rec_pdf["chunk_id"]
    assert hits[1]["page_number"] == 42
    assert hits[1]["html_anchor"] is None

    # Verify transaction rollback leaves row count unchanged
    conn = get_connection(TEST_DB_URL)
    try:
        with pytest.raises(psycopg2.Error):
            with transaction(conn):
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM chunk_embeddings;")
                    cur.execute("INSERT INTO chunk_embeddings (chunk_id) VALUES ('nonexistent');")
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM chunk_embeddings;")
            assert cur.fetchone()[0] == 2
    finally:
        conn.close()
