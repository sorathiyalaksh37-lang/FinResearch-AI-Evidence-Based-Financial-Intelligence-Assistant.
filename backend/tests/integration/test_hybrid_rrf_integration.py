"""Isolated PostgreSQL integration tests for Phase 5 Step 5.4 Hybrid RRF Search."""

from __future__ import annotations

import os
from unittest.mock import patch

import numpy as np
import psycopg2
import pytest

from backend.app.core.config import get_settings
from backend.app.db.ingest_embeddings import format_pgvector
from backend.app.db.migrator import DEFAULT_MIGRATIONS_DIR, apply_migrations
from backend.app.db.session import get_connection, transaction
from backend.app.embeddings.benchmark.model_loader import LoadedCandidateModel
from backend.app.retrieval.hybrid_rrf import RRFError, hybrid_search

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


class _MockModel:
    def encode(self, texts, **kwargs):
        return _unit_vec(0).reshape(1, 768)


@pytest.fixture(autouse=True)
def _seed_hybrid_rrf_test_db():
    apply_migrations(database_url=TEST_DB_URL, migrations_dir=DEFAULT_MIGRATIONS_DIR)
    conn = get_connection(TEST_DB_URL)
    try:
        with transaction(conn):
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE chunk_embeddings, document_chunks RESTART IDENTITY CASCADE;")
                rows = [
                    ("aapl-c1", "aapl-10k-fy2024", "Apple Inc.", "AAPL", "FY2024", "USD", "U.S. GAAP", "CONSOLIDATED", "HTML_IXBRL", "SECTION_AND_HTML_ANCHOR", None, "#a1", "0000320193-24-000123", "Apple consolidated operating income and net sales FY2024", 0),
                    ("aapl-c2", "aapl-10k-fy2024", "Apple Inc.", "AAPL", "FY2024", "USD", "U.S. GAAP", "CONSOLIDATED", "HTML_IXBRL", "SECTION_AND_HTML_ANCHOR", None, "#a2", "0000320193-24-000123", "Apple supply chain risk factors disclosure", 1),
                    ("msft-c1", "msft-10k-fy2025", "Microsoft Corporation", "MSFT", "FY2025", "USD", "U.S. GAAP", "CONSOLIDATED", "HTML_IXBRL", "SECTION_AND_HTML_ANCHOR", None, "#m1", "0000950170-25-100235", "Microsoft operating income and cloud revenue FY2025", 0),
                ]
                for cid, did, comp, tick, fy, cur_c, std, bas, fmt, cit_t, pg, anch, acc, txt, v_i in rows:
                    cur.execute(
                        """
                        INSERT INTO document_chunks (
                            chunk_id, document_id, source_sha256, content_hash,
                            company_name, ticker_symbol, fiscal_year, chunk_type, chunk_index,
                            content, token_count, section_title, reporting_period,
                            reporting_currency, accounting_standard, reporting_basis,
                            source_format, citation_reference_type, page_number,
                            html_anchor, sec_accession_number
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s,'narrative',1,%s,10,'Item 7','2024',%s,%s,%s,%s,%s,%s,%s,%s);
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


def test_hybrid_rrf_real_db_filtering_and_partial_failure() -> None:
    lm = LoadedCandidateModel(
        model_key="bge-base",
        model_id="BAAI/bge-base-en-v1.5",
        model=_MockModel(),
        tokenizer=None,
        revision="rev",
        actual_dimension=768,
        max_seq_length=512,
        parameter_count=None,
        device="cpu",
        load_time_sec=0.0,
    )

    resp = hybrid_search(
        "What was Apple's operating income in FY2024?",
        database_url=TEST_DB_URL,
        loaded_model=lm,
    )
    assert resp.dense_status == "OK"
    assert resp.fts_status == "OK"
    assert resp.candidates[0].chunk_id == "aapl-c1"
    assert resp.candidates[0].dense_rank == 1
    assert resp.candidates[0].fts_rank == 1
    assert all(c.ticker_symbol == "AAPL" for c in resp.candidates)

    # Partial failure: dense fails, FTS still succeeds and reports warning
    with patch("backend.app.retrieval.hybrid_rrf.search_by_vector", side_effect=RuntimeError("pgvector down")):
        partial = hybrid_search(
            "What was Apple's operating income in FY2024?",
            database_url=TEST_DB_URL,
            loaded_model=lm,
        )
    assert partial.dense_status == "FAILED"
    assert partial.fts_status == "OK"
    assert len(partial.retrieval_warnings) == 1
    assert partial.candidates[0].chunk_id == "aapl-c1"

    # Both fail -> controlled RRFError
    with patch("backend.app.retrieval.hybrid_rrf.search_by_vector", side_effect=RuntimeError("d")), \
         patch("backend.app.retrieval.hybrid_rrf.search_fts", side_effect=RuntimeError("f")):
        with pytest.raises(RRFError, match="Both dense and FTS retrieval failed"):
            hybrid_search("What was Apple's operating income in FY2024?", database_url=TEST_DB_URL, loaded_model=lm)
