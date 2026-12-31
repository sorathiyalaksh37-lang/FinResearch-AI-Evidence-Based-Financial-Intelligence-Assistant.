"""Unified CLI orchestrator for Phase 4 Step 4.8 SQL & Vector ingestion."""

from __future__ import annotations

import argparse
import sys
from typing import Any

from backend.app.db.ingestion_validator import validate_database_integrity
from backend.app.db.sql_ingestion import (
    DEFAULT_CHUNKS_DIR,
    ingest_sql_chunks,
    load_and_validate_chunk_files,
)
from backend.app.db.vector_ingestion import ingest_vector_embeddings
from backend.app.embeddings.production_generator import DEFAULT_PRODUCTION_EMBEDDINGS_DIR


def run_ingestion_pipeline(
    *,
    chunks_dir: str = DEFAULT_CHUNKS_DIR,
    embeddings_dir: str = DEFAULT_PRODUCTION_EMBEDDINGS_DIR,
    database_url: str | None = None,
    batch_size: int = 500,
    dry_run: bool = False,
    verify_only: bool = False,
    skip_existing: bool = False,
    source: str = "all",
) -> dict[str, Any]:
    """Run SQL ingestion, vector ingestion, and post-ingestion integrity verification."""
    sql_res: dict[str, Any] | None = None
    vec_res: dict[str, Any] | None = None

    if not verify_only:
        expected_hashes: dict[str, str] | None = None
        if source in ("all", "sql"):
            sql_res = ingest_sql_chunks(
                chunks_dir=chunks_dir,
                database_url=database_url,
                batch_size=batch_size,
                dry_run=dry_run,
                skip_existing=skip_existing,
            )
        if source in ("all", "vector"):
            chunks, _ = load_and_validate_chunk_files(chunks_dir)
            expected_hashes = {c.chunk_id: c.content_hash for c in chunks}
            vec_res = ingest_vector_embeddings(
                embeddings_dir=embeddings_dir,
                database_url=database_url,
                batch_size=batch_size,
                dry_run=dry_run,
                skip_existing=skip_existing,
                expected_chunk_hashes=expected_hashes,
            )

    integrity = validate_database_integrity(database_url=database_url)
    has_failures = (
        (sql_res is not None and sql_res["failed"] > 0)
        or (vec_res is not None and vec_res["failed"] > 0)
        or integrity["status"] != "SUCCESS"
    )
    return {
        "sql": sql_res,
        "vector": vec_res,
        "integrity": integrity,
        "final_status": "FAILED" if has_failures else "SUCCESS",
    }


def _print_summary(res: dict[str, Any]) -> None:
    if res["sql"] is not None:
        s = res["sql"]
        print("SQL INGESTION")
        print(f"Expected: {s['expected']}")
        print(f"Inserted: {s['inserted']}")
        print(f"Updated: {s['updated']}")
        print(f"Skipped: {s['skipped']}")
        print(f"Failed: {s['failed']}")
        print()
    if res["vector"] is not None:
        v = res["vector"]
        print("VECTOR INGESTION")
        print(f"Expected: {v['expected']}")
        print(f"Inserted: {v['inserted']}")
        print(f"Updated: {v['updated']}")
        print(f"Skipped: {v['skipped']}")
        print(f"Failed: {v['failed']}")
        print()
    i = res["integrity"]
    print("INTEGRITY VALIDATION")
    print(f"Chunks: {i['chunks']}")
    print(f"Embeddings: {i['embeddings']}")
    print(f"Missing embeddings: {i['missing_embeddings']}")
    print(f"Orphan embeddings: {i['orphan_embeddings']}")
    print(f"Invalid dimensions: {i['invalid_dimensions']}")
    print(f"Duplicate IDs: {i['duplicate_ids']}")
    print(f"Citation errors: {i['citation_errors']}")
    print()
    print(f"FINAL STATUS: {res['final_status']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="FinResearch AI Step 4.8 SQL & Vector ingestion.")
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--skip-existing", action="store_true")
    parser.add_argument("--source", choices=["all", "sql", "vector"], default="all")
    parser.add_argument("--chunks-dir", default=DEFAULT_CHUNKS_DIR)
    parser.add_argument("--embeddings-dir", default=DEFAULT_PRODUCTION_EMBEDDINGS_DIR)
    parser.add_argument("--database-url", default=None)
    args = parser.parse_args()

    res = run_ingestion_pipeline(
        chunks_dir=args.chunks_dir,
        embeddings_dir=args.embeddings_dir,
        database_url=args.database_url,
        batch_size=args.batch_size,
        dry_run=args.dry_run,
        verify_only=args.verify_only,
        skip_existing=args.skip_existing,
        source=args.source,
    )
    _print_summary(res)
    if res["final_status"] != "SUCCESS":
        sys.exit(1)


if __name__ == "__main__":
    main()
