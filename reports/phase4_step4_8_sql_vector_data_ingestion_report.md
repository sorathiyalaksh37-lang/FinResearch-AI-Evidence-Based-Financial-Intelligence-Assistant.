# Phase 4 – Step 4.8: SQL & Vector Data Ingestion Report

**Date:** 2026-12-31  
**Project:** FinResearch AI – Financial Research Assistant  
**Database:** PostgreSQL `18.7` + `pgvector 1.0.0` (`finresearch`)

---

## 1. Initial Database State & Audit

Read-only audit prior to Step 4.8 changes confirmed:
- `document_chunks = 15,804` (`15,804` distinct `chunk_id`s)
- `chunk_embeddings = 15,804` (`15,804` distinct `chunk_id`s)
- `missing_embeddings = 0`, `orphan_embeddings = 0`, `invalid_vectors = 0`, `citation_errors = 0`, `blank_metadata = 0`
- Production artifacts (`data/processed/embeddings/bge-base-en-v1.5/`): `vectors.npy` (`(15804, 768)`, `float32`), `records.jsonl` (`15,804` lines), `manifest.json` (`BAAI/bge-base-en-v1.5`, `generated_embeddings = 15804`, `failed_count = 0`).

---

## 2. Existing Architecture & Problems Addressed

Step 4.5's `ingest_embeddings.py` combined SQL and vector writes in one module without:
- Separate validation of `data/processed/chunks/*.jsonl` against `DocumentChunk`.
- A stale-embedding guard when a chunk's `content_hash` changes without a matching re-generated embedding.
- `--dry-run`, `--verify-only`, `--skip-existing`, or `--source` CLI modes.
- A dedicated post-ingestion SQL + vector + citation + HNSW integrity validator.

---

## 3. Architecture Implemented & Files Created/Modified

- [sql_ingestion.py](../backend/app/db/sql_ingestion.py): Validates `DocumentChunk` records from `data/processed/chunks/*.jsonl`, detects duplicates, enforces the stale-embedding guard, and performs parameterized `execute_values` batch upserts into `document_chunks`.
- [vector_ingestion.py](../backend/app/db/vector_ingestion.py): Validates `manifest.json`, `vectors.npy` (`float32`, `768` dims, finite, L2-normalized within `1e-3`), `vector_index` mapping, `content_hash` parity with source chunks, and parent FK presence before batch-upserting into `chunk_embeddings`.
- [ingestion_validator.py](../backend/app/db/ingestion_validator.py): Read-only integrity audit checking counts, uniqueness, missing/orphan embeddings, `vector_dims = 768`, PDF/HTML citation rules, metadata completeness, and `idx_chunk_embeddings_hnsw_cosine` validity.
- [ingest_all.py](../backend/app/db/ingest_all.py): Unified CLI supporting `--batch-size`, `--dry-run`, `--verify-only`, `--skip-existing`, and `--source {all,sql,vector}`.
- Tests: [test_sql_ingestion.py](../backend/tests/unit/test_sql_ingestion.py), [test_vector_ingestion.py](../backend/tests/unit/test_vector_ingestion.py), [test_ingestion_validation.py](../backend/tests/unit/test_ingestion_validation.py), and [test_full_database_ingestion.py](../backend/tests/integration/test_full_database_ingestion.py).
- Modified: [README.md](../README.md) (updated Step 4.8 status and report link).

---

## 4. SQL & Vector Ingestion Behavior, Idempotency & Transactions

- **New chunks/embeddings:** Inserted in batches (`batch_size = 500`), each batch committed atomically via `with transaction(conn):` (reusing `managed_connection()` from `session.py`).
- **Unchanged records:** Matched by `(chunk_id, content_hash)` for SQL and `(chunk_id, model_revision, content_hash)` for vectors and **skipped** (`0` unnecessary writes).
- **Updated chunks / Stale-embedding guard:** If `content_hash` changes while an existing embedding is attached and `allow_content_update=False`, `sql_ingestion` flags the record in `failed_records` rather than silently pairing stale vectors with new text; `vector_ingestion` likewise rejects any vector whose `content_hash` disagrees with the source chunk.
- **Dry-run & Verify-only:** Both perform zero database writes (`batches_committed = 0`).

---

## 5. Verification, Before/After Counts & Test Results

- **`ingest_all --source sql --dry-run --batch-size 500`:** `Expected: 15804, Inserted: 0, Updated: 0, Skipped: 15804, Failed: 0, FINAL STATUS: SUCCESS`
- **`ingest_all --source vector --dry-run --batch-size 500`:** `Expected: 15804, Inserted: 0, Updated: 0, Skipped: 15804, Failed: 0, FINAL STATUS: SUCCESS`
- **`ingest_all --verify-only`:** `Chunks: 15804, Embeddings: 15804, Missing: 0, Orphan: 0, Invalid dims: 0, Duplicate IDs: 0, Citation errors: 0, FINAL STATUS: SUCCESS`
- **`ingest_all --batch-size 500` (Idempotent Sync):** `SQL Skipped: 15804, Vector Skipped: 15804, Failed: 0, FINAL STATUS: SUCCESS`
- **PostgreSQL Health Check (`backend.app.db.health`):** `HEALTHY` (`15,804` / `15,804`, `vector(768)`, `hnsw_index_valid: true`)
- **Vector Search Smoke Test (`AAPL Note 7`):** `aapl-10k-fy2024:accounting_note:00171:4b026ea712c3` (`similarity_score = 0.832434`)
- **Step 4.8 Tests (`4` unit + `1` isolated PostgreSQL integration test):** **`5 passed in 0.58s`**
- **Full `pytest` Suite (`PYTHONPATH=. pytest -q backend/tests/`):** **`77 passed, 5 warnings in 9.54s`** (`0` skipped, `0` failed)

---

## 6. Security, Limitations & Reproduction Commands

- **Security:** Uses `Settings` / `managed_connection` with redacted DSNs in errors and parameterized `psycopg2` queries (`execute_values` / `%s` bindings).
- **Limitations:** Batch commits are per-batch (`500` rows); if a later batch fails, earlier committed batches remain committed and rerunning `ingest_all` resumes idempotently. Step 4.9 (Database integrity & retrieval readiness audit) and hybrid retrieval (FTS + RRF) are not started.
- **Reproduction Commands:**
```bash
PYTHONPATH=. python3 -m backend.app.db.ingest_all --source sql --dry-run --batch-size 500
PYTHONPATH=. python3 -m backend.app.db.ingest_all --source vector --dry-run --batch-size 500
PYTHONPATH=. python3 -m backend.app.db.ingest_all --verify-only
PYTHONPATH=. python3 -m backend.app.db.ingest_all --batch-size 500
PYTHONPATH=. pytest -q backend/tests/
```
