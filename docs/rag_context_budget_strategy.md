# RAG Context Token-Budget Strategy (Phase 6 – Step 6.1)

## 1. Budget Allocation Model (`ContextBudgetConfig`)

All token limits are **configurable** via `Settings` / `ContextBudgetConfig` and **must be validated against the selected LLM's actual context window** before Step 6.2 deployment. Initial proposed defaults target an `8,192`-token minimum-baseline prompt budget (leaving headroom for larger-window models such as `128k` models):

| Parameter | Proposed Default | Purpose |
|---|---:|---|
| `max_total_context_tokens` | `8,192` | Hard ceiling for `system + query + evidence + reserved_answer` |
| `reserved_system_tokens` | `800` | Grounded financial-research system instructions & formatting rules |
| `reserved_query_tokens` | `400` | User question (`fts_max_query_length = 1000` chars) + intent wrapper |
| `reserved_answer_tokens` | `1,800` | Output completion budget (`max_tokens`) |
| `evidence_token_budget` | `4,800` | Net budget for all rendered `<evidence>` blocks (`8192 - 800 - 400 - 1800 - 392 safety`) |
| `max_evidence_items` | `15` | Hard cap on total evidence items (SQL metrics + chunks) |
| `max_sql_metric_items` | `12` | Maximum structured `SQL_METRIC` items per context |
| `max_narrative_items` | `10` | Maximum `NARRATIVE_CHUNK` items per context |
| `max_tokens_per_narrative_item` | `520` | Per-chunk cap (`450`-token chunk + protected citation/scope header) |
| `max_tokens_per_metric_item` | `120` | Per-metric cap (protected metadata + normalized/raw values) |
| `min_tokens_per_company_share` | `900` | Minimum reserved evidence tokens per requested company in comparisons |

---

## 2. Tokenizer-Aware Estimation

- **Primary estimator:** Use the target LLM's tokenizer (e.g., `tiktoken` `cl100k_base` / `o200k_base` matching the configured OpenAI model) to count exact tokens on each rendered `<evidence>` block, **not** raw character length (`len(text) // 4`).
- **Deterministic fallback:** If the tokenizer fails to load, fall back to `math.ceil(len(text.split()) * 1.35) + 16` (conservative word-to-token upper bound) and emit `ContextWarningCode.TOKENIZER_FALLBACK`.

---

## 3. Per-Company & Per-Evidence-Type Allocation

1. **SQL Metrics First (for numeric/comparison intents):** `SQL_METRIC` records are compact (`~60–80` tokens each) and carry exact `Decimal` precision; allocate up to `min(1,200 tokens, 25% of evidence_budget)` to `SQL_METRIC` items first for `METRIC_LOOKUP`, `COMPANY_COMPARISON`, `YEAR_COMPARISON`, `MULTI_COMPANY_MULTI_YEAR_COMPARISON`, and `FINANCIAL_STATEMENT_LOOKUP`.
2. **Narrative-First Intents:** For `ACCOUNTING_POLICY`, `RISK_DISCLOSURE`, and `NARRATIVE_RESEARCH`, allocate at least `80%` of `evidence_token_budget` to `NARRATIVE_CHUNK` items (`accounting_note`, `narrative`).
3. **Multi-Company Fair Share:** When `len(extracted_tickers) >= 2`, partition the narrative budget evenly (`evidence_budget // len(tickers)`) and select candidates round-robin per ticker before filling any remaining budget by priority rank.

---

## 4. Safe Truncation & Exclusion Logging

- **Protected metadata header (never truncated):** `evidence_id`, `document_id`, `company_name`, `ticker_symbol`, `fiscal_year`, `reporting_period`, `reporting_basis`, `reporting_currency`, `accounting_standard`, `page_number(s)`, `html_anchor`, `sec_accession_number`, `metric_code`, `raw_value`, `normalized_value`, `unit`, `currency`, and `scale_multiplier`.
- **Body-only sentence-boundary trimming:** If a `NARRATIVE_CHUNK` exceeds `max_tokens_per_narrative_item` or remaining budget (with `>= 120` body tokens remaining), trim only its body `content` at the last complete sentence boundary, append `[TRUNCATED]`, set `was_truncated=True`, and emit `EVIDENCE_TRUNCATED`.
- **SQL metrics are atomic:** `SQL_METRIC` items are **never partially truncated**; if a metric does not fit, it is excluded whole.
- **Explicit exclusion audit:** Every dropped item is recorded in `ContextBuildResult.exclusions` (`ContextExclusionRecord` with `source_id`, `evidence_type`, `reason="BUDGET_EXCEEDED"`, `token_count`) and triggers `EVIDENCE_DROPPED_BUDGET` — evidence is never silently discarded.
