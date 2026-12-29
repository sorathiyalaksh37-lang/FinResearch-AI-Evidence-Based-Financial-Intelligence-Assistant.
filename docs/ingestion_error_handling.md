# Ingestion Error Handling, Logging, and Validation Strategy

This document defines fault tolerance, logging, validation, and retry policies for **FinResearch AI**'s Phase 3 ingestion pipelines (`NFR-003`, `NFR-007`, `NFR-008`).

---

## 1. Error Taxonomy & Handling Strategy

| Error Category | Example Scenario | Handling Policy |
| :--- | :--- | :--- |
| **Pre-Flight Integrity Error** | Missing raw file, SHA-256 mismatch vs. registry, or encrypted PDF | **Fail fast** for that document; log `CRITICAL`, mark `extraction_status = FAILED`, do not emit partial JSON. |
| **Page-Level PDF Error** | Non-fatal PDF syntax object error (`ISS-004`) or `pdfplumber` table timeout on a single page | **Isolate & continue:** Catch per-page exception, log `WARNING` with `document_id` and `page_number`, fall back to `fitz` text for that page, mark `COMPLETED_WITH_WARNINGS`. |
| **Empty / Unreadable PDF Page** | Image-only separator or blank page | **Record & continue:** Emit empty-page warning metadata (`is_empty_page = true`) so page numbering stays exact. |
| **HTML/iXBRL Context Mismatch** | Unresolved `contextRef` or malformed numeric scale on a single `<ix:nonFraction>` tag | **Isolate & continue:** Log `WARNING` with `fact_id` and `contextRef`, preserve raw displayed text without inventing a numeric conversion. |
| **Schema Validation Error** | Output fails Pydantic `NormalizedDocument` validation (e.g., missing `page_number` on a PDF block or missing `html_anchor` on HTML) | **Reject output:** Do not write final `.json` artifact; discard `.tmp` file and log `ERROR`. |

---

## 2. Retry & Atomic Write Rules

- **Local File Parsing:** Deterministic local parsing errors (e.g., corrupt PDF) are **not** retried blindly; transient I/O locks may retry up to `2` times with short backoff.
- **Atomic Artifact Persistence:**
  1. Write normalized JSON to `data/processed/normalized/<document_id>.json.tmp`.
  2. Validate the serialized payload against `NormalizedDocument` (Pydantic).
  3. Atomically rename `.tmp` → `<document_id>.json`.
  4. Never leave half-written JSON files in `data/processed/normalized/`.

---

## 3. Structured Logging Requirements

Every ingestion run emits structured JSON logs containing:
- `timestamp` (UTC ISO-8601)
- `document_id`, `source_format`, `pipeline` (`pdf_pipeline` / `html_ixbrl_pipeline`)
- `event` (`ingestion_started`, `page_warning`, `table_extracted`, `ixbrl_facts_extracted`, `validation_passed`, `ingestion_completed`, `ingestion_failed`)
- `duration_ms`, `blocks_extracted`, `tables_extracted`, `warnings_count`
- No secrets or raw file contents dumped into logs (`NFR-008`).

---

## 4. Testing Strategy for Next Steps (Step 3.2+)

Using `pytest` (`NFR-005`):
1. **Unit Tests:**
   - PDF text/table extraction on single-page fixtures, empty-page handling, and `statement_scope` (`CONSOLIDATED` vs. `STANDALONE`) tagging.
   - HTML/iXBRL cleanup (verifying `<script>`/`<style>` removed while `<ix:nonFraction>` values and `id=` anchors are preserved) and `contextRef` resolution.
   - Pydantic validation rejecting PDF blocks without `page_number` or HTML blocks with artificial page numbers.
2. **Integration Tests:**
   - End-to-end execution of Pipeline A on sample Reliance/TCS pages and Pipeline B on sample Apple/Microsoft 10-K sections, verifying idempotency (second run skips when SHA-256 matches).
