# Phase 3 – Step 3.4: Integration Test Hardening & Failure Handling Verification Report

**Date:** 2026-12-29  
**Scope:** Targeted integration-test hardening and failure-isolation verification for [run_ingestion.py](../backend/app/ingestion/run_ingestion.py).

---

## 1. Tests Added & Production Hardening

Added 6 new integration tests in [test_unified_ingestion.py](../backend/tests/integration/test_unified_ingestion.py):
1. `test_fresh_pdf_processing_via_unified_orchestrator` (Task 1)
2. `test_fresh_html_ixbrl_processing_via_unified_orchestrator` (Task 2)
3. `test_registry_validation_and_duplicate_id_isolation` (Task 3)
4. `test_unsupported_format_and_missing_file_isolate_valid_docs` (Tasks 4 & 5)
5. `test_parser_failure_preserves_existing_output_and_cleans_tmp` (Task 6)
6. `test_targeted_reprocessing_preserves_other_doc_byte_for_byte` (Task 7)

**Small Hardening Improvements Applied:**
- Added duplicate `document_id` detection in [run_ingestion.py](../backend/app/ingestion/run_ingestion.py) so duplicate registry entries fail explicitly (`Duplicate document_id '...' in registry`) without overwriting or breaking valid entries.
- Added `tmp_path.unlink(missing_ok=True)` exception cleanup in `write_normalized_atomically` in [pdf_pipeline.py](../backend/app/ingestion/pdf_pipeline.py).

---

## 2. Verification Results by Task

| Task | Scenario Verified | Outcome |
| :--- | :--- | :---: |
| **Task 1** | Fresh PDF processing via `run_unified_ingestion` (spy confirms `parse_pdf_document` called, `NormalizedDocument` valid, SHA-256 & `PAGE_NUMBER` citations preserved) | **PASS** |
| **Task 2** | Fresh `HTML_IXBRL` processing via `run_unified_ingestion` (spy confirms `parse_html_ixbrl_document` called, numeric value `391035000000.0`, `iso4217:USD`, period dates, anchor preserved, `page_number = None`) | **PASS** |
| **Task 3** | Registry validation: missing `document_id`, missing `file_format`, missing `local_file_path`, and duplicate `document_id` all fail safely while the valid document succeeds | **PASS** |
| **Task 4** | Unsupported format (`DOCX`) rejected with clear error (`Unsupported file_format 'DOCX'`), valid document processed | **PASS** |
| **Task 5** | Missing source file fails safely (`not found`), creates no partial JSON, valid document processed | **PASS** |
| **Task 6** | Mocked parser exception (`RuntimeError`) leaves existing valid JSON byte-for-byte unchanged and leaves `0` `.tmp` files | **PASS** |
| **Task 7** | Targeted `--force` on 1 of 2 documents leaves the unselected document's JSON byte-for-byte identical; subsequent non-force run skips both (`skipped = 2`) | **PASS** |

---

## 3. Full Regression Test Results (`pytest`)

Command: `PYTHONPATH=. pytest -v backend/tests/`
- `backend/tests/integration/test_unified_ingestion.py`: `9 / 9` passed
- `backend/tests/unit/test_html_ixbrl_parser.py`: `11 / 11` passed
- `backend/tests/unit/test_pdf_parser.py`: `16 / 16` passed
- **Total:** **`36 passed in 1.53s`** (`0` failures).

---

## 4. Source Data Immutability & Limitations

- **Source Data Immutability:** Verified `12 / 12` raw files under `data/raw/` match their canonical registry `sha256_checksum` values.
- **Remaining Limitations:** Phase 4 components (chunking, embeddings, PostgreSQL/`pgvector`, retrieval, and RAG) remain unimplemented by design.
