# Phase 5 – Step 5.6: SQL-Based Financial Metric Retrieval Report

**Date:** 2027-01-01  
**Project:** FinResearch AI – Financial Research Assistant  
**Database:** PostgreSQL `18.7` + `pgvector 1.0.0` (`finresearch`)

---

## 1. Implementation Summary & Source-Data Audit Findings

Step 5.6 implemented structured SQL financial metric storage, extraction, and retrieval (`financial_metrics` via migration `003_add_financial_metrics.sql`).

- **iXBRL Coverage (`AAPL`, `MSFT`):** `6` SEC 10-K filings provide non-dimensional, non-nil US GAAP facts across `FY2024`–`FY2026` (`REVENUE`, `COST_OF_REVENUE`, `GROSS_PROFIT`, `OPERATING_EXPENSES`, `OPERATING_INCOME`, `NET_INCOME`, `DILUTED_EPS`, `BASIC_EPS`, `TOTAL_ASSETS`, `TOTAL_LIABILITIES`, `TOTAL_EQUITY`, `OPERATING_CASH_FLOW`, `CAPITAL_EXPENDITURE`, `INCOME_TAX_EXPENSE`, and `INTEREST_EXPENSE` for MSFT FY2024).
- **TCS PDF Coverage:** `tcs-ar-fy2024_p0055_t000` (`p.55`) and `tcs-ar-fy2026_p0035_t000` (`p.35`) provide verified `CONSOLIDATED` and `STANDALONE` rows (`REVENUE`, `OPERATING_EXPENSES`, `INTEREST_EXPENSE`, `INCOME_TAX_EXPENSE`, `NET_INCOME`) across `FY2024`–`FY2026` in `INR crores`.
- **Reliance PDF Limitation:** Reliance's normalized `pdfplumber` tables (`reliance-ar-fy2024..fy2026`) separated numeric columns from row labels, leaving numeric-only tables without in-table row labels; per project integrity rules, no values were guessed or fabricated.

---

## 2. Files Created & Modified

- **Created:**
  - [003_add_financial_metrics.sql](../backend/app/db/migrations/003_add_financial_metrics.sql)
  - [financial_metric_registry.py](../backend/app/retrieval/financial_metric_registry.py)
  - [financial_metric_extractor.py](../backend/app/db/financial_metric_extractor.py)
  - [financial_metric_retrieval.py](../backend/app/retrieval/financial_metric_retrieval.py)
  - [test_financial_metric_registry.py](../backend/tests/unit/test_financial_metric_registry.py)
  - [test_financial_metric_extraction.py](../backend/tests/unit/test_financial_metric_extraction.py)
  - [test_financial_metric_retrieval.py](../backend/tests/unit/test_financial_metric_retrieval.py)
  - [test_financial_metric_integration.py](../backend/tests/integration/test_financial_metric_integration.py)
  - [sql_financial_metric_retrieval.md](../docs/sql_financial_metric_retrieval.md)
  - `reports/phase5_step5_6_sql_financial_metric_retrieval_report.md`
- **Modified:**
  - [README.md](../README.md) (updated Step 5.6 status and links)

---

## 3. Extraction, Idempotency & Real-Data Queries (`13` Queries)

- **Extraction (`financial_metric_extractor`):** `extracted = 194`, `rejected = 825` (dimensional/segment/quarterly/nil/unsupported-period facts), `inserted = 194`, `updated = 0`, `skipped = 0`. Second run: `inserted = 0`, `updated = 0`, `skipped = 194`.

| # | Query | Status | Result (`normalized_value` & `unit`) | Citation |
| :-: | :--- | :---: | :--- | :--- |
| 1 | Apple's revenue in FY2024 | `FOUND` | `391035000000.000000 USD` (`raw=391,035`) | `#f-66` (`0000320193-24-000123`) |
| 2 | Apple's net income in FY2025 | `FOUND` | `112010000000.000000 USD` (`raw=112,010`) | `#f-114` (`0000320193-25-000079`) |
| 3 | Microsoft's net income in FY2024 | `FOUND` | `88136000000.000000 USD` (`raw=88,136`) | `#F_3c4d16...` (`0000950170-24-087843`) |
| 4 | Microsoft's revenue in FY2025 | `FOUND` | `281724000000.000000 USD` (`raw=281,724`) | `#F_54f7ed...` (`0000950170-25-100235`) |
| 5 | Reliance's revenue in FY2024 | `NOT_FOUND` | Unavailable in structured PDF tables | — |
| 6 | Reliance's net income in FY2025 | `NOT_FOUND` | Unavailable in structured PDF tables | — |
| 7 | TCS consolidated revenue in FY2024 | `FOUND` | `240893.000000 INR crores` (`raw=2,40,893`) | `p.55` (`tcs-ar-fy2024_p0055_t000`) |
| 8 | TCS consolidated net income in FY2025 | `FOUND` | `48797.000000 INR crores` (`raw=48,797`) | `p.35` (`tcs-ar-fy2026_p0035_t000`) |
| 9 | TCS standalone revenue in FY2025 | `FOUND` | `214853.000000 INR crores` (`raw=2,14,853`) | `p.35` (`tcs-ar-fy2026_p0035_t000`) |
| 10 | Microsoft operating income in FY2025 | `FOUND` | `128528000000.000000 USD` (`raw=128,528`) | `#F_73173a...` (`0000950170-25-100235`) |
| 11 | Apple diluted EPS in FY2024 | `FOUND` | `6.080000 USD per share` (`raw=6.08`) | `#f-108` (`0000320193-24-000123`) |
| 12 | Apple total assets in FY2026 | `FOUND` | `404548000000.000000 USD` (`raw=404,548`) | `#f-181` (`0000320193-26-000026`) |
| 13 | Microsoft operating cash flow in FY2025 | `FOUND` | `136162000000.000000 USD` (`raw=136,162`) | `#F_18e56d...` (`0000950170-25-100235`) |

---

## 4. Test Results, Database Integrity & Boundary Confirmation

- **Step 5.6 Tests (`6` unit + `1` isolated PostgreSQL integration test):** **`7 passed in 0.49s`**.
- **Full Regression Suite (`PYTHONPATH=. pytest -q backend/tests/`):** **`107 passed, 5 warnings in 12.70s`** (`0` failed, `0` skipped).
- **Database Integrity (`ingest_all --verify-only` & `migrator status`):** `15,804` chunks, `15,804` embeddings (`768`-d unchanged), `0` missing/orphan embeddings, `0` citation errors, migrations `001`, `002`, `003` valid (`194` rows in `financial_metrics`).
- **Boundary Confirmation:** Step 5.7 (Hybrid retrieval evaluation & optimization) and LLM answer generation were **not** started.
