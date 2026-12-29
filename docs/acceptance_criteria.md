# Acceptance Criteria

This document defines testable acceptance criteria for the functional requirements of **FinResearch AI – Financial Research Assistant**. Each criterion specifies a concrete condition, action, and verifiable outcome.

---

## Document Management & Indexing

### AC-001: Valid PDF Upload (FR-001)
- **Given** a user is on the document upload interface,
- **When** the user uploads a valid, machine-readable financial PDF report,
- **Then** the system accepts the file, displays it in the document catalog with a processing/indexed status, and allows the user to delete it later.

### AC-002: Invalid File Rejection (FR-002)
- **Given** a user attempts to upload a file,
- **When** the file is not a PDF (e.g., `.txt`, `.exe`, `.jpg`), is empty (0 bytes), is corrupted, or is an unreadable/password-protected PDF,
- **Then** the system rejects the upload, does not create partial database or vector entries, and displays a clear error message explaining why the file was rejected.

### AC-003: Metadata Extraction and Storage (FR-003)
- **Given** a valid financial PDF report is uploaded and processed,
- **When** metadata extraction completes,
- **Then** the SQL database contains a record for the document with `document_id`, `filename`, `company`, `report_type`, `reporting_period`, `page_count`, and `ingestion_timestamp`.

### AC-004: Chunking with Preserved Page Metadata (FR-004)
- **Given** a multi-page financial PDF is indexed,
- **When** text chunks are generated and stored in the vector index,
- **Then** 100% of stored chunks include valid `document_id` and `page_number` metadata matching the source PDF's page range.

---

## Search & Retrieval

### AC-005: Semantic Search Retrieval (FR-005)
- **Given** at least one financial report is indexed,
- **When** a user submits a conceptual query that does not use the exact wording in the report (e.g., *"headwinds in international sales"* when the report says *"foreign currency and regional demand challenges"*),
- **Then** the semantic search returns relevant chunks from the appropriate section with document and page metadata.

### AC-006: Keyword Search Retrieval (FR-006)
- **Given** indexed reports contain specific financial terms or identifiers,
- **When** a user searches for an exact term or phrase (e.g., *"goodwill impairment"*),
- **Then** the keyword search returns chunks containing that exact term along with their document and page numbers.

### AC-007: Hybrid Search Ranking (FR-007)
- **Given** both semantic and keyword search are enabled,
- **When** a user submits a query combining specific financial terms and natural-language intent,
- **Then** the hybrid search returns a deduplicated, ranked list of chunks combining results from both retrieval methods.

---

## Question Answering, Analysis & Citations

### AC-008: Grounded RAG Question Answering (FR-008)
- **Given** a financial report is indexed,
- **When** a user asks a factual question covered by the report,
- **Then** the system generates an answer whose factual claims are supported by the retrieved context and displays or links to the retrieved evidence.

### AC-009: Multi-Document Retrieval (FR-009)
- **Given** multiple reports are indexed (e.g., an annual report and a quarterly report, or reports from multiple companies),
- **When** a user asks a question requiring information from more than one document,
- **Then** the system retrieves chunks from all relevant documents and attributes each part of the answer to its respective source document and page.

### AC-010: Financial Metric Extraction (FR-010)
- **Given** an indexed report contains financial metrics (e.g., total revenue, operating income, net income),
- **When** a user asks for a specific metric for a given company and period,
- **Then** the system returns the exact reported value, unit/currency, reporting period, and a page-level citation to the source report.

### AC-011: Company Comparison with Period and Currency Identification (FR-011)
- **Given** reports for at least two companies (e.g., Company A and Company B) are indexed,
- **When** a user asks to compare a metric or risk area between the two companies,
- **Then** the response clearly identifies each company's reporting period, currency/units, and separate page-level citations, and explicitly notes if any requested data is missing for one of the companies.

### AC-012: Multi-Period Comparison (FR-012)
- **Given** reports for at least two reporting periods for the same company (e.g., FY2023 and FY2024) are indexed,
- **When** a user asks how a metric or strategic topic changed over time,
- **Then** the response contrasts the values or commentary from each period, labels each period clearly, and cites the respective source document and page for each period.

### AC-013: Evidence-Based Summarization (FR-013)
- **Given** a report containing lengthy narrative sections (such as MD&A or Risk Factors) is indexed,
- **When** a user requests a summary of that section or topic,
- **Then** the system produces a concise, structured summary grounded strictly in retrieved passages, with page-level citations for key points.

### AC-014: Page-Level Source Citations (FR-014)
- **Given** the system generates any answer from indexed documents,
- **When** the response is returned to the user,
- **Then** every factual claim or extracted figure includes a valid citation referencing an existing indexed document and a valid page number within that document.

---

## Session Management & Safety Fallback

### AC-015: Research History Persistence (FR-015)
- **Given** a user executes one or more queries in a research session,
- **When** the user opens the research history view,
- **Then** previous queries, timestamps, answers, and source citations are displayed accurately from SQL storage.

### AC-016: Explicit Insufficient-Evidence Response (FR-016)
- **Given** the indexed documents do not contain information needed to answer a user's question (e.g., asking about an unindexed company, an undisclosed future forecast, or a non-existent metric),
- **When** the user submits that question,
- **Then** the system does not invent numbers or speculate, and instead returns an explicit insufficient-evidence response stating that supporting evidence is not available in the indexed documents.
