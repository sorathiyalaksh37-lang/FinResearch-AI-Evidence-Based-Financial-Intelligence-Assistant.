# Query Preprocessing & Shared Metadata Filtering (Phase 5, Step 5.3)

This document describes the deterministic query preprocessing and shared metadata filtering layer implemented in **FinResearch AI**.

---

## 1. Architecture Overview

`preprocess_query(query_text)` ([query_preprocessor.py](../backend/app/retrieval/query_preprocessor.py)) transforms a natural-language question into a `PreprocessedQuery` Pydantic object while preserving `original_query` and `normalized_query` for dense semantic retrieval, generating a focused `fts_query` for PostgreSQL `websearch_to_tsquery`, and constructing a validated `SharedMetadataFilter` ([metadata_filter.py](../backend/app/retrieval/metadata_filter.py)) consumed identically by `search_by_vector()` and `search_fts()`.

---

## 2. Company, Ticker & Fiscal-Year Extraction Rules

- **Supported Companies (`COMPANY_REGISTRY`):** `AAPL` (`Apple Inc.`), `MSFT` (`Microsoft Corporation`), `RELIANCE` (`Reliance Industries Limited`), `TCS` (`Tata Consultancy Services Limited`). Matching is case-insensitive and word-boundary-delimited.
- **Unsupported Companies:** Known non-corpus companies (e.g., `Alphabet`, `Google`, `Amazon`, `Infosys`, `Wipro`) are recorded in `unresolved_companies` and `validation_errors` (`is_valid = False`)—never silently falling back to an unrestricted search.
- **Fiscal Years:** Supports `FY2024`, `FY 2024`, `fiscal year 2025`, `financial year 2026`, `from FY2024 to FY2026`, and `fiscal years 2024 and 2025`. Preserves company-specific fiscal calendars (Apple: last Saturday of Sep; Microsoft: Jul 1–Jun 30; Reliance/TCS: Apr 1–Mar 31). Two-digit `FY24` is flagged as ambiguous rather than guessed; unsupported years (e.g. `FY2020`) are rejected in `unsupported_years`.

---

## 3. Financial Metric Aliases & Reporting Basis

- **Metric Catalog ([metric_aliases.py](../backend/app/retrieval/metric_aliases.py)):** Longest-phrase non-overlapping matching resolves `17` canonical metrics (`REVENUE`, `OPERATING_INCOME`, `NET_INCOME`, `GROSS_PROFIT`, `EBITDA`, `OPERATING_CASH_FLOW`, `INVESTING_CASH_FLOW`, `FINANCING_CASH_FLOW`, `FREE_CASH_FLOW`, `DILUTED_EPS`, `BASIC_EPS`, `EARNINGS_PER_SHARE`, `INCOME_TAX_EXPENSE`, `CAPITAL_EXPENDITURE`, `TOTAL_ASSETS`, `TOTAL_LIABILITIES`, `TOTAL_EQUITY`).
- **Reporting Basis:** Extracts `CONSOLIDATED`, `STANDALONE`, or `GENERAL` when explicit; leaves unspecified otherwise (never treating document-level `BOTH` as metric-level basis). Conflicting bases (`consolidated and standalone as one figure`) set `is_valid = False`.
- **Currency & Accounting Standard:** Extracts `USD`, `INR`, `U.S. GAAP`, `Ind AS`; flags ambiguous `$` symbols and rejects cross-currency conflicts (e.g., Apple + Reliance constrained to `USD`).

---

## 4. Intent Classification & Shared Filter Integration

- **10 Deterministic Intents (`QueryIntent`):** `METRIC_LOOKUP`, `YEAR_COMPARISON`, `COMPANY_COMPARISON`, `MULTI_COMPANY_MULTI_YEAR_COMPARISON`, `NARRATIVE_RESEARCH`, `ACCOUNTING_POLICY`, `FINANCIAL_STATEMENT_LOOKUP`, `RISK_DISCLOSURE`, `GENERAL_DOCUMENT_SEARCH`, `AMBIGUOUS_QUERY`.
- **Shared SQL Adapter (`build_metadata_filter_sql`):** Generates identical parameterized `= %s` / `= ANY(%s)` `WHERE` clauses for both `vector_search.py` and `fts_search.py` across `ticker_symbol`, `fiscal_year`, `reporting_currency`, `accounting_standard`, `reporting_basis`, `chunk_type`, `document_id`, and `source_format`.
- **Limitations:** Rule-based intent and entity extraction does not handle arbitrary unseen company names or implicit multi-turn coreference without explicit context.
