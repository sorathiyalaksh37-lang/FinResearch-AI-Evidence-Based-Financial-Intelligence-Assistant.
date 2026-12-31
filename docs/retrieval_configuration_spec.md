# Retrieval Configuration & Security Specification (Phase 5, Step 5.1)

This document defines centralized configuration parameters, timeout/resource limits, and security controls for **FinResearch AI**'s planned hybrid retrieval engine.

---

## 1. Proposed Retrieval Configuration Parameters

All parameters below will be added to `Settings` (`backend/app/core/config.py`) with environment-variable overrides in `.env.example` during Phase 5 implementation—never hardcoded inside retrieval modules.

| Setting Name | Proposed Default | Valid Range | Purpose |
| :--- | :---: | :---: | :--- |
| `RETRIEVAL_DENSE_TOP_K` | `40` | `5..200` | Candidate count from `pgvector` cosine search |
| `RETRIEVAL_FTS_TOP_K` | `40` | `5..200` | Candidate count from PostgreSQL FTS `GIN` search |
| `RETRIEVAL_RRF_K` | `60` | `1..200` | RRF smoothing constant $k$ |
| `RETRIEVAL_RRF_DENSE_WEIGHT` | `1.0` | `0.0..5.0` | Weight applied to dense RRF term |
| `RETRIEVAL_RRF_FTS_WEIGHT` | `1.0` | `0.0..5.0` | Weight applied to FTS RRF term |
| `RETRIEVAL_RERANK_TOP_N` | `25` | `5..100` | RRF candidates forwarded to cross-encoder |
| `RETRIEVAL_FINAL_TOP_K` | `8` | `1..30` | Final evidence chunks returned after reranking |
| `RERANKER_MODEL_NAME` | `BAAI/bge-reranker-base` | non-empty | Cross-encoder model identifier |
| `RERANKER_MAX_LENGTH` | `512` | `128..8192` | Maximum combined `(query + doc)` token budget |
| `RERANKER_BATCH_SIZE` | `16` | `1..64` | Cross-encoder inference batch size |
| `RETRIEVAL_DB_TIMEOUT_MS` | `5000` | `500..30000` | PostgreSQL `SET LOCAL statement_timeout` |
| `RETRIEVAL_TOTAL_TIMEOUT_SEC` | `15` | `1..120` | End-to-end retrieval budget |
| `RETRIEVAL_MIN_EVIDENCE_CHUNKS` | `1` | `1..10` | Minimum chunks required to pass evidence gate |

---

## 2. Security & Reliability Controls

1. **SQL Parameterization:** 100% of `WHERE` filters (`ticker_symbol`, `fiscal_year`, `reporting_basis`), `websearch_to_tsquery`, and `vector` literals use `psycopg2` bound parameters (`%s`). Zero f-string SQL value interpolation.
2. **Input Validation:** Bound query length (`1..1,000` chars), strip control characters, and validate filter enums against allowed values (`AAPL`, `MSFT`, `RELIANCE`, `TCS`, `CONSOLIDATED`, `STANDALONE`, `GENERAL`).
3. **Database Timeouts & Pool Safety:** Execute read-only retrieval inside `get_pooled_connection()` with `SET LOCAL statement_timeout = ...` so runaway FTS/vector queries abort cleanly without exhausting the connection pool.
4. **Secret Protection:** Reuse `redact_database_url()` in all error logs; never log DSN credentials or API keys.
5. **Graceful Model Fallback:** If the cross-encoder fails to load or exceeds `RETRIEVAL_TOTAL_TIMEOUT_SEC`, log a structured warning and return RRF-ranked candidates with `reranked = false`; if dense embedding fails, fall back to FTS-only (`retrieval_mode = "fts_fallback"`).
