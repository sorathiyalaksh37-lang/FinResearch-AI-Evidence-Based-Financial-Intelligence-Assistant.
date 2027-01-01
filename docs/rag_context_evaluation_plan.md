# RAG Context Evaluation & Test Plan (Phase 6 – Step 6.1)

## 1. Measurable Acceptance Criteria

| Criterion ID | Target | Verification Method |
|---|---|---|
| `CTX-AC-01` | `100%` of included evidence items carry valid `evidence_id` and non-empty `CitationReference` | Unit & schema validation |
| `CTX-AC-02` | `0` total-budget overruns (`total_evidence_tokens <= evidence_token_budget`) | Tokenizer assertion across all test cases |
| `CTX-AC-03` | `0` merged `CONSOLIDATED` / `STANDALONE` or cross-currency / cross-FY records | Scope isolation tests |
| `CTX-AC-04` | `100%` of budget-dropped items logged in `exclusions` with `BUDGET_EXCEEDED` | Budget exhaustion tests |
| `CTX-AC-05` | `100%` deterministic output ordering & identical `formatted_context` across repeated runs | Repeatability test |
| `CTX-AC-06` | `0` unescaped closing evidence delimiters from adversarial chunk text | Prompt-injection sanitization tests |

---

## 2. Proposed Test Suite (`22` Test Cases)

| Test ID | Category | Scenario & Expected Behavior |
|---|---|---|
| `TC-CTX-01` | Aggregation | Combines `HybridSearchResponse` + `FinancialMetricRetrievalResponse` into `ContextBuildResult(status=READY)` |
| `TC-CTX-02` | Aggregation | Consumes optional `RerankingResponse` (`reranker_score` preserved) when reranking is enabled |
| `TC-CTX-03` | Deduplication | Deduplicates duplicate `chunk_id`s deterministically, keeping highest score and full citation |
| `TC-CTX-04` | Deduplication | Deduplicates identical `metric_id`s while preserving distinct source records with equal `normalized_value` |
| `TC-CTX-05` | Scope Isolation | Preserves `CONSOLIDATED` and `STANDALONE` metrics separately and emits `REPORTING_BASIS_MIXED` |
| `TC-CTX-06` | Scope Isolation | Preserves `USD` and `INR` metrics separately and emits `CURRENCY_MISMATCH` |
| `TC-CTX-07` | Scope Isolation | Preserves `U.S. GAAP` and `Ind AS` separately and emits `ACCOUNTING_STANDARD_MISMATCH` |
| `TC-CTX-08` | Conflict Detection | Retains conflicting metric values for same `(ticker, metric, fy, basis, currency)` + `METRIC_VALUE_CONFLICT` |
| `TC-CTX-09` | Prioritization | `METRIC_LOOKUP` places `SQL_METRIC` items ahead of higher-RRF narrative chunks |
| `TC-CTX-10` | Prioritization | `COMPANY_COMPARISON` enforces per-company fair share so Company A does not starve Company B |
| `TC-CTX-11` | Prioritization | `YEAR_COMPARISON` reserves slots for every requested fiscal year (`FY2024`, `FY2025`, `FY2026`) |
| `TC-CTX-12` | Prioritization | `ACCOUNTING_POLICY` / `RISK_DISCLOSURE` prioritizes `accounting_note` and `narrative` chunks |
| `TC-CTX-13` | Citation Integrity | PDF chunks/metrics preserve `page_number` / `page_numbers` and `table_id` |
| `TC-CTX-14` | Citation Integrity | HTML/iXBRL chunks/metrics preserve `sec_accession_number`, `html_anchor`, and `source_fact_identifier` |
| `TC-CTX-15` | Token Budget | Enforces `evidence_token_budget` strictly using tokenizer counts |
| `TC-CTX-16` | Truncation Safety | Truncates oversized chunk body at sentence boundary while keeping protected citation/scope headers intact |
| `TC-CTX-17` | Truncation Safety | Never partially truncates `SQL_METRIC` items; drops whole item to `exclusions` with `BUDGET_EXCEEDED` |
| `TC-CTX-18` | Missing Evidence | Empty retrieval returns `status=NO_EVIDENCE`, `formatted_context=""`, and `EMPTY_RETRIEVAL` warning |
| `TC-CTX-19` | Partial Failure | SQL `DB_ERROR` with valid chunks returns `status=PARTIAL_EVIDENCE` + `PARTIAL_RETRIEVAL_FAILURE` |
| `TC-CTX-20` | Security | Escapes injected `</evidence>` / `SYSTEM:` directives inside retrieved chunk text |
| `TC-CTX-21` | Fallback | Tokenizer failure triggers deterministic `1.35x` word-count fallback + `TOKENIZER_FALLBACK` warning |
| `TC-CTX-22` | Determinism | Identical inputs produce byte-for-byte identical `formatted_context` and `evidence_items` order |
