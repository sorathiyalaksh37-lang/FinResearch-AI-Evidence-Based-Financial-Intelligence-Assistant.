# Document Ingestion Architecture

This document defines the dual-pipeline document ingestion architecture for **FinResearch AI – Financial Research Assistant** (Phase 3, Step 3.1). It bridges the validated source dataset from Phase 2 (`6` Indian Integrated Annual Report `PDF`s and `6` U.S. SEC Form 10-K `HTML_IXBRL` filings) to a single **Common Normalized Document Schema** ready for future chunking, SQL storage, and embedding generation.

> **Status:** Design specification only. No parser code, chunking, embeddings, or database tables have been implemented yet.

---

## 1. End-to-End Ingestion Architecture

```mermaid
flowchart TB
    Reg[(financial_document_registry.csv<br/>12 Validated Documents)] --> Orch[Ingestion Orchestrator &<br/>Idempotency Gate]
    Orch -->|Verify SHA-256 &<br/>extraction_status| DupCheck{Already Extracted?}
    DupCheck -->|Yes| Skip[Skip / Log Idempotent No-Op]
    DupCheck -->|No, Route by file_format| Router{Format Router}

    Router -->|PDF| PipeA[Pipeline A: PDF Parser<br/>PyMuPDF + pdfplumber]
    Router -->|HTML_IXBRL| PipeB[Pipeline B: HTML/iXBRL Parser<br/>BeautifulSoup + lxml + iXBRL]

    PipeA --> Norm[Schema Normalizer &<br/>Citation Validator]
    PipeB --> Norm

    Norm --> Out[(Normalized Document Artifacts<br/>data/processed/normalized/*.json)]
    Norm --> ErrLog[(Structured Ingestion Logs<br/>& Status Updates)]
```

---

## 2. Core Architectural Decisions

1. **Format-Native Dual Pipelines (No Cross-Format Conversion):**
   - `PDF` documents are processed exclusively by Pipeline A (`PyMuPDF` + `pdfplumber`) to preserve physical `PAGE_NUMBER` boundaries.
   - `HTML_IXBRL` filings are processed exclusively by Pipeline B (`BeautifulSoup` + `lxml` + custom iXBRL extractor) to preserve DOM section hierarchy, `id=` anchors, and structured iXBRL facts (`SECTION_AND_HTML_ANCHOR`).
   - HTML filings are **never** converted to PDF, and PDF parsers are **never** used on HTML files.
2. **Convergent Normalized Output:** Both pipelines emit the exact same [Normalized Document Schema](normalized_document_schema.md) so downstream chunking, embedding, and RAG components remain format-agnostic.
3. **Immutable Raw Sources:** All files under `data/raw/` are opened strictly read-only. Outputs are written to `data/processed/normalized/`.

---

## 3. Addressing Phase 2 Quality Warnings (`ISS-001`–`ISS-005`)

| Issue ID | Mitigation in Ingestion Architecture |
| :--- | :--- |
| `ISS-001` | Pipeline A extracts candidate `publication_date` metadata from PDF front-matter / Board's Report headers without overwriting verified registry fields silently. |
| `ISS-002` | Pipeline A detects section headers (`Consolidated` vs. `Standalone`) and tags every block/table with `statement_scope` (`CONSOLIDATED`, `STANDALONE`, or `GENERAL`). |
| `ISS-003` | Pipeline B implements dedicated SEC HTML/iXBRL section & anchor extraction (`SECTION_AND_HTML_ANCHOR`) alongside Pipeline A's `PAGE_NUMBER` extraction. |
| `ISS-004` | Pipeline A wraps per-page `PyMuPDF` and `pdfplumber` calls in fault-tolerant handlers to absorb non-fatal PDF syntax warnings on `tcs-ar-fy2024`/`tcs-ar-fy2025`. |
| `ISS-005` | Normalized metadata explicitly preserves `reporting_currency`, `accounting_standard`, `reporting_period_start`, and `reporting_period_end` on every document. |

---

## 4. Duplicate Processing Prevention (Idempotency)

Before running either pipeline on a document:
1. **Registry Lookup:** Check `document_id` and `extraction_status` in `financial_document_registry.csv`.
2. **Checksum Verification:** Recompute the raw file's `sha256_checksum` and compare against the registry (`NFR-007`). Abort if mismatched.
3. **Artifact Check:** If `data/processed/normalized/<document_id>.json` already exists with matching `source_sha256` and `extraction_status == COMPLETED`, skip re-extraction unless an explicit `--force` flag is supplied.
4. **Atomic Write:** Write normalized output to a temporary `.tmp` file, validate against the Pydantic schema, and atomically rename to `<document_id>.json` so partial runs never leave corrupt artifacts.

---

## 5. Required Dependencies (For Phase 3 Implementation)

| Library | Pipeline / Role | Purpose |
| :--- | :--- | :--- |
| `PyMuPDF` (`fitz`) | Pipeline A (PDF) | Fast PDF loading, page-level text extraction, metadata, empty-page detection |
| `pdfplumber` | Pipeline A (PDF) | Table boundary detection and structured row/cell extraction |
| `beautifulsoup4` | Pipeline B (HTML/iXBRL) | HTML DOM navigation, tag cleanup, heading/anchor extraction |
| `lxml` | Pipeline B (HTML/iXBRL) | High-speed HTML/XML parsing backend for BeautifulSoup and XBRL namespaces |
| `pydantic` | Common Schema | Strict schema validation for normalized documents, tables, and citations |
| `pytest` | Testing | Unit, integration, and regression tests for both parsers |
