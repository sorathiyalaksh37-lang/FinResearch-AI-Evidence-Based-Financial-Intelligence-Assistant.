# Functional Requirements

This document defines the functional requirements for **FinResearch AI – Financial Research Assistant**, consistent with the project scope established in [Project Scope](project_scope.md).

---

## Priority Legend

- **Must Have:** Core capability required for the initial version (MVP).
- **Should Have:** High-value capability planned for the initial release if schedule permits, or immediately following core RAG workflows.
- **Could Have:** Desirable capability that may be deferred without blocking core research workflows.

---

## Functional Requirements Specification

### FR-001: User Document Upload and Management
- **Requirement ID:** FR-001
- **Requirement Name:** User Document Upload and Management
- **Description:** The system shall allow users to upload financial reports, view the list of indexed documents, inspect document metadata, and remove documents from the workspace.
- **Expected Behavior:**
  - Users can select and upload one or more financial report files through the interface.
  - Uploaded documents appear in a document catalog showing filename, company, report type, reporting period, and processing status.
  - Users can delete a document, which removes both its SQL metadata/records and its associated vector index entries.
- **Priority:** Must Have

---

### FR-002: PDF Validation and Document Processing
- **Requirement ID:** FR-002
- **Requirement Name:** PDF Validation and Document Processing
- **Description:** The system shall validate uploaded files to ensure they are supported, readable PDF documents before text extraction and indexing.
- **Expected Behavior:**
  - Non-PDF files, corrupted PDFs, empty files, or files exceeding configured size limits are rejected with a clear, descriptive error message.
  - Password-protected or image-only (non-machine-readable) PDFs are flagged and rejected with an explanation consistent with initial scope constraints.
  - Valid PDFs are parsed page by page, preserving exact page numbers and text structure.
- **Priority:** Must Have

---

### FR-003: Financial Document Metadata Extraction
- **Requirement ID:** FR-003
- **Requirement Name:** Financial Document Metadata Extraction
- **Description:** The system shall extract and store structured metadata for each ingested financial document in a relational SQL database.
- **Expected Behavior:**
  - For each document, the system records metadata such as document ID, filename, company name, ticker/identifier (if available), report type (e.g., Annual Report / 10-K, Quarterly Report / 10-Q), reporting period/fiscal year, currency, page count, and ingestion timestamp.
  - Users can view or correct extracted metadata if automatic detection is incomplete.
  - Metadata is available for filtering during search and Q&A.
- **Priority:** Must Have

---

### FR-004: Document Chunking and Indexing
- **Requirement ID:** FR-004
- **Requirement Name:** Document Chunking and Indexing
- **Description:** The system shall split extracted document text into manageable chunks, generate vector embeddings, and store both the chunks and embeddings for retrieval.
- **Expected Behavior:**
  - Extracted text is segmented into coherent chunks with configurable size and overlap.
  - Every chunk retains provenance metadata: `document_id`, `company`, `report_type`, `reporting_period`, `page_number`, and `chunk_index`.
  - Embeddings are generated and persisted in the vector store, and corresponding chunk text/metadata are indexed for keyword/SQL lookup.
- **Priority:** Must Have

---

### FR-005: Semantic Search
- **Requirement ID:** FR-005
- **Requirement Name:** Semantic Search
- **Description:** The system shall support vector-based semantic search to retrieve passages conceptually relevant to a user's natural-language query, even when exact keywords differ.
- **Expected Behavior:**
  - User queries are converted into embeddings and matched against indexed document chunks using similarity scoring.
  - Search results return ranked passages along with similarity scores, document names, and page numbers.
  - Optional metadata filters (e.g., company, fiscal year) narrow the search space before or during retrieval.
- **Priority:** Must Have

---

### FR-006: Keyword Search
- **Requirement ID:** FR-006
- **Requirement Name:** Keyword Search
- **Description:** The system shall support exact and lexical keyword search across indexed financial documents to locate specific terms, accounting line items, or proper nouns.
- **Expected Behavior:**
  - Users can search for exact phrases, financial terms (e.g., "goodwill impairment", "revolving credit facility"), or identifiers.
  - The system returns matching chunks ordered by lexical relevance, preserving document and page metadata.
- **Priority:** Should Have

---

### FR-007: Hybrid Search
- **Requirement ID:** FR-007
- **Requirement Name:** Hybrid Search
- **Description:** The system shall combine semantic vector search and keyword search into a unified retrieval pipeline to improve recall and precision on financial queries.
- **Expected Behavior:**
  - Both semantic similarity results and keyword match results are retrieved and merged using a consistent ranking/fusion strategy.
  - Duplicate chunks are deduplicated while retaining the highest-relevance context for downstream LLM generation.
- **Priority:** Should Have

---

### FR-008: RAG-Based Question Answering
- **Requirement ID:** FR-008
- **Requirement Name:** RAG-Based Question Answering
- **Description:** The system shall answer natural-language financial questions by retrieving relevant evidence chunks and structured SQL records, then generating a grounded response using an LLM.
- **Expected Behavior:**
  - The LLM receives only the retrieved context, relevant SQL query results, and strict grounding instructions.
  - Generated answers directly address the user's question without introducing external, unverified financial facts.
  - Supporting evidence snippets are accessible alongside the generated answer.
- **Priority:** Must Have

---

### FR-009: Multi-Document Retrieval
- **Requirement ID:** FR-009
- **Requirement Name:** Multi-Document Retrieval
- **Description:** The system shall retrieve and synthesize evidence across multiple indexed financial reports within a single query.
- **Expected Behavior:**
  - When a query spans multiple filings (e.g., an annual report and a subsequent quarterly report, or reports from multiple companies), the retriever gathers relevant chunks from all applicable documents.
  - The generated answer integrates findings across documents while clearly attributing each statement to its respective source document and page.
- **Priority:** Must Have

---

### FR-010: Financial Metric Extraction
- **Requirement ID:** FR-010
- **Requirement Name:** Financial Metric Extraction
- **Description:** The system shall support extracting and querying key financial metrics (such as revenue, net income, operating margin, capital expenditures, and total debt) from indexed reports and structured SQL tables.
- **Expected Behavior:**
  - Users can ask for specific financial metrics for a given company and reporting period.
  - The system retrieves the relevant figures, states the unit and currency (e.g., USD millions) as reported in the source, and cites the exact document and page number.
- **Priority:** Must Have

---

### FR-011: Company Comparison
- **Requirement ID:** FR-011
- **Requirement Name:** Company Comparison
- **Description:** The system shall enable users to compare financial metrics, business segments, or risk disclosures between two or more companies based on their indexed reports.
- **Expected Behavior:**
  - The system retrieves evidence separately for each target company.
  - Responses present a structured comparison (e.g., side-by-side summary or table) that explicitly labels each company's reporting period, currency, and source citations.
  - If data is available for one company but missing for another, the system clearly states the gap.
- **Priority:** Must Have

---

### FR-012: Multi-Period Comparison
- **Requirement ID:** FR-012
- **Requirement Name:** Multi-Period Comparison
- **Description:** The system shall enable users to compare a single company's financial performance, metrics, or management commentary across multiple reporting periods (e.g., FY2023 vs. FY2024, or Q1 vs. Q2).
- **Expected Behavior:**
  - The system filters and retrieves evidence across the specified reporting periods.
  - Responses highlight period-over-period differences, clearly label each period's values/statements, and cite the corresponding report and page for each period.
- **Priority:** Must Have

---

### FR-013: Evidence-Based Summarization
- **Requirement ID:** FR-013
- **Requirement Name:** Evidence-Based Summarization
- **Description:** The system shall generate structured, plain-English summaries of lengthy narrative sections such as Management's Discussion and Analysis (MD&A) and Risk Factors.
- **Expected Behavior:**
  - Users can request summaries of specific sections or topics within one or more reports.
  - Summaries capture key drivers, risks, and caveats strictly from the retrieved text and include page-level citations for summarized points.
- **Priority:** Must Have

---

### FR-014: Page-Level Source Citations
- **Requirement ID:** FR-014
- **Requirement Name:** Page-Level Source Citations
- **Description:** The system shall attach explicit document-level and page-level source references to every factual claim, metric, and summary point in generated responses.
- **Expected Behavior:**
  - Every factual statement includes a citation formatted with at least the document name (or company/period identifier) and exact page number (e.g., `[CompanyA_2024_10K.pdf, p. 42]`).
  - Users can inspect the underlying retrieved text passage corresponding to each citation.
- **Priority:** Must Have

---

### FR-015: Research History
- **Requirement ID:** FR-015
- **Requirement Name:** Research History
- **Description:** The system shall record and allow users to review past queries, generated answers, and cited sources within their research session or workspace.
- **Expected Behavior:**
  - Each user query, applied filters, generated response, and associated citations are saved in the SQL database.
  - Users can browse previous questions and revisit earlier findings without re-running the query.
- **Priority:** Should Have

---

### FR-016: Handling Unavailable or Insufficient Evidence
- **Requirement ID:** FR-016
- **Requirement Name:** Handling Unavailable or Insufficient Evidence
- **Description:** The system shall detect when indexed documents lack sufficient supporting evidence to answer a query and respond transparently without fabricating information.
- **Expected Behavior:**
  - When retrieval returns no relevant chunks above a configured relevance threshold, or when retrieved passages do not contain the requested fact/period/company, the system refuses to speculate.
  - The system outputs a clear insufficient-evidence message explaining what could not be verified from the currently indexed documents.
- **Priority:** Must Have
