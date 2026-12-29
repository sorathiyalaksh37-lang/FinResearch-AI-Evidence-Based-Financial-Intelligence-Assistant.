# Phase 3 – Step 3.2: PDF Parser Quality Validation & Test Hardening Report

**Date:** 2026-12-29  
**Scope:** Quality audit of Pipeline A (`PyMuPDF` + `pdfplumber` + `Pydantic`), unit test hardening, and verification of all 6 normalized PDF outputs under `data/processed/normalized/`.

---

## 1. Test Coverage Matrix

| Step 3.2 Requirement | Test Function(s) | Status |
| :--- | :--- | :---: |
| PDF loading & checksum/signature validation | `test_pdf_loading_text_pages_tables_dedup_and_scope`, `test_invalid_pdf_handling` | **PASS** |
| Invalid / missing / encrypted PDF handling | `test_invalid_pdf_handling` | **PASS** |
| Text extraction & physical 1-indexed page numbering | `test_pdf_loading_text_pages_tables_dedup_and_scope` | **PASS** |
| Empty-page detection & warning generation | `test_pdf_loading_text_pages_tables_dedup_and_scope`, `test_warning_generation_on_table_and_page_errors` | **PASS** |
| Table extraction (`pdfplumber` headers/rows/bbox) | `test_pdf_loading_text_pages_tables_dedup_and_scope` | **PASS** |
| Table/text bounding-box deduplication (`>= 50%`) | `test_pdf_loading_text_pages_tables_dedup_and_scope`, `test_bbox_overlap_deduplication_threshold` (4 cases) | **PASS** |
| Statement scope classification (`CONSOLIDATED`/`STANDALONE`/`GENERAL`) | `test_pdf_loading_text_pages_tables_dedup_and_scope`, `test_statement_scope_classification` (6 cases) | **PASS** |
| Citation validation (`PAGE_NUMBER`) | `test_pdf_loading_text_pages_tables_dedup_and_scope`, `test_pydantic_citation_validation` | **PASS** |
| Pydantic schema & `TABLE` payload validation | `test_pydantic_citation_validation`, `test_content_block_requires_table_data_for_table_type` | **PASS** |
| Idempotency & `--force` reprocessing | `test_idempotency_and_atomic_output` | **PASS** |
| Atomic `.tmp` + `os.replace` persistence | `test_idempotency_and_atomic_output` | **PASS** |

---

## 2. Tests Added and Results

Added 12 new parametrized and fault-injection test cases to [backend/tests/unit/test_pdf_parser.py](../backend/tests/unit/test_pdf_parser.py):
- `test_statement_scope_classification` (6 parametrized cases: Table of Contents, MD&A cross-references, Consolidated Balance Sheet, Standalone P&L, Note continuation, Corporate Governance)
- `test_bbox_overlap_deduplication_threshold` (4 parametrized cases: inside table, partial overlap `>= 50%`, explanatory text below table, header above table)
- `test_warning_generation_on_table_and_page_errors` (simulates `pdfplumber.page.Page.find_tables` exception and verifies `COMPLETED_WITH_WARNINGS` + warning messages)
- `test_content_block_requires_table_data_for_table_type` (verifies `ValidationError` when `table_data` is omitted for `ContentType.TABLE`)

**Full Test Suite Result:** `PYTHONPATH=. pytest -v backend/tests/unit/test_pdf_parser.py` → **`16 passed in 0.28s`**.

---

## 3. Deduplication Quality Findings

- Inspected `reliance-ar-fy2025.json` pages `13` and `93` alongside the `>= 50%` bounding-box intersection logic in `_bbox_overlap_ratio`.
- Confirmed that genuine table cells extracted by `pdfplumber` are suppressed from narrative `text_block`s (`21,444` overlapping blocks deduplicated across all 6 PDFs), while surrounding headings and explanatory footnotes outside table bounding boxes remain intact (`43,621` narrative blocks preserved).

---

## 4. Warning Detection Findings

- Confirmed via `test_warning_generation_on_table_and_page_errors` and `test_pdf_loading_text_pages_tables_dedup_and_scope` that empty-page, table-extraction, and page-text exceptions actively populate `extraction_warnings` and set `extraction_status = COMPLETED_WITH_WARNINGS`.
- On the 6 real Indian Integrated Annual Reports, `0` empty pages were found (`4` nearly-empty divider pages `< 20` chars were flagged in `page_summaries`: pages `337–338` in `tcs-ar-fy2024` and pages `333–334` in `tcs-ar-fy2025`).

---

## 5. Statement Scope Distribution & Defect Fixed

| `document_id` | `CONSOLIDATED` Blocks | `STANDALONE` Blocks | `GENERAL` Blocks |
| :--- | :---: | :---: | :---: |
| `reliance-ar-fy2024` | 3,606 | 1,678 | 4,134 |
| `reliance-ar-fy2025` | 2,978 | 2,128 | 2,283 |
| `reliance-ar-fy2026` | 4,876 | 3,490 | 2,843 |
| `tcs-ar-fy2024` | 2,210 | 1,272 | 1,991 |
| `tcs-ar-fy2025` | 1,692 | 2,194 | 2,262 |
| `tcs-ar-fy2026` | 2,665 | 1,097 | 2,860 |

**Defect Identified & Fixed:**
- During inspection of `reliance-ar-fy2025.json` Page 13 (`Management Discussion and Analysis`), `detect_statement_scope` matched a passing reference to `"standalone financial statements"` in the body text before checking `GENERAL_SECTION_PATTERNS`, and did not guard against pages mentioning both `Consolidated` and `Standalone` (such as Tables of Contents).
- **Fix Applied:** Updated `detect_statement_scope` in [backend/app/ingestion/pdf_parser.py](../backend/app/ingestion/pdf_parser.py) to check `GENERAL_SECTION_PATTERNS` (including `Table of Contents`) in the page header first, and to fall back to `GENERAL` rather than guessing when both `CONSOLIDATED` and `STANDALONE` headings appear on the same page.

---

## 6. Normalized JSON Validation Results

All 6 files in `data/processed/normalized/` passed programmatic audit against `financial_document_registry.csv` and `NormalizedDocument`:
- **6 / 6** validated cleanly against Pydantic `NormalizedDocument`.
- **6 / 6** matched registry `document_id`, `source_sha256`, and `page_count` (`1,488` total pages).
- **100%** of `content_blocks` carried matching `document_id`, `citation_reference_type = PAGE_NUMBER`, and valid `1 <= page_number <= page_count` (zero cross-document leakage).
- **Idempotency Re-run:** `PYTHONPATH=. python3 -m backend.app.ingestion.pdf_pipeline` returned `SKIPPED_IDEMPOTENT` for all 6 PDFs without modifying original PDFs or JSON outputs.

---

## 7. Remaining Limitations

- The 6 existing JSON files under `data/processed/normalized/` were generated prior to the `detect_statement_scope` refinement; running `python3 -m backend.app.ingestion.pdf_pipeline --force` will refresh them with the improved MD&A/ToC scope classification when desired.
- HTML/iXBRL filings (Apple & Microsoft) remain unparsed until Phase 3, Step 3.3.
