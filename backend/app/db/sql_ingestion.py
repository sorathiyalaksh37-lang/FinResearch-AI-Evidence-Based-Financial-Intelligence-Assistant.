"""Modular SQL chunk ingestion into document_chunks (Phase 4, Step 4.8)."""

from __future__ import annotations

import glob
import json
import os
import time
from pathlib import Path
from typing import Any

from psycopg2.extras import Json, execute_values

from backend.app.core.logging import get_logger
from backend.app.db.session import managed_connection, transaction
from backend.app.schemas.chunk import DocumentChunk

logger = get_logger(__name__)

DEFAULT_CHUNKS_DIR = "data/processed/chunks"


class StaleEmbeddingError(RuntimeError):
    """Raised when chunk content changed but no matching updated embedding is supplied."""


def load_and_validate_chunk_files(
    chunks_dir: str = DEFAULT_CHUNKS_DIR,
) -> tuple[list[DocumentChunk], list[dict[str, str]]]:
    """Read chunk JSONL files, validate against DocumentChunk, and detect duplicate IDs."""
    paths = sorted(glob.glob(os.path.join(chunks_dir, "*.jsonl")))
    if not paths:
        raise FileNotFoundError(f"No chunk JSONL files found in '{chunks_dir}'")

    chunks: list[DocumentChunk] = []
    seen_ids: set[str] = set()
    failed: list[dict[str, str]] = []

    for path in paths:
        with open(path, encoding="utf-8") as f:
            for line_no, line in enumerate(f, start=1):
                if not line.strip():
                    continue
                raw: Any = None
                try:
                    raw = json.loads(line)
                    chunk = DocumentChunk.model_validate(raw)
                except Exception as exc:
                    cid = (
                        str(raw.get("chunk_id", f"{Path(path).name}:{line_no}"))
                        if isinstance(raw, dict)
                        else f"{Path(path).name}:{line_no}"
                    )
                    failed.append({"chunk_id": cid, "reason": f"Chunk validation error: {exc}"})
                    continue

                if chunk.chunk_id in seen_ids:
                    failed.append({
                        "chunk_id": chunk.chunk_id,
                        "reason": "Duplicate chunk_id in source chunk files",
                    })
                    continue

                seen_ids.add(chunk.chunk_id)
                chunks.append(chunk)

    return chunks, failed


def _chunk_tuple(c: DocumentChunk) -> tuple[Any, ...]:
    return (
        c.chunk_id,
        c.document_id,
        c.source_sha256,
        c.content_hash,
        c.company_name,
        c.ticker_symbol,
        c.fiscal_year,
        c.chunk_type.value,
        c.chunk_index,
        c.content,
        c.token_count,
        c.section_title,
        Json(c.section_hierarchy),
        c.reporting_period,
        c.reporting_currency,
        c.accounting_standard,
        c.reporting_basis.value,
        c.source_format.value,
        c.citation_reference_type.value,
        c.page_number,
        Json(c.page_numbers),
        c.html_anchor,
        c.sec_accession_number,
        c.table_id,
        Json(c.ixbrl_fact_ids),
        Json(c.source_block_ids),
        Json(c.metadata),
    )


def ingest_sql_chunks(
    *,
    chunks_dir: str = DEFAULT_CHUNKS_DIR,
    database_url: str | None = None,
    batch_size: int = 500,
    dry_run: bool = False,
    skip_existing: bool = False,
    allow_content_update: bool = False,
) -> dict[str, Any]:
    """Synchronize validated DocumentChunk records into PostgreSQL document_chunks."""
    if batch_size <= 0:
        raise ValueError("batch_size must be >= 1")

    t0 = time.perf_counter()
    chunks, failed_records = load_and_validate_chunk_files(chunks_dir)
    expected = len(chunks) + len(failed_records)
    inserted = 0
    updated = 0
    skipped = 0
    batches_committed = 0

    with managed_connection(database_url) as conn:
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start : start + batch_size]
            batch_ids = [c.chunk_id for c in batch]

            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT dc.chunk_id, dc.content_hash, ce.chunk_id IS NOT NULL AS has_emb
                    FROM document_chunks dc
                    LEFT JOIN chunk_embeddings ce ON ce.chunk_id = dc.chunk_id
                    WHERE dc.chunk_id = ANY(%s)
                    """,
                    (batch_ids,),
                )
                existing = {row[0]: (row[1], bool(row[2])) for row in cur.fetchall()}

            to_upsert: list[tuple[Any, ...]] = []
            for c in batch:
                prev = existing.get(c.chunk_id)
                if prev is None:
                    inserted += 1
                    to_upsert.append(_chunk_tuple(c))
                elif skip_existing or prev[0] == c.content_hash:
                    skipped += 1
                else:
                    # Content changed on an existing chunk
                    if prev[1] and not allow_content_update:
                        failed_records.append({
                            "chunk_id": c.chunk_id,
                            "reason": (
                                "Stale embedding guard: chunk content_hash changed while an existing "
                                "embedding is attached; re-generate embeddings before updating."
                            ),
                        })
                        continue
                    updated += 1
                    to_upsert.append(_chunk_tuple(c))

            if not dry_run and to_upsert:
                with transaction(conn):
                    with conn.cursor() as cur:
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
                            to_upsert,
                            page_size=len(to_upsert),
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
