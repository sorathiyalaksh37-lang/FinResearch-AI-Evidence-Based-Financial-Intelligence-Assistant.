# System Architecture

This document presents the end-to-end technical architecture of **FinResearch AI – Financial Research Assistant**, spanning data ingestion, document processing, embedding, hybrid retrieval, RAG generation, backend APIs, frontend UI, and PostgreSQL storage.

---

## 1. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Client["Frontend (React + TypeScript + Vite)"]
        UI[Research Workspace UI]
        Charts[Recharts Visualizations]
        Viewer[Citation & Evidence Viewer]
    end

    subgraph API["Backend (FastAPI - Python)"]
        UploadRouter[Upload & Document Router]
        QueryRouter[Search & RAG Q&A Router]
        HistoryRouter[Research History Router]
        IngestSvc[Ingestion & PDF Pipeline]
        RetSvc[Hybrid Retrieval & Rerank Service]
        LLMSvc[OpenAI LLM & Citation Verifier]
    end

    subgraph Models["Local ML Models (Sentence Transformers)"]
        EmbedModel[BAAI/bge-base-en-v1.5<br/>768-dim Embeddings]
        RerankModel[BAAI/bge-reranker-base<br/>Cross-Encoder Reranker]
    end

    subgraph External["External API"]
        OpenAI[OpenAI API]
    end

    subgraph Storage["Database (PostgreSQL + pgvector)"]
        RelTables[(Relational Tables<br/>companies, documents, pages,<br/>metrics, history, citations)]
        FTS[(PostgreSQL FTS<br/>tsvector + GIN)]
        VecDB[(pgvector<br/>vector 768 + HNSW)]
    end

    UI --> UploadRouter
    UI --> QueryRouter
    UI --> HistoryRouter
    UI --> Charts
    UI --> Viewer

    UploadRouter --> IngestSvc
    IngestSvc --> EmbedModel
    IngestSvc --> RelTables
    IngestSvc --> FTS
    IngestSvc --> VecDB

    QueryRouter --> RetSvc
    RetSvc --> EmbedModel
    RetSvc --> RerankModel
    RetSvc --> RelTables
    RetSvc --> FTS
    RetSvc --> VecDB

    QueryRouter --> LLMSvc
    LLMSvc --> OpenAI
    LLMSvc --> RelTables
```

---

## 2. Subsystem Architectures

### 2.1 Data Ingestion & Document Processing Architecture
1. **Upload & Validation:** FastAPI receives the PDF upload, checks file extension, MIME/magic bytes, size limits, and password protection (`FR-002`, `AC-002`).
2. **Page Extraction:** PyMuPDF extracts page-by-page text and verifies machine-readability; `pdfplumber` extracts structured financial statement tables.
3. **Normalization & Metadata:** Pandas/NumPy normalize extracted table values while preserving currency, units, and Consolidated/Standalone scope; metadata is registered in `financial_documents` (`FR-003`).

### 2.2 Embedding Architecture
1. **Token-Aware Chunking:** Page text is split into overlapping chunks (`300–400` tokens) with strict `document_id` and `page_number` provenance (`FR-004`).
2. **Vectorization:** `BAAI/bge-base-en-v1.5` generates `768`-dimensional embeddings stored in `embeddings` (`pgvector`) while `document_chunks` automatically populates `search_tsv` for FTS.

### 2.3 Retrieval & RAG Generation Architecture
- Implements the 10-stage pipeline in [Retrieval Architecture](retrieval_architecture.md): query preprocessing, SQL metadata filtering, parallel FTS + `pgvector` search, RRF fusion, cross-encoder reranking, context assembly, OpenAI LLM synthesis, and programmatic citation verification.

### 2.4 Backend Architecture (FastAPI)
- Modular layered design:
  - **Routers (`api/`):** HTTP request/response handling and Pydantic validation.
  - **Services (`services/`):** Ingestion, retrieval, comparison, summarization, and LLM orchestration.
  - **Repositories (`db/`):** Parameterized SQL and `pgvector` queries.
  - **Core (`core/`):** Configuration, logging, and security utilities.

### 2.5 Frontend Architecture (React + TypeScript + Vite)
- Single-page application with four core views:
  1. **Document Catalog & Upload:** Upload PDFs, inspect validation status and metadata.
  2. **Research Q&A Workspace:** Natural-language query input, company/period filters, grounded answer panel, and clickable page-level citation drawer.
  3. **Comparison & Metrics View:** Side-by-side company/period tables and Recharts visualizations.
  4. **Research History:** Browse past queries, answers, and verified citations.

### 2.6 Database Architecture
- Single PostgreSQL instance with `pgvector` extension enabled, hosting 9 core tables (`companies`, `financial_documents`, `document_pages`, `document_chunks`, `embeddings`, `financial_metrics`, `research_queries`, `generated_answers`, `source_citations`) as detailed in [Database Architecture](database_architecture.md).
