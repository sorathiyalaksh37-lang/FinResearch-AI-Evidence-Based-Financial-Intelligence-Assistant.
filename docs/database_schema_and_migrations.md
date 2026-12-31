# Implemented Database Schema & Migration Guide

This document describes the **actual implemented PostgreSQL 18.7 + `pgvector 1.0.0` schema** and the `psycopg2`-based migration system in **FinResearch AI**.

> **Note:** For the long-term target ER design (including planned Phase 5+ tables such as `research_queries`, `generated_answers`, and `source_citations`), see [Database Architecture](database_architecture.md). Only the three tables below currently exist in the database.

---

## 1. Implemented Entity-Relationship Diagram

```mermaid
erDiagram
    document_chunks ||--o| chunk_embeddings : "has_768d_vector"
    schema_migrations {
        integer version PK
        text filename UK
        char64 checksum
        timestamptz applied_at
        integer execution_ms
        boolean baseline
    }
    document_chunks {
        text chunk_id PK
        text document_id
        char64 source_sha256
        char64 content_hash
        text company_name
        varchar20 ticker_symbol
        varchar20 fiscal_year
        varchar30 chunk_type
        integer chunk_index
        text content
        integer token_count
        text section_title
        jsonb section_hierarchy
        text reporting_period
        varchar10 reporting_currency
        varchar50 accounting_standard
        varchar30 reporting_basis
        varchar20 source_format
        varchar40 citation_reference_type
        integer page_number
        jsonb page_numbers
        text html_anchor
        text sec_accession_number
        text table_id
        jsonb ixbrl_fact_ids
        jsonb source_block_ids
        jsonb metadata
        timestamptz created_at
        timestamptz updated_at
    }
    chunk_embeddings {
        bigserial embedding_id PK
        text chunk_id UK
        text document_id
        varchar120 model_name
        varchar100 model_revision
        integer embedding_dimension
        vector768 embedding
        timestamptz created_at
        timestamptz updated_at
    }
```

---

## 2. Implemented Tables, Constraints & Indexes

### 2.1 `document_chunks`
- **Primary Key:** `chunk_id` (`TEXT`)
- **CHECK Constraints:**
  - `chunk_index >= 0`
  - `token_count >= 1 AND token_count <= 450`
  - `page_number IS NULL OR page_number >= 1`
  - `chk_pdf_citation_integrity`: when `source_format = 'PDF'`, enforces `citation_reference_type = 'PAGE_NUMBER'`, `page_number IS NOT NULL`, `html_anchor IS NULL`, `sec_accession_number IS NULL`.
  - `chk_html_citation_integrity`: when `source_format = 'HTML_IXBRL'`, enforces `citation_reference_type = 'SECTION_AND_HTML_ANCHOR'`, `page_number IS NULL`, `html_anchor IS NOT NULL`, `sec_accession_number IS NOT NULL`.
- **Indexes:** `document_chunks_pkey`, `idx_document_chunks_doc_id`, `idx_document_chunks_company_fy (ticker_symbol, fiscal_year)`, `idx_document_chunks_basis (reporting_basis)`, `idx_document_chunks_type (chunk_type)`.

### 2.2 `chunk_embeddings`
- **Primary Key:** `embedding_id` (`BIGSERIAL`)
- **Foreign Key:** `chunk_id REFERENCES document_chunks(chunk_id) ON DELETE CASCADE`
- **Unique Constraint:** `UNIQUE (chunk_id)`
- **CHECK Constraint:** `embedding_dimension = 768`
- **Vector Column:** `embedding vector(768) NOT NULL`
- **Indexes:** `chunk_embeddings_pkey`, `chunk_embeddings_chunk_id_key`, `idx_chunk_embeddings_doc_id`, and `idx_chunk_embeddings_hnsw_cosine USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)`.

### 2.3 `schema_migrations`
- Tracks applied migrations (`version INTEGER PRIMARY KEY`, `filename TEXT UNIQUE`, `checksum CHAR(64)`, `applied_at TIMESTAMPTZ`, `execution_ms INTEGER`, `baseline BOOLEAN`).

---

## 3. Migration Management (`backend/app/db/migrator.py`)

- **Directory & Naming:** SQL files live in `backend/app/db/migrations/` and must match `^(\d{3})_([a-z0-9_]+)\.sql$` (e.g., `001_init_pgvector.sql`).
- **Checksums:** SHA-256 of UTF-8 SQL file contents. Any modification to an already-applied historical migration raises `MigrationChecksumMismatchError` and halts execution.
- **Concurrency Protection:** Acquires PostgreSQL session advisory lock `pg_advisory_lock(47004700)` during `apply_migrations` and releases it in `finally`.
- **Baseline Handling:** If `schema_migrations` is empty and `001_init_pgvector.sql` objects already exist cleanly, `001` is recorded with `baseline = TRUE` without re-executing DDL.
- **Commands:**
  - Check status: `PYTHONPATH=. python3 -m backend.app.db.migrator status`
  - Apply pending migrations: `PYTHONPATH=. python3 -m backend.app.db.migrator apply`
- **Failure & Recovery Strategy:**
  - Pending migrations run inside PostgreSQL transactions; SQL errors roll back cleanly without recording the version.
  - Historical migrations are immutable; schema changes must be delivered as new forward migrations (`002_...sql`).
  - Before applying destructive or large DDL in production, take a logical backup (`pg_dump -Fc finresearch > finresearch_pre_migration.dump`) and restore with `pg_restore` if forward-fix is not feasible.
