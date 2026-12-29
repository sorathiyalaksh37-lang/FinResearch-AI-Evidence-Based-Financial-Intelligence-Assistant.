# Dataset Collection Plan

This document outlines the proposed collection strategy for assembling the initial **FinResearch AI** financial document dataset.

> **Status:** Planning only. No files have been downloaded and no ingestion scripts have been written.

---

## 1. Collection Goals

- **Core Annual Corpus:** Collect **3 annual reports per company** across the 4 target companies (**~12 annual reports total**).
- **Supplemental Quarterly & Presentation Corpus (Optional Phase 1 Expansion):** Collect recent quarterly filings (Form 10-Q for US companies, quarterly financial results for Indian companies) and investor presentations to test multi-document synthesis (`FR-009`) and multi-period comparisons (`FR-012`).

---

## 2. Step-by-Step Collection Strategy

### Step 1: Official Portal Retrieval
- **US Companies (Apple, Microsoft):**
  - Retrieve Form 10-K PDFs from the company's Investor Relations SEC Filings page or generate/download official PDFs from SEC EDGAR (`CIK 0000320193` for Apple, `CIK 0000789019` for Microsoft).
- **Indian Companies (Reliance Industries, TCS):**
  - Retrieve Integrated Annual Report PDFs from each company's official Investor Relations portal, cross-checking publication dates and financial result filings against NSE (`RELIANCE`, `TCS`) and BSE (`500325`, `532540`).

### Step 2: Standardized Naming & Directory Organization (Proposed)
Store collected PDFs in a structured local data directory (outside version control if large) organized by country, ticker, and document type:

```text
data/raw/
├── US/
│   ├── AAPL/
│   │   ├── AAPL_10K_FY2024.pdf
│   │   ├── AAPL_10K_FY2025.pdf
│   │   └── AAPL_10K_FY2026.pdf
│   └── MSFT/
│       ├── MSFT_10K_FY2024.pdf
│       ├── MSFT_10K_FY2025.pdf
│       └── MSFT_10K_FY2026.pdf
└── IN/
    ├── RELIANCE/
    │   ├── RELIANCE_AR_FY2024.pdf
    │   ├── RELIANCE_AR_FY2025.pdf
    │   └── RELIANCE_AR_FY2026.pdf
    └── TCS/
        ├── TCS_AR_FY2024.pdf
        ├── TCS_AR_FY2025.pdf
        └── TCS_AR_FY2026.pdf
```

### Step 3: Metadata Registration
- Register each collected PDF into the metadata catalog matching [Financial Document Metadata Schema](financial_document_metadata_schema.md).
- Verify `page_count`, `source_url`, `publication_date`, `fiscal_year`, and `reporting_period` before indexing.

### Step 4: Quality Gate Check
- Run the validation checks defined in [Data Quality and Validation](data_quality_and_validation.md) (machine-readable text check, completeness check, and consolidated vs. standalone verification) before marking `document_status` as `validated`.

---

## 3. Collection Prioritization

1. **Priority 1 (Core Benchmark):** 12 Annual Reports / Form 10-K filings (3 years × 4 companies).
2. **Priority 2 (Quarterly & Multi-Doc Testing):** 4–8 recent Form 10-Q / quarterly result PDFs and 4 recent investor presentations for testing `UC-08` (Multi-Document Retrieval) and `UC-05` (Multi-Period Comparison).
