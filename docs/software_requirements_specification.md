# Software Requirements Specification (SRS)
## FinResearch AI – Financial Research Assistant

**Version:** 1.0 (Phase 1 – Step 1.2)  
**Status:** Draft / Requirements Definition (No application code implemented yet)

---

## 1. Introduction

### 1.1 Purpose
This Software Requirements Specification (SRS) defines the functional requirements, non-functional requirements, system constraints, acceptance criteria, and traceability for **FinResearch AI – Financial Research Assistant**. It serves as the baseline engineering specification for subsequent architecture design and implementation phases.

### 1.2 Scope
FinResearch AI is an AI-powered financial research platform designed around Retrieval-Augmented Generation (RAG), vector embeddings, SQL storage, and Large Language Models (LLMs). Users can upload machine-readable financial PDF reports, search and retrieve relevant sections, extract financial metrics, compare companies and reporting periods, summarize narrative disclosures, and receive grounded answers with page-level source citations.

For detailed scope boundaries, see [Project Scope](project_scope.md).

### 1.3 Definitions and Acronyms
- **RAG:** Retrieval-Augmented Generation — combining external document retrieval with LLM generation to ground answers in source evidence.
- **LLM:** Large Language Model.
- **MD&A:** Management's Discussion and Analysis section of a financial report.
- **SQL:** Structured Query Language (used for document metadata, extracted structured metrics, and research history).
- **MVP:** Minimum Viable Product (initial version).

### 1.4 Reference Documents
- [Problem Statement](problem_statement.md)
- [Project Objectives](project_objectives.md)
- [Project Scope](project_scope.md)
- [Target Users](target_users.md)
- [Use Cases](use_cases.md)
- [Functional Requirements](functional_requirements.md)
- [Non-Functional Requirements](non_functional_requirements.md)
- [System Constraints](system_constraints.md)
- [Acceptance Criteria](acceptance_criteria.md)
- [Requirements Traceability Matrix](requirements_traceability_matrix.md)

---

## 2. Overall Description

### 2.1 Product Perspective
FinResearch AI is a standalone research application combining:
1. **PDF Ingestion & Parsing Layer:** Validates and extracts page-numbered text from financial PDFs.
2. **Storage & Indexing Layer:** Stores document metadata, structured metrics, and research history in SQL, alongside chunked text embeddings in a vector index.
3. **Retrieval Layer:** Supports semantic search, keyword search, hybrid search, and metadata-filtered multi-document retrieval.
4. **Grounded Generation Layer:** Synthesizes answers, comparisons, and summaries using an LLM strictly constrained to retrieved evidence and explicit citation formatting.

### 2.2 User Classes
As detailed in [Target Users](target_users.md), primary user classes include:
- Financial Analysts
- Investment Researchers
- Business Analysts
- Finance & Business Students
- Research Teams

### 2.3 Design and Implementation Constraints
Key constraints are documented in [System Constraints](system_constraints.md), including:
- Machine-readable PDF ingestion only in the initial version (`CON-001`).
- Focus on publicly available financial reports (`CON-002`).
- No real-time stock trading or live market data feeds (`CON-003`).
- No personalized investment recommendations (`CON-004`).
- Single-workspace initial scope without enterprise SSO/RBAC (`CON-005`).
- Dependency considerations for external LLM/embedding APIs (`CON-006`).

---

## 3. External Interface Requirements

### 3.1 User Interface
- Document upload, validation feedback, and catalog management view.
- Query input interface with optional metadata filters (company, report type, reporting period).
- Answer display panel showing grounded responses, inline page-level citations, and inspectable source passages.
- Research history view for reviewing past queries and cited outputs.

### 3.2 Data and Storage Interfaces
- **SQL Database Interface:** Stores document metadata, extracted financial metrics, and query/research history using parameterized queries.
- **Vector Store Interface:** Stores text chunk embeddings and provenance metadata (`document_id`, `page_number`, `company`, `reporting_period`) for similarity search.

### 3.3 External Model Interfaces
- **Embedding Model Interface:** Converts document chunks and user queries into dense vector representations.
- **LLM Interface:** Generates grounded answers, comparisons, and summaries from retrieved context, enforcing strict citation and insufficient-evidence fallback rules.

---

## 4. Functional Requirements Summary

All 16 functional requirements (`FR-001` through `FR-016`) are specified in full in [Functional Requirements](functional_requirements.md):

| ID | Requirement Name | Priority |
| :--- | :--- | :--- |
| FR-001 | User Document Upload and Management | Must Have |
| FR-002 | PDF Validation and Document Processing | Must Have |
| FR-003 | Financial Document Metadata Extraction | Must Have |
| FR-004 | Document Chunking and Indexing | Must Have |
| FR-005 | Semantic Search | Must Have |
| FR-006 | Keyword Search | Should Have |
| FR-007 | Hybrid Search | Should Have |
| FR-008 | RAG-Based Question Answering | Must Have |
| FR-009 | Multi-Document Retrieval | Must Have |
| FR-010 | Financial Metric Extraction | Must Have |
| FR-011 | Company Comparison | Must Have |
| FR-012 | Multi-Period Comparison | Must Have |
| FR-013 | Evidence-Based Summarization | Must Have |
| FR-014 | Page-Level Source Citations | Must Have |
| FR-015 | Research History | Should Have |
| FR-016 | Handling Unavailable or Insufficient Evidence | Must Have |

---

## 5. Non-Functional Requirements Summary

All 11 non-functional requirement categories (`NFR-001` through `NFR-011`) are detailed in [Non-Functional Requirements](non_functional_requirements.md):
- `NFR-001` Performance
- `NFR-002` Scalability
- `NFR-003` Reliability
- `NFR-004` Security
- `NFR-005` Maintainability
- `NFR-006` Usability
- `NFR-007` Data Integrity
- `NFR-008` Observability and Logging
- `NFR-009` Retrieval Accuracy
- `NFR-010` Answer Faithfulness
- `NFR-011` Citation Accuracy

All quantitative metrics in `NFR-001` through `NFR-011` are **proposed targets** pending future implementation and benchmarking.

---

## 6. Verification, Acceptance, and Traceability

- **Acceptance Criteria:** Testable pass/fail criteria (`AC-001` through `AC-016`) are defined in [Acceptance Criteria](acceptance_criteria.md).
- **Traceability:** Full end-to-end mapping across objectives, requirements, use cases, and acceptance criteria is maintained in [Requirements Traceability Matrix](requirements_traceability_matrix.md).
