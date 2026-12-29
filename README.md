# FinResearch AI – Financial Research Assistant

**FinResearch AI** is a planned AI-powered financial research platform designed to help users analyze financial reports, retrieve relevant sections, compare company information, summarize evidence, and receive answers backed by accurate, page-level source references.

The platform is designed around a Retrieval-Augmented Generation (RAG) architecture combining document embeddings, structured SQL storage, and Large Language Models (LLMs).

---

## Project Overview

Financial analysts, researchers, and business teams spend significant time manually reading lengthy annual reports, quarterly filings, and investor disclosures. FinResearch AI aims to streamline this workflow by providing fast, evidence-based answers grounded directly in source documents rather than unverified model memory.

> **Current Status:** Phase 1, Step 1.4 — Technology Stack, Model Selection Strategy, Database Architecture, Retrieval Pipeline, System Architecture, Directory Blueprint, and Security & Configuration completed. Phase 1 documentation is complete; no datasets have been downloaded and no application code or dependencies have been implemented yet.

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

---

## Repository Structure

```text
.
├── README.md
└── docs/
    ├── acceptance_criteria.md
    ├── data_quality_and_validation.md
    ├── database_architecture.md
    ├── dataset_collection_plan.md
    ├── financial_data_sources.md
    ├── financial_document_metadata_schema.md
    ├── functional_requirements.md
    ├── model_selection_strategy.md
    ├── non_functional_requirements.md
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
