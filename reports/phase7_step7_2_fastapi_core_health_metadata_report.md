# Phase 7 – Step 7.2: FastAPI Core Application, Health & Metadata Endpoints Report

## 1. Files Created and Modified

- **Created:**
  - `backend/app/main.py` (`create_app()`, `app`, `lifespan`, `CORSMiddleware`, safe exception handler)
  - `backend/app/schemas/api.py` (`APIErrorResponse`, `HealthDependencyStatus`, `HealthResponse`, `CompanySummary`, `CompanyListResponse`)
  - `backend/app/api/__init__.py`, `dependencies.py`
  - `backend/app/api/routers/__init__.py`, `health.py`, `companies.py`, `metrics.py`
  - `backend/tests/unit/test_api_core.py`
  - `reports/phase7_step7_2_fastapi_core_health_metadata_report.md`
- **Modified:**
  - `backend/app/core/config.py` (`APP_ENV`, `CORS_ORIGINS` validation rejecting `*`)
  - `.env.example`
  - `backend/requirements.txt` (`fastapi>=0.115.0`, `uvicorn>=0.30.6`)
  - `README.md`

## 2. Implemented Endpoints & Dependency Versions

- **Installed Versions:** `fastapi==0.115.0`, `uvicorn==0.30.6`.
- **Endpoints:**
  - `GET /health` — Reuses `check_database_health()` and probes Ollama `/api/tags` separately (`503` if DB unhealthy; `200` `"degraded"` if DB healthy and Ollama offline).
  - `GET /api/v1/companies` — Deterministic list from `COMPANY_REGISTRY` (`AAPL`, `MSFT`, `RELIANCE`, `TCS`).
  - `GET /api/v1/companies/{ticker}` — Case-insensitive lookup (`404` on unknown ticker).
  - `GET /api/v1/metrics/{ticker}` — Reuses `retrieve_financial_metrics()` with optional `fiscal_year`, `reporting_basis`, and `metric_code` filters (`404` unknown ticker, `422` invalid filter, `503` DB error).

## 3. Verification Results

- `PYTHONPATH=. pytest -v backend/tests/unit/test_api_core.py` -> `6 passed`
- `PYTHONPATH=. pytest -q backend/tests/` -> `213 passed, 5 warnings`
- `PYTHONPATH=. python3 -m backend.app.db.ingest_all --verify-only` -> `15,804` chunks, `15,804` embeddings, `0` errors (`FINAL STATUS: SUCCESS`)
- **Live Endpoint Verification (against real PostgreSQL):** `/health` (`degraded` with DB `healthy` & Ollama `unavailable`), `/api/v1/companies` (`4` companies), `/api/v1/companies/AAPL` (`200`), `/api/v1/companies/UNKNOWN` (`404`), `/api/v1/metrics/AAPL?fiscal_year=FY2025` (`200`).

## 4. Boundaries Confirmed

- `/api/v1/research/query` was **not** implemented (belongs to Step 7.3).
- Phase 5 retrieval, Phase 6 answer-generation, and database schema/data were **not** modified.
