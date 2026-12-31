"""Modular vector embedding ingestion into chunk_embeddings (Phase 4, Step 4.8)."""

from __future__ import annotations

import json
import os
import time
from typing import Any

import numpy as np
from psycopg2.extras import execute_values

from backend.app.db.ingest_embeddings import (
    EXPECTED_DIMENSION,
    EmbeddingIngestionError,
    format_pgvector,
    validate_vector,
)
from backend.app.db.session import managed_connection, transaction
from backend.app.embeddings.production_generator import DEFAULT_PRODUCTION_EMBEDDINGS_DIR

EXPECTED_MODEL_NAME = "BAAI/bge-base-en-v1.5"
NORM_TOLERANCE = 1e-3


def validate_embedding_artifacts(
    embeddings_dir: str = DEFAULT_PRODUCTION_EMBEDDINGS_DIR,
    *,
    expected_chunk_hashes: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], np.ndarray, dict[str, Any], list[dict[str, str]]]:
    """Validate manifest.json, vectors.npy, and records.jsonl mappings."""
    vectors_path = os.path.join(embeddings_dir, "vectors.npy")
    records_path = os.path.join(embeddings_dir, "records.jsonl")
    manifest_path = os.path.join(embeddings_dir, "manifest.json")

    for req in (vectors_path, records_path):
        if not os.path.exists(req):
            raise FileNotFoundError(f"Missing required embedding artifact: '{req}'")

    manifest: dict[str, Any] = {}
    if os.path.exists(manifest_path):
        with open(manifest_path, encoding="utf-8") as mf:
            manifest = json.load(mf)
        if manifest.get("model_name") != EXPECTED_MODEL_NAME:
            raise EmbeddingIngestionError(
                f"Unexpected model_name in manifest: {manifest.get('model_name')}"
            )
        if manifest.get("embedding_dimension") != EXPECTED_DIMENSION:
            raise EmbeddingIngestionError(
                f"Unexpected embedding_dimension in manifest: {manifest.get('embedding_dimension')}"
            )

    vectors = np.load(vectors_path, mmap_mode="r")
    if vectors.ndim != 2 or vectors.shape[1] != EXPECTED_DIMENSION:
        raise EmbeddingIngestionError(
            f"Expected (*, {EXPECTED_DIMENSION}) vectors matrix, got {vectors.shape}"
        )

    valid_records: list[dict[str, Any]] = []
    failed_records: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    with open(records_path, encoding="utf-8") as rf:
        for line_no, line in enumerate(rf, start=1):
            if not line.strip():
                continue
            rec: Any = None
            try:
                rec = json.loads(line)
                cid = rec["chunk_id"]
                if cid in seen_ids:
                    raise EmbeddingIngestionError(f"Duplicate chunk_id '{cid}' in records.jsonl")
                seen_ids.add(cid)

                if rec.get("embedding_dimension") != EXPECTED_DIMENSION:
                    raise EmbeddingIngestionError(
                        f"Invalid embedding_dimension={rec.get('embedding_dimension')}"
                    )

                v_idx = int(rec["vector_index"])
                if v_idx < 0 or v_idx >= vectors.shape[0]:
                    raise EmbeddingIngestionError(f"vector_index {v_idx} out of bounds")

                vec = np.asarray(vectors[v_idx], dtype=np.float32)
                validate_vector(vec, EXPECTED_DIMENSION)
                norm_err = abs(float(np.linalg.norm(vec)) - 1.0)
                if norm_err > NORM_TOLERANCE:
                    raise EmbeddingIngestionError(
                        f"Vector norm out of tolerance: |norm - 1| = {norm_err:.6f}"
                    )

                if expected_chunk_hashes is not None:
                    if cid not in expected_chunk_hashes:
                        raise EmbeddingIngestionError(
                            f"Embedding record '{cid}' has no matching source chunk"
                        )
                    if expected_chunk_hashes[cid] != rec.get("content_hash"):
                        raise EmbeddingIngestionError(
                            f"Content hash mismatch for '{cid}': embedding is stale relative to chunk"
                        )

                valid_records.append(rec)
            except Exception as exc:
                cid_str = (
                    str(rec.get("chunk_id", f"line:{line_no}"))
                    if isinstance(rec, dict)
                    else f"line:{line_no}"
                )
                failed_records.append({"chunk_id": cid_str, "reason": str(exc)})

    if manifest and manifest.get("generated_embeddings") is not None:
        expected_gen = int(manifest["generated_embeddings"])
        if len(valid_records) + len(failed_records) != expected_gen:
            raise EmbeddingIngestionError(
                f"Manifest generated_embeddings={expected_gen} != records count={len(valid_records) + len(failed_records)}"
            )

    return valid_records, vectors, manifest, failed_records


def ingest_vector_embeddings(
    *,
    embeddings_dir: str = DEFAULT_PRODUCTION_EMBEDDINGS_DIR,
    database_url: str | None = None,
    batch_size: int = 500,
    dry_run: bool = False,
    skip_existing: bool = False,
    expected_chunk_hashes: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Validate and batch-upsert embedding vectors into chunk_embeddings."""
    if batch_size <= 0:
        raise ValueError("batch_size must be >= 1")

    t0 = time.perf_counter()
    records, vectors, _, failed_records = validate_embedding_artifacts(
        embeddings_dir, expected_chunk_hashes=expected_chunk_hashes
    )
    expected = len(records) + len(failed_records)
    inserted = 0
    updated = 0
    skipped = 0
    batches_committed = 0

    with managed_connection(database_url) as conn:
        for start in range(0, len(records), batch_size):
            batch = records[start : start + batch_size]
            batch_ids = [r["chunk_id"] for r in batch]

            with conn.cursor() as cur:
                cur.execute(
                    "SELECT chunk_id FROM document_chunks WHERE chunk_id = ANY(%s);",
                    (batch_ids,),
                )
                present_chunks = {row[0] for row in cur.fetchall()}

                cur.execute(
                    """
                    SELECT ce.chunk_id, ce.model_revision, dc.content_hash
                    FROM chunk_embeddings ce
                    JOIN document_chunks dc ON dc.chunk_id = ce.chunk_id
                    WHERE ce.chunk_id = ANY(%s);
                    """,
                    (batch_ids,),
                )
                existing_emb = {row[0]: (row[1], row[2]) for row in cur.fetchall()}

            emb_values: list[tuple[Any, ...]] = []
            for rec in batch:
                cid = rec["chunk_id"]
                if cid not in present_chunks:
                    failed_records.append({
                        "chunk_id": cid,
                        "reason": "Missing parent chunk in document_chunks (FK guard)",
                    })
                    continue

                prev = existing_emb.get(cid)
                if prev is not None and (
                    skip_existing
                    or (prev[0] == rec["model_revision"] and prev[1] == rec.get("content_hash"))
                ):
                    skipped += 1
                    continue

                if prev is None:
                    inserted += 1
                else:
                    updated += 1

                vec = np.asarray(vectors[int(rec["vector_index"])], dtype=np.float32)
                emb_values.append((
                    cid,
                    rec["document_id"],
                    rec["model_name"],
                    rec["model_revision"],
                    rec["embedding_dimension"],
                    format_pgvector(vec),
                ))

            if not dry_run and emb_values:
                with transaction(conn):
                    with conn.cursor() as cur:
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
                batches_committed += 1

    return {
        "expected": expected,
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "failed": len(failed_records),
        "failed_records": failed_records,
        "batches_committed": batches_committed,
        "dry_run": dry_run,
        "duration_sec": round(time.perf_counter() - t0, 3),
    }
