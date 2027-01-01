# RAG Context Construction Architecture & Strategy (Phase 6 – Step 6.1)

## 1. Repository & Interface Audit

The context construction layer sits immediately downstream of the Phase 5 Hybrid Retrieval System and upstream of the planned Phase 6 `LLMClient` generation layer. It consumes existing Pydantic contracts without modifying Phase 3–5 schemas or database tables:

| Existing Component | Module Path | Key Interfaces Reused |
|---|---|---|
| Query Preprocessing | `backend/app/retrieval/query_preprocessor.py` | `preprocess_query()`, `PreprocessedQuery`, `QueryIntent`, `COMPANY_REGISTRY` |
| Metadata Filtering | `backend/app/retrieval/metadata_filter.py` | `SharedMetadataFilter` |
| Hybrid RRF Retrieval | `backend/app/retrieval/hybrid_rrf.py` | `hybrid_search()`, `HybridSearchResponse`, `FusedCandidate` |
| Cross-Encoder Reranking (Opt-in) | `backend/app/retrieval/cross_encoder_reranker.py` | `rerank_rrf_candidates()`, `RerankingResponse`, `RerankedCandidate` |
| SQL Financial Metrics | `backend/app/retrieval/financial_metric_retrieval.py` | `retrieve_metrics_for_query()`, `FinancialMetricRetrievalResponse`, `FinancialMetricRecord`, `FinancialMetricRetrievalStatus` |
| Runtime Configuration | `backend/app/core/config.py` | `Settings`, `get_settings()` |
| Planned LLM Layer | `docs/model_selection_strategy.md` | Planned `LLMClient` abstraction (not yet implemented in `backend/app/`; Step 6.1 defines its input contract) |

---

## 2. End-to-End Context Construction Pipeline

```text
User Query (PreprocessedQuery)
  │
  ├──► [1] Retrieval Result Aggregation
  │      ├─ HybridSearchResponse.candidates (FusedCandidate[])  [or RerankingResponse.candidates]
  │      └─ FinancialMetricRetrievalResponse.records (FinancialMetricRecord[])
  │
  ├──► [2] Evidence Normalization (Deterministic)
  │      └─ Map FusedCandidate/RerankedCandidate -> NarrativeEvidence; FinancialMetricRecord -> FinancialMetricEvidence
  │
  ├──► [3] Evidence Deduplication (Deterministic)
  │      ├─ Narrative: deduplicate by stable chunk_id (keep highest-priority rank/score)
  │      └─ Metrics: deduplicate by (metric_id) / (document_id, source_fact_identifier or source_table_id, fiscal_year, reporting_basis)
  │
  ├──► [4] Metadata & Scope Validation (Deterministic)
  │      └─ Verify reporting_basis isolation, currency consistency, accounting_standard, and metric conflicts
  │
  ├──► [5] Financial Evidence Prioritization (Deterministic Policy)
  │      └─ Intent-aware ordering & per-company/per-year balance (never override scope for raw score)
  │
  ├──► [6] Token-Budget Allocation (Tokenizer-Aware Deterministic)
  │      └─ Enforce total, per-item, per-company, and per-type budgets; log ContextExclusionRecord
  │
  ├──► [7] Structured Context Construction (Deterministic)
  │      └─ Render citation-safe, prompt-injection-isolated XML/delimited evidence blocks
  │
  ├──► [8] Context Validation (Deterministic Gate)
  │      └─ Verify non-empty citations, token bounds, no dropped scope metadata, and status assignment
  │
  └──► [9] LLM-Ready Context Output (ContextBuildResult)
```

- **Deterministic vs. Model-Assisted Stages:** All nine stages in context construction use **100% deterministic logic**. Financial values, units, currencies, fiscal periods, reporting bases, and citation identifiers are never synthesized or altered by a model. Model-assisted logic is strictly confined to upstream dense/reranker scoring (Phase 5) and downstream answer synthesis (Phase 6, Step 6.2+).

---

## 3. Evidence Input Contracts

### A. Narrative & Document Chunk Evidence (`FusedCandidate` / `RerankedCandidate`)
Preserves: `chunk_id`, `document_id`, `content`, `chunk_type` (`narrative`, `table`, `accounting_note`, `ixbrl_fact_group`), `company_name`, `ticker_symbol`, `fiscal_year`, `reporting_period`, `reporting_currency`, `accounting_standard` (optional), `reporting_basis`, `section_title`, `page_number` (optional), `page_numbers` (optional list), `html_anchor` (optional), `sec_accession_number` (optional), `table_id` (optional), `citation_reference_type`, `rrf_score` (from `FusedCandidate.rrf_score` or `RerankedCandidate.original_rrf_score`), and `reranker_score` (optional).

### B. Structured Financial Metric Evidence (`FinancialMetricRecord`)
Preserves: `metric_id`, `metric_code`, `metric_name`, `company_name`, `ticker_symbol`, `fiscal_year`, `period_start` (optional), `period_end` (optional), `period_type`, `raw_value`, `normalized_value` (`Decimal`), `scale_multiplier` (`Decimal`), `currency`, `unit`, `accounting_standard`, `reporting_basis`, `document_id`, `source_format`, `source_table_id` (optional), `source_page_number` (optional), `source_html_anchor` (optional), `accession_number` (optional), `source_fact_identifier` (optional), `validation_status`, and `is_restated`.
- Missing metrics are **never** treated as `0` and **never** fabricated or inferred from narrative text.

---

## 4. Normalization, Deduplication & Scope Isolation Rules

1. **Chunk deduplication:** `FusedCandidate` already merges Dense and FTS hits by `chunk_id`; context construction enforces a secondary `chunk_id` uniqueness guard (retaining the entry with the highest `reranker_score` if present, else `rrf_score`).
2. **Metric deduplication:** Deduplicate `FinancialMetricRecord` strictly by `metric_id` (DB primary key) or composite provenance key `(document_id, source_fact_identifier, source_table_id, metric_code, fiscal_year, reporting_basis, currency)`. Distinct source records with equal numeric values (e.g., identical revenue in two filings or restated vs. original) are **never** merged.
3. **Scope isolation:** Records with different `fiscal_year`, `reporting_basis` (`CONSOLIDATED` vs `STANDALONE`), `currency` (`USD` vs `INR`), or `accounting_standard` (`U.S. GAAP` vs `Ind AS`) are preserved as separate evidence items and explicitly tagged.
4. **Conflict detection:** If two records share `(ticker_symbol, metric_code, fiscal_year, reporting_basis, currency)` with different `normalized_value`, both are retained and a `METRIC_VALUE_CONFLICT` warning is emitted.

---

## 5. Financial Evidence Prioritization Policy

Prioritization is driven deterministically by `PreprocessedQuery.query_intent` rather than raw retrieval score alone:

| `QueryIntent` | Primary Evidence | Secondary Evidence | Balance Rule |
|---|---|---|---|
| `METRIC_LOOKUP` | `SQL_METRIC` (matching `metric_codes`, `fiscal_years`, `reporting_basis`) | Top `table` / `ixbrl_fact_group` / `narrative` chunks explaining the metric | Exact scope match ranks ahead of higher-RRF narrative |
| `COMPANY_COMPARISON` | `SQL_METRIC` per requested `ticker_symbol` | Balanced chunks per company | Round-robin per-company quota ensures no single company starves others |
| `YEAR_COMPARISON` | `SQL_METRIC` across all requested `fiscal_years` | Chronologically ordered chunks | Reserve slots for every requested fiscal year before adding extra chunks |
| `MULTI_COMPANY_MULTI_YEAR_COMPARISON` | `SQL_METRIC` matrix (`company × year`) | Balanced narrative/table context | Enforce `(ticker, fiscal_year)` coverage floor |
| `ACCOUNTING_POLICY` / `RISK_DISCLOSURE` / `NARRATIVE_RESEARCH` | `narrative` & `accounting_note` chunks | Supporting `SQL_METRIC` (if any) | Prefer `CONSOLIDATED` unless `STANDALONE` explicitly requested |
| `FINANCIAL_STATEMENT_LOOKUP` | `SQL_METRIC` + `table` / `ixbrl_fact_group` chunks | Explanatory `accounting_note` | Preserve table headers & units intact |

---

## 6. Citation Preservation Strategy

Every evidence item receives a deterministic local context ID (`EVID-M001`, `EVID-C001`, ...) mapped 1-to-1 to its immutable source citation metadata:
- **PDF chunks/metrics:** `document_id`, `page_number` / `page_numbers`, `table_id` (if applicable).
- **HTML/iXBRL chunks/metrics:** `document_id`, `sec_accession_number`, `html_anchor`, `source_fact_identifier` (for metrics).
- **Truncation invariance:** Citation headers, financial scope tags, metric units, currencies, and fiscal periods are rendered in a protected metadata header **excluded from truncation**; only the body `content` of narrative chunks may be trimmed at sentence boundaries if needed.

---

## 7. Conflict, Missing-Evidence & Security Design

### Conflict & Missing-Evidence Matrix
- **Missing metric / empty retrieval / no narrative:** Emit structured status (`NO_EVIDENCE` or `PARTIAL_EVIDENCE`) and explicit `ContextBuildWarning` (`MISSING_SQL_METRIC`, `EMPTY_RETRIEVAL`, `NO_NARRATIVE_EVIDENCE`). Never substitute `0` or guess.
- **Missing company / fiscal year:** Emit `UNRESOLVED_COMPANY` or `MISSING_FISCAL_YEAR` warning from `PreprocessedQuery`.
- **Conflicting `reporting_basis` / `currency` / `accounting_standard`:** Keep separated, emit `REPORTING_BASIS_MIXED`, `CURRENCY_MISMATCH`, or `ACCOUNTING_STANDARD_MISMATCH` warning; never sum or directly compare incompatible currencies/standards.
- **Partial retrieval failures:** If SQL fails (`DB_ERROR`) while chunk retrieval succeeds (or vice versa), build context from available evidence with `PARTIAL_EVIDENCE` status and `PARTIAL_RETRIEVAL_FAILURE` warning.

### Security & Prompt-Injection Isolation
- **Untrusted data boundary:** All retrieved chunk text and raw metric strings are treated as **untrusted data**, never instructions.
- **Structural separation:** System instructions live exclusively in the trusted `system` message; retrieved evidence is wrapped in explicit delimited blocks (`<evidence id="EVID-C001" ...>...</evidence>`) with any closing delimiter tags inside source text escaped.
- **Input limits & graceful failure:** Enforce max query length (`fts_max_query_length = 1000`), max candidate counts, tokenizer fallback (deterministic word-to-token upper-bound multiplier `1.35x` if HF tokenizer is unavailable, logged as `TOKENIZER_FALLBACK`), and strict Pydantic validation on all metadata fields.
