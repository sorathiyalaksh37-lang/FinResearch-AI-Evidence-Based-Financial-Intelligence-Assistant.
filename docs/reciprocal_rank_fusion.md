# Reciprocal Rank Fusion (RRF) Implementation (Phase 5, Step 5.4)

This document describes the Reciprocal Rank Fusion (RRF) hybrid retrieval implementation in **FinResearch AI** (`backend/app/retrieval/hybrid_rrf.py`).

---

## 1. Architecture & Formula

```text
User query -> preprocess_query() -> SharedMetadataFilter
   ├── Dense (vector_search, top 40) ──┐
   └── FTS   (fts_search, top 40)    ──┼──> compute_rrf_fusion (k=60) -> Top 25 FusedCandidates
```

$$\text{RRF}(d) = \sum_{r \in \{\text{dense}, \text{fts}\}} \frac{w_r}{k + \text{rank}_r(d)}$$

- **1-Based Ranks:** Each individual result list is deduplicated by `chunk_id` before assigning 1-based ranks (`1, 2, ...`). Missing candidates contribute `0.0` (never rank `0`).
- **Deterministic Sorting:** `(-rrf_score, best_rank, chunk_id)` ensures reproducible tie-breaking.
- **Scores:** `rrf_score`, `dense_contribution`, and `fts_contribution` are ordinal fusion scores, **not** probabilities. Original `similarity_score` (`dense_score`) and `fts_rank` (`fts_score`) are retained as diagnostic metadata only.

---

## 2. Worked Numerical Example ($k = 60, w_{\text{dense}} = 1.0, w_{\text{fts}} = 1.0$)

- **Chunk A** (Dense #1, FTS #2): $1/61 + 1/62 = 0.01639344 + 0.01612903 = \mathbf{0.03252247}$
- **Chunk C** (Dense #3, FTS #1): $1/63 + 1/61 = 0.01587302 + 0.01639344 = \mathbf{0.03226646}$
- **Chunk B** (Dense #2, FTS absent): $1/62 = \mathbf{0.01612903}$
- **Chunk E** (Dense absent, FTS #3): $1/63 = \mathbf{0.01587302}$

---

## 3. Configuration, Failure Handling & Limitations

- **Defaults (`backend/app/core/config.py`):** `dense_top_k = 40`, `fts_top_k = 40`, `rrf_k = 60`, `rrf_dense_weight = 1.0`, `rrf_fts_weight = 1.0`, `rrf_final_top_k = 25`, `rrf_max_final_top_k = 100`.
- **Metadata Conflict Guard:** Overlapping `chunk_id`s are checked for `document_id`, `ticker_symbol`, `fiscal_year`, and `reporting_basis` parity; mismatches raise `RRFError`.
- **Partial Failures:** If either Dense or FTS fails, `hybrid_search` records `FAILED` status + warning in `HybridSearchResponse` and fuses the surviving list. If both fail, it raises `RRFError`.
- **Known Limitations:** Cross-encoder reranking (Step 5.5) and SQL metric calculation (Step 5.6) are not yet implemented; multi-company comparisons without per-entity decomposition can still favor one entity's chunks in the top-25 pool.
