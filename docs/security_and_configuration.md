# Security and Configuration

This document defines the security controls, configuration management, logging, and error-handling standards for **FinResearch AI**, aligned with `NFR-003`, `NFR-004`, `NFR-008`, and `CON-006`.

---

## 1. Environment Variables & Secret Protection

- **Zero Hardcoded Secrets:** API keys, database passwords, and connection strings must never appear in source code, Dockerfiles, or documentation (`NFR-004`).
- **`.env` + `.gitignore`:** Local secrets reside in `.env` (excluded via `.gitignore`). Only `.env.example` with placeholder values is committed to version control.
- **Proposed Configuration Variables:**
  - `DATABASE_URL` — PostgreSQL connection string
  - `OPENAI_API_KEY` — OpenAI API credential
  - `OPENAI_MODEL` — Target LLM identifier
  - `EMBEDDING_MODEL_NAME` — e.g., `BAAI/bge-base-en-v1.5`
  - `RERANKER_MODEL_NAME` — e.g., `BAAI/bge-reranker-base`
  - `MAX_UPLOAD_SIZE_MB` — Maximum allowed PDF upload size
  - `LOG_LEVEL` — `INFO` / `DEBUG` / `WARNING`

---

## 2. Input Validation & File Upload Restrictions

- **PDF Validation (`FR-002`, `AC-002`):**
  - Enforce maximum file size (`MAX_UPLOAD_SIZE_MB`).
  - Validate both file extension (`.pdf`) and file header magic bytes (`%PDF-`)—do not trust client-provided MIME types alone.
  - Reject encrypted/password-protected PDFs, 0-byte files, and image-only PDFs with zero extractable text.
- **Path Traversal Prevention:** Never use raw user-supplied filenames directly as filesystem paths; sanitize filenames and store files under generated `document_id` keys.
- **Query Validation:** Enforce Pydantic schema validation on all FastAPI endpoints, bounding query length and filter values.

---

## 3. Database Security

- **Parameterized Queries:** 100% of SQL and `pgvector` queries must use bound parameters—never string interpolation or f-strings—to prevent SQL injection (`NFR-004`).
- **Least Privilege:** The application database user should only hold permissions required for application tables and `pgvector` operations, not superuser privileges.

---

## 4. Logging & Observability (`NFR-008`)

- **Structured JSON Logging:** Log ingestion events, retrieval latencies, top retrieved `chunk_id`s, LLM token usage, and errors in structured format.
- **Secret Redaction:** Never log `OPENAI_API_KEY`, `DATABASE_URL` credentials, or authorization headers.

---

## 5. Error Handling (`NFR-003`)

- **Graceful Degradation:** Wrap external OpenAI API calls and PDF parsing operations in explicit `try/except` handlers with timeouts and bounded retries.
- **Transaction Rollback:** Wrap multi-table document ingestion writes (`financial_documents`, `document_pages`, `document_chunks`, `embeddings`) in database transactions so failed uploads leave zero orphaned records.
- **Safe User Messages:** Return clean, plain-English error messages to the UI without exposing internal stack traces, file paths, or database details.
