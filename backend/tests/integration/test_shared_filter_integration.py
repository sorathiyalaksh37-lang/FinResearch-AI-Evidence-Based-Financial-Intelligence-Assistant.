"""Isolated PostgreSQL integration tests verifying equivalent Dense & FTS filter scopes."""

from __future__ import annotations

import os

import numpy as np
import psycopg2
import pytest

from backend.app.core.config import get_settings
from backend.app.db.ingest_embeddings import format_pgvector
from backend.app.db.migrator import DEFAULT_MIGRATIONS_DIR, apply_migrations
from backend.app.db.session import get_connection, transaction
from backend.app.retrieval.fts_search import search_fts
from backend.app.retrieval.query_preprocessor import preprocess_query
from backend.app.retrieval.vector_search import search_by_vector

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


def _unit_vec(idx: int) -> np.ndarray:
    v = np.zeros(768, dtype=np.float32)
    v[idx] = 1.0
    return v


@pytest.fixture(autouse=True)
def _seed_shared_filter_test_db():
    apply_migrations(database_url=TEST_DB_URL, migrations_dir=DEFAULT_MIGRATIONS_DIR)
    conn = get_connection(TEST_DB_URL)
    try:
        with transaction(conn):
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE chunk_embeddings, document_chunks RESTART IDENTITY CASCADE;")
                records = [
                    ("aapl-24", "aapl-10k-fy2024", "Apple Inc.", "AAPL", "FY2024", "USD", "U.S. GAAP", "CONSOLIDATED", "HTML_IXBRL", "SECTION_AND_HTML_ANCHOR", None, "#a1", "0000320193-24-000123", "Apple revenue FY2024", 0),
                    ("msft-25", "msft-10k-fy2025", "Microsoft Corporation", "MSFT", "FY2025", "USD", "U.S. GAAP", "CONSOLIDATED", "HTML_IXBRL", "SECTION_AND_HTML_ANCHOR", None, "#m1", "0000950170-25-100235", "Microsoft revenue FY2025", 1),
                    ("tcs-25-cons", "tcs-ar-fy2025", "Tata Consultancy Services Limited", "TCS", "FY2025", "INR", "Ind AS", "CONSOLIDATED", "PDF", "PAGE_NUMBER", 10, None, None, "TCS consolidated revenue FY2025", 2),
                    ("tcs-25-stnd", "tcs-ar-fy2025", "Tata Consultancy Services Limited", "TCS", "FY2025", "INR", "Ind AS", "STANDALONE", "PDF", "PAGE_NUMBER", 304, None, None, "TCS standalone revenue FY2025", 3),
                ]
                for cid, did, comp, tick, fy, cur_c, std, bas, fmt, cit_t, pg, anch, acc, txt, v_i in records:
                    cur.execute(
                        """
                        INSERT INTO document_chunks (
                            chunk_id, document_id, source_sha256, content_hash,
                            company_name, ticker_symbol, fiscal_year, chunk_type, chunk_index,
                            content, token_count, section_title, reporting_period,
                            reporting_currency, accounting_standard, reporting_basis,
                            source_format, citation_reference_type, page_number,
                            html_anchor, sec_accession_number
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s,'narrative',1,%s,10,'Revenue','2024-2025',%s,%s,%s,%s,%s,%s,%s,%s);
                        """,
                        (cid, did, "a" * 64, "b" * 64, comp, tick, fy, txt, cur_c, std, bas, fmt, cit_t, pg, anch, acc),
                    )
                    cur.execute(
                        """
                        INSERT INTO chunk_embeddings (
                            chunk_id, document_id, model_name, model_revision, embedding_dimension, embedding
                        ) VALUES (%s,%s,'BAAI/bge-base-en-v1.5','rev',768,%s::vector);
                        """,
                        (cid, did, format_pgvector(_unit_vec(v_i))),
                    )
    finally:
        conn.close()


def test_dense_and_fts_respect_equivalent_shared_filters() -> None:
    # 1. Single company + FY
    pq1 = preprocess_query("What was Apple's revenue in FY2024?")
    dense1 = search_by_vector(_unit_vec(0), top_k=10, filters=pq1.metadata_filters, database_url=TEST_DB_URL)
    fts1 = search_fts(pq1.fts_query, filters=pq1.metadata_filters, top_k=10, database_url=TEST_DB_URL)
    assert [r["chunk_id"] for r in dense1] == ["aapl-24"]
    assert [r.chunk_id for r in fts1] == ["aapl-24"]

    # 2. Standalone isolation for TCS
    pq2 = preprocess_query("Show TCS standalone revenue in FY2025")
    dense2 = search_by_vector(_unit_vec(3), top_k=10, filters=pq2.metadata_filters, database_url=TEST_DB_URL)
    fts2 = search_fts(pq2.fts_query, filters=pq2.metadata_filters, top_k=10, database_url=TEST_DB_URL)
    assert [r["chunk_id"] for r in dense2] == ["tcs-25-stnd"]
    assert [r.chunk_id for r in fts2] == ["tcs-25-stnd"]

    # 3. Multi-company comparison (AAPL + MSFT)
    pq3 = preprocess_query("Compare Apple and Microsoft revenue")
    dense3 = search_by_vector(_unit_vec(0), top_k=10, filters=pq3.metadata_filters, database_url=TEST_DB_URL)
    fts3 = search_fts("revenue", filters=pq3.metadata_filters, top_k=10, database_url=TEST_DB_URL)
    assert {r["chunk_id"] for r in dense3} == {"aapl-24", "msft-25"}
    assert {r.chunk_id for r in fts3} == {"aapl-24", "msft-25"}
