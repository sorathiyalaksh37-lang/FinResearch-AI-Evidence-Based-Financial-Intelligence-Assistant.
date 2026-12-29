# Data Quality and Validation

This document identifies the key financial reporting challenges across US and Indian filings and establishes data quality and source verification rules for **FinResearch AI**.

---

## 1. Financial Reporting Challenges

### 1. Different Currencies
- **Challenge:** US companies (Apple, Microsoft) report in **U.S. Dollars (USD)**, often in millions, whereas Indian companies (Reliance Industries, TCS) report in **Indian Rupees (INR)**, typically in crores (`₹ Crore`).
- **Impact:** Direct numeric comparisons without explicitly stating currency and scale (millions vs. crores) will mislead users.
- **Mitigation Rule:** Always preserve and display exact currency and scale units as stated in the source table or passage (`FR-010`, `FR-011`). Do not silently convert currencies.

### 2. Different Fiscal Years
- **Challenge:** Apple's fiscal year ends on the last Saturday of September, Microsoft's ends June 30, and Reliance/TCS end March 31.
- **Impact:** "FY2025" refers to different calendar months across these four companies.
- **Mitigation Rule:** Store explicit `reporting_period` date ranges in metadata and require comparative answers to label each company's fiscal year-end clearly (`AC-011`).

### 3. Consolidated vs. Standalone Statements
- **Challenge:** Indian annual reports and exchange filings publish **both Standalone** (parent entity only) and **Consolidated** (parent + subsidiaries) financial statements.
- **Impact:** Mixing standalone revenue from one period with consolidated revenue from another creates invalid comparisons.
- **Mitigation Rule:** Prefer **Consolidated** financial statements for company-level analysis and comparisons, and explicitly tag or state whether a retrieved figure is Consolidated or Standalone.

### 4. Restated Financial Figures
- **Challenge:** Companies occasionally restate prior-year comparative numbers in newer annual reports due to accounting standard updates, discontinued operations, or reclassifications.
- **Impact:** A metric for FY2024 reported in the FY2024 filing may differ slightly from the FY2024 comparative column in the FY2025 filing.
- **Mitigation Rule:** Always cite the specific filing (`document_type` and `fiscal_year`) from which a number was extracted so analysts know whether a figure is as originally reported or restated in a later filing.

### 5. Different Accounting Standards
- **Challenge:** US filings follow **U.S. GAAP**, while Indian filings follow **Ind AS** (Indian Accounting Standards, converged with IFRS).
- **Impact:** Line-item definitions (e.g., revenue recognition, lease accounting, R&D capitalization, or EBITDA conventions) may differ between US GAAP and Ind AS.
- **Mitigation Rule:** Preserve exact line-item terminology from the source filing and avoid assuming identical accounting treatment across jurisdictions.

### 6. PDF Table Extraction Difficulties
- **Challenge:** Financial statements contain multi-level headers, merged cells, footnotes, negative numbers in parentheses `(1,234)`, and wide tables spanning multiple columns.
- **Impact:** Naive text extraction can scramble row labels and column values, corrupting metric extraction.
- **Mitigation Rule:** Validate extracted table text during ingestion, preserve page boundaries, and verify numeric alignment before relying on automated SQL metric extraction.

---

## 2. Source Verification & Data Quality Rules

1. **Official Source Verification:** Every document must originate from SEC EDGAR, NSE India, BSE India, or the company's official Investor Relations portal, with `source_url` recorded.
2. **Machine-Readable Text Check:** Every PDF must contain extractable text across its pages (no image-only scans, per `CON-001` and `FR-002`).
3. **File Integrity Check:** Reject 0-byte, truncated, or password-protected PDFs (`AC-002`).
4. **Page Count & Metadata Completeness:** All 13 fields in [Financial Document Metadata Schema](financial_document_metadata_schema.md) must be populated before indexing.
5. **No Silent Modification:** Numbers, currencies, negative signs, and units must never be rounded or altered during ingestion (`NFR-007`).
6. **Duplicate Prevention:** Prevent ingesting duplicate copies of the exact same filing for the same `company_name`, `document_type`, and `fiscal_year`.
