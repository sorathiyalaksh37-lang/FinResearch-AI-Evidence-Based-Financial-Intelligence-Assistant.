# Retrieval Query Flow & Evidence Integrity (Phase 5, Step 5.1)

This document traces the end-to-end query execution flow, query-type routing, citation preservation, and insufficient-evidence safeguards for **FinResearch AI**.

---

## 1. End-to-End Query Flow

```mermaid
flowchart LR
    U[User Query] --> P[Preprocess & Validate]
    P --> E[Extract Entities, FY, Basis, Intent]
    E --> F[Build SQL Metadata Filters]
    F --> D[Dense Search<br/>top 40]
    F --> K[FTS Search<br/>top 40]
    F --> M[Structured Metric Check<br/>iXBRL / Tables]
    D --> RRF[RRF Fusion k=60<br/>top 25]
    K --> RRF
    RRF --> RR[Cross-Encoder Rerank<br/>top 8]
    M --> EG[Evidence & Conflict Gate]
    RR --> EG
    EG --> |Pass| ANS[Downstream Answer Generation]
    EG --> |Fail / Conflict| SAFE[Explicit Insufficient-Evidence / Clarification]
```

---

## 2. Handling Diverse Financial Query Types

1. **Exact Metric Questions (e.g., Apple FY2024 Net Income):** Extract `(AAPL, FY2024, CONSOLIDATED)`, boost/include `chunk_type IN ('ixbrl_fact_group', 'table')` alongside `narrative`, fuse via RRF, and prefer exact `ixbrl_fact_group` duration/instant matches.
2. **Narrative & Risk Disclosures:** Dense retrieval + FTS over `narrative` chunks with `ticker_symbol` / `fiscal_year` filters.
3. **Accounting Policies & Footnotes:** FTS phrase matching on `section_title` (`Note 7`, `Unearned Revenue`) + dense semantic search over `accounting_note` chunks.
4. **Table-Oriented Questions:** Weighted FTS on `section_title`, `table_id`, and pipe-delimited row labels + RRF fusion.
5. **Multi-Company Comparisons (e.g., Apple vs Microsoft):** Decompose into **per-company sub-queries** (`ticker_symbol = 'AAPL'` and `ticker_symbol = 'MSFT'`, `reporting_basis = 'CONSOLIDATED'`) so one company's high-scoring chunks cannot crowd out the other. Preserve each company's currency (`USD` vs `INR`) and accounting standard (`U.S. GAAP` vs `Ind AS`) without silent conversion.
6. **Multi-Year Comparisons (e.g., FY2024–FY2026):** Decompose per `fiscal_year` (`FY2024`, `FY2025`, `FY2026`) so all requested years are represented in the final evidence pool.
7. **Consolidated vs Standalone:** Filter explicitly on `reporting_basis` (`CONSOLIDATED` vs `STANDALONE`); never mix both in one metric comparison.
8. **Ambiguous or No-Result Queries:** If filters yield `0` rows or reranker scores fall below `min_reranker_score`, return a deterministic insufficient-evidence response listing the missing company/year/scope.

---

## 3. Citation Preservation & Conflict Detection

- **PDF Citations:** Every retrieved chunk retains `document_id`, `citation_reference_type = 'PAGE_NUMBER'`, `page_number`, and `page_numbers`.
- **HTML/iXBRL Citations:** Every retrieved chunk retains `document_id`, `citation_reference_type = 'SECTION_AND_HTML_ANCHOR'`, `sec_accession_number`, `html_anchor`, and `page_number = None` (never fabricated).
- **Conflict Detection Gate:** Before passing evidence to downstream generation, check retrieved chunks for:
  - Mixed `reporting_currency` (`USD` vs `INR`) or `accounting_standard` (`U.S. GAAP` vs `Ind AS`) on single-entity queries.
  - Mixed `reporting_basis` (`CONSOLIDATED` vs `STANDALONE`) when only one basis was requested.
  - Divergent `reporting_period` dates or restated comparative values.
  - When a conflict is detected, attach an explicit warning or request disambiguation rather than synthesizing a blended number.
