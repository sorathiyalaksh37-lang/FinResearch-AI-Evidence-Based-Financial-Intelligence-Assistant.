# Hybrid Retrieval Architecture (Phase 5, Step 5.1)

This document defines the target hybrid retrieval architecture for **FinResearch AI**, grounded in the actual PostgreSQL 18.7 + `pgvector 1.0.0` schema (`document_chunks`, `chunk_embeddings`, `schema_migrations`) and the `15,804`-chunk corpus.

---

## 1. Repository & Schema Audit Findings

1. **Implemented Tables (`001_init_pgvector.sql` + `schema_migrations`):**
   - `document_chunks` (`15,804` rows): `chunk_id` (PK), `document_id`, `source_sha256`, `content_hash`, `company_name`, `ticker_symbol`, `fiscal_year`, `chunk_type`, `chunk_index`, `content`, `token_count`, `section_title`, `section_hierarchy` (`JSONB`), `reporting_period`, `reporting_currency`, `accounting_standard`, `reporting_basis`, `source_format`, `citation_reference_type`, `page_number`, `page_numbers` (`JSONB`), `html_anchor`, `sec_accession_number`, `table_id`, `ixbrl_fact_ids` (`JSONB`), `source_block_ids` (`JSONB`), `metadata` (`JSONB`).
   - `chunk_embeddings` (`15,804` rows): `embedding_id` (PK), `chunk_id` (`UNIQUE FK -> document_chunks.chunk_id ON DELETE CASCADE`), `document_id`, `model_name` (`BAAI/bge-base-en-v1.5`), `model_revision` (`a5beb1e3e68b9ab74eb54cfd186867f64f240e1a`), `embedding_dimension` (`768`), `embedding vector(768)` with `idx_chunk_embeddings_hnsw_cosine`.
2. **Existing Retrieval Code:** `backend/app/retrieval/vector_search.py` implements dense-only `search_by_vector` and `search_by_text` using `CANDIDATE_MODELS["bge-base"]`, `load_candidate_model`, and `encode_texts`.
3. **Design Constraints:**
   - Preserve all `15,804` chunks and `768`-d embeddings without regenerating vectors or altering `idx_chunk_embeddings_hnsw_cosine`.
   - `document_chunks` does **not** yet have a `tsvector` column or `GIN` index; FTS must be introduced via a forward migration (`002_add_fts_search.sql`) in Step 5.2.
   - No `financial_metrics` / `financial_facts` table exists yet in PostgreSQL; structured `IXBRLFact` records reside in `data/processed/normalized/*.json` and `chunk_type = 'ixbrl_fact_group'` chunks.

---

## 2. End-to-End Hybrid Retrieval Architecture

```mermaid
flowchart TD
    Q[User Query + Optional UI Filters] --> QP[Query Preprocessing & Entity/Period Extraction]
    QP --> MV[Metadata & Scope Validation]
    MV --> |Path A: Semantic| DR[Dense Retrieval<br/>BGE Base + pgvector <=>]
    MV --> |Path B: Lexical| FTS[Keyword Retrieval<br/>PostgreSQL FTS GIN + ts_rank_cd]
    MV --> |Path C: Exact Metrics| SQL[Structured Metric Path<br/>iXBRL Facts / Table Lookup]
    DR --> RRF[Reciprocal Rank Fusion<br/>k=60 + Deduplication]
    FTS --> RRF
    RRF --> RR[Cross-Encoder Reranking<br/>BAAI/bge-reranker-base]
    RR --> EV[Evidence & Conflict Validation Gate]
    SQL --> EV
    EV --> |Sufficient Evidence| OUT[Ranked Financial Evidence + Citations]
    EV --> |Missing / Conflicting| FALLBACK[Insufficient-Evidence / Clarification Response]
```

---

## 3. Component Responsibilities

1. **Dense Retrieval (`pgvector`):** Reuses `BAAI/bge-base-en-v1.5` with `"Represent this sentence for searching relevant passages: "` query instruction and `<=>` cosine distance. Best for narrative, risk disclosures, accounting policies, and paraphrased concepts.
2. **Keyword Retrieval (PostgreSQL FTS):** Uses a weighted `tsvector` generated column (`search_tsv`) + `GIN` index over `section_title`, `company_name`/`ticker_symbol`, `fiscal_year`, `table_id`, and `content` (with camelCase iXBRL token splitting) to recover exact line items, tickers, numbers, and table headers where dense-only scored `0.0000` (`table`) and `0.0714` (`ixbrl_fact_group`).
3. **Metadata Filtering:** Applies SQL `WHERE` predicates on `ticker_symbol`, `fiscal_year`, `reporting_currency`, `accounting_standard`, `reporting_basis`, `chunk_type`, `document_id`, and `source_format` before or during candidate scoring.
4. **Reciprocal Rank Fusion (RRF):** Combines dense and FTS ranked lists deterministically without requiring score calibration.
5. **Cross-Encoder Reranking:** Jointly scores `(query, chunk_content)` pairs for the top RRF candidates within the `512`-token combined limit.
6. **Structured Metric Retrieval:** Routes exact numeric/period/unit queries to structured `IXBRLFact` / normalized table records so SQL/Python performs any arithmetic—never the LLM.
7. **Evidence & Citation Gate:** Enforces PDF `page_number` and HTML `html_anchor` + `sec_accession_number` preservation, detects scope/currency/period conflicts, and blocks unsupported answers.
