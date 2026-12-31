"""Unit tests for Phase 4 Step 4.7 migration discovery, ordering, checksums, and status."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.app.db.migrator import (
    DuplicateMigrationError,
    InvalidMigrationError,
    compute_checksum,
    discover_migrations,
    validate_applied_checksums,
)


def test_migration_discovery_and_numeric_ordering(tmp_path: Path) -> None:
    (tmp_path / "002_add_fts.sql").write_text("SELECT 2;", encoding="utf-8")
    (tmp_path / "001_init_pgvector.sql").write_text("SELECT 1;", encoding="utf-8")

    found = discover_migrations(tmp_path)
    assert [m.version for m in found] == [1, 2]
    assert [m.filename for m in found] == ["001_init_pgvector.sql", "002_add_fts.sql"]
    assert found[0].checksum == compute_checksum("SELECT 1;")


def test_duplicate_version_and_invalid_filenames_rejected(tmp_path: Path) -> None:
    (tmp_path / "001_first.sql").write_text("SELECT 1;", encoding="utf-8")
    (tmp_path / "001_second.sql").write_text("SELECT 2;", encoding="utf-8")
    with pytest.raises(DuplicateMigrationError, match="Duplicate migration version 001"):
        discover_migrations(tmp_path)

    bad_dir = tmp_path / "bad_name"
    bad_dir.mkdir()
    (bad_dir / "init.sql").write_text("SELECT 1;", encoding="utf-8")
    with pytest.raises(InvalidMigrationError, match="Invalid migration filename"):
        discover_migrations(bad_dir)

    empty_dir = tmp_path / "empty_sql"
    empty_dir.mkdir()
    (empty_dir / "001_empty.sql").write_text("   \n", encoding="utf-8")
    with pytest.raises(InvalidMigrationError, match="is empty"):
        discover_migrations(empty_dir)


def test_modified_historical_migration_detected(tmp_path: Path) -> None:
    f = tmp_path / "001_init_pgvector.sql"
    f.write_text("CREATE TABLE a (id INT);", encoding="utf-8")
    original_checksum = compute_checksum("CREATE TABLE a (id INT);")

    # Simulate file modification after migration was already applied
    f.write_text("CREATE TABLE a (id BIGINT);", encoding="utf-8")
    migrations = discover_migrations(tmp_path)
    applied = {1: {"version": 1, "filename": "001_init_pgvector.sql", "checksum": original_checksum}}
    mismatches = validate_applied_checksums(migrations, applied)
    assert len(mismatches) == 1
    assert "modified" in mismatches[0]["reason"].lower()
