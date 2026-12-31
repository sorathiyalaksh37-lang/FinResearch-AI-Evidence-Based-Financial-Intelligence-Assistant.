# Phase 5 – Step 5.1: Hybrid Retrieval Architecture & Strategy Design Report

**Date:** 2026-12-31  
**Project:** FinResearch AI – Financial Research Assistant  
**Step Type:** Design & Documentation Only (Zero code, migration, or database changes)

---

## 1. Executive Summary

Step 5.1 defines the production hybrid retrieval architecture for **FinResearch AI** to address the dense-only retrieval gaps measured in Step 4.4 (`BAAI/bge-base-en-v1.5`: overall `Recall@10 = 0.3646`, `table Recall@10 = 0.0000`, `ixbrl_fact_group Recall@10 = 0.0714`). The design combines `pgvector` dense retrieval, weighted PostgreSQL Full-Text Search (`tsvector` + `GIN`), strict metadata/reporting-basis filtering, Reciprocal Rank Fusion ($k=60$), `BAAI/bge-reranker-base` cross-encoder reranking, structured `iXBRL`/table metric routing, and a citation/conflict validation gate.

---

## 2. Deliverables Created & Modified

### Created Documentation
1. [hybrid_retrieval_architecture.md](../docs/hybrid_retrieval_architecture.md) — End-to-end architecture, Mermaid diagram, repository audit findings, and design constraints.
2. [hybrid_retrieval_strategy.md](../docs/hybrid_retrieval_strategy.md) — Dense retrieval, weighted FTS (`002_add_fts_search.sql` plan), metadata filtering, RRF formula + worked example, reranker comparison, and structured metric strategy.
3. [retrieval_query_flow.md](../docs/retrieval_query_flow.md) — Query-type routing, multi-company/multi-year decomposition, citation preservation, and conflict detection.
4. [retrieval_configuration_spec.md](../docs/retrieval_configuration_spec.md) — Centralized `Settings` parameters, timeouts, SQL parameterization, and fallback controls.
5. [retrieval_evaluation_plan.md](../docs/retrieval_evaluation_plan.md) — Ablation plan over the `48` ground-truth queries (`Q-001`–`Q-048`).

### Modified
- [README.md](../README.md) — Updated status to Phase 5, Step 5.1 complete and linked all new design docs and this report.

---

## 3. Repository Audit & Key Design Decisions

- **Existing Schema Verified:** `document_chunks` (`15,804` rows) and `chunk_embeddings` (`15,804` rows, `vector(768)`, `idx_chunk_embeddings_hnsw_cosine`) remain intact. No `search_tsv` column or `financial_facts` table exists yet.
- **Weighted FTS + CamelCase Expansion:** Planned migration `002_add_fts_search.sql` will index `section_title`, `ticker_symbol`, `fiscal_year`, `reporting_basis` (Weight `A`), `company_name`/`table_id` (Weight `B`), and camelCase-expanded `content` (Weight `C`) with a `GIN` index.
- **Reporting-Basis Safety:** Document-level `BOTH` is never conflated with chunk-level `CONSOLIDATED`, `STANDALONE`, or `GENERAL`.
- **RRF & Reranking:** Fuse top `40` dense + top `40` FTS via RRF ($k=60$) into top `25` candidates, then rerank with `BAAI/bge-reranker-base` (within `512` combined tokens) down to top `8`.
- **Boundary Confirmation:** No FTS code, migrations, RRF code, reranker downloads, or FastAPI endpoints were implemented; `15,804` database rows and embeddings remain untouched.
