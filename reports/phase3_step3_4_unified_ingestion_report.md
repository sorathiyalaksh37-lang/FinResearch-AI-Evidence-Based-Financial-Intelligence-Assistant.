# Phase 3 – Step 3.4: Unified Ingestion Pipeline Report

**Date:** 2026-12-29  
**Entry Point:** `python3 -m backend.app.ingestion.run_ingestion`  
**Scope:** Integration of Pipeline A (`PDF`) and Pipeline B (`HTML_IXBRL`) into one unified, registry-driven ingestion orchestrator.

---

## 1. Files Created and Modified

**Created:**
- [backend/app/ingestion/run_ingestion.py](../backend/app/ingestion/run_ingestion.py) — Unified registry-driven orchestrator supporting full-registry runs, `--document-id` filtering, `--force` reprocessing, format routing, and structured summary reporting.
- [backend/tests/integration/test_unified_ingestion.py](../backend/tests/integration/test_unified_ingestion.py) — Integration tests covering PDF/HTML routing, idempotency, `--force`, unsupported format/missing file/invalid registry handling, and full 12-document canonical registry validation.
- [reports/phase3_step3_4_unified_ingestion_report.md](../reports/phase3_step3_4_unified_ingestion_report.md) — This report.

**Modified:**
- [README.md](../README.md) — Updated status to Phase 3, Step 3.4 and linked this report.

---

## 2. Unified Architecture & Routing Behavior

1. **Registry Discovery:** Reads `data/metadata/financial_document_registry.csv` and optionally filters to `--document-id` targets (reporting missing IDs as `FAILED`).
2. **Row Validation:** Verifies required fields (`document_id`, `company_name`, `ticker_symbol`, `fiscal_year`, `file_format`, `local_file_path`, `sha256_checksum`).
3. **Shared Idempotency Gate:** Reuses `is_already_processed` from `pdf_pipeline.py` (comparing `source_sha256` and `extraction_status` on `data/processed/normalized/<document_id>.json`).
4. **Format-Native Routing:**
   - `file_format == "PDF"` → `parse_pdf_document` (Pipeline A)
   - `file_format == "HTML_IXBRL"` → `parse_html_ixbrl_document` (Pipeline B)
   - Any other format → explicit `ValueError` logged and recorded as `FAILED`.
5. **Atomic Persistence:** Reuses `write_normalized_atomically` (`.json.tmp` → Pydantic validation → `os.replace`).

---

## 3. Schema & Content-Block Contract Decisions

- **Backward-Compatible Unified Schema:** `NormalizedDocument`, `ContentBlock`, `TableData`, and `IXBRLFact` in [normalized_document.py](../backend/app/schemas/normalized_document.py) require no breaking changes.
- **Format-Specific Citation Rules:**
  - `PDF` blocks carry `citation_reference_type = PAGE_NUMBER` with `1`-indexed `page_number` and `html_anchor = null`.
  - `HTML_IXBRL` blocks and `IXBRLFact`s carry `citation_reference_type = SECTION_AND_HTML_ANCHOR` with `html_anchor` + `sec_accession_number` and `page_number = null` (no artificial page numbers).

---

## 4. Twelve-Document Verification & Idempotency Results

- **Full-Registry Run (`python3 -m backend.app.ingestion.run_ingestion`):**
  - `total_discovered`: `12` (`6` `PDF`, `6` `HTML_IXBRL`)
  - `skipped`: `12` (`SKIPPED_IDEMPOTENT`)
  - `failed`: `0`
- **Targeted `--force` Run (`--document-id aapl-10k-fy2025 --force`):**
  - `total_discovered`: `1` (`aapl-10k-fy2025` reprocessed to `COMPLETED` with `698` blocks and `1,131` iXBRL facts; other 11 documents untouched).
- **Post-Force Idempotency Re-run:**
  - `total_discovered`: `12`, `skipped`: `12`, `failed`: `0`.

---

## 5. Integration & Regression Test Results (`pytest`)

Command: `PYTHONPATH=. pytest -v backend/tests/`
- `backend/tests/integration/test_unified_ingestion.py`: `3 / 3` passed
- `backend/tests/unit/test_html_ixbrl_parser.py`: `11 / 11` passed
- `backend/tests/unit/test_pdf_parser.py`: `16 / 16` passed
- **Total:** **`30 passed`** (`0` failures).

---

## 6. Known Limitations & Immutability Confirmation

- **Known Limitations:** `ixt-sec:numwordsen` (`28` spelled-out numbers) preserves `raw_value` with `numeric_value = None`; `ixbrl_facts` store `section_title = "iXBRL Inline Fact"`; Phase 4 chunking, embeddings, SQL tables, and RAG remain unimplemented.
- **Source File Immutability:** Confirmed all 12 original PDF and HTML/iXBRL files under `data/raw/` remain unchanged with matching SHA-256 checksums.
