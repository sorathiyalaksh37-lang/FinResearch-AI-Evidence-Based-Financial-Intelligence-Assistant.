# Database Architecture

This document defines the proposed **PostgreSQL + `pgvector`** relational and vector database schema for **FinResearch AI**. Storing relational metadata, full-text search vectors, and dense embeddings in a single PostgreSQL instance guarantees transactional consistency (`NFR-007`).

---

## 1. Entity-Relationship Overview

```mermaid
erDiagram
    companies ||--o{ financial_documents : "publishes"
    financial_documents ||--o{ document_pages : "contains"
    financial_documents ||--o{ financial_metrics : "reports"
    document_pages ||--o{ document_chunks : "splits_into"
    document_chunks ||--|| embeddings : "has_vector"
    research_queries ||--|| generated_answers : "produces"
    generated_answers ||--o{ source_citations : "backed_by"
    document_chunks ||--o{ source_citations : "referenced_in"
    financial_documents ||--o{ source_citations : "cited_from"
```

---

## 2. Proposed Table Definitions

### 2.1 `companies`
Stores normalized company master records.
- `company_id` (UUID / `SERIAL`, **PK**)
- `company_name` (`TEXT`, NOT NULL)
- `ticker_symbol` (`VARCHAR(20)`, NOT NULL)
- `country` (`VARCHAR(50)`, NOT NULL)
- `industry` (`VARCHAR(100)`, NOT NULL)
- `fiscal_year_end_rule` (`TEXT`) — e.g., `"Last Saturday of September"`, `"June 30"`, `"March 31"`
- `default_currency` (`VARCHAR(10)`, NOT NULL) — e.g., `USD`, `INR`
- `created_at` (`TIMESTAMPTZ`, DEFAULT `now()`)

### 2.2 `financial_documents`
Maps directly to [Financial Document Metadata Schema](financial_document_metadata_schema.md).
- `document_id` (`VARCHAR(100)`, **PK**) — e.g., `aapl-10k-fy2025`
- `company_id` (**FK** -> `companies.company_id`, NOT NULL)
- `document_type` (`VARCHAR(50)`, NOT NULL) — `10-K`, `10-Q`, `Annual Report`, `Quarterly Results`, `Investor Presentation`
- `fiscal_year` (`VARCHAR(20)`, NOT NULL)
- `reporting_period` (`VARCHAR(100)`, NOT NULL)
- `publication_date` (`DATE`)
- `source_url` (`TEXT`, NOT NULL)
- `local_file_path` (`TEXT`, NOT NULL)
- `page_count` (`INTEGER`, NOT NULL)
- `document_status` (`VARCHAR(20)`, NOT NULL) — `planned`, `downloaded`, `validated`, `indexed`, `failed`
- `created_at` (`TIMESTAMPTZ`, DEFAULT `now()`)

### 2.3 `document_pages`
Preserves exact page-level text and page numbers for auditability (`FR-002`, `FR-014`).
- `page_id` (`BIGSERIAL`, **PK**)
- `document_id` (`VARCHAR(100)`, **FK** -> `financial_documents.document_id` ON DELETE CASCADE, NOT NULL)
- `page_number` (`INTEGER`, NOT NULL) — 1-indexed physical PDF page number
- `raw_text` (`TEXT`, NOT NULL)
- `char_count` (`INTEGER`, NOT NULL)
- **Unique Constraint:** `(document_id, page_number)`

### 2.4 `document_chunks`
Stores segmented text passages and PostgreSQL Full Text Search (`tsvector`) representations (`FR-004`, `FR-006`).
- `chunk_id` (`BIGSERIAL`, **PK**)
- `document_id` (`VARCHAR(100)`, **FK** -> `financial_documents.document_id` ON DELETE CASCADE, NOT NULL)
- `page_id` (`BIGINT`, **FK** -> `document_pages.page_id` ON DELETE CASCADE, NOT NULL)
- `page_number` (`INTEGER`, NOT NULL) — denormalized for fast retrieval & citation formatting
- `chunk_index` (`INTEGER`, NOT NULL) — sequential index within document
- `section_title` (`TEXT`) — optional detected heading (e.g., `Item 1A. Risk Factors`)
- `chunk_text` (`TEXT`, NOT NULL)
- `token_count` (`INTEGER`, NOT NULL)
- `search_tsv` (`tsvector` GENERATED ALWAYS AS `to_tsvector('english', chunk_text)` STORED)
- **Index:** `GIN (search_tsv)` for fast lexical keyword retrieval (`@@` with `websearch_to_tsquery`).

### 2.5 `embeddings`
Stores dense vector embeddings in `pgvector` (`FR-004`, `FR-005`).
- `embedding_id` (`BIGSERIAL`, **PK**)
- `chunk_id` (`BIGINT`, **FK** -> `document_chunks.chunk_id` ON DELETE CASCADE, UNIQUE, NOT NULL)
- `model_name` (`VARCHAR(100)`, NOT NULL) — e.g., `BAAI/bge-base-en-v1.5`
- `embedding` (`vector(768)`, NOT NULL)
- `created_at` (`TIMESTAMPTZ`, DEFAULT `now()`)
- **Index:** `HNSW (embedding vector_cosine_ops)` using cosine distance operator `<=>`.

### 2.6 `financial_metrics`
Stores structured financial figures extracted from statements or validated tables (`FR-010`, `FR-011`).
- `metric_id` (`BIGSERIAL`, **PK**)
- `document_id` (`VARCHAR(100)`, **FK** -> `financial_documents.document_id` ON DELETE CASCADE, NOT NULL)
- `company_id` (**FK** -> `companies.company_id`, NOT NULL)
- `metric_name` (`VARCHAR(100)`, NOT NULL) — e.g., `Total Revenue`, `Net Income`
- `metric_value` (`NUMERIC(20, 4)`, NOT NULL)
- `unit` (`VARCHAR(30)`, NOT NULL) — e.g., `Millions`, `Crores`
- `currency` (`VARCHAR(10)`, NOT NULL) — e.g., `USD`, `INR`
- `statement_scope` (`VARCHAR(20)`, NOT NULL) — `Consolidated` or `Standalone`
- `fiscal_year` (`VARCHAR(20)`, NOT NULL)
- `page_number` (`INTEGER`, NOT NULL)

### 2.7 `research_queries`
Persists user query history (`FR-015`).
- `query_id` (`UUID`, **PK**)
- `query_text` (`TEXT`, NOT NULL)
- `applied_filters` (`JSONB`) — e.g., `{"company": ["AAPL", "MSFT"], "fiscal_year": ["FY2025"]}`
- `created_at` (`TIMESTAMPTZ`, DEFAULT `now()`)

### 2.8 `generated_answers`
Stores synthesized responses, model metadata, and insufficient-evidence flags (`FR-008`, `FR-016`, `NFR-008`).
- `answer_id` (`UUID`, **PK**)
- `query_id` (`UUID`, **FK** -> `research_queries.query_id` ON DELETE CASCADE, UNIQUE, NOT NULL)
- `answer_text` (`TEXT`, NOT NULL)
- `has_sufficient_evidence` (`BOOLEAN`, NOT NULL)
- `llm_model` (`VARCHAR(100)`, NOT NULL)
- `latency_ms` (`INTEGER`)
- `created_at` (`TIMESTAMPTZ`, DEFAULT `now()`)

### 2.9 `source_citations`
Links every generated answer to exact retrieved chunks and page numbers (`FR-014`, `NFR-011`).
- `citation_id` (`BIGSERIAL`, **PK**)
- `answer_id` (`UUID`, **FK** -> `generated_answers.answer_id` ON DELETE CASCADE, NOT NULL)
- `document_id` (`VARCHAR(100)`, **FK** -> `financial_documents.document_id`, NOT NULL)
- `chunk_id` (`BIGINT`, **FK** -> `document_chunks.chunk_id`, NOT NULL)
- `page_number` (`INTEGER`, NOT NULL)
- `relevance_score` (`DOUBLE PRECISION`)

---

## 3. Integrity and Cascade Rules

- **Clean Deletion (`FR-001`, `NFR-007`):** Deleting a row in `financial_documents` cascades automatically to `document_pages`, `document_chunks`, `embeddings`, and `financial_metrics`, preventing orphaned chunks or dangling vectors.
- **Page Validation:** `document_chunks.page_number` and `source_citations.page_number` must always match `document_pages.page_number` (`1 <= page_number <= financial_documents.page_count`).
