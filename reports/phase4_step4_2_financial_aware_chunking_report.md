# Phase 4 – Step 4.2: Financial-Aware Chunking Implementation Report

**Date:** 2026-12-30  
**Entry Point:** `python3 -m backend.app.chunking.run_chunking`  
**Tokenizer:** `BAAI/bge-base-en-v1.5` (`transformers==5.14.1`, `BertTokenizer`, `vocab_size=30522`, `model_max_length=512`, `add_special_tokens=True` adds `+2` `[CLS]`/`[SEP]` tokens)

---

## 1. Files Created and Modified

**Created:**
- [backend/app/schemas/chunk.py](../backend/app/schemas/chunk.py) — `ChunkType` and `DocumentChunk` Pydantic v2 schema with strict citation, token (`<= 450`), and non-empty content validators.
- [backend/app/chunking/tokenizer.py](../backend/app/chunking/tokenizer.py) — Lazy-loaded `BGETokenizer` wrapper (`BAAI/bge-base-en-v1.5`) with `TokenizerLoadError` on failure.
- [backend/app/chunking/chunk_ids.py](../backend/app/chunking/chunk_ids.py) — Deterministic, highly collision-resistant `chunk_id` (`{document_id}:{chunk_type}:{chunk_index:05d}:{short_sha12}`) and `content_hash`.
- [backend/app/chunking/base.py](../backend/app/chunking/base.py) — Shared token limits, sentence splitter, context headers, and `finalize_drafts`.
- [backend/app/chunking/narrative_chunker.py](../backend/app/chunking/narrative_chunker.py) — Strategy A: Heading- and scope-aware narrative chunker with sentence-aligned `50`-token overlap.
- [backend/app/chunking/table_chunker.py](../backend/app/chunking/table_chunker.py) — Strategy B: Table-aware chunker preserving headers, units, currency, period, and `table_id`.
- [backend/app/chunking/ixbrl_chunker.py](../backend/app/chunking/ixbrl_chunker.py) — Strategy C: Context/dimension-isolated iXBRL fact chunker (`<= 12` facts, `<= 350` tokens).
- [backend/app/chunking/note_chunker.py](../backend/app/chunking/note_chunker.py) — Strategy D: Accounting-note chunker preserving note numbers, hierarchy, and table links.
- [backend/app/chunking/chunk_writer.py](../backend/app/chunking/chunk_writer.py) — Atomic `.jsonl.tmp` + `os.replace` persistence and SHA-256 idempotency.
- [backend/app/chunking/run_chunking.py](../backend/app/chunking/run_chunking.py) — Unified CLI and orchestrator supporting all docs, `--document-id`, and `--force`.
- [backend/tests/unit/test_chunking.py](../backend/tests/unit/test_chunking.py) — Unit and pipeline tests for all chunking strategies and invariants.
- `data/processed/chunks/*.jsonl` & `*.diagnostics.json` — 12 chunked JSONL files and 12 diagnostic JSONs.

**Modified:**
- [backend/requirements.txt](../backend/requirements.txt) — Added `transformers>=4.40.0`.
- [README.md](../README.md) — Updated status to Phase 4, Step 4.2 and linked this report.

---

## 2. Chunk Counts by Document and Chunk Type (`12 / 12` Documents)

| `document_id` | Total Chunks | `narrative` | `table` | `accounting_note` | `ixbrl_fact_group` | Token Min / Med / Max |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `aapl-10k-fy2024` | 689 | 165 | 95 | 13 | 416 | 23 / 294 / 426 |
| `aapl-10k-fy2025` | 680 | 166 | 93 | 13 | 408 | 23 / 296 / 439 |
| `aapl-10k-fy2026` | 750 | 191 | 100 | 14 | 445 | 23 / 297 / 450 |
| `msft-10k-fy2024` | 1,660 | 298 | 132 | 19 | 1,211 | 18 / 293 / 442 |
| `msft-10k-fy2025` | 1,594 | 271 | 125 | 18 | 1,180 | 18 / 291 / 445 |
| `msft-10k-fy2026` | 1,616 | 275 | 129 | 18 | 1,194 | 18 / 296 / 448 |
| `reliance-ar-fy2024` | 1,257 | 735 | 485 | 37 | 0 | 21 / 279 / 419 |
| `reliance-ar-fy2025` | 1,174 | 688 | 450 | 36 | 0 | 21 / 271 / 424 |
| `reliance-ar-fy2026` | 1,249 | 855 | 320 | 74 | 0 | 20 / 324 / 432 |
| `tcs-ar-fy2024` | 1,358 | 697 | 598 | 63 | 0 | 21 / 244 / 450 |
| `tcs-ar-fy2025` | 1,425 | 767 | 606 | 52 | 0 | 21 / 287 / 445 |
| `tcs-ar-fy2026` | 1,443 | 716 | 592 | 135 | 0 | 23 / 223 / 442 |
| **Total** | **14,895** | **5,822** | **3,725** | **472** | **4,854** | **18 / 289 / 450** |

---

## 3. Token Distribution, Citation Completeness & Scope Separation

- **Token Distribution (`14,895` chunks):** `min = 18`, `median = 289`, `p95 = 362`, `max = 450`.
- **Oversized Chunks (`> 450` tokens):** **`0`** (`0%`).
- **Citation Completeness:** **`100%`** (`0` missing citations; all `PDF` chunks carry `page_number` + `page_numbers`; all `HTML_IXBRL` chunks carry `html_anchor` + `sec_accession_number` and `page_number = None`).
- **Reporting Scope Separation:** SEC Form 10-Ks are tagged `CONSOLIDATED` (with dimensional/segment iXBRL facts isolated by `context_ref`); Indian Integrated Annual Reports cleanly separate `CONSOLIDATED`, `STANDALONE`, and `GENERAL` chunks without ever merging scopes.
- **Unchunkable Records (`169` logged in `*.diagnostics.json`):**
  - `133` oversized single `ix:nonNumeric` text-block iXBRL facts (`> 450` tokens — already captured as narrative/table `content_blocks`).
  - `36` oversized wide PDF/HTML table rows or headers exceeding `450` tokens (logged rather than silently splitting rows).

---

## 4. Test Results & Idempotency

- **Full `pytest` Suite:** `PYTHONPATH=. pytest -v backend/tests/` → **`43 passed`** (`7` new chunking tests + `9` unified ingestion tests + `11` HTML/iXBRL tests + `16` PDF tests).
- **Idempotency Verification:** Re-running `python3 -m backend.app.chunking.run_chunking` immediately returned `SKIPPED_IDEMPOTENT` for all 12 documents.

---

## 5. Known Limitations & Immutability Confirmation

- **Known Limitations:** `133` narrative-length `ix:nonNumeric` text-block facts exceed `450` tokens as single facts (their text is already covered by Strategy A/B/D `content_blocks`); `36` wide table headers/rows exceeding `450` tokens are flagged in diagnostics rather than truncated.
- **Data Immutability Confirmation:** Phase 3 normalized JSON files under `data/processed/normalized/` and raw source files under `data/raw/` remain completely unmodified; no embeddings, PostgreSQL/`pgvector` tables, or RAG components were created.
