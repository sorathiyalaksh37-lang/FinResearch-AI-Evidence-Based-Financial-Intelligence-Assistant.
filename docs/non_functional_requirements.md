# Non-Functional Requirements

This document specifies the non-functional requirements (NFRs) for **FinResearch AI – Financial Research Assistant**.

> **Important Note on Targets:** All quantitative targets listed below are **proposed design targets** for initial development and testing. They have **not yet been benchmarked** and do not represent verified performance of an implemented system.

---

## Non-Functional Requirements Specification

### NFR-001: Performance
- **Category:** Performance
- **Description:** The system should process queries and document uploads within timeframes suitable for interactive financial research.
- **Proposed Targets (Not Yet Benchmarked):**
  - Standard single-document RAG query response time: **≤ 5 seconds** (excluding external LLM provider outages).
  - Multi-document or comparative RAG query response time: **≤ 10 seconds**.
  - PDF ingestion and indexing (for a 150-page machine-readable PDF): **≤ 60 seconds**.
- **Verification Method:** End-to-end latency timing logs measured during benchmark testing with representative financial filings.

---

### NFR-002: Scalability
- **Category:** Scalability
- **Description:** The storage, indexing, and retrieval layers should scale smoothly as the number of indexed financial reports grows within a research workspace.
- **Proposed Targets (Not Yet Benchmarked):**
  - Support at least **100+ indexed financial reports** (approx. 15,000+ pages / 50,000+ text chunks) without significant degradation in retrieval latency.
  - Vector and SQL query latency should remain within **≤ 500 ms** at the 100-document scale.
- **Verification Method:** Load and volume testing with synthetic and public multi-company filing collections.

---

### NFR-003: Reliability
- **Category:** Reliability
- **Description:** The system should handle partial failures (such as malformed PDFs or transient external LLM API timeouts) gracefully without crashing or corrupting stored data.
- **Proposed Targets (Not Yet Benchmarked):**
  - **0 unhandled crashes** during invalid file upload or external API timeout scenarios.
  - Failed document ingestion jobs should cleanly roll back partial SQL/vector writes so no orphaned chunks remain.
- **Verification Method:** Fault-injection testing (corrupted PDFs, simulated API timeouts, interrupted uploads).

---

### NFR-004: Security
- **Category:** Security
- **Description:** The system should protect API credentials, sanitize user inputs, and prevent unsafe file handling or SQL injection.
- **Proposed Targets (Not Yet Benchmarked):**
  - **100% of external API keys** stored via environment variables or secret configuration—never hardcoded in source files or committed to version control.
  - **100% parameterized SQL queries** to prevent SQL injection.
  - Strict file-type and size validation on uploads to prevent arbitrary file execution or path traversal.
- **Verification Method:** Static code review, dependency/secret scanning, and negative input testing.

---

### NFR-005: Maintainability
- **Category:** Maintainability
- **Description:** The codebase should follow a modular, cleanly separated architecture (ingestion, chunking, embeddings, SQL storage, retrieval, LLM generation, UI) so components can be updated or swapped independently.
- **Proposed Targets (Not Yet Benchmarked):**
  - Clear separation of concerns across modules with documented interfaces.
  - Automated unit and integration test coverage target of **≥ 80%** on core retrieval, parsing, and citation logic.
- **Verification Method:** Codebase architecture review and automated test coverage reporting.

---

### NFR-006: Usability
- **Category:** Usability
- **Description:** The interface should be intuitive for financial analysts, researchers, and students without requiring technical knowledge of embeddings or SQL.
- **Proposed Targets (Not Yet Benchmarked):**
  - Users can upload a report, ask a question, and inspect cited source passages in **≤ 3 steps**.
  - Error messages (e.g., invalid PDF, missing evidence) are written in plain, actionable English.
- **Verification Method:** Task-based usability walkthroughs against the defined use cases.

---

### NFR-007: Data Integrity
- **Category:** Data Integrity
- **Description:** Document metadata in SQL, text chunks, and vector embeddings must remain synchronized, with exact preservation of page numbers and numeric values.
- **Proposed Targets (Not Yet Benchmarked):**
  - **100% consistency** between SQL document records and vector store entries (no dangling chunks after deletion; no missing page metadata).
  - Extracted numbers and units must not be altered or rounded silently during chunking or retrieval.
- **Verification Method:** Automated integrity checks comparing SQL records, vector index metadata, and source PDF page counts.

---

### NFR-008: Observability and Logging
- **Category:** Observability and Logging
- **Description:** The system should log key operational events, retrieval results, errors, and LLM call metadata for debugging and auditing.
- **Proposed Targets (Not Yet Benchmarked):**
  - Structured logs recorded for **100% of ingestion jobs, retrieval queries, LLM requests, and system errors** (including latency and retrieved chunk IDs, excluding sensitive secrets).
- **Verification Method:** Inspection of structured log outputs during integration and error-handling tests.

---

### NFR-009: Retrieval Accuracy
- **Category:** Retrieval Accuracy
- **Description:** The retrieval pipeline (semantic, keyword, and hybrid) should surface the genuinely relevant source passages needed to answer financial questions.
- **Proposed Targets (Not Yet Benchmarked):**
  - Achieve **≥ 85% Recall@5** (or top-k relevant passage hit rate) on a curated evaluation set of financial Q&A pairs.
- **Verification Method:** Offline retrieval evaluation using a labeled benchmark dataset of financial questions and ground-truth source pages.

---

### NFR-010: Answer Faithfulness
- **Category:** Answer Faithfulness
- **Description:** Generated answers must remain strictly grounded in retrieved context and SQL data, avoiding fabricated figures or unsupported claims.
- **Proposed Targets (Not Yet Benchmarked):**
  - **≥ 95% faithfulness score** on evaluation datasets (claims supported by retrieved context).
  - **100% refusal/insufficient-evidence rate** on out-of-scope or unanswerable test queries where no supporting evidence exists in indexed files.
- **Verification Method:** Groundedness/faithfulness evaluation (manual audit and automated LLM-as-judge checks) against source passages.

---

### NFR-011: Citation Accuracy
- **Category:** Citation Accuracy
- **Description:** Every citation attached to an answer must accurately point to the document and page number that actually contains the cited information.
- **Proposed Targets (Not Yet Benchmarked):**
  - **≥ 95% citation precision** (every cited document + page number genuinely supports the attached statement).
  - **0 fabricated document names or non-existent page numbers** in generated responses.
- **Verification Method:** Automated validation that cited document IDs and page numbers exist in retrieved chunks, plus manual spot-checks against source PDFs.
