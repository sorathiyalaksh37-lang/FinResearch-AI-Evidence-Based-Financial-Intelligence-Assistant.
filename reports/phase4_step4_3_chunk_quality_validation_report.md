# Phase 4 – Step 4.3: Chunk Quality Validation Report

**Date:** 2026-12-30  
**Scope:** Automated validation of all `12` documents and `15,794` generated chunks in `data/processed/chunks/` against `data/processed/normalized/` using `BAAI/bge-base-en-v1.5` (`transformers==5.14.1`).

---

## 1. Quality Gate Summary (`docs/chunk_quality_validation_plan.md`)

| Gate | Description | Result | Status |
| :--- | :--- | :--- | :---: |
| `CQ-001` | Empty chunks (`len(content.strip()) > 0`) | `0` empty chunks across `15,794` | **PASS** |
| `CQ-002` | Chunking/embedding hard cap (`<= 450` tokens) | `0` oversized chunks (`max = 450`); `0` tokenizer mismatches | **PASS** |
| `CQ-003` | Unique `chunk_id`s per document | `100%` unique (`0` duplicate IDs) | **PASS** |
| `CQ-004` | Non-empty `section_title` & `section_hierarchy` | `0` missing headings | **PASS** |
| `CQ-005` | Table `table_id` & header preservation | `0` missing `table_id`s; `1` header string mismatch (`tcs-ar-fy2024_p0041_t000` split cell) | **WARNING** |
| `CQ-006` | Currency & reporting period on tables/iXBRL | `100%` populated (`0` missing) | **PASS** |
| `CQ-007` | Format-native citation completeness | `0` invalid citations; `0` unverifiable HTML anchors (`100%` complete) | **PASS** |
| `CQ-008` | Reporting-basis separation (`CONSOLIDATED`/`STANDALONE`/`GENERAL`) | `0` scope conflicts (`0` mixed-scope chunks) | **PASS** |
| `CQ-009` | Fiscal-year & metadata consistency vs. normalized docs | `0` metadata mismatches (`0` cross-document leakage) | **PASS** |
| `CQ-010` | iXBRL fact, context, period, unit & dimension traceability | `0` missing facts (`100%` of `9,054` facts); `0` missing contexts | **PASS** |

> **Reranker Budget Note:** The `450`-token hard cap applies strictly to the **chunking/embedding stage** (`BAAI/bge-base-en-v1.5`). At query time, the reranker (`BAAI/bge-reranker-base`) must tokenize the actual `(query, document)` pair and enforce `max_document_tokens = 512 - query_tokens - special_token_overhead`.

---

## 2. Per-Document Chunk & Token Summary (`15,794` Chunks)

- **Global Token Distribution:** `min = 18`, `median = 293.0`, `mean = 251.43`, `p95 = 361`, `p99 = 405`, `max = 450`.
- **Source Block & Fact Coverage:** `100%` of narrative `TEXT_BLOCK`s (`0` missing across all 12 docs), `100%` of tables (`0` missing across all 12 docs), and `100%` of iXBRL facts (`0` missing across all 6 SEC 10-Ks).
- **Table Cell Substring Check:** `10` tables (`5` in `tcs-ar-fy2024`, `5` in `tcs-ar-fy2026`) flagged in `tables_with_missing_cells` because Fallback 2 (`_split_long_cells_in_row`) split a single long narrative cell across `(Part 1/2)` and `(Part 2/2)` chunks, inserting a part header between halves of the cell string. All words remain present across the two parts.

---

## 3. Exact & Near-Duplicate Analysis

- **Exact Body Duplicates (excluding context header):** `0` in all 6 SEC 10-Ks; `21` groups across the 6 Indian PDFs (`reliance-ar-fy2024`: 7, `reliance-ar-fy2025`: 5, `reliance-ar-fy2026`: 1, `tcs-ar-fy2024`: 1, `tcs-ar-fy2025`: 2, `tcs-ar-fy2026`: 5) — caused by legitimate repeated boilerplate/headers across separate pages or sections. No chunks were deleted.
- **Near-Duplicates (`Jaccard >= 0.85` on 4-word shingles):** `236` candidate pairs total (`27` Apple, `4` Microsoft, `186` Reliance, `19` TCS), categorized into `intentional_narrative_overlap` (`6`), `cross_scope_disclosure_repetition` (`4`), and `legitimate_or_candidate_repetition` (`226`).

---

## 4. Sample Inspection & Recommended Corrections

See [phase4_step4_3_manual_sample_inspection.md](phase4_step4_3_manual_sample_inspection.md) for the 14 deterministic samples. Three non-blocking improvement opportunities were identified for a future refinement pass:
1. **Note Body Routing (`aapl-10k-fy2025`, `msft-10k-fy2025`):** `is_note_section` in `note_chunker.py` matched Note headings (`Note 7`, `NOTE 10`) but not subsequent paragraphs whose `section_title` was `"Note 7 – Income Taxes"`, creating short heading-only `accounting_note` chunks.
2. **Numbered Non-Note Lists (`tcs-ar-fy2025` p. 67):** `NOTE_HEADING_RE` (`^\d+\.\s+[A-Z]`) matched AGM e-voting instructions (`1. Members may attend...`) as `accounting_note` instead of `narrative`.
3. **Upstream PDF Font Glyphs (`reliance-ar-fy2025` p. 72, `tcs-ar-fy2025` p. 213):** Custom PDF font encodings (`₹` → `C`/`H`, `(cid:1008)`) originate from Phase 3 PDF text extraction.

---

## 5. Test Results (`pytest`) & Boundaries

- **Full `pytest` Suite:** `PYTHONPATH=. pytest -v backend/tests/` → **`49 passed in 7.97s`** (`4` new validation test functions in `test_chunk_validation.py` + `45` existing tests).
- **Boundaries Confirmed:** Zero embeddings generated, zero PostgreSQL/`pgvector` tables created, zero chunks deleted, and zero modifications to `data/processed/normalized/` or `data/raw/`.
