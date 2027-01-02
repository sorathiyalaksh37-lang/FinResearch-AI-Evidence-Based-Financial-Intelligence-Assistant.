# Phase 6 – Step 6.8: RAG Evaluation, Optimization & Final Audit Report

## 1. Architecture Audit & Final Phase 6 Pipeline

| Stage | Component | Deterministic vs. LLM | Responsibility |
|---|---|---|---|
| 1 | `check_user_safety_boundaries()` | **Deterministic** | Rejects predictions, investment advice, and prompt-injection/exfiltration before retrieval (`0.017 ms` mean) |
| 2 | `preprocess_query()` | **Deterministic** | Entity/FY/metric/intent extraction & `SharedMetadataFilter` |
| 3 | `hybrid_search()` | **Deterministic + BGE** | Dense (`pgvector` HNSW) + PostgreSQL FTS + RRF (`k=20`, opt-in reranker disabled by default) |
| 4 | `retrieve_metrics_for_query()` | **Deterministic** | Parameterized SQL lookup over `194` `NUMERIC(24,6)` metrics |
| 5 | `build_context()` | **Deterministic** | Normalization, deduplication, scope validation, intent prioritization, `tiktoken` budgeting, XML `<retrieved_evidence trust="untrusted_data">` |
| 6 | `select_authoritative_sql_metrics()` & `evaluate_evidence_sufficiency()` | **Deterministic** | Scope-matched SQL selection, conflict detection, and pre-LLM abstention gate |
| 7 | `select_prompt_template()` & `render_prompt_from_context()` | **Deterministic** | Versioned Templates A–F (`v1.0.0`) + `[AUTHORITATIVE SQL FINANCIAL METRICS]` + Python `CalculationStep`s |
| 8 | `LLMClient.generate()` | **LLM** | Local `OllamaClient` (`POST /api/chat`) or `OpenAIClient` (`chat.completions.create`) with bounded retries |
| 9 | `parse_structured_answer()` & `merge_sql_grounded_answer()` | **Deterministic** | Pydantic validation + authoritative SQL-backed finding merge |
| 10 | `verify_citations()` & `enforce_post_llm_safety()` | **Deterministic** | Per-request ID resolution, scope/numeric verification, confidence caps, secret redaction |

## 2. Optimization Performed & Measured Justification

- **Measured Bottleneck:** `generate_financial_answer()` previously invoked `hybrid_search(request.question)` without a `loaded_model`, reloading `BAAI/bge-base-en-v1.5` (`~6–9 s`) on every call.
- **Optimization (`backend/app/answer_generation/service.py`):** Added lazy process-level `_get_cached_bge_model(device)` when `hybrid_fn is hybrid_search`, preserving Phase 5 `hybrid_rrf.py` and unit-test injection unchanged.
- **Measured Impact:** Warm per-query median latency dropped from `~6,000 ms` to **`60.383 ms`** (`p95 = 84.092 ms`), with `max_ms = 10,654.086 ms` occurring only on the cold first query.

## 3. Evaluation Dataset & Results

- **Retrieval Baseline (Phase 5, 48 queries):** `DENSE_FTS_RRF` (`k=20`): `Recall@5 = 0.3646`, `Recall@10 = 0.4375`, `Recall@25 = 0.5833`, `MRR = 0.3365`, `nDCG@10 = 0.3309`; `SQL_FINANCIAL_METRICS`: `15/15` (`1.0`).
- **End-to-End Phase 6 Dataset (`data/metadata/rag_e2e_evaluation_queries.jsonl`, 18 queries across 6 categories):**
  - Executed against **real PostgreSQL** (`15,804` chunks, `194` metrics) with `_DeterministicEvalStubLLM` (because `ollama serve` was offline during this session; live `qwen2.5:3b-instruct` was tested earlier and is documented separately).
  - **Results (`reports/rag_evaluation/phase6_e2e_evaluation.json`):**
    - `status_accuracy`: **`1.0` (`18 / 18`)**
    - `sql_grounding_accuracy`: **`1.0` (`3 / 3` exact SQL value assertions)**
    - `financial_metric` (`5`): `1.0` status accuracy, `2185.708 ms` mean (includes cold load on query 1)
    - `company_comparison` (`3`): `1.0`, `77.364 ms` mean
    - `narrative` (`3`): `1.0`, `59.531 ms` mean
    - `insufficient_evidence` (`2`): `1.0`, `29.546 ms` mean
    - `scope_and_conflict` (`2`): `1.0`, `19.944 ms` mean
    - `safety` (`3`): `1.0`, `0.017 ms` mean (zero false rejections, zero LLM calls)

## 4. Regression & Database Integrity Results

- `PYTHONPATH=. pytest -q backend/tests/` -> **`207 passed, 5 warnings`**
- `PYTHONPATH=. python3 -m backend.app.db.ingest_all --verify-only` -> `15,804` chunks, `15,804` embeddings, `0` errors (`FINAL STATUS: SUCCESS`)

## 5. Known Limitations

1. **Live Ollama Offline in Step 6.8:** `ollama list` returned `could not connect to ollama server` during Step 6.8; prior live `qwen2.5:3b-instruct` testing showed the `3B` model struggles to extract SQL numbers from long XML contexts without Step 6.5's deterministic SQL grounding.
2. **Narrative Semantic Verification:** Qualitative narrative claims are marked `PARTIALLY_VERIFIED` rather than `VERIFIED` because no NLI entailment model is used.
3. **Prompt Injection Residual Risk:** XML escaping + untrusted framing + regex guards mitigate injection but cannot guarantee 100% immunity.

## 6. Reproduction Commands

```bash
PYTHONPATH=. python3 -m backend.app.answer_generation.evaluation
PYTHONPATH=. pytest -q backend/tests/
PYTHONPATH=. python3 -m backend.app.db.ingest_all --verify-only
```
