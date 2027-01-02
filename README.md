# FinResearch AI – Financial Research Assistant

**FinResearch AI** is a planned AI-powered financial research platform designed to help users analyze financial reports, retrieve relevant sections, compare company information, summarize evidence, and receive answers backed by accurate, page-level source references.

The platform is designed around a Retrieval-Augmented Generation (RAG) architecture combining document embeddings, structured SQL storage, and Large Language Models (LLMs).

---

## Project Overview

Financial analysts, researchers, and business teams spend significant time manually reading lengthy annual reports, quarterly filings, and investor disclosures. FinResearch AI aims to streamline this workflow by providing fast, evidence-based answers grounded directly in source documents rather than unverified model memory.

> **Current Status:** Phase 7, Step 7.6 — Financial Research Dashboard Implementation complete (`DashboardPage`, `BackendHealthProvider`, `useCompanies`, `StatCard`, `SystemHealthOverview`, `CompanyOverviewSection`, `ResearchEntryCard`; `15/15` Vitest tests, `typecheck`, `lint`, `vite build`, and live FastAPI verification passing). Ready for Step 7.7.

---

## Planned Architecture Principles

- **Evidence-First Retrieval:** Search and retrieve relevant passages from uploaded or indexed financial reports using semantic embeddings.
- **Structured & Unstructured Support:** Combine vector search (for narrative text such as risk factors and management discussions) with SQL-based querying (for structured metadata and extracted financial figures).
- **Grounded Generation:** Use LLMs to synthesize clear answers strictly from retrieved evidence.
- **Traceable Citations:** Attach document and page-level references to every claim so users can verify the original source.
- **Safe Fallback:** Explicitly inform the user when supporting evidence is unavailable in the indexed documents instead of guessing.

---

## Documentation Structure

| Document | Phase / Step | Description |
| :--- | :--- | :--- |
| [Problem Statement](docs/problem_statement.md) | Phase 1, Step 1.1 | Real-world challenges financial analysts face when manually researching lengthy financial documents. |
| [Project Objectives](docs/project_objectives.md) | Phase 1, Step 1.1 | Clear, measurable goals and success criteria for the platform. |
| [Project Scope](docs/project_scope.md) | Phase 1, Step 1.1 | Breakdown of initial version (MVP) features, excluded features, and future enhancements. |
| [Target Users](docs/target_users.md) | Phase 1, Step 1.1 | User personas, needs, and workflows across analysts, researchers, students, and teams. |
| [Use Cases](docs/use_cases.md) | Phase 1, Step 1.1 | Detailed realistic use cases covering search, comparison, extraction, citations, and fallback handling. |
| [Software Requirements Specification](docs/software_requirements_specification.md) | Phase 1, Step 1.2 | Comprehensive SRS overview tying together requirements, interfaces, constraints, and traceability. |
| [Functional Requirements](docs/functional_requirements.md) | Phase 1, Step 1.2 | Detailed functional requirements (`FR-001`–`FR-016`) with priorities and expected behaviors. |
| [Non-Functional Requirements](docs/non_functional_requirements.md) | Phase 1, Step 1.2 | Quality attributes (`NFR-001`–`NFR-011`) with proposed, unbenchmarked targets. |
| [System Constraints](docs/system_constraints.md) | Phase 1, Step 1.2 | Technical, domain, and operational constraints (`CON-001`–`CON-006`). |
| [Acceptance Criteria](docs/acceptance_criteria.md) | Phase 1, Step 1.2 | Testable pass/fail acceptance criteria (`AC-001`–`AC-016`). |
| [Requirements Traceability Matrix](docs/requirements_traceability_matrix.md) | Phase 1, Step 1.2 | End-to-end mapping between objectives, requirements, use cases, and acceptance criteria. |
| [Financial Data Sources](docs/financial_data_sources.md) | Phase 1, Step 1.3 | Verified regulatory portals (SEC EDGAR, NSE, BSE), official IR URLs, and target document types. |
| [Target Company Universe](docs/target_company_universe.md) | Phase 1, Step 1.3 | Initial 4 companies (Apple, Microsoft, Reliance, TCS), fiscal vs. calendar years, and planned 3-year coverage. |
| [Dataset Collection Plan](docs/dataset_collection_plan.md) | Phase 1, Step 1.3 | Proposed collection workflow, folder structure, and prioritization for ~12 annual reports. |
| [Financial Document Metadata Schema](docs/financial_document_metadata_schema.md) | Phase 1, Step 1.3 | 13-field metadata schema for SQL filtering, provenance, and citation accuracy. |
| [Data Quality and Validation](docs/data_quality_and_validation.md) | Phase 1, Step 1.3 | Cross-market reporting challenges (currency, FY, GAAP vs. Ind AS) and source validation rules. |
| [Technology Stack](docs/technology_stack.md) | Phase 1, Step 1.4 | Justification, alternatives, trade-offs, and integration for the proposed stack. |
| [Model Selection Strategy](docs/model_selection_strategy.md) | Phase 1, Step 1.4 | Embedding (`BAAI/bge-base-en-v1.5`), reranker (`BAAI/bge-reranker-base`), and OpenAI LLM strategy. |
| [Database Architecture](docs/database_architecture.md) | Phase 1, Step 1.4 | PostgreSQL + `pgvector` + FTS relational/vector schema and ER diagram. |
| [Retrieval Architecture](docs/retrieval_architecture.md) | Phase 1, Step 1.4 | 10-stage hybrid retrieval, reranking, citation verification, and evidence-gate pipeline. |
| [System Architecture](docs/system_architecture.md) | Phase 1, Step 1.4 | End-to-end architecture across ingestion, retrieval, backend, frontend, and storage. |
| [Project Directory Structure](docs/project_directory_structure.md) | Phase 1, Step 1.4 | Proposed modular directory blueprint for Phase 2+ implementation. |
| [Security and Configuration](docs/security_and_configuration.md) | Phase 1, Step 1.4 | Environment variables, secret protection, upload validation, SQL safety, and logging. |
| [Financial Document Collection Guide](docs/financial_document_collection_guide.md) | Phase 2, Step 2.1 | SOP for authentic annual report verification, consolidated vs. standalone selection, and file preservation. |
| [Collection Manifest CSV](data/metadata/financial_document_collection_manifest.csv) | Phase 2, Step 2.1–2.2 | Verified 12-report manifest (FY2024–FY2026) with direct official URLs and download status. |
| [Downloaded Document Inventory](data/metadata/downloaded_document_inventory.csv) | Phase 2, Step 2.2 | File-level validation inventory (size, page count, SHA-256 checksum, download/validation status). |
| [Canonical Document Registry](data/metadata/financial_document_registry.csv) | Phase 2, Step 2.3 | Normalized 28-field canonical registry for all 12 validated filings (`PAGE_NUMBER` vs `SECTION_AND_HTML_ANCHOR`). |
| [Dataset Catalog](docs/dataset_catalog.md) | Phase 2, Step 2.3 | Complete dataset overview, distributions, citation strategy, and directory structure. |
| [Phase 2 Quality Audit Report](reports/phase2_dataset_quality_audit_report.md) | Phase 2, Step 2.4 | Comprehensive integrity, PDF/HTML quality, content suitability, and citation-readiness audit (`PASS`). |
| [Dataset Quality Issue Register](data/metadata/dataset_quality_issues.csv) | Phase 2, Step 2.4 | Tracked non-blocking operational warnings (`ISS-001`–`ISS-005`) for Phase 3 ingestion. |
| [Document Ingestion Architecture](docs/document_ingestion_architecture.md) | Phase 3, Step 3.1 | Dual-pipeline ingestion orchestrator, idempotency gate, and Phase 3 dependency plan. |
| [PDF Parser Design](docs/pdf_parser_design.md) | Phase 3, Step 3.1 | Pipeline A design (`PyMuPDF` + `pdfplumber`), `statement_scope` tagging, and `PAGE_NUMBER` citations. |
| [HTML/iXBRL Parser Design](docs/html_ixbrl_parser_design.md) | Phase 3, Step 3.1 | Pipeline B design (`BeautifulSoup` + `lxml` + iXBRL), anchor preservation, and `SECTION_AND_HTML_ANCHOR` citations. |
| [Normalized Document Schema](docs/normalized_document_schema.md) | Phase 3, Step 3.1 | Common JSON/Pydantic schema unifying PDF and HTML/iXBRL outputs. |
| [Ingestion Error Handling](docs/ingestion_error_handling.md) | Phase 3, Step 3.1 | Fault taxonomy, atomic writes, structured logging, and `pytest` testing strategy. |
| [Phase 3 Step 3.2 PDF Parser Report](reports/phase3_step3_2_pdf_parser_report.md) | Phase 3, Step 3.2 | Pipeline A implementation, extraction/deduplication stats for 6 PDFs, and `pytest` results. |
| [Phase 3 Step 3.2 Quality Validation Report](reports/phase3_step3_2_pdf_quality_validation_report.md) | Phase 3, Step 3.2 | Test hardening (`16/16` passed), deduplication/scope audit, and JSON integrity verification. |
| [Phase 3 Step 3.3 HTML/iXBRL Parser Report](reports/phase3_step3_3_html_ixbrl_parser_report.md) | Phase 3, Step 3.3 | Pipeline B implementation, 6 SEC 10-K stats (`9,054` iXBRL facts), and `20/20` `pytest` results. |
| [Phase 3 Step 3.3 Quality Validation Report](reports/phase3_step3_3_html_ixbrl_quality_validation_report.md) | Phase 3, Step 3.3 | Numeric/context/unit/dimension audit, `ixt:fixed-zero` fix, and `27/27` `pytest` pass. |
| [Phase 3 Step 3.4 Unified Ingestion Report](reports/phase3_step3_4_unified_ingestion_report.md) | Phase 3, Step 3.4 | Unified orchestrator (`run_ingestion`), 12-doc verification, idempotency, and `30/30` `pytest` pass. |
| [Phase 3 Step 3.4 Integration Hardening Report](reports/phase3_step3_4_integration_test_hardening_report.md) | Phase 3, Step 3.4 | Hardened failure-isolation, duplicate-ID, `.tmp` cleanup, and `36/36` `pytest` pass. |
| [Chunking Architecture](docs/chunking_architecture.md) | Phase 4, Step 4.1 | End-to-end chunking pipeline, empirical audit findings, and design principles. |
| [Chunking Strategy](docs/chunking_strategy.md) | Phase 4, Step 4.1 | Four strategies (narrative, table, iXBRL fact, accounting note) and `300–380` token sizing. |
| [Chunk Metadata Schema](docs/chunk_metadata_schema.md) | Phase 4, Step 4.1 | Unified `DocumentChunk` schema, deterministic chunk IDs, and citation rules. |
| [Chunk Quality Validation Plan](docs/chunk_quality_validation_plan.md) | Phase 4, Step 4.1 | Automated validation gates (`CQ-001`–`CQ-010`) and measurable quality metrics. |
| [Phase 4 Step 4.1 Chunking Design Report](reports/phase4_step4_1_chunking_architecture_report.md) | Phase 4, Step 4.1 | Summary of normalized-data audit, design decisions, and Step 4.1 deliverables. |
| [Phase 4 Step 4.2 Chunking Report](reports/phase4_step4_2_financial_aware_chunking_report.md) | Phase 4, Step 4.2 | Implementation of 4 chunkers, `14,895` validated chunks (`BAAI/bge-base-en-v1.5`), and `43/43` `pytest` pass. |
| [Phase 4 Step 4.2 Unchunkable Audit Report](reports/phase4_step4_2_unchunkable_record_audit_report.md) | Phase 4, Step 4.2 | Audit & full recovery of all `169` unchunkable records (`15,794` chunks, `0` remaining, `45/45` tests). |
| [Phase 4 Step 4.3 Chunk Quality Validation Report](reports/phase4_step4_3_chunk_quality_validation_report.md) | Phase 4, Step 4.3 | Full quality audit across `15,794` chunks (`CQ-001`–`CQ-010`, `49/49` `pytest` pass). |
| [Phase 4 Step 4.3 Sample Inspection Report](reports/phase4_step4_3_manual_sample_inspection.md) | Phase 4, Step 4.3 | Deterministic 14-sample inspection across Apple, Microsoft, Reliance, and TCS. |
| [Phase 4 Step 4.3 CQ-005 Table Audit](reports/phase4_step4_3_cq005_table_audit_report.md) | Phase 4, Step 4.3 | Cell-by-cell audit of 10 flagged tables (`col 0` truncation defect identified, `50/50` tests). |
| [Phase 4 Step 4.3 CQ-005 Remediation](reports/phase4_step4_3_cq005_remediation_report.md) | Phase 4, Step 4.3 | Final fix for `col 0` truncation, 1-col rows, zero-overlap cells, and `15,804` validated chunks (`51/51` tests). |
| [Phase 4 Step 4.4 Benchmark Dataset Report](reports/phase4_step4_4_embedding_benchmark_dataset_report.md) | Phase 4, Step 4.4 | `48`-query ground-truth evaluation dataset across 4 companies, 4 chunk types, and 12 categories. |
| [Phase 4 Step 4.4 Embedding Benchmark Report](reports/phase4_step4_4_embedding_model_benchmark_report.md) | Phase 4, Step 4.4 | Two-model BGE benchmark (`bge-base` vs `bge-small` on `15,804` chunks) & model recommendation (`58/58` tests). |
| [Phase 4 Step 4.5 Production Embeddings & pgvector Report](reports/phase4_step4_5_production_embedding_and_pgvector_ingestion_report.md) | Phase 4, Step 4.5 | `15,804` `BAAI/bge-base-en-v1.5` embeddings generated, idempotently ingested into `pgvector`, and verified (`63/63` tests). |
| [Implemented Database Schema & Migrations](docs/database_schema_and_migrations.md) | Phase 4, Step 4.7 | Actual implemented PostgreSQL + `pgvector` schema, constraints, indexes, and `migrator.py` guide. |
| [Phase 4 Step 4.6 PostgreSQL & pgvector Verification Report](reports/phase4_step4_6_postgresql_pgvector_setup_report.md) | Phase 4, Step 4.6 | PostgreSQL 18.7 & `pgvector 1.0.0` infrastructure audit, pooling/timeout hardening, health check (`68/68` tests). |
| [Phase 4 Step 4.7 Database Schema & Migration Report](reports/phase4_step4_7_database_schema_and_migration_report.md) | Phase 4, Step 4.7 | `schema_migrations` baseline, SHA-256 checksum & advisory-lock migration manager, `15,804` rows preserved (`72/72` tests). |
| [Phase 4 Step 4.8 SQL & Vector Ingestion Report](reports/phase4_step4_8_sql_vector_data_ingestion_report.md) | Phase 4, Step 4.8 | Modular SQL/vector ingestion, stale-embedding guard, `--dry-run`/`--verify-only`, `15,804` rows preserved (`77/77` tests). |
| [Phase 4 Step 4.9 Readiness Audit Report](reports/phase4_step4_9_database_integrity_and_retrieval_readiness_report.md) | Phase 4, Step 4.9 | Final Phase 4 audit: schema, metadata, citations, embeddings, EXPLAIN plans, traceability (`77/77` tests). |
| [Hybrid Retrieval Architecture](docs/hybrid_retrieval_architecture.md) | Phase 5, Step 5.1 | Hybrid dense + FTS + RRF + reranker + SQL metric architecture grounded in live schema. |
| [Hybrid Retrieval Strategy](docs/hybrid_retrieval_strategy.md) | Phase 5, Step 5.1 | Weighted `tsvector` FTS plan, metadata rules, RRF ($k=60$) worked example, and reranker comparison. |
| [Retrieval Query Flow](docs/retrieval_query_flow.md) | Phase 5, Step 5.1 | Query-type routing, multi-company/year decomposition, citation & conflict gates. |
| [Retrieval Configuration Spec](docs/retrieval_configuration_spec.md) | Phase 5, Step 5.1 | Centralized `Settings` parameters, timeouts, SQL parameterization, and fallbacks. |
| [Retrieval Evaluation Plan](docs/retrieval_evaluation_plan.md) | Phase 5, Step 5.1 | 5-way ablation plan on `Q-001`–`Q-048` (`Dense`, `FTS`, `RRF`, `RRF+Rerank`, `Filtered`). |
| [Phase 5 Step 5.1 Architecture Report](reports/phase5_step5_1_hybrid_retrieval_architecture_report.md) | Phase 5, Step 5.1 | Summary of Step 5.1 hybrid retrieval design & boundary verification. |
| [PostgreSQL Full-Text Search](docs/postgresql_full_text_search.md) | Phase 5, Step 5.2 | Weighted `search_tsv` (`GENERATED ALWAYS ... STORED`), `GIN` index, `websearch_to_tsquery`, and `ts_rank_cd`. |
| [Phase 5 Step 5.2 PostgreSQL FTS Report](reports/phase5_step5_2_postgresql_full_text_search_report.md) | Phase 5, Step 5.2 | Migration `002` (`15,804` rows backfilled), `EXPLAIN ANALYZE`, 10 real-data queries, `84/84` tests. |
| [Query Preprocessing & Metadata Filtering](docs/query_preprocessing_and_metadata_filtering.md) | Phase 5, Step 5.3 | Deterministic entity/FY/metric/intent extraction & `SharedMetadataFilter` specification. |
| [Phase 5 Step 5.3 Preprocessing & Filters Report](reports/phase5_step5_3_metadata_filtering_and_query_preprocessing_report.md) | Phase 5, Step 5.3 | Shared filter integration across Dense & FTS, 10 real-data queries, `90/90` tests. |
| [Reciprocal Rank Fusion (RRF)](docs/reciprocal_rank_fusion.md) | Phase 5, Step 5.4 | RRF architecture, formula, worked example, deduplication, and partial-failure handling. |
| [Phase 5 Step 5.4 RRF Report](reports/phase5_step5_4_reciprocal_rank_fusion_report.md) | Phase 5, Step 5.4 | Hybrid RRF implementation (`k=60`), 10 real-data queries (`36–181 ms`), `95/95` tests. |
| [Cross-Encoder Reranking](docs/cross_encoder_reranking.md) | Phase 5, Step 5.5 | `BAAI/bge-reranker-base` lazy singleton, `512`-token truncation, batching, and RRF fallback. |
| [Phase 5 Step 5.5 Reranking Report](reports/phase5_step5_5_cross_encoder_reranking_report.md) | Phase 5, Step 5.5 | End-to-end `hybrid_search_and_rerank`, 10 real-data queries (`687–1,033 ms`), `100/100` tests. |
| [SQL Financial Metric Retrieval](docs/sql_financial_metric_retrieval.md) | Phase 5, Step 5.6 | `financial_metrics` schema (`003`), iXBRL/PDF extraction, canonical mappings, and SQL retrieval. |
| [Phase 5 Step 5.6 SQL Metrics Report](reports/phase5_step5_6_sql_financial_metric_retrieval_report.md) | Phase 5, Step 5.6 | `194` verified metrics extracted, `13` real-data queries verified, `107/107` tests. |
| [Retrieval Evaluation & Optimization](docs/retrieval_evaluation_and_optimization.md) | Phase 5, Step 5.7 | Reproducible 6-config ablation protocol, dev/val optimization, and routing guidance. |
| [Phase 5 Step 5.7 Evaluation Report](reports/phase5_step5_7_retrieval_evaluation_report.md) | Phase 5, Step 5.7 | 48-query ablation (`DENSE_FTS_RRF` `k=20`), `15/15` SQL metric suite, `116/116` `pytest` pass. |
| [RAG Context Construction Architecture](docs/rag_context_construction_architecture.md) | Phase 6, Step 6.1 | 9-stage deterministic context pipeline, evidence inputs, prioritization, and prompt-injection isolation. |
| [RAG Context Schema](docs/rag_context_schema.md) | Phase 6, Step 6.1 | Pydantic context models (`ContextBuildRequest`–`ContextBuildResult`) and 4 illustrative JSON examples. |
| [RAG Context Budget Strategy](docs/rag_context_budget_strategy.md) | Phase 6, Step 6.1 | Configurable token budgets, per-company/type allocation, safe truncation, and exclusion logging. |
| [RAG Context Evaluation Plan](docs/rag_context_evaluation_plan.md) | Phase 6, Step 6.1 | 22 proposed context-construction test cases and measurable acceptance criteria (`CTX-AC-01`–`06`). |
| [Phase 6 Step 6.1 Report](reports/phase6_step6_1_context_architecture_report.md) | Phase 6, Step 6.1 | Summary of Step 6.1 design deliverables, reused Phase 3–5 interfaces, and open decisions. |
| [Phase 6 Step 6.2 Context Builder Report](reports/phase6_step6_2_context_builder_implementation_report.md) | Phase 6, Step 6.2 | Deterministic Context Builder (`backend/app/context/`), `TokenCounter`, scope/budget gates, `135/135` `pytest` pass. |
| [LLM Client Architecture](docs/llm_client_architecture.md) | Phase 6, Step 6.3 | Provider-independent `LLMClient`, `OpenAIClient` (`chat.completions`), bounded retries & usage tracking. |
| [LLM Configuration & Security](docs/llm_configuration_and_security.md) | Phase 6, Step 6.3 | `SecretStr` API key handling, `OPENAI_MODEL` config, secret redaction, and safe logging. |
| [Phase 6 Step 6.3 LLM Client Report](reports/phase6_step6_3_llm_client_implementation_report.md) | Phase 6, Step 6.3 | Summary of `backend/app/llm/` implementation, 15 mocked test functions (20 test cases), and `150/150` `pytest` pass. |
| [Phase 6 Step 6.4 Prompt Engineering Report](reports/phase6_step6_4_prompt_engineering_report.md) | Phase 6, Step 6.4 | Modular prompt architecture (`backend/app/prompts/`), Templates A–F, versioning, `163/163` `pytest` pass. |
| [Phase 6 Step 6.5 Answer Generation Report](reports/phase6_step6_5_grounded_answer_generation_report.md) | Phase 6, Step 6.5 | Local `OllamaClient` (`POST /api/chat`), `generate_financial_answer()`, deterministic math, `183/183` `pytest` pass. |
| [Phase 6 Step 6.6 Citation Verification Report](reports/phase6_step6_6_citation_verification_report.md) | Phase 6, Step 6.6 | Deterministic citation resolution, scope/numeric checking, claim mapping, `191/191` `pytest` pass. |
| [Phase 6 Step 6.7 Safety Guardrails Report](reports/phase6_step6_7_insufficient_evidence_safety_guardrails_report.md) | Phase 6, Step 6.7 | Evidence sufficiency engine, confidence caps, abstention & safety boundaries, `205/205` `pytest` pass. |
| [Phase 6 Step 6.8 Final Audit Report](reports/phase6_step6_8_rag_evaluation_optimization_final_audit_report.md) | Phase 6, Step 6.8 | 18-query E2E evaluation (`100%` status/SQL accuracy), BGE cache optimization (`60.4 ms` median), `207/207` `pytest` pass. |
| [Phase 7 Step 7.1 Architecture Audit](reports/phase7_step7_1_application_architecture_audit_report.md) | Phase 7, Step 7.1 | Full codebase audit, API/frontend architecture proposal, and integration plan. |
| [Phase 7 Step 7.2 FastAPI Core Report](reports/phase7_step7_2_fastapi_core_health_metadata_report.md) | Phase 7, Step 7.2 | FastAPI app (`backend/app/main.py`), CORS, `/health`, `/companies`, `/metrics`, `213/213` `pytest` pass. |
| [Phase 7 Step 7.3 Research Query API Report](reports/phase7_step7_3_financial_research_query_api_report.md) | Phase 7, Step 7.3 | `POST /api/v1/research/query`, threadpool offloading, error mapping, `219/219` `pytest` pass. |
| [Phase 7 Step 7.4 API Validation Report](reports/phase7_step7_4_api_testing_validation_report.md) | Phase 7, Step 7.4 | API contract/OpenAPI/security/live HTTP validation, `222/222` `pytest` pass. |
| [Phase 7 Step 7.5 Frontend Foundation Report](reports/phase7_step7_5_react_frontend_architecture_report.md) | Phase 7, Step 7.5 | React 18 + Vite + TS + Tailwind + Axios + Router foundation, `typecheck`/`lint`/`vitest`/`build` pass. |
| [Phase 7 Step 7.6 Dashboard Report](reports/phase7_step7_6_financial_research_dashboard_report.md) | Phase 7, Step 7.6 | Financial Research Dashboard UI, shared `BackendHealthProvider`, `15/15` Vitest pass, live FastAPI verified. |

---

## Repository Structure

```text
.
├── README.md
├── data/
│   ├── metadata/
│   │   ├── dataset_quality_issues.csv
│   │   ├── downloaded_document_inventory.csv
│   │   ├── financial_document_collection_manifest.csv
│   │   └── financial_document_registry.csv
│   └── raw/
│       ├── apple/FY2024–FY2026/
│       ├── microsoft/FY2024–FY2026/
│       ├── reliance/FY2024–FY2026/
│       └── tcs/FY2024–FY2026/
├── reports/
│   ├── phase2_dataset_quality_audit_report.md
│   ├── phase3_step3_2_pdf_parser_report.md
│   ├── phase3_step3_2_pdf_quality_validation_report.md
│   ├── phase3_step3_3_html_ixbrl_parser_report.md
│   ├── phase3_step3_3_html_ixbrl_quality_validation_report.md
│   ├── phase3_step3_4_integration_test_hardening_report.md
│   ├── phase3_step3_4_unified_ingestion_report.md
│   ├── phase4_step4_1_chunking_architecture_report.md
│   ├── phase4_step4_2_financial_aware_chunking_report.md
│   ├── phase4_step4_2_unchunkable_record_audit_report.md
│   ├── phase4_step4_3_chunk_quality_validation_report.md
│   ├── phase4_step4_3_cq005_remediation_report.md
│   ├── phase4_step4_3_cq005_table_audit_report.md
│   └── phase4_step4_3_manual_sample_inspection.md
└── docs/
    ├── acceptance_criteria.md
    ├── chunk_metadata_schema.md
    ├── chunk_quality_validation_plan.md
    ├── chunking_architecture.md
    ├── chunking_strategy.md
    ├── data_quality_and_validation.md
    ├── database_architecture.md
    ├── dataset_catalog.md
    ├── dataset_collection_plan.md
    ├── document_ingestion_architecture.md
    ├── financial_data_sources.md
    ├── financial_document_collection_guide.md
    ├── financial_document_metadata_schema.md
    ├── functional_requirements.md
    ├── html_ixbrl_parser_design.md
    ├── ingestion_error_handling.md
    ├── model_selection_strategy.md
    ├── non_functional_requirements.md
    ├── normalized_document_schema.md
    ├── pdf_parser_design.md
    ├── problem_statement.md
    ├── project_directory_structure.md
    ├── project_objectives.md
    ├── project_scope.md
    ├── requirements_traceability_matrix.md
    ├── retrieval_architecture.md
    ├── security_and_configuration.md
    ├── software_requirements_specification.md
    ├── system_architecture.md
    ├── system_constraints.md
    ├── target_company_universe.md
    ├── target_users.md
    ├── technology_stack.md
    └── use_cases.md
```

---

## Running the Backend API (FastAPI)

1. Copy `.env.example` to `.env` and configure `DATABASE_URL`, `CORS_ORIGINS`, `LLM_PROVIDER` (`ollama` default), and `OLLAMA_MODEL`.
2. Start the API server:
   ```bash
   PYTHONPATH=. uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
   ```
3. Interactive OpenAPI documentation: `http://localhost:8000/docs`
4. Implemented endpoints:
   - `GET /health` — Returns `200` (`healthy` or `degraded` if Ollama is offline) or `503` if PostgreSQL is unavailable.
   - `GET /api/v1/companies` — Lists supported companies (`AAPL`, `MSFT`, `RELIANCE`, `TCS`).
   - `GET /api/v1/companies/{ticker}` — Case-insensitive company metadata lookup (`404` on unknown ticker).
   - `GET /api/v1/metrics/{ticker}` — Structured SQL financial metrics with optional `fiscal_year`, `reporting_basis`, and `metric_code` filters.
   - `POST /api/v1/research/query` — End-to-end grounded financial research query (requires local Ollama `ollama serve` running for LLM synthesis; returns `503` if DB or Ollama is unavailable, `504` on timeout, `422` on validation error).

Example research query:
```bash
curl -X POST http://localhost:8000/api/v1/research/query \
  -H "Content-Type: application/json" \
  -d '{"question": "What was Apple'\''s revenue in FY2025?", "company_tickers": ["AAPL"], "fiscal_years": ["FY2025"], "reporting_basis": "CONSOLIDATED"}'
```

---

## Running the Frontend Foundation (`frontend/`)

- **Stack:** React 18, TypeScript, Vite, Tailwind CSS, Axios, React Router, Recharts, Lucide React.
- **Environment:** Copy `frontend/.env.example` to `frontend/.env` (`VITE_API_BASE_URL=http://127.0.0.1:8000`). Note: `VITE_*` variables are exposed to browser code; never place secrets there.
- **Commands (run in a second terminal while FastAPI runs on `:8000`):**
  ```bash
  cd frontend
  npm install
  npm run dev        # Vite dev server at http://127.0.0.1:5173
  npm run typecheck  # Strict TypeScript check
  npm run lint       # ESLint
  npm run test       # Vitest unit/router/API client tests
  npm run build      # Production build (dist/)
  ```
