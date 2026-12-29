# Retrieval Architecture

This document details the 10-stage hybrid RAG retrieval and verification pipeline for **FinResearch AI**, designed to maximize recall, enforce page-level traceability, and prevent unsupported financial answers (`FR-005`–`FR-016`, `NFR-009`–`NFR-011`).

---

## 1. End-to-End 10-Stage Retrieval Pipeline

```mermaid
flowchart LR
    Q[1. User Query] --> P[2. Query Preprocessing]
    P --> MF[3. Metadata Filtering]
    MF --> KW[4. Keyword Retrieval<br/>PostgreSQL FTS]
    MF --> VR[5. Vector Retrieval<br/>pgvector HNSW]
    KW --> HF[6. Hybrid Result Fusion<br/>RRF]
    VR --> HF
    HF --> RR[7. Cross-Encoder Reranking<br/>bge-reranker-base]
    RR --> CC[8. Context Construction<br/>+ SQL Metrics]
    CC --> LLM[9. LLM Generation<br/>OpenAI API]
    LLM --> CV[10. Citation Verification<br/>& Evidence Gate]
```

### Stage 1: User Query
- The user submits a natural-language financial question (e.g., *"Compare Apple and Microsoft R&D expenses in FY2025"*), optionally with UI filters (company, document type, fiscal year).

### Stage 2: Query Preprocessing
- Normalize whitespace, validate length, and extract explicit entity/period hints (e.g., detecting `AAPL`, `Apple`, `FY2025`, or comparative intent).
- Generate two query representations:
  - A sanitized `websearch_to_tsquery` string for PostgreSQL Full Text Search.
  - A `768`-dimensional embedding vector using `BAAI/bge-base-en-v1.5`.

### Stage 3: Metadata Filtering
- Translate UI selections and detected entities into SQL `WHERE` predicates on `financial_documents` (`company_id`, `document_type`, `fiscal_year`, `document_status = 'indexed'`).
- For comparative queries (`FR-011`, `FR-012`), execute retrieval per target company or per target reporting period so one company/period cannot crowd out the other in top-k results.

### Stage 4: Keyword Retrieval (PostgreSQL Full Text Search)
- Query `document_chunks.search_tsv @@ query` using the `GIN` index and rank with `ts_rank` (or `ts_rank_cd`).
- Captures exact financial terms, line items, acronyms, and proper nouns (e.g., `"goodwill impairment"`, `"Ind AS 116"`, `"Oil-to-Chemicals"`).

### Stage 5: Vector Retrieval (`pgvector`)
- Query `embeddings.embedding <=> query_embedding` using the `HNSW` cosine index (`vector_cosine_ops`).
- Captures conceptual and paraphrased matches (e.g., *"international revenue headwinds"* matching *"foreign currency exchange fluctuations"*).

### Stage 6: Hybrid Result Fusion
- Merge top-N keyword results and top-N vector results using **Reciprocal Rank Fusion (RRF)**, deduplicating by `chunk_id`.
- Combines lexical precision with semantic recall into a single candidate pool (e.g., top 20–30 chunks).

### Stage 7: Reranking (`BAAI/bge-reranker-base` Candidate)
- Score each `(query, chunk_text)` pair jointly using the cross-encoder reranker (within its 512-token combined limit).
- Select the top-k highest-scoring chunks (e.g., top 5–8) and apply a **minimum relevance threshold** check.

### Stage 8: Context Construction
- Assemble the final prompt context containing:
  - Top-k reranked chunks, each tagged with `document_id`, `company_name`, `fiscal_year`, `reporting_period`, and `page_number`.
  - Relevant structured rows from `financial_metrics` (with `currency`, `unit`, `statement_scope`, and `page_number`) when metric extraction or comparison is requested.

### Stage 9: LLM Generation
- Call the OpenAI API with strict grounding instructions: synthesize an answer **only** from the supplied context, preserve exact units/currencies/periods, and attach inline citations.

### Stage 10: Citation Verification & Insufficient-Evidence Gate
- **Pre-Generation Gate:** If Stage 7 returns zero chunks above the minimum relevance threshold, bypass LLM synthesis and return an explicit insufficient-evidence response (`FR-016`, `AC-016`).
- **Post-Generation Verification:** Parse citations from the generated response and verify that every cited `document_id` and `page_number` exists in the retrieved chunk/metric set (`NFR-011`). Strip or flag any unverified citation before returning the response and persisting `generated_answers` + `source_citations`.

---

## 2. How This Pipeline Prevents Unsupported Financial Answers

1. **Closed-Context Prompting:** The LLM is never asked to answer from parametric memory; it receives only retrieved chunks and SQL records.
2. **Pre-LLM Relevance Gate:** Queries about unindexed companies or missing metrics fail the retrieval threshold and trigger a deterministic insufficient-evidence message.
3. **Balanced Multi-Entity Retrieval:** Company and period comparisons retrieve evidence per entity/period separately, ensuring missing data for one side is surfaced explicitly rather than guessed.
4. **Programmatic Citation Verification:** Every citation in the output is checked against actual retrieved `document_id` and `page_number` records in PostgreSQL, eliminating fabricated document names or page numbers (`NFR-011`).
