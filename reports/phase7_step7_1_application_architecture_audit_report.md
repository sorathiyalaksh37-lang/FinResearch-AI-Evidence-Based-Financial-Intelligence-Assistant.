# Phase 7 – Step 7.1: Application Architecture & Existing Codebase Audit Report

**Audit Scope:** Strictly audit and design only. No existing Python source files, database schemas/data, `.env`, or package installations were modified.

---

## 1. Executive Summary

FinResearch AI has completed Phases 1–6 (`207/207` `pytest` tests passing, `15,804` chunks, `15,804` embeddings, `194` verified `financial_metrics` rows). The backend domain, retrieval, context, LLM, prompt, citation, and safety layers are modular and production-ready, **but no FastAPI application entry point (`main.py`), HTTP routers, or `frontend/` directory exist yet**. FastAPI, Uvicorn, Node.js, and npm are already available in the local environment.

---

## 2. Repository Structure Findings

- **Top-level layout:** `README.md`, `.env.example`, `.gitignore`, `backend/`, `data/`, `docs/`, `reports/`.
- **Frontend status:** **No `frontend/` directory exists** (`ls -la` confirms zero frontend files).
- **Backend packages (`backend/app/`):**
  - `core/` (`config.py`, `logging.py`)
  - `db/` (`session.py`, `health.py`, `migrator.py`, `migrations/001–003`, `sql_ingestion.py`, `vector_ingestion.py`, `ingest_all.py`, `financial_metric_extractor.py`)
  - `schemas/` (`normalized_document.py`, `chunk.py`, `context.py`, `citation.py`)
  - `ingestion/`, `chunking/`, `embeddings/`
  - `retrieval/` (`query_preprocessor.py`, `metadata_filter.py`, `metric_aliases.py`, `vector_search.py`, `fts_search.py`, `hybrid_rrf.py`, `cross_encoder_reranker.py`, `financial_metric_registry.py`, `financial_metric_retrieval.py`, `evaluation.py`)
  - `context/` (`builder.py`, `normalizer.py`, `prioritizer.py`, `validator.py`, `renderer.py`, `token_counter.py`)
  - `llm/` (`base.py`, `schemas.py`, `exceptions.py`, `openai_client.py`, `ollama_client.py`, `factory.py`)
  - `prompts/` (`base.py`, `instructions.py`, `templates.py`, `versioning.py`, `structured_answer.py`)
  - `citations/` (`resolver.py`, `scope_checker.py`, `numeric_checker.py`, `verifier.py`)
  - `answer_generation/` (`schemas.py`, `service.py`, `prompt_selector.py`, `calculations.py`, `response_parser.py`, `metric_grounding.py`, `safety.py`, `evaluation.py`)
- **Missing API layer:** `grep` across `backend/` confirms zero `FastAPI`, `APIRouter`, or `uvicorn` entry points exist yet.
- **Database tables:** Migrations `001`–`003` define `document_chunks`, `chunk_embeddings`, `financial_metrics`, and `schema_migrations`. No `research_queries` / history table exists yet.

---

## 3. Existing Backend Architecture

- **Configuration:** `backend/app/core/config.py` (`Settings(BaseSettings)`, `get_settings()`) loads `.env` (`LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL=http://localhost:11434`, `OLLAMA_MODEL`, `OPENAI_API_KEY` as `SecretStr`, `DATABASE_URL`).
- **Database:** `psycopg2` pooled connections (`get_pooled_connection`) and `check_database_health()` (`backend/app/db/health.py`).
- **Synchronous Core:** All retrieval, context, LLM (`OllamaClient`/`OpenAIClient`), citation, and answer-generation functions are synchronous; FastAPI endpoints should either define `def` path operations (executed in FastAPI's AnyIO threadpool) or wrap calls with `anyio.to_thread.run_sync` so the event loop is never blocked.

---

## 4. Phase 6 Integration Interfaces & Exact Function Signatures

| Stage | Module & Exact Signature | Reuse Strategy |
|---|---|---|
| Health Check | `backend/app/db/health.py`: `check_database_health(database_url: str \| None = None, *, connect_timeout: int \| None = None) -> dict[str, Any]` | Reuse directly in `GET /health` (+ optional Ollama `/api/tags` probe) |
| Company Registry | `backend/app/retrieval/query_preprocessor.py`: `COMPANY_REGISTRY: dict[str, dict[str, object]]` | Reuse directly in `GET /api/v1/companies` & `/companies/{ticker}` (joined with doc/metric counts from PostgreSQL) |
| SQL Metrics | `backend/app/retrieval/financial_metric_retrieval.py`: `retrieve_financial_metrics(query: FinancialMetricQuery, *, database_url: str \| None = None) -> FinancialMetricRetrievalResponse` | Reuse directly in `GET /api/v1/metrics/{ticker}` |
| End-to-End RAG | `backend/app/answer_generation/service.py`: `generate_financial_answer(request: FinancialAnswerRequest, *, llm_client: LLMClient \| None = None, prompt_registry: PromptRegistry = DEFAULT_PROMPT_REGISTRY, database_url: str \| None = None, ...) -> FinancialAnswerResponse` | Reuse directly inside an API-facing service wrapper for `POST /api/v1/research/query` (no RAG duplication) |
| Query Preprocessing | `backend/app/retrieval/query_preprocessor.py`: `preprocess_query(query_text: str) -> PreprocessedQuery` | Invoked internally by `generate_financial_answer()` |
| Hybrid Retrieval | `backend/app/retrieval/hybrid_rrf.py`: `hybrid_search(...) -> HybridSearchResponse` | Invoked internally by `generate_financial_answer()` (with `_get_cached_bge_model`) |
| Context Builder | `backend/app/context/builder.py`: `build_context(request: ContextBuildRequest, *, token_counter: TokenCounter \| None = None) -> ContextBuildResult` | Invoked internally by `generate_financial_answer()` |
| Citation Verification | `backend/app/citations/verifier.py`: `verify_citations(request: CitationVerificationRequest) -> CitationVerificationResult` | Invoked internally by `generate_financial_answer()` |

---

## 5. Proposed API Endpoint Specifications

| Method & URL | Essential? | Purpose | Request Schema | Response Schema | Validation & Expected Errors |
|---|---|---|---|---|---|
| `GET /health` | **Essential** | Verify FastAPI, PostgreSQL (`pgvector`), and local Ollama reachability | None | `HealthResponse` (`status`, `database`, `llm_provider`, `ollama_reachable`) | `200 OK` (healthy/degraded) or `503 Service Unavailable` if DB down |
| `GET /api/v1/companies` | **Essential** | List supported companies (`AAPL`, `MSFT`, `RELIANCE`, `TCS`), fiscal rules, currencies, and indexed periods | None | `CompanyListResponse` (`companies: list[CompanySummary]`) | `200 OK`; `500`/`503` on DB error |
| `GET /api/v1/companies/{ticker}` | **Essential** | Return metadata, indexed documents, and available fiscal years for one company | Path `ticker: str` | `CompanyDetailResponse` | Uppercase normalize `ticker`; `404 Not Found` for unsupported ticker |
| `POST /api/v1/research/query` | **Essential** | Execute end-to-end grounded RAG answer generation | `ResearchQueryAPIRequest` (wraps `FinancialAnswerRequest` + optional `ticker_filter` / `fiscal_year_filter`) | `FinancialAnswerResponse` (or API DTO wrapping it cleanly) | `question` 3–1000 chars (`422`); `504` on LLM timeout; `503` on DB/Ollama failure |
| `GET /api/v1/metrics/{ticker}` | **Optional (Recommended)** | Query structured SQL `financial_metrics` for metric cards/charts | Query params: `metric_code?`, `fiscal_year?`, `reporting_basis?` | `FinancialMetricRetrievalResponse` | Validate ticker/FY/basis; `404` for unknown ticker; `503` on DB error |
| `GET /api/v1/research/history` | **Optional (Deferred)** | List recent research queries | Query params: `limit`, `offset` | `ResearchHistoryResponse` | **Not currently supported in DB** (requires migration `004_add_research_history.sql` if enabled) |

---

## 6. Proposed Frontend Technology Stack

- **Core:** **React 18+**, **TypeScript**, **Vite** (fast HMR, strict static typing aligned with Pydantic schemas).
- **Styling & Icons:** **Tailwind CSS** + **Lucide React** (`lucide-react`) for clean financial UI badges (verified SQL vs. partially verified narrative vs. abstention).
- **HTTP Client:** Native **`fetch`** wrapped in a typed `apiClient.ts` (with `AbortController` timeout handling) — avoids extra Axios bundle weight.
- **Routing & Charts (Optional/Minimal):** **React Router** only if multi-page navigation (e.g., `/`, `/companies/:ticker`) is needed; **Recharts** only if multi-year metric trend charts are rendered from `GET /api/v1/metrics/{ticker}`.

---

## 7. Proposed Frontend Directory Structure

```text
frontend/
├── index.html
├── package.json
├── tsconfig.json
├── vite.config.ts
├── .env.example              # VITE_API_BASE_URL=http://localhost:8000
└── src/
    ├── main.tsx
    ├── App.tsx
    ├── types/                # TypeScript mirrors of FinancialAnswerResponse, CitationVerificationResult, CompanySummary
    ├── services/             # apiClient.ts, researchApi.ts, companiesApi.ts, metricsApi.ts
    ├── hooks/                # useResearchQuery.ts, useCompanies.ts
    ├── components/
    │   ├── QueryForm.tsx     # Question input, company/FY filters, submit & loading state
    │   ├── AnswerPanel.tsx   # Answer text, confidence badge, safety/abstention banner
    │   ├── MetricCards.tsx   # Verified SQL metric cards (value, unit, currency, basis, GAAP/Ind AS)
    │   ├── CitationList.tsx  # Verified vs. Partially Verified vs. Unverified citations & provenance
    │   └── ScopeBadges.tsx   # Ticker, FY, Currency, Standard, Reporting Basis pills
    ├── pages/
    │   └── ResearchPage.tsx
    └── utils/                # formatters.ts (currency/scale formatting without mutating backend values)
```

---

## 8. Financial Research User Experience Requirements

- **Inputs:** Free-text financial research question + optional company selector (`AAPL`, `MSFT`, `RELIANCE`, `TCS`) and fiscal year selector (`FY2024`–`FY2026`).
- **Clear Grounding Distinction:**
  - **SQL-Backed Figures:** Render in dedicated **Metric Cards** with a `VERIFIED (SQL)` badge, showing exact `raw_value`/`normalized_value`, `currency`, `unit`, `fiscal_year`, `reporting_basis` (`CONSOLIDATED`/`STANDALONE`), and `accounting_standard` (`U.S. GAAP`/`Ind AS`).
  - **Narrative Explanations:** Render with `PARTIALLY_VERIFIED` / `UNVERIFIED` citation badges (`Semantic entailment not deterministically verified`) and link to PDF `page_number`/`table_id` or SEC `sec_accession_number` + `html_anchor`.
- **Abstention & Safety States:** Dedicated warning/abstention banner when `status === "INSUFFICIENT_EVIDENCE"` displaying `insufficient_evidence_reason`, `sufficiency.missing_requirements`, `conflicts`, and `warnings`.

---

## 9. Security and Reliability Requirements

- **CORS:** Explicit allowlist via `CORS_ORIGINS` in `Settings` (e.g., `http://localhost:5173` for Vite dev), never `*` with credentials in production.
- **Validation & Timeouts:** Enforce `question` length (`<= 1000` chars matching `fts_max_query_length`), HTTP request timeouts exceeding `LLM_TIMEOUT_SECONDS` (`e.g., 65s`), and structured JSON error responses (`503` when PostgreSQL or Ollama is unreachable, `504` on timeout) without stack traces or secrets.
- **Logging & Secrets:** Never log `OPENAI_API_KEY`, DB credentials, or full retrieved context; log `trace_id`, latency, status, and token counts.
- **Frontend Env:** Only expose `VITE_API_BASE_URL` in `frontend/.env.example` — never place LLM keys in frontend code.

---

## 10. Testing Strategy

- **Backend API Tests (`FastAPI TestClient`):** Request validation (`422`), `GET /health` (mocked DB/Ollama healthy & `503`), `GET /api/v1/companies`, `POST /api/v1/research/query` (mocked `generate_financial_answer` for `SUCCESS`, `INSUFFICIENT_EVIDENCE`, unsupported prediction, `503` Ollama down, `503` DB down, citation serialization, CORS headers).
- **Frontend Tests (Vitest + React Testing Library):** `QueryForm` validation, `MetricCards` rendering of SQL vs. narrative badges, `CitationList` provenance rendering, abstention banner rendering, and mocked `fetch` error handling.
- **End-to-End Smoke Test:** Start FastAPI + Vite locally against PostgreSQL (and Ollama when running) to verify the full browser-to-DB flow.

---

## 11. Risks and Recommendations

| Severity | Risk | Recommendation |
|---|---|---|
| **High** | First-query cold start (`~10.6s` BGE load) + synchronous blocking in FastAPI | Pre-warm `_get_cached_bge_model` in FastAPI `lifespan` startup and run `generate_financial_answer` in FastAPI's threadpool (`def` route) |
| **High** | Local Ollama daemon offline (`503` on LLM-requiring queries) | Probe Ollama in `/health` and surface a clear `503` / degraded UI banner rather than crashing |
| **Medium** | Missing `fastapi` / `uvicorn` in `backend/requirements.txt` | Add `fastapi>=0.115.0`, `uvicorn>=0.30.0`, `httpx>=0.27.0` to `backend/requirements.txt` in Step 7.2 |
| **Medium** | `GET /api/v1/research/history` has no DB table | Defer history persistence to an optional later step (`004` migration) rather than inventing in-memory state |
| **Low** | Local `qwen2.5:3b-instruct` narrative quality | Keep deterministic SQL metric grounding enabled and surface `PARTIALLY_VERIFIED` badges honestly |

---

## 12. Proposed Phase 7 Step-by-Step Implementation Plan

- **Step 7.2:** FastAPI Core App, Configuration (`CORS_ORIGINS`), Health & Metadata Endpoints (`/health`, `/api/v1/companies`, `/api/v1/companies/{ticker}`, `/api/v1/metrics/{ticker}`), and API tests.
- **Step 7.3:** Research Query Endpoint (`POST /api/v1/research/query`), API error mapping, lifespan BGE pre-warming, and integration tests.
- **Step 7.4:** Frontend Scaffold (Vite + React + TypeScript + Tailwind), typed API client, and core UI components (`QueryForm`, `AnswerPanel`, `MetricCards`, `CitationList`).
- **Step 7.5:** Frontend–Backend Integration, Error/Abstention UX, and End-to-End Verification.

## 13. Exact Files Expected in Subsequent Steps

- **Backend (Steps 7.2–7.3):** `backend/app/main.py`, `backend/app/api/v1/router.py`, `backend/app/api/v1/health.py`, `backend/app/api/v1/companies.py`, `backend/app/api/v1/research.py`, `backend/app/api/v1/metrics.py`, `backend/app/schemas/api.py`, `backend/tests/integration/test_api_endpoints.py`, updates to `backend/app/core/config.py` and `backend/requirements.txt`.
- **Frontend (Steps 7.4–7.5):** `frontend/` scaffold as outlined in Section 7.
