# Phase 4 – Step 4.5: Production Embedding Generation & PostgreSQL + pgvector Ingestion Report

**Date:** 2026-12-31  
**Project:** FinResearch AI – Financial Research Assistant  
**Selected Model:** `BAAI/bge-base-en-v1.5` (`768` dimensions, commit `a5beb1e3e68b9ab74eb54cfd186867f64f240e1a`)

---

## 1. Objective & Reused Architecture

Step 4.5 generates permanent `768`-dimensional embeddings for all validated financial chunks and ingests them alongside full metadata and citations into **PostgreSQL 18 + `pgvector 1.0.0`**.

- **Reused Step 4.4 Modules:** `CANDIDATE_MODELS["bge-base"]` ([model_config.py](../backend/app/embeddings/benchmark/model_config.py)), `load_candidate_model` ([model_loader.py](../backend/app/embeddings/benchmark/model_loader.py)), and `audit_sequence_lengths` / `encode_texts` / `validate_embedding_matrix` ([embedding_encoder.py](../backend/app/embeddings/benchmark/embedding_encoder.py)).
- **Reused Schemas:** `DocumentChunk` ([chunk.py](../backend/app/schemas/chunk.py)) for strict Pydantic validation of all `15,804` source chunks prior to encoding.
- **Configuration & Logging:** `Settings` ([config.py](../backend/app/core/config.py)) + `.env.example` (zero hardcoded credentials) and `get_logger` ([logging.py](../backend/app/core/logging.py)).

---

## 2. Production Embedding Generation

- **Generator:** [production_generator.py](../backend/app/embeddings/production_generator.py)
- **Output Directory (separate from benchmark):** `data/processed/embeddings/bge-base-en-v1.5/`
  - `vectors.npy` (`15804 × 768`, `float32`, L2-normalized, SHA-256 `1c8e0d8faec61b4674a4cd4e55feba6f1c03acd4e849f1eeb3f82a83b05b0ac9`)
  - `records.jsonl` (`15,804` lines mapping `chunk_id`, `document_id`, `vector_index`, `model_name`, `model_revision`, `embedding_dimension`, and full metadata/citations, SHA-256 `19fa34b1727a59e72091bdf41f6a00b60182ad533a6f157c8ba2597a8ce8f54c`)
  - `manifest.json` (inventory, SHA-256 checksums, sequence-length audit, timings)
- **Sequence-Length Audit (`max_seq_length = 512`):**
  - `min = 18`, `median = 293.0`, `p95 = 361`, `max = 450` tokens
  - **Truncated chunks:** **`0` (`0.0%`)**
- **Statistics:** `eligible_chunks = 15,804`, `generated_embeddings = 15,804`, `failed_count = 0`, `encode_time_sec = 650.939s` (`24.28 chunks/s` on `mps`, `batch_size = 32`).

---

## 3. PostgreSQL + pgvector Schema & Index Design

- **Database:** PostgreSQL `18.7` with `pgvector` extension `1.0.0` (`finresearch` & `finresearch_test`).
- **Migration Script:** [001_init_pgvector.sql](../backend/app/db/migrations/001_init_pgvector.sql)
- **Tables:**
  - `document_chunks`: stores `chunk_id` (PK), `document_id`, `source_sha256`, `content_hash`, company/ticker/FY/period/currency/accounting standard/basis, `chunk_type`, `content`, `token_count` (`1..450`), `section_title`, `section_hierarchy`, `table_id`, `ixbrl_fact_ids`, `source_block_ids`, and `CHECK` constraints enforcing citation integrity (`PDF` requires `PAGE_NUMBER` + non-null `page_number` + null `html_anchor`/`sec_accession_number`; `HTML_IXBRL` requires `SECTION_AND_HTML_ANCHOR` + `page_number IS NULL` + non-null `html_anchor`/`sec_accession_number`).
  - `chunk_embeddings`: stores `embedding_id` (PK), `chunk_id` (`UNIQUE`, FK `ON DELETE CASCADE`), `document_id`, `model_name`, `model_revision`, `embedding_dimension` (`CHECK = 768`), and `embedding vector(768)`.
- **Index Choice (`HNSW`):**
  - `CREATE INDEX idx_chunk_embeddings_hnsw_cosine ON chunk_embeddings USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);`
  - **Why HNSW over IVFFlat:** HNSW requires no training step (`lists` tuning/re-clustering), handles incremental upserts cleanly, and provides high recall at low query latency for `15,804` vectors. Using `vector_cosine_ops` (`<=>`) matches our L2-normalized `float32` BGE Base embeddings.
  - **Trade-off:** Slightly higher index build memory/time than IVFFlat, which is negligible at `15,804 × 768` (`46.30 MB` raw vectors).

---

## 4. Batch Ingestion, Idempotency & Data Integrity

- **Ingestor:** [ingest_embeddings.py](../backend/app/db/ingest_embeddings.py) (`batch_size = 500`, memory-mapped `vectors.npy`, per-batch transaction).
- **Idempotency:** Checks `(content_hash, model_revision)` for existing `chunk_id`s and skips unchanged rows; updates via `ON CONFLICT (chunk_id) DO UPDATE` only when changed.
- **Ingestion Run 1:** `total_records = 15,804`, `inserted = 15,804`, `updated = 0`, `skipped = 0`, `failed = 0`.
- **Ingestion Run 2 (Idempotency):** `total_records = 15,804`, `inserted = 0`, `updated = 0`, `skipped = 15,804`, `failed = 0`.
- **Database Verification (`psql`):**
  - `document_chunks`: `15,804` rows, `15,804` unique `chunk_id`s (`7,779` `HTML_IXBRL`, `8,025` `PDF`).
  - `chunk_embeddings`: `15,804` rows, `min_dim = 768`, `max_dim = 768`.

---

## 5. Basic Vector Search Verification

Implemented in [vector_search.py](../backend/app/retrieval/vector_search.py) using BGE Base query instruction + `<=>` cosine distance:
1. **HTML/iXBRL Query:** `"What does Apple Inc.'s Note 7 on Income Taxes cover in FY2024?"` (`--top-k 3`)
   - Top-1: `aapl-10k-fy2024:accounting_note:00171:4b026ea712c3` (`similarity_score = 0.832434`, `page_number = null`, `html_anchor = "#dom_block_518"`, `sec_accession_number = "0000320193-24-000123"`).
2. **PDF Query:** `"What does Reliance Industries' FY2026 annual report state about climate change and environmental impacts?"` (`--top-k 3`)
   - Top-1: `reliance-ar-fy2026:narrative:00151:f18fad9c0e52` (`similarity_score = 0.769397`, `citation_reference_type = "PAGE_NUMBER"`, `page_number = 33`).

---

## 6. Automated Test Results

- **Full `pytest` Suite:** `PYTHONPATH=. pytest -q backend/tests/` → **`63 passed, 5 warnings in 7.91s`** (`0` skipped, `0` failed).
  - `58` existing regression tests (ingestion, chunking, validation, Step 4.4 benchmark).
  - `4` new Step 4.5 unit tests ([test_production_embeddings_and_search.py](../backend/tests/unit/test_production_embeddings_and_search.py)).
  - `1` real PostgreSQL + `pgvector` integration test ([test_pgvector_ingestion_and_search.py](../backend/tests/integration/test_pgvector_ingestion_and_search.py)) verifying schema creation, citation constraints, idempotent re-ingestion, empty search, similarity ordering, and transaction rollback.

---

## 7. Reproduction Commands

```bash
PYTHONPATH=. python3 -m backend.app.embeddings.production_generator --batch-size 32 --device mps
PYTHONPATH=. python3 -m backend.app.db.init_db
PYTHONPATH=. python3 -m backend.app.db.ingest_embeddings --batch-size 500
PYTHONPATH=. python3 -m backend.app.retrieval.vector_search "What does Apple Inc.'s Note 7 on Income Taxes cover in FY2024?" --top-k 3
PYTHONPATH=. pytest -q backend/tests/
```

---

## 8. Limitations & Next Steps

- **Dense-Only Scope:** This step implements dense `pgvector` search only. As shown in Step 4.4, pipe-delimited financial tables and camelCase iXBRL tags require **PostgreSQL Full-Text Search (`tsvector` + RRF hybrid retrieval), metadata filtering, SQL metric extraction, and cross-encoder reranking** in subsequent phases before the system is production-ready for end-to-end RAG.
