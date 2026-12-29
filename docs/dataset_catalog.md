# FinResearch AI – Dataset Catalog

This catalog summarizes the canonical, validated source dataset registered in [financial_document_registry.csv](../data/metadata/financial_document_registry.csv).

> **Processing Status:** All 12 documents are **raw source documents** (`document_status = VALIDATED`, `extraction_status = NOT_STARTED`). No text extraction, OCR, chunking, embedding generation, or SQL ingestion has been performed yet.

---

## 1. Dataset Overview

- **Total Documents:** 12 annual reports / Form 10-K filings
- **Total Companies:** 4 (2 United States, 2 India)
- **Reporting Periods:** 3 fiscal years per company (`FY2024`, `FY2025`, `FY2026`)
- **Total Collection Size:** `136,283,560` bytes (~129.97 MiB)
- **Integrity:** 100% verified against SHA-256 checksums (`12` unique checksums, `0` duplicates)

---

## 2. Target Companies & Reporting Coverage

| Company | Ticker | Country | Industry | Fiscal Year Cycle | Currency | Accounting Standard | Reporting Basis |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Apple Inc.** | `AAPL` | United States | Consumer Technology & Services | Ends last Saturday of September | `USD` | `U.S. GAAP` | `CONSOLIDATED` |
| **Microsoft Corporation** | `MSFT` | United States | Enterprise Software & Cloud | July 1 – June 30 | `USD` | `U.S. GAAP` | `CONSOLIDATED` |
| **Reliance Industries Limited** | `RELIANCE` | India | Diversified Conglomerate | April 1 – March 31 | `INR` | `Ind AS` | `BOTH` (Consolidated primary) |
| **Tata Consultancy Services Limited** | `TCS` | India | IT Services & Consulting | April 1 – March 31 | `INR` | `Ind AS` | `BOTH` (Consolidated primary) |

---

## 3. Canonical Document Records (12 Filings)

| `document_id` | Company | `fiscal_year` | `reporting_period_start` → `end` | `file_format` | `page_count` | `file_size_bytes` | `citation_reference_type` |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `aapl-10k-fy2024` | Apple Inc. | `FY2024` | `2023-10-01` → `2024-09-28` | `HTML_IXBRL` | — | `1,503,889` | `SECTION_AND_HTML_ANCHOR` |
| `aapl-10k-fy2025` | Apple Inc. | `FY2025` | `2024-09-29` → `2025-09-27` | `HTML_IXBRL` | — | `1,520,317` | `SECTION_AND_HTML_ANCHOR` |
| `aapl-10k-fy2026` | Apple Inc. | `FY2026` | `2025-09-28` → `2026-09-26` | `HTML_IXBRL` | — | `1,650,112` | `SECTION_AND_HTML_ANCHOR` |
| `msft-10k-fy2024` | Microsoft Corp. | `FY2024` | `2023-07-01` → `2024-06-30` | `HTML_IXBRL` | — | `6,861,020` | `SECTION_AND_HTML_ANCHOR` |
| `msft-10k-fy2025` | Microsoft Corp. | `FY2025` | `2024-07-01` → `2025-06-30` | `HTML_IXBRL` | — | `8,158,176` | `SECTION_AND_HTML_ANCHOR` |
| `msft-10k-fy2026` | Microsoft Corp. | `FY2026` | `2025-07-01` → `2026-06-30` | `HTML_IXBRL` | — | `8,585,610` | `SECTION_AND_HTML_ANCHOR` |
| `reliance-ar-fy2024` | Reliance Industries | `FY2024` | `2023-04-01` → `2024-03-31` | `PDF` | `159` | `15,471,517` | `PAGE_NUMBER` |
| `reliance-ar-fy2025` | Reliance Industries | `FY2025` | `2024-04-01` → `2025-03-31` | `PDF` | `146` | `11,762,229` | `PAGE_NUMBER` |
| `reliance-ar-fy2026` | Reliance Industries | `FY2026` | `2025-04-01` → `2026-03-31` | `PDF` | `147` | `9,681,400` | `PAGE_NUMBER` |
| `tcs-ar-fy2024` | TCS | `FY2024` | `2023-04-01` → `2024-03-31` | `PDF` | `340` | `16,745,229` | `PAGE_NUMBER` |
| `tcs-ar-fy2025` | TCS | `FY2025` | `2024-04-01` → `2025-03-31` | `PDF` | `336` | `23,905,717` | `PAGE_NUMBER` |
| `tcs-ar-fy2026` | TCS | `FY2026` | `2025-04-01` → `2026-03-31` | `PDF` | `360` | `30,438,344` | `PAGE_NUMBER` |

---

## 4. Distributions & Source Portals

- **File Format Distribution:** `6` `PDF` documents (Reliance & TCS; `1,488` total pages) and `6` `HTML_IXBRL` documents (Apple & Microsoft Form 10-Ks).
- **Reporting Currency Distribution:** `6` `USD` filings and `6` `INR` filings.
- **Accounting Framework Distribution:** `6` `U.S. GAAP` filings and `6` `Ind AS` filings.
- **Reporting Basis Distribution:** `6` `CONSOLIDATED` (US Form 10-Ks) and `6` `BOTH` (Indian Integrated Annual Reports containing both Consolidated and Standalone statements; **Consolidated** is designated as primary for company-level comparisons).
- **Official Sources:**
  - **SEC EDGAR:** Authoritative source for all 6 Apple and Microsoft Form 10-K filings (with SEC accession numbers recorded).
  - **Reliance Industries Investor Relations (`ril.com`):** Authoritative source for Reliance FY2024–FY2026 Integrated Annual Reports.
  - **TCS Investor Relations (`tcs.com` / `ar.tcs.com`):** Authoritative source for TCS FY2024–FY2026 Integrated Annual Reports.

---

## 5. Citation Reference Strategy

FinResearch AI enforces format-accurate citation references so every claim maps directly to the original source structure without fabricating page numbers:

- **`PAGE_NUMBER` (6 PDFs):** Native PDF files have fixed physical page boundaries (`1` to `page_count`), enabling exact page-level citations (`[Document, p. X]`).
- **`SECTION_AND_HTML_ANCHOR` (6 HTML/iXBRL 10-Ks):** SEC EDGAR HTML/iXBRL filings are continuous reflowable web documents without fixed physical pages. Rather than inventing artificial page numbers, citations for these filings will reference the SEC Form 10-K Item/Section heading and HTML anchor/element ID.

---

## 6. Current Dataset Limitations

1. **Dual-Format Ingestion Required:** The Phase 2 ingestion pipeline must support both PDF (`PyMuPDF`/`pdfplumber`) and SEC HTML/iXBRL parsing.
2. **Indian Report `publication_date`:** Blank for the 6 Indian Integrated Annual Reports because exact Board's Report/exchange filing dates have not yet been extracted from inside the PDFs.
3. **Cross-Market Comparison Care:** Comparisons between US (`USD`, `U.S. GAAP`, Sep/Jun FY-end) and Indian (`INR`, `Ind AS`, Mar FY-end) companies must explicitly label currency, scale, accounting standard, and fiscal period dates.

---

## 7. Dataset Directory Structure

```text
data/
├── metadata/
│   ├── downloaded_document_inventory.csv
│   ├── financial_document_collection_manifest.csv
│   └── financial_document_registry.csv
└── raw/
    ├── apple/
    │   ├── FY2024/AAPL_FY2024_10K.htm
    │   ├── FY2025/AAPL_FY2025_10K.htm
    │   └── FY2026/AAPL_FY2026_10K.htm
    ├── microsoft/
    │   ├── FY2024/MSFT_FY2024_10K.htm
    │   ├── FY2025/MSFT_FY2025_10K.htm
    │   └── FY2026/MSFT_FY2026_10K.htm
    ├── reliance/
    │   ├── FY2024/RELIANCE_FY2024_Annual_Report.pdf
    │   ├── FY2025/RELIANCE_FY2025_Annual_Report.pdf
    │   └── FY2026/RELIANCE_FY2026_Annual_Report.pdf
    └── tcs/
        ├── FY2024/TCS_FY2024_Annual_Report.pdf
        ├── FY2025/TCS_FY2025_Annual_Report.pdf
        └── FY2026/TCS_FY2026_Annual_Report.pdf
```
