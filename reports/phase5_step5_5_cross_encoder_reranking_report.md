# Phase 5 – Step 5.5: Cross-Encoder Reranking Report

**Date:** 2026-12-31  
**Project:** FinResearch AI – Financial Research Assistant  
**Model:** `BAAI/bge-reranker-base` (revision `2cfc18c9415c912f9d8155881c133215df768a70`, device `mps`)

---

## 1. Implementation Summary

Step 5.5 implemented the Cross-Encoder reranking stage ([cross_encoder_reranker.py](../backend/app/retrieval/cross_encoder_reranker.py)) integrated with `hybrid_search()` via `hybrid_search_and_rerank()`. It reranks the top `25` RRF candidates in batches of `16` within a `512`-token combined limit and returns the top `8` `RerankedCandidate`s with full financial metadata and citations. Step 5.6 (SQL financial metric retrieval) was **not** started.

---

## 2. Files Created & Modified

- **Created:**
  - [cross_encoder_reranker.py](../backend/app/retrieval/cross_encoder_reranker.py) (`get_reranker`, `prepare_reranker_pairs`, `rerank_rrf_candidates`, `hybrid_search_and_rerank`, `RerankedCandidate`, `RerankingResponse`, `RerankingStatus`)
  - [test_cross_encoder_reranker.py](../backend/tests/unit/test_cross_encoder_reranker.py)
  - [test_reranking_integration.py](../backend/tests/integration/test_reranking_integration.py)
  - [cross_encoder_reranking.md](../docs/cross_encoder_reranking.md)
  - `reports/phase5_step5_5_cross_encoder_reranking_report.md`
- **Modified:**
  - [.env.example](../.env.example) & [config.py](../backend/app/core/config.py) (`RERANKER_*` settings)
  - [README.md](../README.md) (updated Step 5.5 status and links)

---

## 3. Real-Data Validation (`10` Queries on `15,804` Chunks)

- **Model Load (`BAAI/bge-reranker-base`, `rev=2cfc18c9415c912f9d8155881c133215df768a70`, `mps`):** `283,561.24 ms` (initial download + load; cached per-process thereafter).

| # | Query | In / Out / Trunc | Prep / Inf / Total (ms) | Top-1 `chunk_id` (RRF# -> Rerank#1, raw score) & Citation |
| :-: | :--- | :---: | :---: | :--- |
| 1 | Apple's revenue in FY2024 | `25 / 8 / 0` | `5.6 / 681.6 / 687.2` | `aapl-10k-fy2024:narrative:00137:c709b947416c` (`#4 -> #1`, `6.220705`, `#f-362`) |
| 2 | Apple's income tax expense in FY2024 | `25 / 8 / 0` | `6.3 / 770.3 / 776.7` | `aapl-10k-fy2024:narrative:00092:ae57cc067e26` (`#2 -> #1`, `5.403803`, `#dom_block_346`) |
| 3 | Microsoft's FY2025 operating income | `25 / 8 / 2` | `10.2 / 1022.5 / 1032.8` | `msft-10k-fy2025:ixbrl_fact_group:00745:55d60082f479` (`#2 -> #1`, `6.971376`, `#F_d7befd...`) |
| 4 | Microsoft's FY2024 net income | `25 / 8 / 3` | `7.7 / 921.2 / 928.9` | `msft-10k-fy2024:table:00292:03fdad6b3ce6` (`#21 -> #1`, `5.764412`, `#F_79fbb0...`) |
| 5 | Reliance consolidated revenue in FY2026 | `25 / 8 / 0` | `13.3 / 940.2 / 953.6` | `reliance-ar-fy2026:narrative:00766:026f149bd134` (`#1 -> #1`, `5.313335`, `p.96`) |
| 6 | TCS standalone revenue in FY2025 | `25 / 8 / 0` | `10.3 / 934.4 / 944.8` | `tcs-ar-fy2025:narrative:01088:0acea93239f3` (`#14 -> #1`, `3.923020`, `p.258`) |
| 7 | Microsoft accounting policy revenue recognition | `25 / 8 / 0` | `7.7 / 935.9 / 943.6` | `msft-10k-fy2025:ixbrl_fact_group:00489:ba4753b7030a` (`#4 -> #1`, `2.683117`, `#F_83f2e5...`) |
| 8 | Apple's major risk disclosures | `25 / 8 / 0` | `11.3 / 906.6 / 917.9` | `aapl-10k-fy2026:narrative:00075:4dc78e41bf5e` (`#12 -> #1`, `-0.242893`, `#dom_block_220`) |
| 9 | Operating cash flow for Reliance | `25 / 8 / 0` | `10.4 / 927.1 / 937.6` | `reliance-ar-fy2026:narrative:00445:5851a191472e` (`#3 -> #1`, `0.961702`, `p.61`) |
| 10 | Compare Apple and Microsoft diluted EPS | `25 / 8 / 0` | `5.0 / 824.1 / 829.2` | `aapl-10k-fy2026:table:00158:e0c58ae8e598` (`#22 -> #1`, `3.725759`, `#f-406-1`) |

---

## 4. Test Results, Integrity & Limitations

- **Step 5.5 Tests (`4` unit + `1` isolated PostgreSQL integration test):** **`5 passed in 4.78s`**.
- **Full Regression Suite (`PYTHONPATH=. pytest -q backend/tests/`):** **`100 passed, 5 warnings in 8.72s`** (`0` failed, `0` skipped).
- **Database Integrity (`ingest_all --verify-only`):** `15,804` chunks, `15,804` embeddings (`768`-d unchanged), `0` missing/orphan embeddings, `0` citation errors, migrations `001` & `002` valid.
- **Known Limitations:** In Q10 (multi-company comparison), top-5 reranked results all came from `AAPL`, confirming that multi-company queries need per-company decomposition (planned in later retrieval orchestration). Formal Recall@K/nDCG@K ablation belongs to Step 5.7.
- **Boundary Confirmation:** Step 5.6 (SQL financial metric retrieval) was **not** started.
