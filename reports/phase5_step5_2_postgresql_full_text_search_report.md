# Phase 5 – Step 5.2: PostgreSQL Full-Text Search (FTS) Report

**Date:** 2026-12-31  
**Project:** FinResearch AI – Financial Research Assistant  
**Database:** PostgreSQL `18.7` + `pgvector 1.0.0` (`finresearch`)

---

## 1. Summary of Implementation

Step 5.2 implemented PostgreSQL Full-Text Search on `document_chunks` via forward migration `002_add_fts_search.sql`, centralized FTS settings in `Settings` / `.env.example`, and a parameterized `search_fts()` retrieval module (`backend/app/retrieval/fts_search.py`) with `FTSSearchFilters` and `FTSSearchResult`. Hybrid fusion (RRF), reranking, and FastAPI endpoints were **not** started.

---

## 2. Files Created and Modified

- **Created:**
  - [002_add_fts_search.sql](../backend/app/db/migrations/002_add_fts_search.sql)
  - [fts_search.py](../backend/app/retrieval/fts_search.py)
  - [test_fts_search.py](../backend/tests/unit/test_fts_search.py)
  - [test_pgvector_fts.py](../backend/tests/integration/test_pgvector_fts.py)
  - [postgresql_full_text_search.md](../docs/postgresql_full_text_search.md)
  - `reports/phase5_step5_2_postgresql_full_text_search_report.md`
- **Modified:**
  - [.env.example](../.env.example) (added `FTS_*` defaults)
  - [config.py](../backend/app/core/config.py) (added `fts_top_k=40`, `fts_max_top_k=200`, `fts_query_timeout_ms=5000`, `fts_max_query_length=1000`, `fts_text_search_config='english'`)
  - [test_pgvector_migrations.py](../backend/tests/integration/test_pgvector_migrations.py) (updated to copy all real migrations and use `999_bad_migration.sql`)
  - [README.md](../README.md) (updated Step 5.2 status and links)

---

## 3. Schema Audit, Storage Strategy & Migration Details

- **Verified Columns Used:** `section_title` (`text`), `ticker_symbol` (`varchar`), `fiscal_year` (`varchar`), `reporting_basis` (`varchar`), `company_name` (`text`), `table_id` (`text`, nullable), `content` (`text`), `reporting_currency`, `accounting_standard`, `chunk_type`, `document_id`, and all citation columns.
- **Storage Strategy:** `search_tsv tsvector GENERATED ALWAYS AS (...) STORED` with `idx_document_chunks_search_tsv` (`GIN`). Verified `to_tsvector(regconfig, text)`, `setweight`, and `regexp_replace` are `IMMUTABLE` (`provolatile = 'i'`) in PostgreSQL 18.7.
- **Migration Execution (`002_add_fts_search.sql`):**
  - Checksum: `f3c0080767951507645b5ea31b73815739a44d8e9678de7de61730f31963f832`, execution time: `2,011 ms`.
  - Second `migrator apply` run: idempotently skipped `001` and `002`.
  - **Backfill:** `15,804` total rows, `15,804` non-null `search_tsv`, `0` empty `tsvector`s, `idx_document_chunks_search_tsv` `indisvalid = true`.

---

## 4. Query Construction, Ranking & Metadata Filtering

- **Query Construction:** `normalize_fts_query` strips control chars and returns `[]` on empty, whitespace, punctuation-only, or `> 1000`-char inputs; valid queries run via parameterized `websearch_to_tsquery('english'::regconfig, %s)`.
- **Ranking:** `ts_rank_cd(dc.search_tsv, q.tsq, 32)` ordered by `fts_rank DESC, dc.chunk_id ASC` (`fts_top_k = 40`).
- **Metadata Filters:** Parameterized `FTSSearchFilters` on `ticker_symbol`, `fiscal_year`, `reporting_currency`, `accounting_standard`, `reporting_basis`, `chunk_type`, and `document_id`.

---

## 5. Performance (`EXPLAIN ANALYZE`) & Real-Data Queries (`15,804` Chunks)

- **`EXPLAIN ANALYZE` (`"operating income"` + `AAPL` + `FY2024`):** Used `Bitmap Index Scan on idx_document_chunks_search_tsv` (`Execution Time: 5.497 ms`, `35` matching rows).
- **10 Representative Real-Data Queries (`1.10–15.85 ms`):**
  1. Apple FY2024 operating income (`AAPL`, `FY2024`): `10` hits (`12.09 ms`), top1 `aapl-10k-fy2024:ixbrl_fact_group:00393:e2a3215bb241` (`#f-1039`)
  2. Apple income tax expense (`AAPL`): `10` hits (`7.78 ms`), top1 `aapl-10k-fy2026:ixbrl_fact_group:00404:bee520e62926` (`#f-775`)
  3. Microsoft FY2025 revenue (`MSFT`, `FY2025`): `10` hits (`15.85 ms`), top1 `msft-10k-fy2025:narrative:00115:8785cea727fd` (`#dom_block_452`)
  4. Reliance FY2026 consolidated revenue (`RELIANCE`, `FY2026`, `CONSOLIDATED`): `10` hits (`1.17 ms`), top1 `reliance-ar-fy2026:narrative:01062:237d08a02a60` (`p.129`)
  5. TCS accounting policies (`TCS`): `10` hits (`3.76 ms`), top1 `tcs-ar-fy2025:narrative:00730:9a41c1b8c68f` (`p.173`)
  6. Cash flow from operating activities: `10` hits (`1.69 ms`), top1 `tcs-ar-fy2025:table:00771:5593e85862e2` (`p.184`)
  7. Earnings per share: `10` hits (`2.58 ms`), top1 `aapl-10k-fy2024:accounting_note:00138:94ab231e4cf6` (`#dom_block_471`)
  8. Financial risk disclosures (`narrative`): `10` hits (`1.10 ms`), top1 `aapl-10k-fy2026:narrative:00030:eeeca76122ce` (`#dom_block_118`)
  9. Table-oriented (`"net sales" products services`, `table`): `3` hits (`1.10 ms`), top1 `aapl-10k-fy2024:table:00108:a046c45fb5a8` (`#dom_block_405`)
  10. iXBRL fact-oriented (`EarningsPerShareDiluted OR diluted`, `ixbrl_fact_group`): `10` hits (`1.73 ms`), top1 `msft-10k-fy2024:ixbrl_fact_group:00576:70633202ee97` (`#F_e9ae2f7a-a543-4200-9b38-588cef333eb4`)

---

## 6. Test Results, Integrity & Limitations

- **Step 5.2 Tests (`5` unit + `2` isolated PostgreSQL integration tests):** **`7 passed in 0.17s`**.
- **Full Regression Suite (`PYTHONPATH=. pytest -q backend/tests/`):** **`84 passed, 5 warnings in 8.65s`** (`0` failed, `0` skipped).
- **Database Integrity (`ingest_all --verify-only` & `db.health`):** `15,804` chunks, `15,804` embeddings (`768`-d, unchanged), `0` missing/orphan embeddings, `0` citation errors, `idx_chunk_embeddings_hnsw_cosine` valid.
- **Known Limitations:** English stemming normalizes words (`operating` -> `oper`, `income` -> `incom`) without financial synonym expansion (`EPS` -> `earnings per share`)—planned for RRF/query preprocessing in Step 5.3+. Formal Recall@K/nDCG@K benchmarking is deferred to the hybrid evaluation step.

---

## 7. Reproduction Commands

```bash
PYTHONPATH=. python3 -m backend.app.db.migrator status
PYTHONPATH=. python3 -m backend.app.retrieval.fts_search '"net sales" products services' --chunk-type table --top-k 5
PYTHONPATH=. python3 -m backend.app.db.ingest_all --verify-only
PYTHONPATH=. pytest -q backend/tests/
```
