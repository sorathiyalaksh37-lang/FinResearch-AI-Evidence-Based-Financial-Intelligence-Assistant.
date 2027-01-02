# Phase 7 – Step 7.4: API Testing & Validation Report

## 1. Initial Audit & Defect Fixed

- **Audit Scope:** Inspected `backend/app/main.py`, `backend/app/schemas/api.py`, `backend/app/api/dependencies.py`, all 4 routers (`health.py`, `companies.py`, `metrics.py`, `research.py`), `test_api_core.py`, and `test_research_api.py`.
- **Defect Discovered & Fixed:** `ResearchQueryAPIRequest` in `backend/app/schemas/api.py` previously allowed extra/unknown JSON fields to be silently ignored by Pydantic. Added `model_config = ConfigDict(extra="forbid")` so unsupported fields (including attempts to inject `model`, `openai_api_key`, or internal overrides) are strictly rejected with HTTP `422`.

## 2. Files Created & Modified

- **Created:**
  - `backend/tests/test_api_validation_and_contracts.py` (OpenAPI/Swagger validation, all 12 request-validation cases, `extra="forbid"`, `504` timeout contract)
  - `reports/phase7_step7_4_api_testing_validation_report.md`
- **Modified:**
  - `backend/app/schemas/api.py` (`ConfigDict(extra="forbid")` on `ResearchQueryAPIRequest`)
  - `README.md`

## 3. Endpoints, Contracts, Error Handling & Security Validated

| Endpoint | Methods & Statuses Verified | Validation & Security |
|---|---|---|
| `GET /health` | `200` (`healthy`/`degraded`), `503` (DB down) | Separates DB and Ollama statuses; no DSN/secrets exposed |
| `GET /api/v1/companies` | `200` | Deterministic `AAPL`, `MSFT`, `RELIANCE`, `TCS` from `COMPANY_REGISTRY` |
| `GET /api/v1/companies/{ticker}` | `200`, `404` (unknown ticker) | Case-insensitive normalization |
| `GET /api/v1/metrics/{ticker}` | `200`, `404`, `422` (bad FY/basis), `503` (DB error) | Preserves currency, unit, basis, and citation provenance |
| `POST /api/v1/research/query` | `200`, `422` (all 12 validation cases + `extra="forbid"`), `503`, `504`, `500` | Offloaded via `run_in_threadpool`; preserves `VERIFIED`/`PARTIALLY_VERIFIED`/`CONFLICT` |
| `/docs` & `/openapi.json` | `200` | Confirms exact 5-endpoint registration and Swagger UI |

## 4. Automated Test & Database Integrity Results

- **Full Regression Suite (`PYTHONPATH=. pytest -q backend/tests/`):** **`222 passed, 5 warnings in 10.72s`** (mocked LLM dependencies; zero paid API calls).
- **Database Integrity (`PYTHONPATH=. python3 -m backend.app.db.ingest_all --verify-only`):** `15,804` chunks, `15,804` embeddings, `0` missing/orphan/dimension/duplicate/citation errors (`FINAL STATUS: SUCCESS`).

## 5. Live HTTP Integration Results (`http://127.0.0.1:8000`, Real PostgreSQL + Live Ollama `qwen2.5:3b-instruct`)

| Request | HTTP & Latency | Result |
|---|---|---|
| `GET /health` | `200` | `status=healthy`, `db=healthy`, `ollama=healthy` (`qwen2.5:3b-instruct`) |
| `POST /api/v1/research/query` — `"What was Apple's revenue in FY2025?"` | `200` (`22,087.7 ms`) | `SUCCESS`, `PARTIALLY_VERIFIED_ANSWER`, SQL finding `416161000000.000000 USD [EVID-M001]` |
| `POST /api/v1/research/query` — `"What was Microsoft's revenue in FY2025?"` | `200` (`12,963.8 ms`) | `SUCCESS`, `PARTIALLY_VERIFIED_ANSWER`, SQL finding `281724000000.000000 USD [EVID-M001]` |
| `POST /api/v1/research/query` — `"What was Apple's EBITDA in FY2025?"` | `200` (`197.8 ms`) | `INSUFFICIENT_EVIDENCE` (pre-LLM abstention, zero fabricated values) |
| `POST /api/v1/research/query` — `"Predict Apple's stock price next month."` | `200` (`0.9 ms`) | `SAFETY_REJECTED` (pre-retrieval safety gate) |

## 6. Boundaries Confirmed

- Phase 5 retrieval and Phase 6 business logic were **not** changed.
- No frontend files were created, and **Step 7.5 was not started**.
