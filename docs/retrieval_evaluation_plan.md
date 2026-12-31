# Retrieval Evaluation Plan (Phase 5, Step 5.1)

This document defines the fair, reproducible evaluation methodology for benchmarking Phase 5 hybrid retrieval against the Step 4.4 dense-only baseline using the **existing 48 ground-truth queries** (`Q-001`–`Q-048` in `data/metadata/embedding_benchmark_queries.jsonl`).

> **Rule:** Ground-truth labels in `embedding_benchmark_queries.jsonl` must **not** be altered to inflate scores.

---

## 1. Ablation Configurations to Compare

| Configuration | Description |
| :--- | :--- |
| **1. Dense-Only (Baseline)** | `BAAI/bge-base-en-v1.5` + `pgvector` `<=>` (measured in Step 4.4: `R@5 = 0.3229`, `R@10 = 0.3646`, `MRR = 0.2875`, `nDCG@10 = 0.2827`) |
| **2. FTS-Only** | PostgreSQL `search_tsv` (`GIN`) + `ts_rank_cd` (no vector search) |
| **3. Hybrid RRF** | Dense (`top 40`) + FTS (`top 40`) fused with RRF ($k=60$) |
| **4. Hybrid RRF + Reranking** | Hybrid RRF (`top 25`) reranked by `BAAI/bge-reranker-base` |
| **5. Hybrid + Metadata Filtering** *(Separate Experiment)* | Same as #4 with extracted/gold `ticker_symbol`, `fiscal_year`, and `reporting_basis` filters—reported separately from unfiltered retrieval |

---

## 2. Metrics & Breakdowns

- **Primary Metrics:** `Recall@5`, `Recall@10`, `MRR`, `nDCG@5`, `nDCG@10`, `Hit Rate@10`.
- **Required Breakdowns:**
  - By chunk type (`table`, `ixbrl_fact_group`, `narrative`, `accounting_note`) — specifically tracking recovery from Step 4.4's `0.0000` table R@10 and `0.0714` iXBRL R@10.
  - By company (`AAPL`, `MSFT`, `RELIANCE`, `TCS`) and by all `12` query categories.
  - Subsets: `exact_metric`, `multi_evidence`, `multi_document`, and `reporting_scope_sensitive`.
- **Latency:** Warm-up queries excluded; report `p50` (median) and `p95` end-to-end retrieval latency (ms) across all `48` queries, separating DB query time from model inference time.
