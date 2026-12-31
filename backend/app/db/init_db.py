"""Database schema and pgvector extension initialization."""

from __future__ import annotations

import argparse
from pathlib import Path

from backend.app.db.migrator import DEFAULT_MIGRATIONS_DIR, apply_migrations
from backend.app.db.session import get_connection, transaction

DEFAULT_MIGRATION_PATH = DEFAULT_MIGRATIONS_DIR / "001_init_pgvector.sql"


def init_database(
    database_url: str | None = None,
    migration_path: Path | None = None,
) -> None:
    """Run versioned migrations (or a specific migration file when explicitly provided)."""
    if migration_path is not None:
        sql = migration_path.read_text(encoding="utf-8")
        conn = get_connection(database_url)
        try:
            with transaction(conn):
                with conn.cursor() as cur:
                    cur.execute(sql)
        finally:
            conn.close()
        return

    apply_migrations(database_url=database_url, migrations_dir=DEFAULT_MIGRATIONS_DIR)


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize PostgreSQL + pgvector schema.")
    parser.add_argument("--database-url", default=None)
    args = parser.parse_args()
    init_database(database_url=args.database_url)
    print("Initialized PostgreSQL + pgvector schema successfully.")


if __name__ == "__main__":
    main()
