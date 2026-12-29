# Financial Document Collection Guide

This guide establishes standard operating procedures for collecting, verifying, and cataloging official financial reports for **FinResearch AI**, aligned with [Dataset Collection Plan](dataset_collection_plan.md) and [Data Quality and Validation](data_quality_and_validation.md).

---

## 1. How to Identify an Authentic Annual Report

- **Use Official Sources Only:** Download reports exclusively from:
  - Regulatory filing databases: **SEC EDGAR** (for U.S. Form 10-K) and **NSE India / BSE India** (for Indian exchange filings).
  - Official company **Investor Relations (IR)** portals (`investor.apple.com`, `microsoft.com/investor`, `ril.com/investor-relations`, `tcs.com/investor-relations`).
- **Verify Filing Header & Auditor Sign-Off:** Confirm the document includes the company's legal name, fiscal year-end date, independent auditor's report, and full audited financial statements.
- **Reject Third-Party Mirrors:** Never collect PDFs from study-sharing sites, blogs, or unverified third-party aggregators.

---

## 2. Distinguishing Annual Reports from Quarterly Reports & Presentations

| Document Type | Key Indicators | Action |
| :--- | :--- | :--- |
| **Annual Report / Form 10-K** | Covers full 12-month fiscal year; includes audited financial statements, Item 1A Risk Factors, Item 7 MD&A (US) or Board's Report & BRSR (India). | **Include** in core annual corpus (`document_type = 10-K` or `Annual Report`). |
| **Quarterly Report / Form 10-Q** | Covers Q1, Q2, or Q3 (3-month or 9-month unaudited periods). | **Do not mix** into the 12-report annual baseline; store separately if collected later. |
| **Investor Presentation** | Slide deck format; high-level bullets and charts without full audited notes. | **Do not use** as a substitute for an annual report. |

---

## 3. Selecting Consolidated vs. Standalone Statements

- Indian Integrated Annual Reports (Reliance Industries, TCS) include **both** Consolidated (parent + subsidiaries) and Standalone (parent entity only) financial statements.
- **Standard Rule:** Always prioritize **Consolidated** financial statements for company-level research and cross-company comparisons.
- **Metadata Tagging:** In the manifest and SQL metadata, record `Consolidated & Standalone` when the PDF contains both sections, and ensure metric extraction explicitly tags `statement_scope = Consolidated` or `Standalone`.

---

## 4. Handling Different Fiscal-Year Calendars

Never assume "FY2025" means the same calendar months across companies:
- **Apple Inc.:** Ends on the last Saturday of September (e.g., FY2026 ended `2026-09-26`).
- **Microsoft Corporation:** Runs `July 1 – June 30` (e.g., FY2026 ended `2026-06-30`).
- **Reliance Industries & TCS:** Run `April 1 – March 31` (e.g., FY2026 / FY2025-26 ended `2026-03-31`).

Always record both `fiscal_year` (e.g., `FY2026`) and the explicit date range in `reporting_period`.

---

## 5. Recording Unavailable Reports

If a target report is not yet published or cannot be located on official portals:
- Set `availability_status` in `data/metadata/financial_document_collection_manifest.csv` to `not_yet_published`, `not_found`, or `verification_required`.
- Document the reason and recommended alternative period (e.g., shifting the 3-year window back by one fiscal year) in the `notes` column rather than silently omitting the row or inventing a URL.

---

## 6. Preserving Original Downloaded Files

- Save downloaded PDFs into their exact `planned_local_file_path` (e.g., `data/raw/US/AAPL/AAPL_10K_FY2025.pdf`).
- **Never edit, re-save, compress, or overwrite** original downloaded PDFs, as altering PDFs can shift page numbers and break `page_number` citation integrity.

---

## 7. Avoiding Duplicate Documents

- Check `document_id` (e.g., `aapl-10k-fy2025`) and `(company_name, document_type, fiscal_year)` in the manifest before downloading.
- If a company publishes both a Form 10-K on SEC EDGAR and a glossy "Annual Report" wrapper on IR, use the **Form 10-K** PDF as the single authoritative U.S. annual filing to avoid duplicate chunk indexing.

---

## 8. Recording Source URLs and Publication Information

- Record the exact official landing or filing URL in `source_url` and the verification date (`YYYY-MM-DD`) in `verification_date`.
- Where SEC EDGAR provides an exact filing date (e.g., `2025-10-31`), record it in `publication_date`. Where an Indian IR portal does not display the exact upload date on the index page, leave `publication_date` blank during pre-collection and populate it from the report cover / Board's Report / BSE/NSE filing timestamp at download time.

---

## 9. Handling PDF and HTML Reports

- **Native PDF Available (Reliance, TCS, Apple/Microsoft IR):** Download the machine-readable PDF directly. Verify text is selectable (not scanned images) before indexing.
- **HTML-Primary SEC Filings (SEC EDGAR 10-K):** SEC EDGAR hosts primary 10-K filings in HTML/iXBRL, while Apple and Microsoft IR portals also provide official PDF exports of their 10-K filings. Prefer the official IR-hosted 10-K PDF; if converting an official SEC EDGAR HTML filing to PDF locally, record the conversion in `notes` and preserve the resulting PDF as the canonical file for page-number consistency.

---

## 10. Download Procedure and Validation Approach (Step 2.2)

### Download & Directory Convention
Save each annual report into `data/raw/<company>/<FY>/<TICKER>_<FY>_Annual_Report.pdf` (e.g., `data/raw/reliance/FY2026/RELIANCE_FY2026_Annual_Report.pdf`). Never overwrite an existing file without first checking its SHA-256 checksum.

### Post-Download Validation Checklist
Every downloaded PDF must pass the following checks before being recorded in `data/metadata/downloaded_document_inventory.csv`:
1. File exists and is non-empty (`file_size_bytes > 0`).
2. Starts with `%PDF-` header and ends with `%%EOF` trailer.
3. Opens cleanly in a PDF metadata parser (e.g., `CGPDFDocument` / PyMuPDF) without encryption errors.
4. Exact `page_count` and `file_size_bytes` recorded (without extracting or altering text).
5. `sha256_checksum` computed and compared across all downloaded files to verify zero duplicates.
6. If a target URL returns HTTP 403 / bot-protection or only hosts HTML/iXBRL, do **not** bypass access controls or fabricate a PDF—record `not_downloaded` in the inventory with the exact reason.
