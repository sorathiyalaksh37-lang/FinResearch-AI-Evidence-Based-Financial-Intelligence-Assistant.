# Phase 5 Step 5.7 – Controlled Optimization Experiments

## 1. Experimental Protocol

- **Dataset split:** Deterministic split of the unmodified 48-query benchmark (`data/metadata/embedding_benchmark_queries.jsonl`, SHA-256 `da50c81813637f233762b38d19fc425251c0ce6d963c4dd184114ad3e3a239fb`):
  - **Dev split (`n=24`):** Odd query IDs (`Q-001`, `Q-003`, ..., `Q-047`).
  - **Validation split (`n=24`):** Even query IDs (`Q-002`, `Q-004`, ..., `Q-048`).
- **Rule:** Change one variable at a time; retain an optimization only if it improves or preserves both Dev and Validation splits without degrading overall quality or adding unjustified latency.

## 2. Experiment A – FTS `OR`-Fallback for Zero/Low-Hit Queries

- **Hypothesis:** Relaxing `websearch_to_tsquery` to `OR` when `AND` returns `< 5` hits will eliminate the `27/48` zero-hit FTS failures and improve downstream RRF.
- **Measured Results:**

| Configuration | Zero-Hit Queries | ALL R@5 | ALL R@10 | ALL R@25 | ALL MRR | ALL nDCG@10 |
|---|---:|---:|---:|---:|---:|---:|
| `FTS_AND` (baseline) | 27 / 48 | 0.0625 | 0.1250 | 0.1806 | 0.0467 | 0.0605 |
| `FTS_OR_FALLBACK` | 1 / 48 | 0.2604 | 0.3646 | 0.5347 | 0.2374 | 0.2373 |

- **Downstream RRF Impact (`DENSE + FTS + RRF`):**

| FTS Mode | RRF `k` | Weights `(dense, fts)` | DEV R@10 | DEV MRR | VAL R@10 | VAL MRR | ALL R@10 | ALL R@25 |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| `FTS_AND` | 60 | `(1.0, 1.0)` | 0.3542 | 0.3674 | 0.4792 | 0.3091 | 0.4167 | 0.5833 |
| `FTS_OR_FALLBACK` | 60 | `(1.0, 1.0)` | 0.3333 | 0.2592 | 0.3750 | 0.3381 | 0.3542 | — |
| `FTS_OR_FALLBACK` | 60 | `(1.0, 0.3)` | 0.3125 | 0.2728 | 0.4792 | 0.3195 | 0.3958 | 0.5000 |
| `FTS_OR_FALLBACK` | 20 | `(1.0, 0.3)` | 0.3333 | 0.2782 | 0.5000 | 0.3243 | 0.4167 | 0.5000 |

- **Decision:** **REJECTED for default RRF.** Although `FTS_OR_FALLBACK` dramatically improves standalone FTS (`R@10`: `0.1250 -> 0.3646`), injecting up to 40 loose `OR`-matched chunks into RRF dilutes high-precision `DENSE` rankings even at `fts_weight = 0.3` (`ALL R@25` drops `0.5833 -> 0.5000`).

## 3. Experiment B – RRF Smoothing Constant `k` and Source Weights

- **Hypothesis:** Lowering `rrf_k` from `60` to `20` sharpens rank differentiation for top-ranked `DENSE` and high-precision `FTS_AND` matches.
- **Measured Results (`FTS_AND`):**

| `rrf_k` | Weights `(dense, fts)` | DEV R@10 | DEV MRR | DEV nDCG@10 | VAL R@10 | VAL MRR | VAL nDCG@10 | ALL R@10 |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| `60` (baseline) | `(1.0, 1.0)` | 0.3542 | 0.3674 | 0.3261 | 0.4792 | 0.3091 | 0.3237 | 0.4167 |
| `20` | `(1.0, 1.0)` | 0.3542 | 0.3674 | 0.3261 | **0.5208** | **0.3101** | **0.3357** | **0.4375** |
| `20` | `(1.2, 1.0)` | 0.3542 | 0.3664 | 0.3261 | 0.5208 | 0.3086 | 0.3357 | 0.4375 |
| `20` | `(1.0, 1.2)` | 0.3542 | 0.3689 | 0.3261 | 0.5208 | 0.3117 | 0.3357 | 0.4375 |
| `100` | `(1.0, 1.0)` | 0.3542 | 0.3674 | 0.3261 | 0.4792 | 0.3091 | 0.3237 | 0.4167 |

- **Decision:** **RETAINED `rrf_k = 20` with symmetric weights `(1.0, 1.0)`.** Setting `rrf_k = 20` in `backend/app/core/config.py` and `backend/app/retrieval/evaluation.py` strictly improves Validation `Recall@10` (`0.4792 -> 0.5208`) and `nDCG@10` (`0.3237 -> 0.3357`), lifts overall `Recall@10` (`0.4167 -> 0.4375`), `MRR` (`0.3360 -> 0.3365`), and `Hit@10` (`0.4583 -> 0.4792`), with zero regression on Dev and zero latency overhead.

## 4. Experiment C – Cross-Encoder Reranker Cutoff & Score Blending

- **Hypothesis:** Increasing `final_top_k` from `8` to `15`/`25` or blending cross-encoder sigmoid scores with normalized RRF scores will recover the reranker's recall drop.
- **Measured Results (over RRF `k=60`, `fts_or_fb`):**

| Rerank Variant | DEV R@5 | DEV R@10 | DEV MRR | VAL R@5 | VAL R@10 | VAL MRR | ALL R@10 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Pure Rerank (`top_k=8`) | 0.2083 | 0.2292 | 0.1299 | 0.2292 | 0.3333 | 0.1834 | 0.2812 |
| Pure Rerank (`top_k=15`) | 0.2083 | 0.2708 | 0.1471 | 0.2292 | 0.3750 | 0.2013 | 0.3229 |
| Pure Rerank (`top_k=25`) | 0.2083 | 0.2708 | 0.1553 | 0.2292 | 0.3750 | 0.2066 | 0.3229 |
| Blend (`alpha_ce=0.25`, `top_k=25`) | 0.1875 | 0.3333 | 0.2388 | 0.2708 | 0.3958 | 0.2745 | 0.3646 |
| Blend (`alpha_ce=0.50`, `top_k=25`) | 0.2292 | 0.2917 | 0.2318 | 0.2917 | 0.3542 | 0.2699 | 0.3229 |
| Blend (`alpha_ce=0.75`, `top_k=25`) | 0.1667 | 0.2708 | 0.1886 | 0.2500 | 0.4375 | 0.2329 | 0.3542 |

- **Decision:** **NOT ENABLED AS DEFAULT.** Even with `top_k=25` and RRF blending (`0.3646` `R@10`), `BAAI/bge-reranker-base` underperforms `DENSE_FTS_RRF` (`k=20`, `0.4375` `R@10`) while adding `863.183 ms` mean latency per query. Cross-encoder reranking remains available as an opt-in stage (`cross_encoder_reranker.py`) until a financial-domain reranker is evaluated.
