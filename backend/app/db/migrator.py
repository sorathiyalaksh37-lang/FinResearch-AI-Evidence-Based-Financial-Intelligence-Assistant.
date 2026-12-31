"""Version-controlled, checksum-verified PostgreSQL migration manager (Phase 4, Step 4.7)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.app.db.session import managed_connection, transaction

DEFAULT_MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
MIGRATION_FILENAME_RE = re.compile(r"^(\d{3})_([a-z0-9_]+)\.sql$")
MIGRATION_ADVISORY_LOCK_ID = 47004700


class MigrationError(RuntimeError):
    """Base error for migration discovery, validation, or execution failures."""


class DuplicateMigrationError(MigrationError):
    """Raised when two migration files share the same numeric version."""


class InvalidMigrationError(MigrationError):
    """Raised when a migration filename or SQL file is invalid or empty."""


class MigrationChecksumMismatchError(MigrationError):
    """Raised when an already-applied migration file was modified on disk."""


class MigrationExecutionError(MigrationError):
    """Raised when executing a pending SQL migration fails."""


@dataclass(frozen=True)
class MigrationFile:
    version: int
    filename: str
    path: Path
    checksum: str
    sql: str


def compute_checksum(content: str) -> str:
    """Compute SHA-256 hex digest of migration SQL text."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def discover_migrations(migrations_dir: Path = DEFAULT_MIGRATIONS_DIR) -> list[MigrationFile]:
    """Discover, validate, and numerically order SQL migration files."""
    if not migrations_dir.is_dir():
        raise MigrationError(f"Migrations directory does not exist: {migrations_dir}")

    discovered: list[MigrationFile] = []
    seen_versions: dict[int, str] = {}

    for path in sorted(migrations_dir.iterdir()):
        if path.is_dir() or path.name.startswith("."):
            continue
        match = MIGRATION_FILENAME_RE.match(path.name)
        if not match:
            raise InvalidMigrationError(
                f"Invalid migration filename '{path.name}'; expected NNN_description.sql"
            )
        version = int(match.group(1))
        if version in seen_versions:
            raise DuplicateMigrationError(
                f"Duplicate migration version {version:03d}: '{seen_versions[version]}' and '{path.name}'"
            )
        sql = path.read_text(encoding="utf-8")
        if not sql.strip():
            raise InvalidMigrationError(f"Migration file '{path.name}' is empty")

        seen_versions[version] = path.name
        discovered.append(
            MigrationFile(
                version=version,
                filename=path.name,
                path=path,
                checksum=compute_checksum(sql),
                sql=sql,
            )
        )

    discovered.sort(key=lambda m: m.version)
    return discovered


def _ensure_tracking_table(conn: Any) -> None:
    with transaction(conn):
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    filename TEXT NOT NULL UNIQUE,
                    checksum CHAR(64) NOT NULL,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    execution_ms INTEGER NOT NULL CHECK (execution_ms >= 0),
                    baseline BOOLEAN NOT NULL DEFAULT FALSE
                );
                """
            )


def _fetch_applied(conn: Any) -> dict[int, dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT version, filename, checksum, applied_at, execution_ms, baseline
            FROM schema_migrations
            ORDER BY version ASC;
            """
        )
        rows = cur.fetchall()
    return {
        int(r[0]): {
            "version": int(r[0]),
            "filename": r[1],
            "checksum": r[2],
            "applied_at": r[3].isoformat(),
            "execution_ms": int(r[4]),
            "baseline": bool(r[5]),
        }
        for r in rows
    }


def _verify_initial_schema_present(conn: Any) -> bool:
    """Return True if 001_init_pgvector.sql objects already exist cleanly in public."""
    with conn.cursor() as cur:
        cur.execute("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector');")
        has_vec = bool(cur.fetchone()[0])
        cur.execute(
            """
            SELECT COUNT(*) FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name IN ('document_chunks', 'chunk_embeddings');
            """
        )
        has_tables = int(cur.fetchone()[0]) == 2
        if not (has_vec and has_tables):
            return False
        cur.execute(
            """
            SELECT format_type(a.atttypid, a.atttypmod)
            FROM pg_attribute a
            JOIN pg_class c ON a.attrelid = c.oid
            WHERE c.relname = 'chunk_embeddings' AND a.attname = 'embedding';
            """
        )
        v_row = cur.fetchone()
        cur.execute(
            """
            SELECT ix.indisvalid
            FROM pg_class t
            JOIN pg_index ix ON t.oid = ix.indrelid
            JOIN pg_class i ON i.oid = ix.indexrelid
            WHERE t.relname = 'chunk_embeddings' AND i.relname = 'idx_chunk_embeddings_hnsw_cosine';
            """
        )
        h_row = cur.fetchone()
        return bool(v_row and v_row[0] == "vector(768)" and h_row and h_row[0])


def validate_applied_checksums(
    migrations: list[MigrationFile],
    applied: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Detect any applied migration whose file checksum or name changed on disk."""
    mismatches: list[dict[str, Any]] = []
    by_version = {m.version: m for m in migrations}
    for ver, rec in sorted(applied.items()):
        mf = by_version.get(ver)
        if mf is None:
            mismatches.append({
                "version": ver,
                "filename": rec["filename"],
                "reason": "Applied migration file is missing from disk",
            })
            continue
        if mf.checksum != rec["checksum"]:
            mismatches.append({
                "version": ver,
                "filename": mf.filename,
                "expected_checksum": rec["checksum"],
                "actual_checksum": mf.checksum,
                "reason": "Historical migration file was modified after being applied",
            })
    return mismatches


def get_migration_status(
    database_url: str | None = None,
    migrations_dir: Path = DEFAULT_MIGRATIONS_DIR,
) -> dict[str, Any]:
    """Return applied, pending, and checksum-mismatch status without modifying schema."""
    migrations = discover_migrations(migrations_dir)
    with managed_connection(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema = 'public' AND table_name = 'schema_migrations'
                );
                """
            )
            has_table = bool(cur.fetchone()[0])

        applied = _fetch_applied(conn) if has_table else {}
        mismatches = validate_applied_checksums(migrations, applied)
        pending = [
            {"version": m.version, "filename": m.filename, "checksum": m.checksum}
            for m in migrations
            if m.version not in applied
        ]
        return {
            "tracking_table_exists": has_table,
            "total_discovered": len(migrations),
            "applied_count": len(applied),
            "pending_count": len(pending),
            "checksum_mismatch_count": len(mismatches),
            "applied": list(applied.values()),
            "pending": pending,
            "checksum_mismatches": mismatches,
        }


def apply_migrations(
    database_url: str | None = None,
    migrations_dir: Path = DEFAULT_MIGRATIONS_DIR,
) -> dict[str, Any]:
    """Acquire advisory lock, baseline 001 if pre-existing, and apply pending migrations."""
    migrations = discover_migrations(migrations_dir)

    with managed_connection(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(%s);", (MIGRATION_ADVISORY_LOCK_ID,))
        try:
            _ensure_tracking_table(conn)
            applied = _fetch_applied(conn)
            mismatches = validate_applied_checksums(migrations, applied)
            if mismatches:
                raise MigrationChecksumMismatchError(
                    f"Migration checksum validation failed: {mismatches}"
                )

            baselined: list[str] = []
            executed: list[str] = []
            skipped: list[str] = []

            for mf in migrations:
                if mf.version in applied:
                    skipped.append(mf.filename)
                    continue

                if mf.version == 1 and not applied and _verify_initial_schema_present(conn):
                    with transaction(conn):
                        with conn.cursor() as cur:
                            cur.execute(
                                """
                                INSERT INTO schema_migrations (version, filename, checksum, execution_ms, baseline)
                                VALUES (%s, %s, %s, 0, TRUE);
                                """,
                                (mf.version, mf.filename, mf.checksum),
                            )
                    baselined.append(mf.filename)
                    applied[mf.version] = {"version": mf.version, "filename": mf.filename, "checksum": mf.checksum}
                    continue

                t0 = time.perf_counter()
                try:
                    with transaction(conn):
                        with conn.cursor() as cur:
                            cur.execute(mf.sql)
                            elapsed_ms = int((time.perf_counter() - t0) * 1000)
                            cur.execute(
                                """
                                INSERT INTO schema_migrations (version, filename, checksum, execution_ms, baseline)
                                VALUES (%s, %s, %s, %s, FALSE);
                                """,
                                (mf.version, mf.filename, mf.checksum, elapsed_ms),
                            )
                    executed.append(mf.filename)
                    applied[mf.version] = {"version": mf.version, "filename": mf.filename, "checksum": mf.checksum}
                except Exception as exc:
                    raise MigrationExecutionError(
                        f"Failed applying migration {mf.filename}: {exc}"
                    ) from exc

            return {
                "status": "OK",
                "baselined": baselined,
                "executed": executed,
                "skipped": skipped,
                "total_applied": len(applied),
            }
        finally:
            with conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_unlock(%s);", (MIGRATION_ADVISORY_LOCK_ID,))


def main() -> None:
    parser = argparse.ArgumentParser(description="FinResearch AI PostgreSQL migration manager.")
    parser.add_argument("command", choices=["status", "apply"], help="Migration action to perform.")
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--migrations-dir", default=str(DEFAULT_MIGRATIONS_DIR))
    args = parser.parse_args()

    mdir = Path(args.migrations_dir)
    if args.command == "status":
        out = get_migration_status(database_url=args.database_url, migrations_dir=mdir)
        print(json.dumps(out, indent=2))
        if out["checksum_mismatch_count"] > 0:
            sys.exit(1)
    elif args.command == "apply":
        out = apply_migrations(database_url=args.database_url, migrations_dir=mdir)
        print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
