# Phase 6 – Step 6.5 Remediation: Deterministic Financial Metric Grounding Report

## 1. Files Inspected, Created, and Modified

- **Inspected:** `backend/app/answer_generation/service.py`, `response_parser.py`, `schemas.py`, `calculations.py`, `backend/app/llm/`, `backend/app/prompts/`, `backend/app/schemas/context.py`, `backend/app/retrieval/financial_metric_retrieval.py`.
- **Created:**
  - `backend/app/answer_generation/metric_grounding.py` (`AuthoritativeMetricSummary`, `select_authoritative_sql_metrics()`, `merge_sql_grounded_answer()`)
  - `backend/tests/unit/test_metric_grounding.py`
  - `reports/phase6_step6_5_metric_grounding_remediation_report.md`
- **Modified:**
  - `backend/app/answer_generation/service.py`
  - `backend/app/answer_generation/__init__.py`
  - `backend/tests/unit/test_answer_generation.py`

## 2. Previous Failure Analysis

In the prior live `qwen2.5:3b-instruct` integration test (`"What was Apple's revenue in FY2025?"`), retrieval (`73` chunks, `1` SQL metric `EVID-M001`) and context construction (`3,736 / 4,800` tokens) succeeded, and Ollama returned valid JSON. However, the `3B` model summarized Apple's revenue-recognition accounting policy prose (`Note 2 – Revenue`) instead of extracting `EVID-M001`, returning `confidence="insufficient_evidence"`, `key_findings=[]`, and `evidence_references=[]`.

## 3. Architectural Changes & Deterministic Metric Grounding

1. **Authoritative SQL Scope Selection (`select_authoritative_sql_metrics`):**
   - Filters `FinancialMetricEvidence` items strictly against `PreprocessedQuery` (`extracted_tickers`, `fiscal_years`, `financial_metrics`, `reporting_basis`, `metadata_filters.reporting_currencies`).
   - Detects conflicting values per `(ticker, metric_code, fy, basis, currency)` and refuses to silently pick one (`SQL_METRIC_CONFLICT_UNRESOLVED`).
   - Prefers `CONSOLIDATED` when no explicit basis is requested and both bases exist, without merging them.
2. **Prompt Grounding Block:** Prepends `[AUTHORITATIVE SQL FINANCIAL METRICS]` with exact `EVID-M###` IDs, raw/normalized values, currency, unit, and basis, instructing the LLM not to replace or contradict them.
3. **Intent-Aware Response Merging (`merge_sql_grounded_answer`):**
   - **Exact metric lookup (`METRIC_LOOKUP`, `FINANCIAL_STATEMENT_LOOKUP`):** Deterministically populates `key_findings`, `evidence_references` (`is_verified=False`), and authoritative `answer_text` lead-in, upgrading `confidence` to `HIGH` (or `MEDIUM` if partial conflicts) even when the LLM returns empty findings or `insufficient_evidence`.
   - **Comparison (`COMPANY_COMPARISON`, `YEAR_COMPARISON`, `MULTI_COMPANY_MULTI_YEAR_COMPARISON`):** Combines deterministic SQL findings and `CalculationStep`s with LLM comparison text.
   - **Explanatory / Narrative (`ACCOUNTING_POLICY`, `RISK_DISCLOSURE`, `NARRATIVE_RESEARCH`):** Preserves LLM narrative explanation and attaches supporting SQL refs without overwriting prose.
   - **Citation Verification Separation:** `is_verified` remains `False` until `verify_citations()` runs.

## 4. Before / After Comparison (`"What was Apple's revenue in FY2025?"`)

| Dimension | Before Remediation (Live `qwen2.5:3b-instruct`) | After Remediation (Real PostgreSQL + 3B Empty-Output Mimic) |
|---|---|---|
| `status` | `INSUFFICIENT_EVIDENCE` | `SUCCESS` |
| `confidence` | `insufficient_evidence` | `high` |
| `key_findings` | `[]` | `["Apple Inc. (AAPL) reported Revenue / Net Sales of 416161000000.000000 USD (raw: 416,161, unit: USD) for FY2025 (CONSOLIDATED, U.S. GAAP) [EVID-M001]."]` |
| `citation_verification` | `UNVERIFIED` (`verified=0`) | `VERIFIED` (`verified=1`) |

## 5. Evaluation Across 5 Real-Database Queries

- **Live Ollama Status at Execution Time:** `ollama list` returned `Error: could not connect to ollama server, run 'ollama serve' to start it` (daemon was offline during this session, so live Ollama inference returned `FAILED` connection error across the 5 queries; live Ollama was **not** re-run).
- **Real PostgreSQL Retrieval + Remediation Verification (with `_Mimic3BEmptyLLM` reproducing the exact `qwen2.5:3b-instruct` empty-findings failure):**
  1. `"What was Apple's revenue in FY2025?"` -> `SUCCESS`, `confidence=high`, `416161000000.000000 USD [EVID-M001]`, `VERIFIED (1)`.
  2. `"What was Microsoft's revenue in FY2025?"` -> `SUCCESS`, `confidence=high`, `281724000000.000000 USD [EVID-M001]`, `VERIFIED (1)`.
  3. `"What was TCS's consolidated revenue in FY2025?"` -> `SUCCESS`, `confidence=high`, `255324.000000 INR (INR crores) [EVID-M001]`, `PARTIALLY_VERIFIED (1)`.
  4. `"Explain Apple's accounting policy for revenue recognition in FY2025."` -> Explanatory path preserved LLM output without overwriting prose (`VERIFIED (1)`).
  5. `"What was Apple's EBITDA in FY2025?"` -> `0` SQL metrics; safely returned `INSUFFICIENT_EVIDENCE` (`UNVERIFIED (0)`) without fabricating EBITDA.

## 6. Test Results & Reproduction Commands

- `PYTHONPATH=. pytest -v backend/tests/unit/test_metric_grounding.py` -> `5 passed in 0.86s`
- `PYTHONPATH=. pytest -q backend/tests/` -> `196 passed, 5 warnings in 8.80s`
- `PYTHONPATH=. python3 -m backend.app.db.ingest_all --verify-only` -> `15,804` chunks, `15,804` embeddings, `0` errors (`FINAL STATUS: SUCCESS`)

## 7. Remaining Limitations

1. Live Ollama inference requires `ollama serve` to be running locally (`http://localhost:11434`).
2. Qualitative/explanatory queries (`ACCOUNTING_POLICY`, `RISK_DISCLOSURE`) still depend on the local model's instruction-following capability for prose synthesis.
