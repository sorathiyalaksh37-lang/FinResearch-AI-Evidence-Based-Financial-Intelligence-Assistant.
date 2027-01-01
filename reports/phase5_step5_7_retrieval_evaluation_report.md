# Phase 5 – Step 5.7: Hybrid Retrieval Evaluation & Optimization Report

## 1. Executive Summary

Phase 5, Step 5.7 evaluated the complete FinResearch AI retrieval stack across all 48 verified queries (`Q-001`–`Q-048`), executed controlled dev/validation optimization experiments, and validated the 15-case structured SQL financial metric suite.

- **Recommended primary chunk retriever:** `DENSE_FTS_RRF` (`k=20`) — `Recall@10 = 0.4375`, `Recall@25 = 0.5833`, `MRR = 0.3365`, `nDCG@10 = 0.3309`, `Hit@10 = 0.4792`, `44.925 ms` mean end-to-end latency on `mps`.
- **Structured metric retriever:** `SQL_FINANCIAL_METRICS` — `15 / 15` (`1.0000` accuracy).
- **Test suite:** `116 passed, 5 warnings` (`PYTHONPATH=. pytest -q backend/tests/`).

## 2. Controlled Ablation Comparison

| Configuration | Recall@5 | Recall@10 | Recall@25 | Precision@5 | MRR | nDCG@5 | nDCG@10 | nDCG@25 | Hit@10 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `DENSE_ONLY` | 0.3646 | 0.4167 | 0.4792 | 0.0917 | 0.3294 | 0.3064 | 0.3249 | 0.3403 | 0.4583 |
| `FTS_ONLY` | 0.0625 | 0.1250 | 0.1806 | 0.0125 | 0.0467 | 0.0402 | 0.0605 | 0.0789 | 0.1250 |
| `DENSE_FTS_NO_RRF` | 0.3646 | 0.4583 | 0.5972 | 0.0917 | 0.3398 | 0.3064 | 0.3383 | 0.3732 | 0.5000 |
| `DENSE_FTS_RRF` (`k=20`) | 0.3646 | 0.4375 | 0.5833 | 0.0917 | 0.3365 | 0.3064 | 0.3309 | 0.3664 | 0.4792 |
| `DENSE_FTS_RRF_RERANK` (`top_k=8`) | 0.2500 | 0.3021 | 0.3021 | 0.0625 | 0.1684 | 0.1803 | 0.1959 | 0.1959 | 0.3333 |

### Chunk-Type Breakdown (`DENSE_FTS_RRF`, `k=20`)

| Chunk Type | Count | Recall@5 | Recall@10 | Recall@25 | MRR | nDCG@10 |
|---|---:|---:|---:|---:|---:|---:|
| `accounting_note` | 12 | 0.7917 | 0.8750 | 0.8750 | 0.6521 | 0.6247 |
| `narrative` | 14 | 0.6429 | 0.7500 | 0.8214 | 0.6310 | 0.6277 |
| `ixbrl_fact_group` | 7 | 0.0714 | 0.2143 | 0.3571 | 0.1690 | 0.1289 |
| `table` | 17 | 0.0000 | 0.0000 | 0.2941 | 0.0183 | 0.0000 |

## 3. Latency Summary (48 Queries, `mps`)

| Stage | Mean (ms) | Median (ms) | p95 (ms) | Min (ms) | Max (ms) |
|---|---:|---:|---:|---:|---:|
| `query_preprocessing` | 0.413 | 0.243 | 0.745 | 0.195 | 2.871 |
| `dense_retrieval` | 42.168 | 41.007 | 55.011 | 27.423 | 69.172 |
| `fts_retrieval` | 1.996 | 1.389 | 5.001 | 0.685 | 8.690 |
| `rrf_fusion` | 0.348 | 0.282 | 0.772 | 0.026 | 1.327 |
| `end_to_end_rrf` | 44.925 | 43.729 | 57.910 | 28.602 | 72.133 |
| `reranker_total` | 863.183 | 932.057 | 1043.908 | 0.011 | 1053.534 |
| `end_to_end_rrf_plus_rerank` | 908.109 | 971.192 | 1089.584 | 28.613 | 1101.355 |

Model load times: `bge_base_embedding = 8691.342 ms`, `bge_reranker_base = 6304.385 ms`.

## 4. Optimization Summary

- **Retained:** `rrf_k = 20` (from `60`) in `backend/app/core/config.py` and `backend/app/retrieval/evaluation.py` — lifts `Recall@10` (`0.4167 -> 0.4375`), `nDCG@10` (`0.3249 -> 0.3309`), and `Hit@10` (`0.4583 -> 0.4792`) with zero Dev regression and zero latency cost.
- **Rejected:** `FTS_OR_FALLBACK` in RRF (dilutes precision even at `fts_weight = 0.3`, dropping `Recall@25` from `0.5833` to `0.5000`); default `BAAI/bge-reranker-base` reranking (demotes `accounting_note` MRR `0.6521 -> 0.1521` and adds `863.183 ms` mean latency).

## 5. Artifacts Generated

- [`backend/app/retrieval/evaluation.py`](../backend/app/retrieval/evaluation.py)
- [`reports/retrieval_evaluation/benchmark_summary.json`](../reports/retrieval_evaluation/benchmark_summary.json)
- [`reports/retrieval_evaluation/query_level_results.jsonl`](../reports/retrieval_evaluation/query_level_results.jsonl)
- [`reports/retrieval_evaluation/aggregate_metrics.json`](../reports/retrieval_evaluation/aggregate_metrics.json)
- [`reports/retrieval_evaluation/category_metrics.json`](../reports/retrieval_evaluation/category_metrics.json)
- [`reports/retrieval_evaluation/latency_metrics.json`](../reports/retrieval_evaluation/latency_metrics.json)
- [`reports/retrieval_evaluation/sql_metric_evaluation.json`](../reports/retrieval_evaluation/sql_metric_evaluation.json)
- [`reports/retrieval_evaluation/ablation_comparison.csv`](../reports/retrieval_evaluation/ablation_comparison.csv)
- [`reports/retrieval_evaluation/retrieval_failure_analysis.md`](retrieval_failure_analysis.md)
- [`reports/retrieval_evaluation/optimization_experiments.md`](optimization_experiments.md)
- [`docs/retrieval_evaluation_and_optimization.md`](../docs/retrieval_evaluation_and_optimization.md)
