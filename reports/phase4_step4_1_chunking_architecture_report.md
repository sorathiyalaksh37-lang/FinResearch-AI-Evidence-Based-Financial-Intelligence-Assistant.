# Phase 4 – Step 4.1: Chunking Architecture & Strategy Design Report

**Date:** 2026-12-30  
**Status:** Design Complete (No chunking code, embeddings, or database tables implemented)

---

## 1. Files Created and Modified

**Created:**
- [docs/chunking_architecture.md](../docs/chunking_architecture.md)
- [docs/chunking_strategy.md](../docs/chunking_strategy.md)
- [docs/chunk_metadata_schema.md](../docs/chunk_metadata_schema.md)
- [docs/chunk_quality_validation_plan.md](../docs/chunk_quality_validation_plan.md)
- [reports/phase4_step4_1_chunking_architecture_report.md](../reports/phase4_step4_1_chunking_architecture_report.md)

**Modified:**
- [README.md](../README.md) — Updated status to Phase 4, Step 4.1 and added links to all 5 new documents.

---

## 2. Normalized Data Audit Findings

Inspected `reliance-ar-fy2025.json`, `tcs-ar-fy2025.json`, `aapl-10k-fy2025.json`, and `msft-10k-fy2025.json`:
- **PDF Narrative Blocks:** `6,960` (`Reliance`) and `5,666` (`TCS`) blocks with median `9–13` words (`max = 439` words) — requires section/scope-aware merging.
- **HTML Narrative Blocks:** `644` (`Apple`) and `1,187` (`Microsoft`) blocks with median `9–15` words (`max = 534` words) — requires sentence-level splitting for oversized blocks.
- **Tables:** `429–482` tables in PDFs (`max = 48` rows, `1,084` words) and `54–85` tables in HTML (`max = 41` rows, `1,315` words) — requires header-preserving row-group splitting.
- **iXBRL Facts:** `1,131` (`Apple`) and `1,829` (`Microsoft`) facts — requires `(context_ref, dimensions)`-isolated grouping.

---

## 3. Summary of Design Decisions

- **Token Limits (`BAAI/bge-base-en-v1.5` & `bge-reranker-base`):** Target `300–380` tokens, chunking/embedding hard max `450` tokens, narrative overlap `50` tokens, minimum narrative size `40` tokens, table splits at `<= 420` tokens (`8–12` rows). For reranking (`bge-reranker-base`), `450` tokens is not an unconditional limit; the reranker must tokenize the actual `(query, document)` pair and enforce `max_document_tokens = 512 - query_tokens - special_token_overhead` to prevent silent truncation.
- **Schema & IDs:** Unified `DocumentChunk` schema with conditional format fields (`page_number`/`page_numbers` for PDF; `html_anchor`/`sec_accession_number` for HTML) and deterministic, highly collision-resistant `chunk_id = "{document_id}:{chunk_type}:{chunk_index:05d}:{short_sha12}"` using a 12-character SHA-256 prefix.
- **Quality Gates:** 10 automated checks (`CQ-001`–`CQ-010`) ensuring `0%` oversized chunks, `100%` citation completeness, and zero mixed reporting scopes.
