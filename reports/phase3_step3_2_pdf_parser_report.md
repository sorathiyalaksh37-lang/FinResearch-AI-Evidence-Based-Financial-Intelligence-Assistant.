# Phase 3 – Step 3.2: PDF Parser Implementation Report

**Date:** 2026-12-29  
**Pipeline:** Pipeline A (`PDF` via `PyMuPDF` + `pdfplumber` + `Pydantic`)  
**Documents Processed:** 6 / 6 PDF reports (`Reliance Industries` & `TCS`, `FY2024–FY2026`, `1,488` total pages)

---

## 1. Files Created and Modified

**Created:**
- [backend/requirements.txt](../backend/requirements.txt) — Step 3.2 dependencies (`PyMuPDF`, `pdfplumber`, `pydantic`, `pytest`)
- [backend/app/core/logging.py](../backend/app/core/logging.py) — Structured JSON logger
- [backend/app/schemas/normalized_document.py](../backend/app/schemas/normalized_document.py) — Common Pydantic v2 `NormalizedDocument` schema
- [backend/app/ingestion/pdf_validator.py](../backend/app/ingestion/pdf_validator.py) — Pre-flight existence, SHA-256, signature, encryption, and page-count validator
- [backend/app/ingestion/pdf_parser.py](../backend/app/ingestion/pdf_parser.py) — Page-wise `PyMuPDF` text + `pdfplumber` table extractor with bounding-box deduplication and `statement_scope` detection
- [backend/app/ingestion/pdf_pipeline.py](../backend/app/ingestion/pdf_pipeline.py) — Registry-driven orchestrator with SHA-256 idempotency, `--force` option, and atomic `.tmp` + `os.replace` writes
- [backend/tests/unit/test_pdf_parser.py](../backend/tests/unit/test_pdf_parser.py) — `pytest` suite covering all required parser, schema, validation, and idempotency behaviors
- [.gitignore](../.gitignore) — Ignores Python cache, `.pytest_cache/`, `.env`, and `.tmp` files
- `data/processed/normalized/*.json` — 6 validated normalized JSON artifacts (1 per PDF)

**Modified:**
- [README.md](../README.md) — Updated status to Phase 3, Step 3.2 and linked this report.

---

## 2. Parser Architecture

1. **Pre-Flight Validation (`pdf_validator.py`):** Confirms file existence, non-zero size, `%PDF-` signature, exact SHA-256 match against `financial_document_registry.csv`, unencrypted state, and expected `page_count` without modifying original PDFs.
2. **Table Extraction (`pdfplumber`):** Detects bordered/layout tables per page, normalizes irregular rows/merged cells into uniform headers and data rows, and records `bbox` coordinates and `table_index_on_page`.
3. **Reading-Order Text & Deduplication (`PyMuPDF`):** Extracts text blocks sorted top-to-bottom, left-to-right, and suppresses any text block with `>= 50%` bounding-box area overlap against an extracted `pdfplumber` table on the same page.
4. **Scope & Citation Tagging:** Tracks `CONSOLIDATED`, `STANDALONE`, and `GENERAL` section scopes across pages and attaches `SourceReference(citation_reference_type="PAGE_NUMBER", page_number=...)` to every block and table.
5. **Idempotency & Atomic Persistence (`pdf_pipeline.py`):** Skips documents whose output JSON already exists with matching `source_sha256` and `COMPLETED` status; writes new outputs to `.json.tmp`, validates via Pydantic, and atomically renames.

---

## 3. Extraction Statistics (6 PDFs)

| `document_id` | Status | Pages | Empty / Nearly Empty | Text Blocks | Tables | Deduplicated Blocks | Output Size (KB) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `reliance-ar-fy2024` | `COMPLETED` | 159 | 0 / 0 | 8,947 | 471 | 4,690 | 6,680 |
| `reliance-ar-fy2025` | `COMPLETED` | 146 | 0 / 0 | 6,960 | 429 | 4,355 | 5,446 |
| `reliance-ar-fy2026` | `COMPLETED` | 147 | 0 / 0 | 10,889 | 320 | 902 | 7,521 |
| `tcs-ar-fy2024` | `COMPLETED` | 340 | 0 / 2 | 5,013 | 460 | 3,991 | 4,912 |
| `tcs-ar-fy2025` | `COMPLETED` | 336 | 0 / 2 | 5,666 | 482 | 3,292 | 5,166 |
| `tcs-ar-fy2026` | `COMPLETED` | 360 | 0 / 0 | 6,146 | 476 | 4,214 | 5,513 |
| **Total** | **6 / 6** | **1,488** | **0 / 4** | **43,621** | **2,638** | **21,444** | **35,238** |

---

## 4. Statement Scope Breakdown (Content Blocks)

| `document_id` | `CONSOLIDATED` | `STANDALONE` | `GENERAL` |
| :--- | :---: | :---: | :---: |
| `reliance-ar-fy2024` | 3,606 | 1,678 | 4,134 |
| `reliance-ar-fy2025` | 2,978 | 2,128 | 2,283 |
| `reliance-ar-fy2026` | 4,876 | 3,490 | 2,843 |
| `tcs-ar-fy2024` | 2,210 | 1,272 | 1,991 |
| `tcs-ar-fy2025` | 1,692 | 2,194 | 2,262 |
| `tcs-ar-fy2026` | 2,665 | 1,097 | 2,860 |

---

## 5. Warnings, Failures & Idempotency Verification

- **Failures:** `0` (`0` document-level failures, `0` schema validation errors).
- **Warnings:** `0` empty pages; `4` nearly-empty pages (`< 20` chars, 2 each in `tcs-ar-fy2024` and `tcs-ar-fy2025`, e.g., divider pages) recorded in `page_summaries`.
- **Idempotency Check:** Re-running `python3 -m backend.app.ingestion.pdf_pipeline` immediately after completion returned `SKIPPED_IDEMPOTENT` for all 6 PDFs.

---

## 6. Test Results (`pytest`)

Command: `PYTHONPATH=. pytest -v backend/tests/unit/test_pdf_parser.py`
- `test_pdf_loading_text_pages_tables_dedup_and_scope` — **PASSED**
- `test_invalid_pdf_handling` — **PASSED**
- `test_pydantic_citation_validation` — **PASSED**
- `test_idempotency_and_atomic_output` — **PASSED**

**Result:** `4 passed in 0.25s`.

---

## 7. Output File Locations

- `data/processed/normalized/reliance-ar-fy2024.json`
- `data/processed/normalized/reliance-ar-fy2025.json`
- `data/processed/normalized/reliance-ar-fy2026.json`
- `data/processed/normalized/tcs-ar-fy2024.json`
- `data/processed/normalized/tcs-ar-fy2025.json`
- `data/processed/normalized/tcs-ar-fy2026.json`
