# Phase 4 – Step 4.7: Database Schema Design, Validation & Migration Management Report

**Date:** 2026-12-31  
**Project:** FinResearch AI – Financial Research Assistant  
**Database:** PostgreSQL `18.7` + `pgvector 1.0.0` (`finresearch`)

---

## 1. Executive Summary

Step 4.7 audited the live PostgreSQL `finresearch` database against `001_init_pgvector.sql`, implemented a `psycopg2`-native versioned migration manager (`backend/app/db/migrator.py`) with SHA-256 checksum verification and PostgreSQL advisory locking (`pg_advisory_lock(47004700)`), safely baselined `001_init_pgvector.sql` without recreating tables or touching existing data, and documented the actual implemented schema. All `15,804` chunk and embedding records remain intact, and `72/72` `pytest` tests pass.

---

## 2. Initial Database Audit

Catalog inspection via `information_schema.columns`, `pg_constraint`, `pg_index`, and `pg_extension` confirmed:
- `document_chunks` (`29` columns) and `chunk_embeddings` (`9` columns) matched `001_init_pgvector.sql` exactly.
- No `schema_migrations` table existed prior to Step 4.7.
- Initial row counts: `document_chunks = 15,804`, `chunk_embeddings = 15,804`.

---

## 3. Existing Schema Description

See [Implemented Database Schema & Migration Guide](../docs/database_schema_and_migrations.md) for the full ER diagram and column listing:
- `document_chunks`: stores `chunk_id` (PK), `document_id`, `source_sha256`, `content_hash`, `company_name`, `ticker_symbol`, `fiscal_year`, `chunk_type`, `chunk_index`, `content`, `token_count`, `section_title`, `section_hierarchy`, `reporting_period`, `reporting_currency`, `accounting_standard`, `reporting_basis`, `source_format`, `citation_reference_type`, `page_number`, `page_numbers`, `html_anchor`, `sec_accession_number`, `table_id`, `ixbrl_fact_ids`, `source_block_ids`, `metadata`, `created_at`, `updated_at`.
- `chunk_embeddings`: stores `embedding_id` (PK), `chunk_id` (UNIQUE FK -> `document_chunks.chunk_id ON DELETE CASCADE`), `document_id`, `model_name`, `model_revision`, `embedding_dimension`, `embedding vector(768)`, `created_at`, `updated_at`.
- `schema_migrations`: added in Step 4.7 to track applied versions, filenames, SHA-256 checksums, timestamps, execution time, and `baseline` flag.

---

## 4. Schema Validation

- **Citation Integrity:** `chk_pdf_citation_integrity` enforces `PAGE_NUMBER` + non-null `page_number` + null `html_anchor`/`sec_accession_number` for `PDF`; `chk_html_citation_integrity` enforces `SECTION_AND_HTML_ANCHOR` + `page_number IS NULL` + non-null `html_anchor`/`sec_accession_number` for `HTML_IXBRL`.
- **Token & Vector Bounds:** `token_count BETWEEN 1 AND 450`, `chunk_index >= 0`, `embedding_dimension = 768`, `embedding vector(768) NOT NULL`.

---

## 5. Primary & Foreign Key Verification

- `document_chunks_pkey` (`PRIMARY KEY (chunk_id)`)
- `chunk_embeddings_pkey` (`PRIMARY KEY (embedding_id)`)
- `chunk_embeddings_chunk_id_key` (`UNIQUE (chunk_id)`)
- `chunk_embeddings_chunk_id_fkey` (`FOREIGN KEY (chunk_id) REFERENCES document_chunks(chunk_id) ON DELETE CASCADE`) — prevents orphan embeddings.

---

## 6. Index Verification

All `9` existing indexes on `document_chunks` and `chunk_embeddings` were verified `indisvalid = true`:
- `document_chunks`: `document_chunks_pkey`, `idx_document_chunks_doc_id`, `idx_document_chunks_company_fy`, `idx_document_chunks_basis`, `idx_document_chunks_type`.
- `chunk_embeddings`: `chunk_embeddings_pkey`, `chunk_embeddings_chunk_id_key`, `idx_chunk_embeddings_doc_id`, `idx_chunk_embeddings_hnsw_cosine` (`USING hnsw (embedding vector_cosine_ops) WITH (m='16', ef_construction='64')`).

---

## 7. Migration Architecture

Implemented in [migrator.py](../backend/app/db/migrator.py) directly on `psycopg2` (no unnecessary ORM/Alembic dependency):
- Discovers `NNN_description.sql` files in `backend/app/db/migrations/` in numeric version order.
- Rejects malformed filenames, empty SQL files, and duplicate version numbers.
- Acquires PostgreSQL session advisory lock `pg_advisory_lock(47004700)` during execution to prevent concurrent runs.
- Executes each pending migration inside a transaction (`with transaction(conn):`), rolling back cleanly on failure.

---

## 8. Migration Tracking Implementation

Table `schema_migrations` (`version INTEGER PRIMARY KEY`, `filename TEXT UNIQUE`, `checksum CHAR(64)`, `applied_at TIMESTAMPTZ`, `execution_ms INTEGER`, `baseline BOOLEAN`) records every applied migration and its UTF-8 SHA-256 checksum. `validate_applied_checksums()` raises `MigrationChecksumMismatchError` if any applied migration file is altered or removed on disk.

---

## 9. Existing Migration Baseline Handling

Because `001_init_pgvector.sql` (checksum `9ddc2137ac26c893b816b16322f6dbc83792c5c72a941421e8fd561b21ce715a`) was already applied in Step 4.5, `_verify_initial_schema_present()` verified `vector` extension, `document_chunks`, `chunk_embeddings`, `vector(768)`, and `idx_chunk_embeddings_hnsw_cosine`, and recorded `001_init_pgvector.sql` with `baseline = TRUE` without re-executing it. Re-running `apply` cleanly skipped `001_init_pgvector.sql`.

---

## 10. Files Created

- [migrator.py](../backend/app/db/migrator.py)
- [database_schema_and_migrations.md](../docs/database_schema_and_migrations.md)
- [test_migrations.py](../backend/tests/unit/test_migrations.py)
- [test_pgvector_migrations.py](../backend/tests/integration/test_pgvector_migrations.py)
- `reports/phase4_step4_7_database_schema_and_migration_report.md`

---

## 11. Files Modified

- [init_db.py](../backend/app/db/init_db.py) (wired default initialization through `apply_migrations`)
- [README.md](../README.md) (updated Step 4.7 status, migration commands, and doc/report links)

---

## 12. Tests Implemented

- **Unit Tests ([test_migrations.py](../backend/tests/unit/test_migrations.py)):** numeric ordering, duplicate version rejection, invalid/empty filename rejection, and modified historical migration checksum detection.
- **Isolated PostgreSQL Integration Tests ([test_pgvector_migrations.py](../backend/tests/integration/test_pgvector_migrations.py)):** baseline recognition on `finresearch_test`, idempotent re-execution, failed migration transaction rollback, and checksum mismatch guard.

---

## 13. Test Execution Results

- `PYTHONPATH=. pytest -v backend/tests/unit/test_migrations.py backend/tests/integration/test_pgvector_migrations.py` → **`4 passed in 0.16s`**
- `PYTHONPATH=. pytest -q backend/tests/` → **`72 passed, 5 warnings in 9.63s`** (`0` skipped, `0` failed)

---

## 14. Before-and-After Database Comparison

| Check | Before Step 4.7 | After Step 4.7 |
| :--- | :---: | :---: |
| `document_chunks` rows | `15,804` | **`15,804`** |
| `chunk_embeddings` rows | `15,804` | **`15,804`** |
| `embedding` column type | `vector(768)` | **`vector(768)`** |
| `idx_chunk_embeddings_hnsw_cosine` valid | `true` | **`true`** |
| `schema_migrations` tracked | Not present | **`1` (`001_init_pgvector.sql`, `baseline=true`)** |
| Health check (`backend.app.db.health`) | `HEALTHY` | **`HEALTHY`** |
| Vector search smoke test (`AAPL Note 7`) | `0.832434` | **`0.832434`** |

---

## 15. Migration Commands & 16. Migration Status Commands

```bash
# Check migration status (exits non-zero on checksum mismatch)
PYTHONPATH=. python3 -m backend.app.db.migrator status

# Apply pending migrations (safe baseline + advisory lock + transactional apply)
PYTHONPATH=. python3 -m backend.app.db.migrator apply
```

---

## 17. Security Considerations

- Zero hardcoded database credentials; uses `Settings.database_url` and `redact_database_url()` in connection errors and health reports.
- `schema_migrations` SHA-256 checksums prevent silent tampering of applied migrations.
- Session advisory lock `47004700` prevents concurrent migration races.

---

## 18. Known Limitations

- Forward-only SQL migrations: destructive automatic down-migrations are intentionally omitted; recovery uses transactional rollback on failure and `pg_dump` / `pg_restore` + forward-fix migrations for committed DDL.
- DDL statements that cannot run inside a transaction in PostgreSQL (e.g., `CREATE INDEX CONCURRENTLY`) are not used in current migrations.

---

## 19. Acceptance Checklist

All Step 4.7 acceptance criteria verified: schema audited & documented, `001_init_pgvector.sql` baselined, checksums & tampering detection verified, advisory lock & repeatable execution verified, `15,804` records & `vector(768)` HNSW index preserved, health check & vector search verified, `72/72` `pytest` tests passing, report & `README.md` updated.

---

## 20. Step 4.8 Boundary Confirmation

**Step 4.8 (SQL and vector data ingestion improvements) and hybrid retrieval/reranking were NOT started.**
