# Phase 5 – Step 5.4: Reciprocal Rank Fusion (RRF) Report

**Date:** 2026-12-31  
**Project:** FinResearch AI – Financial Research Assistant  
**Database:** PostgreSQL `18.7` + `pgvector 1.0.0` (`finresearch`)

---

## 1. Implementation Summary

Step 5.4 implemented Reciprocal Rank Fusion (RRF) in [hybrid_rrf.py](../backend/app/retrieval/hybrid_rrf.py) to fuse Dense (`vector_search.py`) and FTS (`fts_search.py`) candidates using `preprocess_query()` and `SharedMetadataFilter`. Cross-encoder reranking (Step 5.5) and SQL financial metric retrieval (Step 5.6) were **not** started.

---

## 2. Files Created and Modified

- **Created:**
  - [hybrid_rrf.py](../backend/app/retrieval/hybrid_rrf.py) (`compute_rrf_fusion`, `hybrid_search`, `FusedCandidate`, `HybridSearchResponse`)
  - [test_rrf_fusion.py](../backend/tests/unit/test_rrf_fusion.py)
  - [test_hybrid_rrf_integration.py](../backend/tests/integration/test_hybrid_rrf_integration.py)
  - [reciprocal_rank_fusion.md](../docs/reciprocal_rank_fusion.md)
  - `reports/phase5_step5_4_reciprocal_rank_fusion_report.md`
- **Modified:**
  - [.env.example](../.env.example) & [config.py](../backend/app/core/config.py) (`dense_top_k=40`, `rrf_k=60`, `rrf_dense_weight=1.0`, `rrf_fts_weight=1.0`, `rrf_final_top_k=25`, `rrf_max_final_top_k=100`)
  - [vector_search.py](../backend/app/retrieval/vector_search.py) (added `dc.accounting_standard` to `SELECT` payload)
  - [README.md](../README.md) (updated Step 5.4 status and links)

---

## 3. Real-Data Validation & Performance (`10` Queries on `15,804` Chunks)

| # | Query | Unique -> Final | Dense / FTS / RRF / Total (ms) | Top-1 `chunk_id` (`d_rk` / `f_rk` / `rrf`) & Citation |
| :-: | :--- | :---: | :---: | :--- |
| 1 | Apple's income tax expense in FY2024 | `66 -> 25` | `34.4 / 1.2 / 0.40 / 36.2` | `aapl-10k-fy2024:ixbrl_fact_group:00345:243dce4a6dc4` (`10 / 13 / 0.027984`, `#f-698`) |
| 2 | Apple's revenue in FY2024 | `73 -> 25` | `39.4 / 21.1 / 0.39 / 61.1` | `aapl-10k-fy2024:accounting_note:00132:ca217bdce783` (`1 / 2 / 0.032522`, `#dom_block_457`) |
| 3 | Microsoft's FY2025 operating income | `68 -> 25` | `48.3 / 2.6 / 0.34 / 52.0` | `msft-10k-fy2025:ixbrl_fact_group:00744:f9d96b50c7a7` (`4 / 1 / 0.032018`, `#F_d7befd...`) |
| 4 | Reliance consolidated revenue in FY2026 | `61 -> 25` | `54.1 / 3.2 / 0.35 / 58.5` | `reliance-ar-fy2026:narrative:00766:026f149bd134` (`9 / 2 / 0.030622`, `p.96`) |
| 5 | TCS standalone revenue in FY2025 | `63 -> 25` | `44.5 / 1.5 / 0.45 / 47.1` | `tcs-ar-fy2025:narrative:01222:72d020b6218d` (`15 / 5 / 0.028718`, `p.287`) |
| 6 | Microsoft accounting policy revenue recognition | `52 -> 25` | `53.5 / 1.8 / 0.38 / 56.0` | `msft-10k-fy2024:narrative:00391:fcd44eb7b1a1` (`3 / 1 / 0.032266`, `#dom_block_1252`) |
| 7 | Apple's major risk disclosures | `64 -> 25` | `54.7 / 5.8 / 0.58 / 61.3` | `aapl-10k-fy2024:narrative:00101:54837018862e` (`3 / 4 / 0.031498`, `#dom_block_388`) |
| 8 | Earnings per share for Apple and Microsoft | `64 -> 25` | `175.6 / 4.5 / 0.39 / 180.7` | `aapl-10k-fy2024:accounting_note:00138:94ab231e4cf6` (`1 / 1 / 0.032787`, `#dom_block_471`) |
| 9 | Operating cash flow for Reliance | `71 -> 25` | `65.3 / 2.7 / 0.50 / 68.7` | `reliance-ar-fy2026:narrative:00445:5851a191472e` (`1 / 3 / 0.032266`, `p.61`) |
| 10 | Compare Reliance and TCS financial performance | `69 -> 25` | `51.9 / 2.4 / 0.55 / 55.2` | `tcs-ar-fy2026:narrative:00213:55bde3cd58eb` (`1 / 5 / 0.031778`, `p.58`) |

---

## 4. Test Results & Database Integrity

- **Step 5.4 Tests (`4` unit + `1` isolated PostgreSQL integration test):** **`5 passed in 0.82s`**.
- **Full Regression Suite (`PYTHONPATH=. pytest -q backend/tests/`):** **`95 passed, 5 warnings in 9.27s`** (`0` failed, `0` skipped).
- **Database Integrity (`ingest_all --verify-only`):** `15,804` chunks, `15,804` embeddings (`768`-d unchanged), `0` missing/orphan embeddings, `0` citation errors, migrations `001` & `002` valid.
- **Known Limitations:** RRF does not perform semantic cross-attention scoring (deferred to Step 5.5 cross-encoder reranking) or formal Recall@K benchmarking (deferred to Step 5.7).

---

## 5. Reproduction Commands

```bash
PYTHONPATH=. python3 -m backend.app.retrieval.hybrid_rrf "What was Apple's revenue in FY2024?" --top-k 5
PYTHONPATH=. python3 -m backend.app.db.ingest_all --verify-only
PYTHONPATH=. pytest -q backend/tests/
```
