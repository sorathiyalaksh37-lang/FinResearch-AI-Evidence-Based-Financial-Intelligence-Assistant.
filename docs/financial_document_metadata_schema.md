# Financial Document Metadata Schema

This document defines the standardized metadata schema for every financial document registered in **FinResearch AI**. This schema supports `FR-003` (Financial Document Metadata Extraction), SQL-filtered retrieval, and page-level source citations (`FR-014`).

---

## 1. Schema Definition

| Field Name | Data Type (Logical) | Required | Description | Example Value |
| :--- | :--- | :--- | :--- | :--- |
| `document_id` | String (UUID / Slug) | Yes | Unique primary identifier for the document | `aapl-10k-fy2025` |
| `company_name` | String | Yes | Official legal or standard company name | `Apple Inc.` |
| `ticker_symbol` | String | Yes | Primary exchange ticker or scrip symbol | `AAPL` |
| `country` | String (ISO / Name) | Yes | Country of primary listing / headquarters | `United States` |
| `industry` | String | Yes | Primary industry classification | `Consumer Technology & Services` |
| `document_type` | Enum / String | Yes | Filing category (`10-K`, `10-Q`, `Annual Report`, `Quarterly Results`, `Investor Presentation`) | `10-K` |
| `fiscal_year` | String / Integer | Yes | Company fiscal year label | `FY2025` |
| `reporting_period` | String | Yes | Specific period covered (e.g., full year or quarter end) | `FY2025 (Ended Sep 27, 2025)` |
| `publication_date` | Date (`YYYY-MM-DD`) | Yes | Official filing or publication date | `2025-10-31` |
| `source_url` | String (URL) | Yes | Official SEC EDGAR, NSE, BSE, or IR source URL | `https://www.sec.gov/edgar/browse/?CIK=0000320193` |
| `local_file_path` | String | Yes | Relative path to the stored PDF in the workspace | `data/raw/US/AAPL/AAPL_10K_FY2025.pdf` |
| `page_count` | Integer | Yes | Total number of pages in the PDF | `120` |
| `document_status` | Enum / String | Yes | Lifecycle state (`planned`, `downloaded`, `validated`, `indexed`, `failed`) | `planned` |

---

## 2. Allowed `document_status` Values

- `planned`: Target document identified in collection plan; not yet downloaded.
- `downloaded`: PDF retrieved from official source; pending validation.
- `validated`: Passed PDF readability, completeness, and metadata checks.
- `indexed`: Text extracted, chunked, embedded, and stored in SQL + vector index.
- `failed`: Validation or ingestion failed (requires inspection or replacement).

---

## 3. Usage in RAG & SQL Architecture

- **Pre-Filtering:** `company_name`, `ticker_symbol`, `country`, `document_type`, and `fiscal_year` allow users and the query router to narrow vector search to specific companies or periods.
- **Citation Formatting:** `company_name`, `document_type`, `fiscal_year`, and `page_count` (validated against chunk `page_number`) ensure citations are accurate and never reference non-existent pages (`NFR-011`).
- **Auditability:** `source_url` and `publication_date` allow analysts to trace any local PDF back to the authoritative regulatory or IR filing.
