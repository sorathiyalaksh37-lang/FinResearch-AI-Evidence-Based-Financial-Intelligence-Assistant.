# Phase 2 – Dataset Integrity & Quality Audit Report

**Audit Date:** 2026-12-29  
**Scope:** All 12 canonical annual financial reports registered in [financial_document_registry.csv](../data/metadata/financial_document_registry.csv)  
**Overall Dataset Readiness Decision:** **PASS (Ready for Phase 3 Ingestion with Documented Controls)**

---

## 1. Executive Summary

A comprehensive physical, metadata, content-suitability, reporting-consistency, and citation-readiness audit was conducted across all **12 collected annual reports** (`6` Indian Integrated Annual Report PDFs and `6` U.S. SEC Form 10-K HTML/iXBRL filings).

- **12 / 12** documents passed physical file existence, size, format, and SHA-256 checksum verification (`0` duplicates, `0` failed files).
- **6 / 6** PDFs opened cleanly without encryption and had `0` empty/unreadable pages (`1,488` total pages), containing Consolidated & Standalone statements, Balance Sheets, P&L, Cash Flows, MD&A, Notes, and Risk disclosures.
- **6 / 6** HTML/iXBRL filings had complete `<html>...</html>` structure, inline XBRL tags, `1,453–2,424` HTML `id=` anchors per filing, and all expected Form 10-K sections.
- **0** documents failed (`FAIL = 0`); **0** documents require blocking manual review (`MANUAL_REVIEW = 0`). Five operational warnings/controls are logged in [dataset_quality_issues.csv](../data/metadata/dataset_quality_issues.csv) for Phase 3 ingestion.

---

## 2. Dataset Composition

| Company | Ticker | Country | Format | Fiscal Years | Currency | Accounting Standard | Reporting Basis |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Apple Inc. | `AAPL` | United States | `HTML_IXBRL` (3) | `FY2024–FY2026` | `USD` | `U.S. GAAP` | `CONSOLIDATED` |
| Microsoft Corporation | `MSFT` | United States | `HTML_IXBRL` (3) | `FY2024–FY2026` | `USD` | `U.S. GAAP` | `CONSOLIDATED` |
| Reliance Industries Limited | `RELIANCE` | India | `PDF` (3) | `FY2024–FY2026` | `INR` | `Ind AS` | `BOTH` |
| Tata Consultancy Services Limited | `TCS` | India | `PDF` (3) | `FY2024–FY2026` | `INR` | `Ind AS` | `BOTH` |

Total collection size: **`136,283,560` bytes** (~129.97 MiB).

---

## 3. File Integrity Results — **PASS**

All 12 files under `data/raw/` were audited against [financial_document_registry.csv](../data/metadata/financial_document_registry.csv) and [downloaded_document_inventory.csv](../data/metadata/downloaded_document_inventory.csv):
- **Existence & Extension Match:** `12 / 12` files exist at their recorded paths with matching extensions (`.pdf` / `.htm`).
- **Exact Byte Size Match:** `12 / 12` match recorded `file_size_bytes`.
- **SHA-256 Recalculation:** `12 / 12` recalculated SHA-256 digests match both CSVs with `12` unique checksums (`0` duplicates).

---

## 4. Metadata Consistency Results — **PASS** (with 1 minor `WARNING`)

- **Cross-CSV Consistency:** `12 / 12` `document_id` values, `local_file_path` values, `file_size_bytes`, and `sha256_checksum` values match across the manifest, inventory, and canonical registry.
- **Schema Normalization:** `file_format` (`PDF` / `HTML_IXBRL`), `reporting_basis` (`CONSOLIDATED` / `BOTH`), and `citation_reference_type` (`PAGE_NUMBER` / `SECTION_AND_HTML_ANCHOR`) are consistently applied.
- **Warning (`ISS-001`):** `publication_date` is blank for the 6 Indian Integrated Annual Reports because exact Board's Report/exchange dates have not been extracted from inside the PDFs yet.

---

## 5. PDF Quality Results — **PASS** (with 1 minor `WARNING`)

Scanned via macOS `PDFKit` (`CGPDFDocument` / `PDFDocument`) across all `1,488` pages without saving extracted text:

| `document_id` | Pages | Empty Pages | Encrypted | Status |
| :--- | :---: | :---: | :---: | :--- |
| `reliance-ar-fy2024` | 159 | 0 | `false` | **PASS** |
| `reliance-ar-fy2025` | 146 | 0 | `false` | **PASS** |
| `reliance-ar-fy2026` | 147 | 0 | `false` | **PASS** |
| `tcs-ar-fy2024` | 340 | 0 | `false` | **PASS** (minor CG log warning) |
| `tcs-ar-fy2025` | 336 | 0 | `false` | **PASS** (minor CG log warning) |
| `tcs-ar-fy2026` | 360 | 0 | `false` | **PASS** |

- **Warning (`ISS-004`):** CoreGraphics logged a non-fatal PDF syntax message while scanning `tcs-ar-fy2024`/`tcs-ar-fy2025`, though all pages (`340` and `336`) opened cleanly with `0` empty pages. Phase 3 should verify both files with `PyMuPDF` and `pdfplumber`.

---

## 6. HTML/iXBRL Quality Results — **PASS**

Inspected all 6 SEC EDGAR Form 10-K filings in memory:

| `document_id` | Complete `<html>...</html>` | iXBRL Tags | HTML `id=` Anchors | SEC Accession Number | Status |
| :--- | :---: | :---: | :---: | :--- | :--- |
| `aapl-10k-fy2024` | `true` | `true` | 1,453 | `0000320193-24-000123` | **PASS** |
| `aapl-10k-fy2025` | `true` | `true` | 1,453 | `0000320193-25-000079` | **PASS** |
| `aapl-10k-fy2026` | `true` | `true` | 1,566 | `0000320193-26-000026` | **PASS** |
| `msft-10k-fy2024` | `true` | `true` | 2,381 | `0000950170-24-087843` | **PASS** |
| `msft-10k-fy2025` | `true` | `true` | 2,363 | `0000950170-25-100235` | **PASS** |
| `msft-10k-fy2026` | `true` | `true` | 2,424 | `0001193125-26-323660` | **PASS** |

---

## 7. Financial Statement Content Suitability — **PASS**

Lightweight in-memory keyword/section checks confirmed all expected financial report components are present in **12 / 12** documents:
- **6 / 6 PDFs (Reliance & TCS):** Verified presence of `Consolidated` and `Standalone` statements, `Balance Sheet`, `Profit and Loss`, `Cash Flows`, `Management Discussion & Analysis`, `Notes / Accounting Policies`, and `Risk` sections.
- **6 / 6 HTML/iXBRL (Apple & Microsoft):** Verified presence of company name, `10-K`, `Statements of Operations` / `Income Statements`, `Balance Sheets`, `Cash Flows`, `MD&A`, `Risk Factors`, and `Notes to Consolidated Financial Statements / Accounting Policies`.

---

## 8. Reporting-Period Consistency — **PASS** (with `WARNING` for Cross-Market Comparisons)

- Apple (`USD`, `U.S. GAAP`, `CONSOLIDATED`, Sep fiscal year-end) and Microsoft (`USD`, `U.S. GAAP`, `CONSOLIDATED`, Jun 30 fiscal year-end) are accurately represented.
- Reliance and TCS (`INR`, `Ind AS`, `BOTH` with Consolidated primary, Mar 31 fiscal year-end) are accurately represented.
- **Warning (`ISS-002`, `ISS-005`):** Cross-market queries comparing US and Indian companies must explicitly surface currency, scale, accounting standard, fiscal-period dates, and Consolidated vs. Standalone scope.

---

## 9. Citation Readiness — **PASS** (with `WARNING` for Dual-Format Parser)

- **PDFs (6/6):** Ready for `PAGE_NUMBER` citations (`document_id`, `local_file_path`, exact `page_count`, 0 empty pages).
- **HTML/iXBRL (6/6):** Ready for `SECTION_AND_HTML_ANCHOR` citations (`document_id`, `SEC_accession_number`, `source_url`, `1,453–2,424` HTML `id=` anchors). No artificial page numbers were created.
- **Warning (`ISS-003`):** Phase 3 ingestion must implement an HTML/iXBRL section/anchor parser alongside `PyMuPDF`/`pdfplumber`.

---

## 10. Issues and Risks

All 5 identified operational items (`ISS-001` through `ISS-005`, severity `LOW` to `MEDIUM`, `0` `HIGH`/`CRITICAL` blockers) are logged in [dataset_quality_issues.csv](../data/metadata/dataset_quality_issues.csv).

---

## 11. Recommended Corrective Actions (For Phase 3)

1. Implement dual-format ingestion: `PyMuPDF`/`pdfplumber` for `PDF` and BeautifulSoup/lxml iXBRL parser for `HTML_IXBRL` (`ISS-003`).
2. Tag Indian financial statement chunks/metrics with `statement_scope` (`Consolidated` vs. `Standalone`) and default company comparisons to `Consolidated` (`ISS-002`).
3. Extract and backfill `publication_date` for the 6 Indian Integrated Annual Reports during Phase 3 metadata parsing (`ISS-001`).
4. Validate `tcs-ar-fy2024` and `tcs-ar-fy2025` with `PyMuPDF`/`pdfplumber` during Phase 3 ingestion (`ISS-004`).
5. Enforce explicit currency, unit, accounting standard, and fiscal period labels in RAG prompts and comparison outputs (`ISS-005`).

---

## 12. Final Dataset Readiness Decision

**PASS — Ready for Phase 3 (Document Ingestion & Parsing).**  
All 12 source documents are authentic, unencrypted, complete, and SHA-256 verified, with zero blocking defects.
