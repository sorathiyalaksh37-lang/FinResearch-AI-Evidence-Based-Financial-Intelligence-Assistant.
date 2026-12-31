# Phase 5 – Step 5.3: Metadata Filtering & Query Preprocessing Report

**Date:** 2026-12-31  
**Project:** FinResearch AI – Financial Research Assistant  
**Database:** PostgreSQL `18.7` + `pgvector 1.0.0` (`finresearch`)

---

## 1. Implementation Summary

Step 5.3 implemented deterministic query preprocessing (`query_preprocessor.py`), a financial metric alias catalog (`metric_aliases.py`), and a shared parameterized metadata filter schema (`metadata_filter.py`) integrated into both `vector_search.py` (dense) and `fts_search.py` (FTS). RRF fusion, cross-encoder reranking, and SQL metric retrieval were **not** started.

---

## 2. Files Created and Modified

- **Created:**
  - [metadata_filter.py](../backend/app/retrieval/metadata_filter.py)
  - [metric_aliases.py](../backend/app/retrieval/metric_aliases.py)
  - [query_preprocessor.py](../backend/app/retrieval/query_preprocessor.py)
  - [test_query_preprocessor_and_filters.py](../backend/tests/unit/test_query_preprocessor_and_filters.py)
  - [test_shared_filter_integration.py](../backend/tests/integration/test_shared_filter_integration.py)
  - [query_preprocessing_and_metadata_filtering.md](../docs/query_preprocessing_and_metadata_filtering.md)
  - `reports/phase5_step5_3_metadata_filtering_and_query_preprocessing_report.md`
- **Modified:**
  - [vector_search.py](../backend/app/retrieval/vector_search.py) (added `filters: SharedMetadataFilter | None = None`)
  - [fts_search.py](../backend/app/retrieval/fts_search.py) (added `FTSSearchFilters.to_shared_filter()` and `SharedMetadataFilter` support)
  - [README.md](../README.md) (updated Step 5.3 status and links)

---

## 3. Real-Data Validation (`10` Representative Questions on `15,804` Chunks)

| # | Query | Intent | Tickers | FYs | Basis | Dense / FTS Hits & Scopes |
| :-: | :--- | :--- | :--- | :--- | :---: | :--- |
| 1 | What was Apple's revenue in FY2024? | `METRIC_LOOKUP` | `AAPL` | `FY2024` | `None` | `10` (`AAPL`) / `10` (`AAPL`) |
| 2 | Compare Apple's revenue in FY2024 and FY2025. | `YEAR_COMPARISON` | `AAPL` | `FY2024, FY2025` | `None` | `10` (`AAPL`) / `10` (`AAPL`) |
| 3 | What was Microsoft's operating income in FY2025? | `METRIC_LOOKUP` | `MSFT` | `FY2025` | `None` | `10` (`MSFT`) / `10` (`MSFT`) |
| 4 | What was Reliance consolidated revenue in FY2026? | `METRIC_LOOKUP` | `RELIANCE` | `FY2026` | `CONSOLIDATED` | `10` (`RELIANCE`) / `10` (`RELIANCE`) |
| 5 | Show TCS standalone revenue in FY2025. | `METRIC_LOOKUP` | `TCS` | `FY2025` | `STANDALONE` | `10` (`TCS`) / `10` (`TCS`) |
| 6 | Compare Reliance and TCS revenue in FY2025. | `COMPANY_COMPARISON` | `RELIANCE, TCS` | `FY2025` | `None` | `10` (`RELIANCE, TCS`) / `10` (`RELIANCE, TCS`) |
| 7 | Explain Microsoft's accounting policy for revenue recognition. | `ACCOUNTING_POLICY` | `MSFT` | `—` | `None` | `10` (`MSFT`) / `10` (`MSFT`) |
| 8 | What were Apple's major risk disclosures? | `RISK_DISCLOSURE` | `AAPL` | `—` | `None` | `10` (`AAPL`) / `10` (`AAPL`) |
| 9 | Show earnings per share for Apple and Microsoft. | `COMPANY_COMPARISON` | `AAPL, MSFT` | `—` | `None` | `10` (`AAPL, MSFT`) / `10` (`AAPL, MSFT`) |
| 10 | What was operating cash flow? | `METRIC_LOOKUP` | `—` | `—` | `None` | `10` (`MSFT, TCS`) / `10` (`MSFT, TCS`) |

---

## 4. Test Results & Database Preservation

- **Step 5.3 Tests (`5` unit + `1` isolated PostgreSQL integration test):** **`6 passed in 0.58s`**.
- **Full Regression Suite (`PYTHONPATH=. pytest -q backend/tests/`):** **`90 passed, 5 warnings in 12.96s`** (`0` failed, `0` skipped).
- **Database Integrity (`ingest_all --verify-only`):** `15,804` chunks, `15,804` embeddings (`768`-d unchanged), `0` missing/orphan embeddings, `0` citation errors, migrations `001` & `002` valid.
- **Known Limitations:** Deterministic rule-based preprocessing does not resolve unseen companies outside the 4-company universe or multi-turn pronoun coreference.
