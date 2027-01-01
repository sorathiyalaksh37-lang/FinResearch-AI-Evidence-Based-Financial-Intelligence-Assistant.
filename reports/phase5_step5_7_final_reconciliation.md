# Phase 5 – Step 5.7: Final Benchmark Reconciliation Report

**Audit Scope:** Documentation and evidence audit only. No retrieval algorithms, database records, benchmark ground truth, model weights, or production configuration were modified during this reconciliation.

---

## 1. Dense Baseline Discrepancy (`Phase 4.4` vs `Phase 5.7 DENSE_ONLY`)

### 1.1 Metric & Pipeline Comparison

| Dimension | Phase 4.4 (`retrieval_evaluator.py`) | Phase 5.7 (`evaluation.py` `DENSE_ONLY`) | Identical? |
|---|---|---|---|
| **Queries & Labels** | 48 queries (`Q-001`–`Q-048`), SHA-256 `da50c81813637f233762b38d19fc425251c0ce6d963c4dd184114ad3e3a239fb` | Same 48 queries & SHA-256 | Yes |
| **Embedding Model** | `BAAI/bge-base-en-v1.5` (`a5beb1e3e68b9ab74eb54cfd186867f64f240e1a`, `768d`) | Same model & revision | Yes |
| **Recall@K / nDCG@K / MRR** | `recall_at_k`, `ndcg_at_k`, `reciprocal_rank` (`retrieval_metrics.py`) | Imports the exact same functions from `retrieval_metrics.py` | Yes |
| **Relevance Labels** | `relevance_grade > 0` (`{1, 2}`) | `relevance_grade > 0` (`{1, 2}`) | Yes |
| **Aggregation** | Macro-average (`mean` across all 48 queries) | Macro-average (`mean` across all 48 queries) | Yes |
| **Duplicate Handling** | Unique `chunk_id`s across `15,804` chunks | Unique `chunk_id`s across `15,804` chunks (`0` duplicates) | Yes |
| **Failed/Missing Queries** | `0` excluded (`48/48` evaluated) | `0` excluded (`48/48` evaluated) | Yes |
| **Ranking Cutoff (`top_k`)** | `top_k = 10` (`rank_corpus`) | `top_k = 40` retrieved, evaluated at `25` (`top_k = 25`) | **No** (affects `MRR` at ranks 11–25) |
| **Metadata Filtering** | **Unfiltered** global cosine over all `15,804` chunks | **Filtered** via `preprocess_query(qtext).metadata_filters` (Step 5.3) | **No** (primary cause of `R@5` / `R@10` delta) |

### 1.2 Empirical Reconciliation

Running `search_by_vector(..., filters=None)` vs `search_by_vector(..., filters=pq.metadata_filters)` in `pgvector` on the same 48 queries reproduces both sets of numbers:

| Run | Recall@5 | Recall@10 | Recall@25 | MRR | nDCG@5 | nDCG@10 |
|---|---:|---:|---:|---:|---:|---:|
| **Phase 4.4 Reported** (`top_k=10`, unfiltered) | **0.3229** | **0.3646** | — | **0.2875** | **0.2661** | **0.2827** |
| **`pgvector` Unfiltered Verification** (`top_k=25`) | **0.3229** | **0.3646** | 0.4583 | 0.2926 | **0.2661** | **0.2827** |
| **Phase 5.7 `DENSE_ONLY`** (`top_k=25`, `pq.metadata_filters`) | **0.3646** | **0.4167** | 0.4792 | 0.3294 | 0.3064 | 0.3249 |

- **Why `Recall@5` (`0.3229 -> 0.3646`) and `Recall@10` (`0.3646 -> 0.4167`) increased:** Step 5.3 metadata filtering (`ticker_symbols`, `fiscal_years`, `reporting_bases`) narrowed the search space for 8 queries:
  - **7 queries improved** (`Q-014`, `Q-019`, `Q-020`, `Q-030`, `Q-043`, `Q-044`, `Q-046`) by eliminating cross-company and cross-year false positives.
  - **1 query regressed** (`Q-045`): `preprocess_query()` extracted `reporting_bases=['STANDALONE']` alongside `ticker_symbols=['AAPL']`, returning `0` hits (`1.0 -> 0.0`) because Apple's 10-K chunks are all `CONSOLIDATED`.
- **Why `MRR` shifted from `0.2875` (Phase 4.4) to `0.2926` (unfiltered `top_k=25`):** Phase 4.4 truncated `rank_corpus` at `top_k=10`, so hits at ranks `11–25` contributed `0.0` to `MRR`, whereas Phase 5.7 evaluated `top_k=25`.

---

## 2. Latency Completeness & `DENSE_FTS_NO_RRF`

### 2.1 Why `DENSE_FTS_NO_RRF` Had `—` in the Summary Table

In `backend/app/retrieval/evaluation.py` (lines 277–281, 369–383), `round_robin_baseline_merge(dense_ids, fts_ids, limit=25)` **was measured** and persisted in `reports/retrieval_evaluation/latency_metrics.json` as `baseline_no_rrf_merge` (`mean=0.011 ms, median=0.008 ms, p95=0.019 ms`), **not** as an end-to-end composite (`prep + dense + fts + no_rrf_merge`), and the summary markdown table omitted it (`—`). Adding `baseline_no_rrf_merge` (`0.011 ms`) to `query_preprocessing + dense_retrieval + fts_retrieval` yields an estimated end-to-end mean of `~44.59 ms` (virtually identical to `end_to_end_rrf = 44.925 ms`).

### 2.2 Complete Latency Breakdown (`reports/retrieval_evaluation/latency_metrics.json`, `n=48`, `mps`)

**Cold Model Loading (one-time per process, excluded from per-query inference):**
- `bge_base_embedding`: `8691.342 ms`
- `bge_reranker_base`: `6304.385 ms`

**Warm Per-Query Inference & Retrieval Stages (`n = 48`):**

| Stage / Configuration | Count | Mean (ms) | Median (ms) | p95 (ms) | Min (ms) | Max (ms) |
|---|---:|---:|---:|---:|---:|---:|
| `query_preprocessing` | 48 | 0.413 | 0.243 | 0.745 | 0.195 | 2.871 |
| `dense_retrieval` (`DENSE_ONLY`) | 48 | 42.168 | 41.007 | 55.011 | 27.423 | 69.172 |
| `fts_retrieval` (`FTS_ONLY`) | 48 | 1.996 | 1.389 | 5.001 | 0.685 | 8.690 |
| `baseline_no_rrf_merge` (merge step only) | 48 | 0.011 | 0.008 | 0.019 | 0.003 | 0.028 |
| `rrf_fusion` (fusion step only) | 48 | 0.348 | 0.282 | 0.772 | 0.026 | 1.327 |
| `end_to_end_rrf` (`DENSE_FTS_RRF`) | 48 | 44.925 | 43.729 | 57.910 | 28.602 | 72.133 |
| `reranker_prep` | 48 | 8.851 | 7.567 | 18.043 | 0.000 | 23.480 |
| `reranker_inference` | 48 | 854.237 | 924.567 | 1020.334 | 0.000 | 1042.344 |
| `reranker_total` | 48 | 863.183 | 932.057 | 1043.908 | 0.011 | 1053.534 |
| `end_to_end_rrf_plus_rerank` (`DENSE_FTS_RRF_RERANK`) | 48 | 908.109 | 971.192 | 1089.584 | 28.613 | 1101.355 |

---

## 3. Query Coverage & Evaluation Integrity

- **Query count:** All `48` queries (`Q-001`–`Q-048`) were evaluated across all 5 chunk retrieval configurations (`count = 48` in `aggregate_metrics.json` and `48` lines in `query_level_results.jsonl`).
- **Zero-hit visibility:** Zero-hit queries were retained with `0.0` metric scores and never excluded (`27/48` zero-hit queries in `FTS_ONLY`, `18/48` zero-hit queries at cutoff `25` in `DENSE_FTS_RRF`, and `Q-045` metadata over-filtering miss in `DENSE_ONLY`).
- **Ground-truth integrity:** `data/metadata/embedding_benchmark_queries.jsonl` is unmodified (`SHA-256: da50c81813637f233762b38d19fc425251c0ce6d963c4dd184114ad3e3a239fb`).

---

## 4. Optimization Validation (`rrf_k = 60` vs `rrf_k = 20`)

### 4.1 Split Metrics (`DEV = 24 odd`, `VAL = 24 even`, `ALL = 48`)

| Split | Config | Recall@5 | Recall@10 | Recall@25 | MRR | nDCG@10 |
|---|---|---:|---:|---:|---:|---:|
| **DEV (`n=24`)** | `rrf_k = 60` | 0.3333 | 0.3542 | 0.4792 | 0.3645 | 0.3261 |
| **DEV (`n=24`)** | `rrf_k = 20` | 0.3333 | 0.3542 | 0.4792 | 0.3645 | 0.3261 |
| **VAL (`n=24`)** | `rrf_k = 60` | 0.3958 | 0.4792 | 0.6875 | 0.3076 | 0.3237 |
| **VAL (`n=24`)** | `rrf_k = 20` | 0.3958 | **0.5208** | 0.6875 | **0.3086** | **0.3357** |
| **ALL (`n=48`)** | `rrf_k = 60` | 0.3646 | 0.4167 | 0.5833 | 0.3360 | 0.3249 |
| **ALL (`n=48`)** | `rrf_k = 20` | 0.3646 | **0.4375** | 0.5833 | **0.3365** | **0.3309** |

### 4.2 Query-Level & Category-Level Changes

- **Query-level changes (`2 / 48` queries):**
  - `Q-004` (`VAL`, `exact_metric`): `Recall@10` `0.0 -> 1.0`, `MRR` `0.0909 -> 0.1000`, `nDCG@10` `0.0 -> 0.2891`.
  - `Q-006` (`VAL`, `financial_statement`): `MRR` `0.0625 -> 0.0769` (first relevant chunk moved from rank `16` to rank `13`).
- **Category-level changes:**
  - `exact_metric`: `R@10` `0.0 -> 0.25`, `MRR` `0.0227 -> 0.025`, `nDCG@10` `0.0 -> 0.0723`.
  - `financial_statement`: `MRR` `0.027 -> 0.0306`.
  - **Zero category-level regressions** across all remaining categories.
- **Methodological limitation (explicitly documented):** On `DEV` alone, `rrf_k=20` was tied with `rrf_k=60`, and the observed improvement came from two `VAL` queries (`Q-004` and `Q-006`). Without a separate held-out test set beyond the 48 queries, the `+0.0208` overall `Recall@10` gain carries small-sample uncertainty and is retained only because it is non-regressive across all 48 queries and adds zero latency.

---

## 5. Reproduction Commands, Final Recommendation & Integrity Confirmation

- **Reproduction command:**
  ```bash
  PYTHONPATH=. python3 -m backend.app.retrieval.evaluation --device mps
  ```
- **Final production configuration recommendation:**
  - Primary chunk retrieval: `DENSE_FTS_RRF` (`rrf_k = 20`, `dense_weight = 1.0`, `fts_weight = 1.0`, `final_top_k = 25`, `44.925 ms` mean latency).
  - Structured financial metrics: `SQL_FINANCIAL_METRICS` via `retrieve_metrics_for_query()` (`15/15` = `100%` suite accuracy).
  - Cross-encoder reranking (`BAAI/bge-reranker-base`): Keep disabled by default (opt-in only) due to `accounting_note` MRR degradation (`0.6521 -> 0.1521`) and `863.183 ms` mean latency overhead.
- **Unresolved limitations:**
  1. `Q-045` demonstrates that strict `STANDALONE` metadata filtering on SEC 10-K issuers (`AAPL`/`MSFT`) yields zero chunks because SEC 10-K filings are `CONSOLIDATED`.
  2. Dense + FTS chunk retrieval remains weak on raw `table` (`R@10 = 0.0000`) and `ixbrl_fact_group` (`R@10 = 0.2143`) chunks, reinforcing reliance on `SQL_FINANCIAL_METRICS` for numeric queries.
- **Data & database immutability:** Verified zero modifications to `15,804` chunks, `15,804` embeddings, `194` `financial_metrics`, migrations `001`–`003`, and `embedding_benchmark_queries.jsonl`.
