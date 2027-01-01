# Phase 6 – Step 6.1: RAG Context Construction Architecture Report

## 1. Summary

Phase 6, Step 6.1 designed the complete deterministic, citation-preserving RAG context construction architecture bridging Phase 5 retrieval (`HybridSearchResponse`, `RerankingResponse`, `FinancialMetricRetrievalResponse`) and the planned Phase 6 `LLMClient` generation layer.

**Boundary confirmation:** This step is **design only**. No context builder code was implemented, no LLM calls were made, and no database tables, embeddings, financial metrics, or ground-truth files were modified.

## 2. Deliverables Created / Modified

- Created [`docs/rag_context_construction_architecture.md`](../docs/rag_context_construction_architecture.md)
- Created [`docs/rag_context_schema.md`](../docs/rag_context_schema.md)
- Created [`docs/rag_context_budget_strategy.md`](../docs/rag_context_budget_strategy.md)
- Created [`docs/rag_context_evaluation_plan.md`](../docs/rag_context_evaluation_plan.md)
- Created [`reports/phase6_step6_1_context_architecture_report.md`](phase6_step6_1_context_architecture_report.md)
- Updated [`README.md`](../README.md) with Phase 6, Step 6.1 status and links.

## 3. Existing Interfaces Inspected

- `backend/app/retrieval/query_preprocessor.py`: `preprocess_query()`, `PreprocessedQuery`, `QueryIntent`, `COMPANY_REGISTRY`
- `backend/app/retrieval/metadata_filter.py`: `SharedMetadataFilter`
- `backend/app/retrieval/hybrid_rrf.py`: `hybrid_search()`, `HybridSearchResponse`, `FusedCandidate`
- `backend/app/retrieval/cross_encoder_reranker.py`: `rerank_rrf_candidates()`, `RerankingResponse`, `RerankedCandidate`
- `backend/app/retrieval/financial_metric_retrieval.py`: `retrieve_metrics_for_query()`, `FinancialMetricRetrievalResponse`, `FinancialMetricRecord`, `FinancialMetricRetrievalStatus`
- `backend/app/core/config.py`: `Settings`, `get_settings()`

## 4. Unresolved Design Decisions (for Step 6.2 Confirmation)

1. **Target OpenAI Model & Window:** Proposed `8,192`-token total budget / `4,800`-token evidence budget assumes an 8K baseline; if Step 6.2 selects a `128K`-context model, `evidence_token_budget` can be scaled upward after validation.
2. **Tokenizer Dependency:** Confirm whether `tiktoken` will be added to `backend/requirements.txt` in Step 6.2 or whether an existing HuggingFace tokenizer is preferred as the local fallback.
