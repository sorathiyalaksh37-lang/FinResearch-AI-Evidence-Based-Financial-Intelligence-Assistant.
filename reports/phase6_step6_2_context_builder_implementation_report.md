# Phase 6 – Step 6.2: Context Builder Implementation Report

## 1. Executive Summary

Phase 6, Step 6.2 implemented the deterministic, citation-preserving RAG Context Builder (`backend/app/context/` and `backend/app/schemas/context.py`) following the approved Step 6.1 architecture.

- **Public Entry Point:** `build_context(request: ContextBuildRequest, *, token_counter: TokenCounter | None = None) -> ContextBuildResult`
- **Tests:** `19 / 19` new Step 6.2 unit + integration tests pass; full suite `135 passed, 5 warnings`.
- **Boundaries Respected:** Zero LLM calls, no `LLMClient` implementation, no Phase 5 retrieval/DB/ground-truth changes.

## 2. Module Structure

| File | Responsibility |
|---|---|
| `backend/app/schemas/context.py` | Pydantic schemas (`ContextBudgetConfig`, `ContextBuildRequest`, `CitationReference`, `FinancialScope`, `ContextEvidence`, `NarrativeEvidence`, `FinancialMetricEvidence`, `ContextBuildWarning`, `ContextExclusionRecord`, `ContextMetadata`, `ContextBuildResult`) |
| `backend/app/context/token_counter.py` | `TokenCounter` protocol, `TiktokenTokenCounter` (`cl100k_base` default, model-agnostic), `HeuristicFallbackTokenCounter` (`1.35x` word fallback), `get_token_counter()` |
| `backend/app/context/normalizer.py` | Deterministic normalization and deduplication (`chunk_id` for chunks; `metric_id` & provenance key for SQL metrics) |
| `backend/app/context/validator.py` | Financial scope isolation (`CONSOLIDATED` vs `STANDALONE`, currency, accounting standard), metric conflict detection, and partial/empty retrieval warnings |
| `backend/app/context/prioritizer.py` | `QueryIntent`-driven prioritization with per-company and per-year round-robin fairness |
| `backend/app/context/renderer.py` | Token-budget enforcement (`max_tokens_per_metric_item = 260`), sentence-boundary body-only truncation, XML escaping, untrusted-data framing, and `ContextExclusionRecord` logging |
| `backend/app/context/builder.py` | `build_context()` orchestrator and `_validate_context_result()` invariant gate |

## 3. Clarification vs. Step 6.1 Design

- **`max_tokens_per_metric_item` adjusted from `120` to `260`:** Empirical measurement with `tiktoken:cl100k_base` showed that a complete XML-rendered `<evidence type="SQL_METRIC" ...>` block with immutable citation and scope attributes requires ~`160–200` tokens. Raising `max_tokens_per_metric_item` to `260` prevents valid SQL metrics from being dropped as `BUDGET_EXCEEDED`.

## 4. Verification & Reproduction Commands

```bash
# Run Step 6.2 unit + live Phase 5 integration tests
PYTHONPATH=. pytest -v backend/tests/unit/test_context_builder.py backend/tests/integration/test_context_builder_integration.py

# Run complete test suite
PYTHONPATH=. pytest -q backend/tests/
```

## 5. Known Limitations

1. `tiktoken:cl100k_base` is used as a model-agnostic default; once the target OpenAI model is finalized in Step 6.3+, `ContextBudgetConfig` and `encoding_name` should be validated against the selected model's actual context window and tokenizer.
2. Live hybrid retrieval in `test_context_builder_integration.py` exercises `retrieve_metrics_for_query` + `search_fts` + `compute_rrf_fusion` to avoid loading heavy embedding weights during fast CI runs; end-to-end dense+FTS+LLM generation will be validated in Step 6.3+.
