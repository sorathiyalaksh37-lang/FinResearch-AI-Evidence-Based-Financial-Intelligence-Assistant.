"""Idempotent, streaming batch ingestion of production embeddings into PostgreSQL + pgvector."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

import numpy as np
from psycopg2.extras import Json, execute_values

from backend.app.db.session import get_connection, transaction
from backend.app.embeddings.production_generator import DEFAULT_PRODUCTION_EMBEDDINGS_DIR

EXPECTED_DIMENSION = 768


class EmbeddingIngestionError(ValueError):
    """Raised when an embedding record fails validation prior to DB write."""


def format_pgvector(vec: np.ndarray) -> str:
    """Format a 1D float32 array as pgvector literal string '[v1,v2,...]'."""
    return "[" + ",".join(f"{float(x):.8f}" for x in vec) + "]"


def validate_vector(vec: np.ndarray, expected_dim: int = EXPECTED_DIMENSION) -> None:
    """Validate 1D vector dimension, finiteness, and non-zero norm."""
    if vec.ndim != 1 or vec.shape[0] != expected_dim:
        raise EmbeddingIngestionError(
            f"Expected {expected_dim}-d vector, got shape {vec.shape}"
        )
    if not np.all(np.isfinite(vec)):
        raise EmbeddingIngestionError("Vector contains NaN or Inf values")
    norm = float(np.linalg.norm(vec))
    if norm <= 1e-8:
        raise EmbeddingIngestionError("Vector has zero norm")


def _ingest_batch(
    conn: Any,
    batch_rows: list[tuple[dict[str, Any], np.ndarray]],
) -> tuple[int, int, int]:
    """Upsert one batch inside a transaction and return (inserted, updated, skipped)."""
    chunk_ids = [r["chunk_id"] for r, _ in batch_rows]

    with transaction(conn):
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT dc.chunk_id, dc.content_hash, ce.model_revision
                FROM document_chunks dc
                LEFT JOIN chunk_embeddings ce ON ce.chunk_id = dc.chunk_id
                WHERE dc.chunk_id = ANY(%s)
                """,
                (chunk_ids,),
            )
            existing = {row[0]: (row[1], row[2]) for row in cur.fetchall()}

            chunk_values = []
            emb_values = []
            inserted = 0
            updated = 0
            skipped = 0

            for rec, vec in batch_rows:
                cid = rec["chunk_id"]
                prev = existing.get(cid)
                if prev is not None and prev[0] == rec["content_hash"] and prev[1] == rec["model_revision"]:
                    skipped += 1
                    continue

                if prev is None:
                    inserted += 1
                else:
                    updated += 1

                chunk_values.append((
                    cid,
                    rec["document_id"],
                    rec["source_sha256"],
                    rec["content_hash"],
                    rec["company_name"],
                    rec["ticker_symbol"],
                    rec["fiscal_year"],
                    rec["chunk_type"],
                    rec["chunk_index"],
                    rec["content"],
                    rec["token_count"],
                    rec["section_title"],
                    Json(rec.get("section_hierarchy", [])),
                    rec["reporting_period"],
                    rec["reporting_currency"],
                    rec["accounting_standard"],
                    rec["reporting_basis"],
                    rec["source_format"],
                    rec["citation_reference_type"],
                    rec.get("page_number"),
                    Json(rec.get("page_numbers", [])),
                    rec.get("html_anchor"),
                    rec.get("sec_accession_number"),
                    rec.get("table_id"),
                    Json(rec.get("ixbrl_fact_ids", [])),
                    Json(rec.get("source_block_ids", [])),
                    Json(rec.get("metadata", {})),
                ))
                emb_values.append((
                    cid,
                    rec["document_id"],
                    rec["model_name"],
                    rec["model_revision"],
                    rec["embedding_dimension"],
                    format_pgvector(vec),
                ))

            if chunk_values:
                execute_values(
                    cur,
                    """
                    INSERT INTO document_chunks (
                        chunk_id, document_id, source_sha256, content_hash,
                        company_name, ticker_symbol, fiscal_year, chunk_type, chunk_index,
                        content, token_count, section_title, section_hierarchy,
                        reporting_period, reporting_currency, accounting_standard,
                        reporting_basis, source_format, citation_reference_type,
                        page_number, page_numbers, html_anchor, sec_accession_number,
                        table_id, ixbrl_fact_ids, source_block_ids, metadata
                    ) VALUES %s
                    ON CONFLICT (chunk_id) DO UPDATE SET
                        source_sha256 = EXCLUDED.source_sha256,
                        content_hash = EXCLUDED.content_hash,
                        content = EXCLUDED.content,
                        token_count = EXCLUDED.token_count,
                        section_title = EXCLUDED.section_title,
                        section_hierarchy = EXCLUDED.section_hierarchy,
                        reporting_basis = EXCLUDED.reporting_basis,
                        page_number = EXCLUDED.page_number,
                        page_numbers = EXCLUDED.page_numbers,
                        html_anchor = EXCLUDED.html_anchor,
                        metadata = EXCLUDED.metadata,
                        updated_at = now()
                    """,
                    chunk_values,
                    page_size=len(chunk_values),
                )

            if emb_values:
                execute_values(
                    cur,
                    """
                    INSERT INTO chunk_embeddings (
                        chunk_id, document_id, model_name, model_revision,
                        embedding_dimension, embedding
                    ) VALUES %s
                    ON CONFLICT (chunk_id) DO UPDATE SET
                        model_name = EXCLUDED.model_name,
                        model_revision = EXCLUDED.model_revision,
                        embedding_dimension = EXCLUDED.embedding_dimension,
                        embedding = EXCLUDED.embedding,
                        updated_at = now()
                    """,
                    emb_values,
                    template="(%s, %s, %s, %s, %s, %s::vector)",
                    page_size=len(emb_values),
                )

    return inserted, updated, skipped


def ingest_production_embeddings(
    *,
    embeddings_dir: str = DEFAULT_PRODUCTION_EMBEDDINGS_DIR,
    database_url: str | None = None,
    batch_size: int = 500,
) -> dict[str, Any]:
    """Stream production embeddings from disk and upsert into PostgreSQL + pgvector."""
    vectors_path = os.path.join(embeddings_dir, "vectors.npy")
    records_path = os.path.join(embeddings_dir, "records.jsonl")
    if not os.path.exists(vectors_path) or not os.path.exists(records_path):
        raise FileNotFoundError(f"Missing vectors.npy or records.jsonl in '{embeddings_dir}'")

    vectors = np.load(vectors_path, mmap_mode="r")
    if vectors.ndim != 2 or vectors.shape[1] != EXPECTED_DIMENSION:
        raise EmbeddingIngestionError(
            f"Expected (*, {EXPECTED_DIMENSION}) vectors matrix, got {vectors.shape}"
        )

    total_records = 0
    inserted_total = 0
    updated_total = 0
    skipped_total = 0
    failed_records: list[dict[str, str]] = []
    seen_chunk_ids: set[str] = set()

    conn = get_connection(database_url)
    try:
        batch: list[tuple[dict[str, Any], np.ndarray]] = []
        with open(records_path, encoding="utf-8") as rf:
            for line_no, line in enumerate(rf, start=1):
                if not line.strip():
                    continue
                total_records += 1
                try:
                    rec = json.loads(line)
                    cid = rec["chunk_id"]
                    if cid in seen_chunk_ids:
                        raise EmbeddingIngestionError(f"Duplicate chunk_id '{cid}' in records.jsonl")
                    seen_chunk_ids.add(cid)

                    if rec.get("embedding_dimension") != EXPECTED_DIMENSION:
                        raise EmbeddingIngestionError(
                            f"Invalid embedding_dimension={rec.get('embedding_dimension')}"
                        )

                    v_idx = int(rec["vector_index"])
                    if v_idx < 0 or v_idx >= vectors.shape[0]:
                        raise EmbeddingIngestionError(f"vector_index {v_idx} out of bounds")

                    vec = np.asarray(vectors[v_idx], dtype=np.float32)
                    validate_vector(vec, EXPECTED_DIMENSION)
                    batch.append((rec, vec))
                except Exception as exc:
                    cid_str = str(rec.get("chunk_id", f"line:{line_no}")) if "rec" in locals() and isinstance(rec, dict) else f"line:{line_no}"
                    failed_records.append({"chunk_id": cid_str, "reason": str(exc)})
                    continue

                if len(batch) >= batch_size:
                    ins, upd, skp = _ingest_batch(conn, batch)
                    inserted_total += ins
                    updated_total += upd
                    skipped_total += skp
                    batch.clear()

        if batch:
            ins, upd, skp = _ingest_batch(conn, batch)
            inserted_total += ins
            updated_total += upd
            skipped_total += skp
            batch.clear()
    finally:
        conn.close()

    return {
        "total_records": total_records,
        "inserted": inserted_total,
        "updated": updated_total,
        "skipped": skipped_total,
        "failed": len(failed_records),
        "failed_records": failed_records,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest production BGE Base embeddings into pgvector.")
    parser.add_argument("--embeddings-dir", default=DEFAULT_PRODUCTION_EMBEDDINGS_DIR)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--batch-size", type=int, default=500)
    args = parser.parse_args()

    summary = ingest_production_embeddings(
        embeddings_dir=args.embeddings_dir,
        database_url=args.database_url,
        batch_size=args.batch_size,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
