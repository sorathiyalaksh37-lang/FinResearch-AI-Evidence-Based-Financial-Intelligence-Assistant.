"""Real PostgreSQL + pgvector infrastructure integration tests (Phase 4, Step 4.6)."""

from __future__ import annotations

import os

import psycopg2
import pytest

from backend.app.core.config import get_settings
from backend.app.db.health import check_database_health
from backend.app.db.init_db import init_database
from backend.app.db.session import close_all_pools, get_pooled_connection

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


def test_pgvector_health_pooling_and_idempotent_init() -> None:
    init_database(database_url=TEST_DB_URL)
    # Repeated init must be safe
    init_database(database_url=TEST_DB_URL)

    report = check_database_health(TEST_DB_URL)
    assert report["status"] == "HEALTHY"
    assert report["connected"] is True
    assert report["pgvector_installed"] is True
    assert report["pgvector_version"] is not None
    assert report["vector_operation_ok"] is True
    assert report["vector_similarity_test"] == pytest.approx(1.0, abs=1e-5)
    assert report["tables_present"] == {"document_chunks": True, "chunk_embeddings": True}
    assert report["vector_column_type"] == "vector(768)"
    assert report["hnsw_index_present"] is True
    assert report["hnsw_index_valid"] is True
    assert report["errors"] == []

    # Verify pooled connection acquisition & cleanup
    with get_pooled_connection(TEST_DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1;")
            assert cur.fetchone()[0] == 1
    close_all_pools()
