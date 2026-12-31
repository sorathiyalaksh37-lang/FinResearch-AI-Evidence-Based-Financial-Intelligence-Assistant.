# Phase 4 – Step 4.9: Database Integrity & Retrieval Readiness Audit Report

**Date:** 2026-12-31  
**Project:** FinResearch AI – Financial Research Assistant  
**Phase Status:** Final Step of Phase 4 (Read-Only Audit & Verification)

---

## 1. Executive Summary

This final Phase 4 audit verified the live **PostgreSQL 18.7 + `pgvector 1.0.0`** database (`finresearch`), financial metadata across all `12` annual reports and `15,804` chunks, PDF and SEC HTML/iXBRL citations, `BAAI/bge-base-en-v1.5` (`768`-d) embedding parity, database indexes and `EXPLAIN` query plans, dense vector retrieval behavior, latency, end-to-end traceability, and test coverage (`77/77` passing).

**Readiness Decision:**
- **Database Infrastructure & Schema:** **READY** (`HEALTHY`, `15,804` chunks & embeddings, `0` integrity errors, `0` migration mismatches).
- **Embedding & Citation Integrity:** **READY** (`100%` artifact-to-DB parity, `0` NaN/Inf/unnormalized vectors, `0` citation errors).
- **Retrieval Relevance Quality:** **READY FOR PHASE 5 HYBRID RETRIEVAL DEVELOPMENT (NOT PRODUCTION-READY ON DENSE-ONLY)** — dense BGE Base retrieval alone scores `0.3646` Recall@10 (`0.0000` on `table` chunks, `0.0714` on `ixbrl_fact_group` chunks), confirming Phase 5 must add **PostgreSQL Full-Text Search, RRF hybrid fusion, metadata pre-filtering, SQL metric lookup, and cross-encoder reranking**.

---

## 2. Audit Scope & 3. Environment Details

- **Scope:** Read-only audit of `finresearch` database, `data/processed/chunks/*.jsonl`, `data/processed/embeddings/bge-base-en-v1.5/`, `backend/app/db/`, `backend/app/retrieval/vector_search.py`, and `backend/tests/`. No embeddings were regenerated, no records were modified, and no Phase 5 hybrid/LLM features were implemented.
- **Environment:** `macOS-26.5.2-arm64`, Python `3.13.9`, PostgreSQL `18.7` (`UTF8`), `pgvector 1.0.0`, `psycopg2 2.9.10`, `BAAI/bge-base-en-v1.5` (commit `a5beb1e3e68b9ab74eb54cfd186867f64f240e1a`, `mps` `float32`).

---

## 4. Database Baseline & 5. Schema Integrity

- **`backend.app.db.health`:** `status = "HEALTHY"`, `pgvector_version = "1.0.0"`, `vector_similarity_test = 1.0`, `vector_column_type = "vector(768)"`, `hnsw_index_present = true`, `hnsw_index_valid = true`, `document_chunks = 15,804`, `chunk_embeddings = 15,804`.
- **`backend.app.db.migrator status`:** `tracking_table_exists = true`, `applied_count = 1` (`001_init_pgvector.sql`, `baseline = true`, checksum `9ddc2137ac26c893b816b16322f6dbc83792c5c72a941421e8fd561b21ce715a`), `pending_count = 0`, `checksum_mismatch_count = 0`.
- **Constraints:** `document_chunks_pkey`, `chunk_embeddings_pkey`, `chunk_embeddings_chunk_id_key` (`UNIQUE`), `FOREIGN KEY (chunk_id) REFERENCES document_chunks(chunk_id) ON DELETE CASCADE`, `chk_pdf_citation_integrity`, `chk_html_citation_integrity`, `token_count BETWEEN 1 AND 450`, `embedding_dimension = 768`.

---

## 6. Financial Metadata Integrity

| Company | Ticker | FY2024 | FY2025 | FY2026 | Currency | Standard |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Apple Inc. | `AAPL` | `749` | `750` | `822` | `USD` | `U.S. GAAP` |
| Microsoft Corporation | `MSFT` | `1,844` | `1,788` | `1,826` | `USD` | `U.S. GAAP` |
| Reliance Industries Limited | `RELIANCE` | `1,257` | `1,179` | `1,267` | `INR` | `Ind AS` |
| Tata Consultancy Services Limited | `TCS` | `1,402` | `1,456` | `1,464` | `INR` | `Ind AS` |

- **Reporting Basis Distribution:** `AAPL` (`2,321` `CONSOLIDATED`), `MSFT` (`5,458` `CONSOLIDATED`), `RELIANCE` (`1,583` `CONSOLIDATED`, `1,012` `STANDALONE`, `1,108` `GENERAL`), `TCS` (`1,335` `CONSOLIDATED`, `1,194` `STANDALONE`, `1,793` `GENERAL`).
- **Chunk Types:** `narrative` (`5,824`), `ixbrl_fact_group` (`5,634`), `table` (`3,854`), `accounting_note` (`492`). Total = `15,804`, `blank_metadata = 0`.

---

## 7. Citation Integrity

- **HTML/iXBRL (`7,779` chunks across 6 SEC 10-Ks):** `7,779` valid citations (`0` fabricated `page_number`s, `0` missing `html_anchor`s, `0` missing `sec_accession_number`s).
- **PDF (`8,025` chunks across 6 Indian Annual Reports):** `8,025` valid citations (`0` null `page_number`s, `0` out-of-bounds page numbers vs `financial_document_registry.csv`, `0` leaked HTML anchors/accession numbers).

---

## 8. Embedding Integrity

- `vectors.npy` (`(15804, 768)`, `float32`), `records.jsonl` (`15,804` lines), and `manifest.json` (`0` failed) match PostgreSQL `chunk_embeddings` (`15,804` rows) with **`0` parity mismatches** on `chunk_id`, `content_hash`, `model_name`, `model_revision`, and `embedding_dimension = 768`.
- L2 norms: `min = 1.000000`, `max = 1.000000`, `finite = True`.

---

## 9. Index Validation & 10. Query Plan Analysis (`EXPLAIN`)

- All `9` indexes report `indisvalid = true`.
- **`EXPLAIN` Findings (without modifying settings):**
  - `chunk_id` lookup: `Index Scan using document_chunks_pkey` (`cost=0.41..8.43`).
  - `document_id` filter: `Index Scan using idx_document_chunks_doc_id` (`cost=0.29..278.90`).
  - `ticker_symbol + fiscal_year` filter: `Index Scan using idx_document_chunks_company_fy` (`cost=0.29..1332.67`).
  - `chunk_type` filter: `Index Scan using idx_document_chunks_type` (`cost=0.29..998.42`).
  - `ticker_symbol`-only filter (`MSFT`, `5,458 / 15,804` = `34.5%` selectivity): `Seq Scan on document_chunks` (expected planner choice for low selectivity).
  - Unfiltered vector top-5 (`15,804` rows): PostgreSQL planner chose `Seq Scan on chunk_embeddings` + `Sort` (`cost=864.05..903.56`) over `idx_chunk_embeddings_hnsw_cosine` (`cost=1146.08..1156.32` when `enable_seqscan = off`) because `15,804` rows fit comfortably in memory. Both plans are valid, and HNSW is ready to take over as corpus size grows.

---

## 11. Vector Retrieval Evaluation & 12. Performance Observations

Evaluated `10` representative queries from `embedding_benchmark_queries.jsonl` via `search_by_vector(..., top_k=5)`:
- **Hits@5 (`4 / 10`):** `Q-013` (`risk_disclosure`, AAPL `0.7333`), `Q-021` (`footnote`, MSFT `0.7992`), `Q-025` (`financial_period`, TCS `0.7751`), `Q-041` (`multi_evidence`, AAPL `0.7602`).
- **Misses@5 (`6 / 10`):** `Q-001` (`exact_metric`), `Q-005` (`financial_statement`), `Q-009` (`revenue_profitability`), `Q-017` (`accounting_policy`), `Q-029` (`cross_company_comparison`), `Q-033` (`multi_year_comparison`) — consistent with Step 4.4's known dense-only limitations on tables, iXBRL tags, and multi-document queries.
- **20-Repetition Latency Measurements (local dev, not a load test):**
  - `DB connect`: `mean = 1.67 ms`, `median = 1.60 ms`, `p95 = 2.12 ms`
  - `Metadata filter (AAPL FY2025)`: `mean = 0.68 ms`, `median = 0.64 ms`, `p95 = 0.76 ms`
  - `Vector top-5 search`: `mean = 4.79 ms`, `median = 4.50 ms`, `p95 = 6.49 ms`

---

## 13. End-to-End Traceability

Verified across all 4 companies (`document_chunks` JOIN `chunk_embeddings`):
- **Apple FY2024 (`HTML_IXBRL`):** `aapl-10k-fy2024:accounting_note:00171:4b026ea712c3` (`USD`, `CONSOLIDATED`, `page_number=None`, `html_anchor=#dom_block_518`, `sec_accession_number=0000320193-24-000123`, `768`d).
- **Microsoft FY2025 (`HTML_IXBRL`):** `msft-10k-fy2025:accounting_note:00264:f9f4f0441e7a` (`USD`, `CONSOLIDATED`, `page_number=None`, `html_anchor=#F_71b6d1f7-87c0-45e8-bfc5-3cbc00bf89c5`, `sec_accession_number=0000950170-25-100235`, `768`d).
- **Reliance FY2026 (`PDF`):** `reliance-ar-fy2026:accounting_note:00105:c96696ace526` (`INR`, `GENERAL`, `page_number=18`, `html_anchor=None`, `768`d).
- **TCS FY2024 (`PDF`):** `tcs-ar-fy2024:table:00053:44a48ecdb8dc` (`INR`, `CONSOLIDATED`, `page_number=16`, `html_anchor=None`, `768`d).

---

## 14. Security Review, 15. Test Results & 16. Before/After State

- **Security:** All SQL uses parameterized `psycopg2` bindings; credentials are read from `Settings` and redacted via `redact_database_url()`.
- **Full Test Suite (`PYTHONPATH=. pytest -q backend/tests/`):** **`77 passed, 5 warnings in 10.35s`** (`0` failed, `0` skipped).
- **Before/After Database Comparison:** `document_chunks = 15,804 -> 15,804`, `chunk_embeddings = 15,804 -> 15,804`, `missing_embeddings = 0`, `orphan_embeddings = 0`, `invalid_dimensions = 0`, `duplicate_ids = 0`, `citation_errors = 0`, `hnsw_index_valid = true`.

---

## 17. Known Limitations, 18. Outstanding Risks & 19. Reproduction Commands

- **Limitations & Risks:** Dense-only cosine retrieval struggles on pipe-delimited tables (`0.0000` R@10 in Step 4.4), camelCase iXBRL tags (`0.0714` R@10), and unfiltered cross-company/multi-year queries; PostgreSQL chooses `Seq Scan` over HNSW at `15,804` rows when unfiltered.
- **Reproduction Commands:**
```bash
PYTHONPATH=. python3 -m backend.app.db.health
PYTHONPATH=. python3 -m backend.app.db.migrator status
PYTHONPATH=. python3 -m backend.app.db.ingest_all --verify-only
PYTHONPATH=. pytest -q backend/tests/
```

---

## 20. Final Phase 4 Readiness Decision

**Phase 4 is COMPLETE and APPROVED for transition to Phase 5 (Hybrid Retrieval, Metadata Filtering, SQL Metric Queries & Reranking).**
