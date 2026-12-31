"""Reusable PostgreSQL & pgvector health check command (Phase 4, Step 4.6)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from backend.app.core.config import get_settings, redact_database_url
from backend.app.db.session import DatabaseConnectionError, managed_connection

REQUIRED_TABLES = ("document_chunks", "chunk_embeddings")
EXPECTED_VECTOR_TYPE = "vector(768)"
EXPECTED_HNSW_INDEX = "idx_chunk_embeddings_hnsw_cosine"


def check_database_health(
    database_url: str | None = None,
    *,
    connect_timeout: int | None = None,
) -> dict[str, Any]:
    """Verify PostgreSQL connectivity, pgvector extension, 768-d vector ops, schema, and counts."""
    settings = get_settings()
    target_url = database_url or settings.database_url
    report: dict[str, Any] = {
        "status": "UNHEALTHY",
        "database_target": redact_database_url(target_url),
        "connected": False,
        "postgresql_version": None,
        "database_name": None,
        "database_user": None,
        "encoding": None,
        "pgvector_installed": False,
        "pgvector_version": None,
        "vector_operation_ok": False,
        "vector_similarity_test": None,
        "tables_present": {},
        "vector_column_type": None,
        "hnsw_index_present": False,
        "hnsw_index_valid": False,
        "record_counts": {},
        "errors": [],
    }

    try:
        with managed_connection(target_url, connect_timeout=connect_timeout) as conn:
            report["connected"] = True
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        version(),
                        current_database(),
                        current_user,
                        pg_encoding_to_char(encoding)
                    FROM pg_database
                    WHERE datname = current_database()
                    """
                )
                row = cur.fetchone()
                report["postgresql_version"] = row[0]
                report["database_name"] = row[1]
                report["database_user"] = row[2]
                report["encoding"] = row[3]

                cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
                ext_row = cur.fetchone()
                if ext_row:
                    report["pgvector_installed"] = True
                    report["pgvector_version"] = ext_row[0]
                else:
                    report["errors"].append("pgvector extension ('vector') is not installed")

                if report["pgvector_installed"]:
                    unit_vec = "[" + ",".join(["1.0"] + ["0.0"] * 767) + "]"
                    cur.execute(
                        "SELECT 1.0 - (%s::vector(768) <=> %s::vector(768))",
                        (unit_vec, unit_vec),
                    )
                    sim = float(cur.fetchone()[0])
                    report["vector_similarity_test"] = round(sim, 6)
                    report["vector_operation_ok"] = abs(sim - 1.0) < 1e-5

                cur.execute(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = 'public' AND table_name = ANY(%s)
                    """,
                    (list(REQUIRED_TABLES),),
                )
                present = {r[0] for r in cur.fetchall()}
                for tbl in REQUIRED_TABLES:
                    report["tables_present"][tbl] = tbl in present
                    if tbl not in present:
                        report["errors"].append(f"Required table '{tbl}' is missing")

                if report["tables_present"].get("chunk_embeddings"):
                    cur.execute(
                        """
                        SELECT format_type(a.atttypid, a.atttypmod)
                        FROM pg_attribute a
                        JOIN pg_class c ON a.attrelid = c.oid
                        WHERE c.relname = 'chunk_embeddings' AND a.attname = 'embedding'
                        """
                    )
                    v_row = cur.fetchone()
                    report["vector_column_type"] = v_row[0] if v_row else None
                    if report["vector_column_type"] != EXPECTED_VECTOR_TYPE:
                        report["errors"].append(
                            f"Expected vector column type '{EXPECTED_VECTOR_TYPE}', got '{report['vector_column_type']}'"
                        )

                    cur.execute(
                        """
                        SELECT ix.indisvalid
                        FROM pg_class t
                        JOIN pg_index ix ON t.oid = ix.indrelid
                        JOIN pg_class i ON i.oid = ix.indexrelid
                        WHERE t.relname = 'chunk_embeddings' AND i.relname = %s
                        """,
                        (EXPECTED_HNSW_INDEX,),
                    )
                    idx_row = cur.fetchone()
                    if idx_row:
                        report["hnsw_index_present"] = True
                        report["hnsw_index_valid"] = bool(idx_row[0])
                        if not report["hnsw_index_valid"]:
                            report["errors"].append(f"HNSW index '{EXPECTED_HNSW_INDEX}' is invalid")
                    else:
                        report["errors"].append(f"HNSW index '{EXPECTED_HNSW_INDEX}' is missing")

                for tbl in REQUIRED_TABLES:
                    if report["tables_present"].get(tbl):
                        cur.execute(f"SELECT COUNT(*) FROM {tbl}")
                        report["record_counts"][tbl] = int(cur.fetchone()[0])

    except (DatabaseConnectionError, Exception) as exc:
        report["errors"].append(str(exc))

    if (
        report["connected"]
        and report["pgvector_installed"]
        and report["vector_operation_ok"]
        and all(report["tables_present"].values())
        and report["vector_column_type"] == EXPECTED_VECTOR_TYPE
        and report["hnsw_index_present"]
        and report["hnsw_index_valid"]
        and not report["errors"]
    ):
        report["status"] = "HEALTHY"

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run PostgreSQL + pgvector health check.")
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--timeout", type=int, default=None)
    args = parser.parse_args()

    result = check_database_health(database_url=args.database_url, connect_timeout=args.timeout)
    print(json.dumps(result, indent=2))
    if result["status"] != "HEALTHY":
        sys.exit(1)


if __name__ == "__main__":
    main()
