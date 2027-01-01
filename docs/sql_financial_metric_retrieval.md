# SQL-Based Financial Metric Retrieval (Phase 5, Step 5.6)

This document describes the structured PostgreSQL financial metric extraction and retrieval subsystem in **FinResearch AI**.

---

## 1. Purpose & Data Model (`003_add_financial_metrics.sql`)

Dense embeddings and FTS retrieve text passages, whereas `financial_metrics` stores exact `NUMERIC(24, 6)` values, units, scales, fiscal periods, reporting bases, and source citations extracted from verified iXBRL facts and structured PDF summary tables.

- **Key Columns:** `metric_id` (PK), `source_record_hash` (`CHAR(64) UNIQUE`), `document_id`, `ticker_symbol`, `company_name`, `metric_code`, `metric_name`, `source_concept`, `raw_value`, `normalized_value` (`NUMERIC(24, 6)`), `currency`, `unit`, `scale_multiplier` (`NUMERIC(20, 6)`), `fiscal_year`, `period_start`, `period_end`, `period_type` (`duration` / `instant`), `reporting_basis` (`CONSOLIDATED` / `STANDALONE` / `GENERAL`), `accounting_standard`, `context_ref`, `unit_ref`, `source_format`, `source_table_id`, `source_page_number`, `source_html_anchor`, `accession_number`, `source_fact_identifier`, `validation_status`, `is_nil`, `is_restated`, `source_metadata` (`JSONB`).
- **Constraints & Indexes:** Enforces PDF (`source_page_number >= 1`, no HTML anchor/accession) and HTML/iXBRL (`source_page_number IS NULL`, non-null `source_html_anchor`) citation checks, plus indexes on `(ticker_symbol, metric_code, fiscal_year)`, `document_id`, `reporting_basis`, `accounting_standard`, `period_end`, and `source_fact_identifier`.

---

## 2. Extraction, Canonical Mapping & Limitations

- **Registry ([financial_metric_registry.py](../backend/app/retrieval/financial_metric_registry.py)):** Deterministic mappings for `16` canonical metric codes (`REVENUE`, `COST_OF_REVENUE`, `GROSS_PROFIT`, `OPERATING_EXPENSES`, `OPERATING_INCOME`, `NET_INCOME`, `DILUTED_EPS`, `BASIC_EPS`, `TOTAL_ASSETS`, `TOTAL_LIABILITIES`, `TOTAL_EQUITY`, `OPERATING_CASH_FLOW`, `CAPITAL_EXPENDITURE`, `FREE_CASH_FLOW`, `INCOME_TAX_EXPENSE`, `INTEREST_EXPENSE`).
- **iXBRL Extraction (`extract_ixbrl_metrics`):** Extracts non-dimensional, non-nil US GAAP facts from `aapl-*` and `msft-*` normalized JSONs, mapping `fiscal_year` from actual `period_end`/`instant_date` against each company's fiscal calendar (`AAPL`: Sept; `MSFT`: Jun 30).
- **PDF Table Extraction (`extract_pdf_summary_metrics`):** Extracts verified `STANDALONE` and `CONSOLIDATED` metrics from TCS Board's Report summary tables (`tcs-ar-fy2024_p0055_t000`, `tcs-ar-fy2026_p0035_t000`) with explicit `(₹ crore)` unit verification (`INR crores`, `scale_multiplier = 10000000`).
- **Reliance PDF Limitation:** `pdfplumber` extracted Reliance's statement tables without row labels inside the table structure (values-only columns); therefore Reliance metrics are **not** fabricated and return `NOT_FOUND` in SQL lookup until dedicated coordinate-based PDF table alignment is added.

---

## 3. Parameterized SQL Retrieval (`financial_metric_retrieval.py`)

- `retrieve_financial_metrics(FinancialMetricQuery)` executes parameterized SQL (`= %s` / `= ANY(%s)`) via `get_pooled_connection()` with `SET LOCAL statement_timeout`, detects conflicting distinct values (`CONFLICT_DETECTED`), and preserves `Decimal` precision without currency conversion.
- `retrieve_metrics_for_query(query_text)` reuses `preprocess_query()` from Step 5.3, returning `FOUND`, `NOT_FOUND`, `UNSUPPORTED_METRIC`, `AMBIGUOUS_QUERY`, `CONFLICT_DETECTED`, or `DB_ERROR`.
