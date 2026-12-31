# Cross-Encoder Reranking (Phase 5, Step 5.5)

This document describes the Cross-Encoder reranking stage in **FinResearch AI** (`backend/app/retrieval/cross_encoder_reranker.py`).

---

## 1. Why a Cross-Encoder & Difference from Bi-Encoder Embeddings

- **Bi-Encoder (`BAAI/bge-base-en-v1.5`):** Encodes query and chunk independently into `768`-d vectors for fast corpus-wide cosine search (`pgvector`). Cannot model fine-grained token-level cross-attention between query terms and table/footnote text.
- **Cross-Encoder (`BAAI/bge-reranker-base`, commit `2cfc18c9415c912f9d8155881c133215df768a70`):** Jointly encodes `(original_query, chunk_content)` through full transformer cross-attention over the top `25` RRF candidates, returning raw relevance logits (with `torch.nn.Identity()` activation) and selecting the top `8` candidates.

---

## 2. Lifecycle, Token Budget & Batch Inference

- **Lazy Singleton Loading (`get_reranker`):** Loaded once per process on first use (never at module import), cached by `(model_name, revision, device, max_length, cache_dir)`, with automatic CPU fallback if MPS/CUDA fails.
- **Tokenizer-Aware Truncation (`prepare_reranker_pairs`):** Reserves `len(query_tokens) + 4` special tokens within `max_length = 512`, truncating only `candidate.content` when needed and flagging `was_truncated = True` without mutating stored database chunks.
- **Batch Inference:** Evaluates `25` candidates in batches of `batch_size = 16` (`2` batches: `16 + 9`) inside `torch.no_grad()`.

---

## 3. Scoring, Deterministic Sorting & Error Handling

- **Raw Logits (Not Probabilities):** `reranker_score` stores the raw Cross-Encoder logit (`score` can be negative or `> 1`, e.g., `-1.96` to `+6.97`). It is strictly a ranking signal—never a calibrated probability or confidence percentage. `original_rrf_score` and `dense_score`/`fts_score` remain separate.
- **Deterministic Sorting:** `(-reranker_score, -original_rrf_score, original_rrf_rank, chunk_id)`.
- **Fallback Policy (`RERANKER_FALLBACK_ON_ERROR=true`):** On model-load, tokenization, or inference failure, returns `status = FALLBACK_RRF_ORDER` preserving original RRF order with `reranker_score = None` and explicit warnings; when `fallback_on_error=False`, raises `RerankerError`.

---

## 4. Configuration & Limitations

- **Defaults (`backend/app/core/config.py`):** `RERANKER_MODEL_NAME=BAAI/bge-reranker-base`, `RERANKER_BATCH_SIZE=16`, `RERANKER_MAX_LENGTH=512`, `RERANKER_FINAL_TOP_K=8`, `RERANKER_DEVICE=auto`, `RERANKER_FALLBACK_ON_ERROR=true`.
- **Measured Real-Data Latency (`mps`, `25` RRF candidates -> `8`):** `prep = 5.0–13.3 ms`, `inference = 681.6–1,022.5 ms`, `total = 687.2–1,032.8 ms` (cold download/load measured separately at `283.6 s`).
- **Known Limitations:** Without per-company query decomposition, a multi-company query (e.g., Apple + Microsoft) can still concentrate top-5 reranked slots on one company's filings.
