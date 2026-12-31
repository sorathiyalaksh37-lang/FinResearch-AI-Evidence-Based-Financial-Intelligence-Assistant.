# PostgreSQL Full-Text Search (FTS) Implementation (Phase 5, Step 5.2)

This document describes the implemented PostgreSQL 18.7 Full-Text Search (FTS) subsystem in **FinResearch AI**.

---

## 1. Search Vector Storage & Maintenance (`002_add_fts_search.sql`)

- **Column:** `document_chunks.search_tsv` (`tsvector GENERATED ALWAYS AS (...) STORED`).
- **Why `GENERATED ALWAYS ... STORED`:** All three functions (`to_tsvector('english'::regconfig, text)`, `setweight`, and `regexp_replace`) are `IMMUTABLE` in PostgreSQL 18.7. Using a stored generated column guarantees automatic backfill of all `15,804` existing rows and zero-trigger synchronization on `INSERT`, `UPDATE`, and `DELETE`.
- **Weighting:**
  - **Weight `A`:** `section_title`, `ticker_symbol`, `fiscal_year`, `reporting_basis`
  - **Weight `B`:** `company_name`, `table_id`
  - **Weight `C`:** `content` with camelCase boundary splitting (`regexp_replace(coalesce(content, ''), '([a-z])([A-Z])', '\1 \2', 'g')`) so iXBRL concept names (e.g., `EarningsPerShareDiluted`) are searchable by constituent English words.
- **Index:** `idx_document_chunks_search_tsv` (`USING gin (search_tsv)`).

---

## 2. Query Construction, Ranking & Filtering (`backend/app/retrieval/fts_search.py`)

- **Query Normalization (`normalize_fts_query`):** Strips control characters (`\x00-\x1f\x7f`), rejects empty, whitespace-only, punctuation-only, or `> fts_max_query_length` (`1000`) inputs—returning `[]` rather than executing an unrestricted scan.
- **Parameterized Search:** Uses `websearch_to_tsquery(%s::regconfig, %s)` inside `get_pooled_connection()` with `SET LOCAL statement_timeout = %s` (`5000 ms` default).
- **Ranking:** `ts_rank_cd(dc.search_tsv, q.tsq, 32)` ordered by `ORDER BY fts_rank DESC, dc.chunk_id ASC`. `fts_rank` is a relative lexical density score, not a probability.
- **Metadata Filters (`FTSSearchFilters`):** Optional equality filters on `ticker_symbol`, `fiscal_year`, `reporting_currency`, `accounting_standard`, `reporting_basis`, `chunk_type`, and `document_id`. Preserves chunk-level `CONSOLIDATED`, `STANDALONE`, and `GENERAL` basis without conflating document-level `BOTH`.

---

## 3. Configuration (`backend/app/core/config.py`)

- `FTS_TOP_K=40` (`1..200`), `FTS_MAX_TOP_K=200`, `FTS_QUERY_TIMEOUT_MS=5000`, `FTS_MAX_QUERY_LENGTH=1000`, `FTS_TEXT_SEARCH_CONFIG=english`.
