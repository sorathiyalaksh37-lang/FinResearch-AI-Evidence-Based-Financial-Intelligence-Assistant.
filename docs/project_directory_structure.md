# Proposed Project Directory Structure

This document defines the proposed modular directory layout for **FinResearch AI**.

> **Note:** This is a design blueprint for Phase 2+ implementation. Source code folders and application files have **not** been created yet.

```text
FinResearch-AI-Evidence-Based-Financial-Intelligence-Assistant/
├── README.md
├── .env.example                      # Template for required environment variables (no secrets)
├── .gitignore
├── docker-compose.yml                # Orchestrates postgres (pgvector), backend, and frontend
├── docs/                             # Phase 1 documentation (existing)
│   └── ...
├── data/                             # Local financial PDFs (gitignored)
│   ├── raw/
│   │   ├── US/
│   │   └── IN/
│   └── processed/
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml / requirements.txt
│   ├── app/
│   │   ├── main.py                   # FastAPI application entrypoint
│   │   ├── core/
│   │   │   ├── config.py             # Pydantic settings & env loading
│   │   │   ├── logging.py            # Structured logging configuration
│   │   │   └── security.py           # File validation & input sanitization
│   │   ├── api/
│   │   │   ├── routes_documents.py   # Upload, list, delete documents
│   │   │   ├── routes_query.py       # Search, RAG Q&A, comparisons, summaries
│   │   │   └── routes_history.py     # Research history endpoints
│   │   ├── schemas/                  # Pydantic request/response models
│   │   ├── db/
│   │   │   ├── session.py            # PostgreSQL connection pool
│   │   │   ├── migrations/           # SQL schema migrations
│   │   │   └── repositories/         # Parameterized SQL & pgvector queries
│   │   ├── ingestion/
│   │   │   ├── pdf_validator.py      # PDF integrity & readability checks
│   │   │   ├── pdf_parser.py         # PyMuPDF text & pdfplumber table extraction
│   │   │   ├── chunker.py            # Token-aware chunking with page provenance
│   │   │   └── embedder.py           # Sentence Transformers embedding generation
│   │   ├── retrieval/
│   │   │   ├── keyword_search.py     # PostgreSQL FTS retrieval
│   │   │   ├── vector_search.py      # pgvector cosine similarity retrieval
│   │   │   ├── hybrid_fusion.py      # Reciprocal Rank Fusion (RRF)
│   │   │   └── reranker.py           # Cross-encoder reranking
│   │   └── generation/
│   │       ├── prompt_builder.py     # Grounded RAG & comparison prompts
│   │       ├── llm_client.py         # Abstracted OpenAI API client
│   │       └── citation_verifier.py  # Post-generation citation & evidence gate
│   └── tests/                        # pytest unit, integration, and RAG eval tests
│       ├── unit/
│       ├── integration/
│       └── evaluation/
└── frontend/
    ├── Dockerfile
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    └── src/
        ├── api/                      # Typed API client for FastAPI
        ├── components/               # Upload, QueryBar, AnswerPanel, CitationDrawer, Charts
        ├── pages/                    # Workspace, Documents, Comparisons, History
        └── types/                    # TypeScript interfaces matching backend schemas
```
