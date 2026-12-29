# Technology Stack Justification

This document defines and justifies the proposed technology stack for **FinResearch AI – Financial Research Assistant**.

> **Status:** Proposed architecture baseline (Phase 1, Step 1.4). Candidate models and retrieval configurations remain subject to benchmarking in later phases. No dependencies have been installed yet.

---

## 1. Stack Overview

| Layer | Proposed Technology | Status |
| :--- | :--- | :--- |
| Programming Language | Python | Selected |
| PDF Processing | PyMuPDF (`fitz`) + `pdfplumber` | Selected |
| Embedding Framework & Candidate | Sentence Transformers (`BAAI/bge-base-en-v1.5`) | Framework Selected / Model Candidate |
| Reranker Candidate | `BAAI/bge-reranker-base` | Candidate (Awaiting Benchmarking) |
| Relational Database | PostgreSQL | Selected |
| Vector Storage & Search | `pgvector` | Selected |
| Keyword Retrieval | PostgreSQL Full Text Search (`tsvector` + GIN) | Selected |
| LLM Provider | OpenAI API | Selected (Abstracted Interface) |
| Backend Framework | FastAPI | Selected |
| Frontend Framework | React + TypeScript + Vite | Selected |
| Data Visualization | Recharts | Selected |
| Data Analysis | Pandas + NumPy | Selected |
| Containerization & Deployment | Docker + Docker Compose | Selected |
| Testing Framework | `pytest` | Selected |

---

## 2. Detailed Technology Justification

### 2.1 Language: Python
- **Purpose:** Primary backend, ingestion, NLP/embedding, retrieval, and testing language.
- **Why Selected:** Industry standard for AI/ML, RAG pipelines, PDF parsing, and financial data processing with mature ecosystem support.
- **Alternatives Considered:** Node.js/TypeScript, Go, Java.
- **Advantages:** Rich ML/NLP libraries (`sentence-transformers`, `pandas`, `numpy`), fast prototyping, strong FastAPI integration.
- **Disadvantages:** Slower raw CPU execution than compiled languages for heavy loops; mitigated by C/Rust-backed libraries (PyMuPDF, PyTorch, NumPy).
- **Integration:** Powers FastAPI backend, PDF ingestion workers, Sentence Transformers inference, OpenAI API client, and `pytest` suite.

### 2.2 PDF Processing: PyMuPDF and `pdfplumber`
- **Purpose:** Extract page-numbered narrative text and structured financial tables from machine-readable PDFs (`FR-002`, `FR-004`).
- **Why Selected:** Combining both tools covers complementary strengths: PyMuPDF provides fast, accurate page-level text extraction and metadata inspection, while `pdfplumber` excels at detecting table boundaries and cell structures in financial statements.
- **Alternatives Considered:** `pypdf`, Apache Tika, Unstructured, cloud OCR/Document AI services.
- **Advantages:** Local execution with zero per-page API cost; exact page-number preservation; strong table extraction control.
- **Disadvantages:** Complex multi-page or borderless tables still require careful post-processing; does not handle scanned image-only PDFs (consistent with `CON-001`).
- **Integration:** Feeds cleaned page text and extracted table records into the chunking pipeline and PostgreSQL `document_pages` / `financial_metrics` tables.

### 2.3 Embeddings: Sentence Transformers (`BAAI/bge-base-en-v1.5` Candidate)
- **Purpose:** Generate dense vector embeddings for document chunks and user queries (`FR-004`, `FR-005`).
- **Why Selected:** Sentence Transformers provides a clean, local, reproducible Python interface for open-weight embedding models without external embedding API latency or per-token cost. `BAAI/bge-base-en-v1.5` is selected as the initial candidate due to strong English retrieval performance at a compact 768-dimension footprint.
- **Alternatives Considered:** OpenAI `text-embedding-3-small` / `text-embedding-3-large`, Cohere Embed, `BAAI/bge-large-en-v1.5`.
- **Advantages:** Zero per-query embedding API cost, data stays local during indexing, 768 dimensions fit comfortably within `pgvector` HNSW index limits.
- **Disadvantages:** Requires local CPU/GPU compute during bulk PDF ingestion; 512-token input limit requires disciplined chunk sizing.
- **Integration:** Invoked during document ingestion and query embedding; vectors are stored and queried in PostgreSQL via `pgvector`.

### 2.4 Reranker Candidate: `BAAI/bge-reranker-base`
- **Purpose:** Re-score top candidate chunks from hybrid retrieval to improve precision before LLM context construction.
- **Why Selected:** Cross-encoder reranking evaluates query-chunk pairs jointly, significantly improving top-k relevance compared to bi-encoder cosine similarity alone.
- **Alternatives Considered:** `BAAI/bge-reranker-v2-m3`, Cohere Rerank API, no reranker (RRF fusion only).
- **Advantages:** Local inference, strong precision boost on nuanced financial questions, no external API dependency.
- **Disadvantages:** Adds inference latency per query; 512-token combined query+chunk limit requires keeping chunks concise.
- **Integration:** Runs after hybrid (keyword + vector) fusion to select top-k evidence chunks passed to the LLM.

### 2.5 Database & Vector Extension: PostgreSQL + `pgvector` + Full Text Search
- **Purpose:** Unified storage for relational metadata, extracted financial metrics, research history, full-text keyword search, and vector similarity search (`FR-003`–`FR-007`, `FR-015`).
- **Why Selected:** Keeping relational data, `tsvector` keyword search, and `pgvector` embeddings in one ACID-compliant database eliminates cross-database synchronization bugs (`NFR-007`) and enables single-query SQL metadata pre-filtering alongside vector/keyword search.
- **Alternatives Considered:** Separate vector DB (Pinecone, Qdrant, Chroma, FAISS) + separate SQLite/PostgreSQL.
- **Advantages:** Single operational datastore, transactional integrity between documents and chunks, native GIN indexes for FTS and HNSW indexes for vectors.
- **Disadvantages:** Less specialized than dedicated distributed vector databases at billion-vector scale (not needed for `NFR-002` target of 100+ reports / ~50,000+ chunks).
- **Integration:** Central persistence layer accessed by FastAPI services and ingestion pipelines.

### 2.6 LLM: OpenAI API
- **Purpose:** Synthesize grounded answers, comparisons, and MD&A summaries strictly from retrieved evidence (`FR-008`–`FR-014`, `FR-016`).
- **Why Selected:** Strong instruction-following, structured output reliability, and consistent citation formatting on complex multi-document financial context.
- **Alternatives Considered:** Anthropic Claude API, Google Gemini API, local open-weight LLMs (via Ollama/vLLM).
- **Advantages:** High reasoning quality, low setup overhead, reliable JSON/structured response support.
- **Disadvantages:** External API dependency, per-token cost, rate limits, and third-party data-handling considerations (`CON-006`).
- **Integration:** Wrapped behind an abstract LLM client interface in the backend so providers can be swapped without changing RAG orchestration.

### 2.7 Backend: FastAPI
- **Purpose:** Expose REST API endpoints for document upload/management, search, RAG Q&A, comparisons, metrics, and research history.
- **Why Selected:** Native Python async support, automatic OpenAPI/Swagger documentation, and Pydantic request/response validation (`NFR-004`).
- **Alternatives Considered:** Flask, Django REST Framework.
- **Advantages:** Clean dependency injection, strict schema validation, fast development velocity.
- **Disadvantages:** Requires explicit setup for background job queues if ingestion scales to very large batches.
- **Integration:** Bridges the React frontend with PostgreSQL, embedding/reranker models, and the OpenAI API.

### 2.8 Frontend & Visualization: React + TypeScript + Vite + Recharts
- **Purpose:** Provide an interactive, analyst-friendly web interface for uploading filings, querying reports, inspecting page-level citations, and visualizing extracted financial metrics (`NFR-006`).
- **Why Selected:** React + TypeScript offers type-safe UI state management; Vite provides fast local builds; Recharts integrates natively with React for clean financial bar/line comparisons.
- **Alternatives Considered:** Streamlit (faster prototype, less UI control), Next.js, Plotly.
- **Advantages:** Production-grade UX, responsive multi-panel layout (answer + side-by-side citation viewer), strong TypeScript contracts matching FastAPI schemas.
- **Disadvantages:** More boilerplate than Streamlit; requires separate frontend build step in Docker.
- **Integration:** Communicates with FastAPI over typed JSON REST endpoints.

### 2.9 Data Analysis: Pandas and NumPy
- **Purpose:** Clean extracted financial tables, normalize numeric formats, compute period-over-period deltas, and prepare structured comparison payloads.
- **Why Selected:** Standard Python toolkit for tabular financial data manipulation and vectorized numeric operations.
- **Alternatives Considered:** Polars, pure Python `csv`/dicts.
- **Advantages:** Seamless integration with `pdfplumber` table outputs and SQL result sets.
- **Disadvantages:** Memory overhead on massive datasets (negligible for single-company financial tables).
- **Integration:** Used in ingestion table normalization and backend metric comparison services.

### 2.10 Deployment & Testing: Docker, Docker Compose, and `pytest`
- **Purpose:** Reproducible local/server environments (`Docker` + `Docker Compose`) and automated unit/integration/RAG testing (`pytest`).
- **Why Selected:** Docker Compose orchestrates PostgreSQL (`pgvector`), FastAPI backend, and Vite/React frontend consistently; `pytest` is the standard Python test runner for `NFR-005` coverage targets.
- **Alternatives Considered:** Manual local virtualenvs, Kubernetes (overkill for initial single-workspace MVP), `unittest`.
- **Advantages:** One-command stack startup, isolated PostgreSQL with `pgvector` pre-installed, clean CI/CD readiness.
- **Disadvantages:** Container image size increases when bundling PyTorch/Sentence Transformers weights.
- **Integration:** Wraps all services and runs automated verification against `AC-001`–`AC-016`.
