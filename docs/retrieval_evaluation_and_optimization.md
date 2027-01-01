# Retrieval Evaluation and Optimization (Phase 5 – Step 5.7)

## 1. Evaluation Framework

The reproducible evaluation runner lives in [`backend/app/retrieval/evaluation.py`](../backend/app/retrieval/evaluation.py) and evaluates six retrieval configurations against the unmodified 48-query benchmark (`data/metadata/embedding_benchmark_queries.jsonl`, SHA-256 `da50c81813637f233762b38d19fc425251c0ce6d963c4dd184114ad3e3a239fb`):

1. **`DENSE_ONLY`**: `BAAI/bge-base-en-v1.5` (`a5beb1e3e68b9ab74eb54cfd186867f64f240e1a`, 768-dim cosine HNSW, `top_k=40`) with `SharedMetadataFilter`.
2. **`FTS_ONLY`**: PostgreSQL `websearch_to_tsquery('english', ...)` + `ts_rank_cd` over `search_tsv` GIN index (`top_k=40`) with `SharedMetadataFilter`.
3. **`DENSE_FTS_NO_RRF`**: Round-robin interleaved merge of `DENSE_ONLY` and `FTS_ONLY` without reciprocal rank scoring (`limit=25`).
4. **`DENSE_FTS_RRF`**: Reciprocal Rank Fusion (`k=20`, `dense_weight=1.0`, `fts_weight=1.0`, `final_top_k=25`).
5. **`DENSE_FTS_RRF_RERANK`**: `DENSE_FTS_RRF` (`top_k=25`) reranked by `BAAI/bge-reranker-base` (`2cfc18c9415c912f9d8155881c133215df768a70`, `final_top_k=8`).
6. **`SQL_FINANCIAL_METRICS`**: Deterministic 15-case SQL evaluation suite over the 194 `financial_metrics` rows (`NUMERIC(24,6)`).

### Command to Reproduce

```bash
PYTHONPATH=. python3 -m backend.app.retrieval.evaluation --device mps
```

## 2. Ablation Results (48 Queries, `mps`)

| Configuration | Recall@5 | Recall@10 | Recall@25 | MRR | nDCG@10 | Hit@10 | Mean Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `DENSE_ONLY` | 0.3646 | 0.4167 | 0.4792 | 0.3294 | 0.3249 | 0.4583 | 42.168 |
| `FTS_ONLY` | 0.0625 | 0.1250 | 0.1806 | 0.0467 | 0.0605 | 0.1250 | 1.996 |
| `DENSE_FTS_NO_RRF` | 0.3646 | 0.4583 | 0.5972 | 0.3398 | 0.3383 | 0.5000 | — |
| `DENSE_FTS_RRF` (`k=20`) | 0.3646 | 0.4375 | 0.5833 | 0.3365 | 0.3309 | 0.4792 | 44.925 |
| `DENSE_FTS_RRF_RERANK` (`top_k=8`) | 0.2500 | 0.3021 | 0.3021 | 0.1684 | 0.1959 | 0.3333 | 908.109 |

- **`SQL_FINANCIAL_METRICS`:** `15 / 15` cases passed (`accuracy = 1.0`, `multi_year_aapl_revenue_count = 3`).

## 3. Production Routing Guidance

1. **Structured numeric metric queries:** Route directly to `retrieve_metrics_for_query()` (`SQL_FINANCIAL_METRICS`, `100%` accuracy on the 15-case suite) and supplement with `DENSE_FTS_RRF` evidence chunks.
2. **Narrative, risk, and accounting-note queries:** Use `DENSE_FTS_RRF` (`k=20`, `44.925 ms` mean latency, `0.8750` `Recall@10` on `accounting_note`, `0.7500` `Recall@10` on `narrative`).
3. **Cross-encoder reranking (`BAAI/bge-reranker-base`):** Keep disabled by default (`opt-in` via `cross_encoder_reranker.py`) because it reduces `accounting_note` MRR (`0.6521 -> 0.1521`) and adds `863.183 ms` mean latency.
