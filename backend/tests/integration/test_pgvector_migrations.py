"""Isolated PostgreSQL + pgvector integration tests for Phase 4 Step 4.7 migrations."""

from __future__ import annotations

import os
from pathlib import Path

import psycopg2
import pytest

from backend.app.core.config import get_settings
from backend.app.db.migrator import (
    DEFAULT_MIGRATIONS_DIR,
    MigrationChecksumMismatchError,
    MigrationExecutionError,
    apply_migrations,
    get_migration_status,
)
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


def test_migration_baseline_forward_execution_rollback_and_checksum_guard(tmp_path: Path) -> None:
    # Ensure isolated test DB has clean baseline state
    conn = get_connection(TEST_DB_URL)
    try:
        with transaction(conn):
            with conn.cursor() as cur:
                cur.execute("DROP TABLE IF EXISTS schema_migrations CASCADE;")
    finally:
        conn.close()

    # 1. Baseline recognition when 001 tables already exist in test DB
    res_base = apply_migrations(database_url=TEST_DB_URL, migrations_dir=DEFAULT_MIGRATIONS_DIR)
    assert res_base["status"] == "OK"
    assert res_base["baselined"] == ["001_init_pgvector.sql"] or res_base["executed"] == ["001_init_pgvector.sql"]

    # 2. Repeated execution is idempotent
    res_repeat = apply_migrations(database_url=TEST_DB_URL, migrations_dir=DEFAULT_MIGRATIONS_DIR)
    assert "001_init_pgvector.sql" in res_repeat["skipped"]
    assert res_repeat["executed"] == []

    # 3. Forward migration + failed migration rollback using isolated temp dir
    mdir = tmp_path / "migs"
    mdir.mkdir()
    orig_001 = (DEFAULT_MIGRATIONS_DIR / "001_init_pgvector.sql").read_text(encoding="utf-8")
    for p in sorted(DEFAULT_MIGRATIONS_DIR.glob("*.sql")):
        (mdir / p.name).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
    (mdir / "999_bad_migration.sql").write_text(
        "CREATE TABLE temp_should_rollback (id INT); SELECT * FROM nonexistent_table_xyz;",
        encoding="utf-8",
    )

    with pytest.raises(MigrationExecutionError, match="999_bad_migration.sql"):
        apply_migrations(database_url=TEST_DB_URL, migrations_dir=mdir)

    # Verify transaction rolled back temp_should_rollback
    conn = get_connection(TEST_DB_URL)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'temp_should_rollback');"
            )
            assert cur.fetchone()[0] is False
    finally:
        conn.close()

    # 4. Checksum mismatch detection on modified 001
    (mdir / "999_bad_migration.sql").unlink()
    (mdir / "001_init_pgvector.sql").write_text(orig_001 + "\n-- tampered\n", encoding="utf-8")
    status = get_migration_status(database_url=TEST_DB_URL, migrations_dir=mdir)
    assert status["checksum_mismatch_count"] == 1
    with pytest.raises(MigrationChecksumMismatchError):
        apply_migrations(database_url=TEST_DB_URL, migrations_dir=mdir)
