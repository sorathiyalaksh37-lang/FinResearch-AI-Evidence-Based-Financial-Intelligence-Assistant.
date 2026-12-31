"""Isolated PostgreSQL integration tests for Phase 5 Step 5.5 Hybrid + Reranking."""

from __future__ import annotations

import os

import numpy as np
import psycopg2
import pytest

from backend.app.core.config import get_settings
from backend.app.db.ingest_embeddings import format_pgvector
from backend.app.db.migrator import DEFAULT_MIGRATIONS_DIR, apply_migrations
from backend.app.db.session import get_connection, transaction
from backend.app.embeddings.benchmark.model_loader import LoadedCandidateModel
from backend.app.retrieval.cross_encoder_reranker import (
    LoadedReranker,
    RerankingStatus,
    hybrid_search_and_rerank,
)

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


class _MockEmbedModel:
    def encode(self, texts, **kwargs):
        return _unit_vec(0).reshape(1, 768)


class _MockCrossEncoder:
    def predict(self, pairs, **kwargs):
        # Score the PDF TCS standalone chunk higher if query mentions standalone
        return np.array([3.5 if "standalone" in doc.lower() else 0.2 for _, doc in pairs], dtype=np.float32)


@pytest.fixture(autouse=True)
def _seed_rerank_test_db():
    apply_migrations(database_url=TEST_DB_URL, migrations_dir=DEFAULT_MIGRATIONS_DIR)
    conn = get_connection(TEST_DB_URL)
    try:
        with transaction(conn):
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE chunk_embeddings, document_chunks RESTART IDENTITY CASCADE;")
                rows = [
                    ("tcs-cons", "tcs-ar-fy2025", "Tata Consultancy Services Limited", "TCS", "FY2025", "INR", "Ind AS", "CONSOLIDATED", "PDF", "PAGE_NUMBER", 12, None, None, "TCS consolidated revenue FY2025", 0),
                    ("tcs-stnd", "tcs-ar-fy2025", "Tata Consultancy Services Limited", "TCS", "FY2025", "INR", "Ind AS", "STANDALONE", "PDF", "PAGE_NUMBER", 304, None, None, "TCS standalone revenue from operations FY2025", 1),
                    ("aapl-note", "aapl-10k-fy2024", "Apple Inc.", "AAPL", "FY2024", "USD", "U.S. GAAP", "CONSOLIDATED", "HTML_IXBRL", "SECTION_AND_HTML_ANCHOR", None, "#n7", "0000320193-24-000123", "Apple Note 7 Income Taxes FY2024", 0),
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
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s,'narrative',1,%s,10,'Financial Statements','2024-2025',%s,%s,%s,%s,%s,%s,%s,%s);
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


def test_hybrid_search_and_rerank_end_to_end_db() -> None:
    lm_emb = LoadedCandidateModel(
        model_key="bge-base", model_id="BAAI/bge-base-en-v1.5", model=_MockEmbedModel(),
        tokenizer=None, revision="rev", actual_dimension=768, max_seq_length=512,
        parameter_count=None, device="cpu", load_time_sec=0.0,
    )
    lm_rerank = LoadedReranker(
        model_name="BAAI/bge-reranker-base", revision="rev-r", device="cpu",
        max_length=512, model=_MockCrossEncoder(), tokenizer=None, load_time_ms=0.0,
    )

    out = hybrid_search_and_rerank(
        "Show TCS standalone revenue in FY2025",
        final_top_k=5,
        database_url=TEST_DB_URL,
        loaded_embedding_model=lm_emb,
        loaded_reranker=lm_rerank,
    )
    assert out.status == RerankingStatus.RERANKED
    assert out.returned_count == 1
    c = out.candidates[0]
    assert c.chunk_id == "tcs-stnd"
    assert c.reporting_basis == "STANDALONE"
    assert c.page_number == 304
    assert c.html_anchor is None
    assert c.reranker_score == pytest.approx(3.5)
    assert c.original_rrf_score > 0.0
