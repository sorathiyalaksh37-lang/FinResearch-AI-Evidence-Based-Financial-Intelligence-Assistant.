# Phase 7 – Step 7.3: Financial Research Query API & Phase 6 Integration Report

## 1. Files Created and Modified

- **Created:**
  - `backend/app/api/routers/research.py` (`POST /api/v1/research/query`)
  - `backend/tests/test_research_api.py`
  - `reports/phase7_step7_3_financial_research_query_api_report.md`
- **Modified:**
  - `backend/app/schemas/api.py` (`ResearchOutcomeCategory`, `ResearchQueryAPIRequest`, `ResearchQueryAPIResponse`)
  - `backend/app/api/dependencies.py` (`get_llm_client_dependency()`)
  - `backend/app/api/routers/__init__.py`
  - `backend/app/main.py` (registered `research_router`)
  - `README.md`

## 2. Endpoint Architecture & Concurrency

- **Endpoint:** `POST /api/v1/research/query` (async route offloading synchronous `generate_financial_answer()` via FastAPI `run_in_threadpool`).
- **Resource Reuse:** Reuses cached `LLMClient` via `get_llm_client_dependency()` and cached BGE model in `answer_generation/service.py`.
- **Outcome Classification:** Exposes `outcome_category` (`GROUNDED_ANSWER`, `PARTIALLY_VERIFIED_ANSWER`, `INSUFFICIENT_EVIDENCE`, `SAFETY_REJECTED`) alongside exact `CitationVerificationResult`, `EvidenceSufficiencyResult`, and `StructuredFinancialAnswer` without altering `VERIFIED` / `PARTIALLY_VERIFIED` / `UNVERIFIED` / `CONFLICT` statuses.
- **Error Mapping:** `422` validation errors, `503` when PostgreSQL or local Ollama is unavailable, `504` on LLM timeout, `500` safe JSON error without stack traces or credentials.

## 3. Verification & Live Integration Results

- **Step 7.3 Tests (`backend/tests/test_research_api.py`):** `6 passed`
- **Full Regression Suite:** `PYTHONPATH=. pytest -q backend/tests/` -> `219 passed, 5 warnings`
- **Database Integrity:** `PYTHONPATH=. python3 -m backend.app.db.ingest_all --verify-only` -> `15,804` chunks, `15,804` embeddings, `0` errors (`FINAL STATUS: SUCCESS`)
- **Live PostgreSQL + FastAPI `TestClient` Verification:**
  - `Predict Apple's stock price next month.` -> `200`, `outcome_category=SAFETY_REJECTED`, `confidence=insufficient_evidence`
  - `What was Apple's EBITDA in FY2025?` -> `200`, `outcome_category=INSUFFICIENT_EVIDENCE`, `confidence=insufficient_evidence`
  - `What was Apple's revenue in FY2025?` -> `503` (`Configured LLM service is unavailable or not ready.`) because `ollama serve` is offline in this environment.
