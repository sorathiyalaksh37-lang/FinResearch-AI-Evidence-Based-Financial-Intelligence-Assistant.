# Requirements Traceability Matrix

This matrix maps **Project Objectives** (from [Project Objectives](project_objectives.md)), **Use Cases** (from [Use Cases](use_cases.md)), **Functional Requirements** (from [Functional Requirements](functional_requirements.md)), **Non-Functional Requirements** (from [Non-Functional Requirements](non_functional_requirements.md)), and **Acceptance Criteria** (from [Acceptance Criteria](acceptance_criteria.md)).

---

## Reference Identifiers

### Project Objectives (Step 1.1)
- **OBJ-1:** Accurate Document Ingestion and Indexing
- **OBJ-2:** High-Precision Evidence Retrieval
- **OBJ-3:** Verifiable Page-Level Citations
- **OBJ-4:** Grounded Answers and Hallucination Prevention
- **OBJ-5:** Multi-Document and Comparative Analysis
- **OBJ-6:** Clear Summarization of Complex Sections
- **OBJ-7:** Responsive and Usable Research Workflow

### Use Cases (Step 1.1)
- **UC-01:** Searching Annual Reports
- **UC-02:** Finding Revenue Information
- **UC-03:** Extracting Financial Metrics
- **UC-04:** Comparing Two Companies
- **UC-05:** Comparing Multiple Reporting Periods
- **UC-06:** Finding Financial Risks
- **UC-07:** Summarizing Management Discussions
- **UC-08:** Retrieving Evidence from Multiple Documents
- **UC-09:** Answering Questions with Page-Level Citations
- **UC-10:** Handling Questions When Supporting Evidence Is Unavailable

---

## Traceability Matrix

| Objective | Functional Requirement(s) | Non-Functional Requirement(s) | Use Case(s) | Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- |
| **OBJ-1:** Accurate Document Ingestion & Indexing | FR-001, FR-002, FR-003, FR-004 | NFR-001, NFR-003, NFR-004, NFR-007, NFR-008 | UC-01, UC-02, UC-03 | AC-001, AC-002, AC-003, AC-004 |
| **OBJ-2:** High-Precision Evidence Retrieval | FR-005, FR-006, FR-007, FR-009 | NFR-001, NFR-002, NFR-009 | UC-01, UC-02, UC-06, UC-08 | AC-005, AC-006, AC-007, AC-009 |
| **OBJ-3:** Verifiable Page-Level Citations | FR-004, FR-014 | NFR-007, NFR-011 | UC-09, UC-01–UC-08 | AC-004, AC-014 |
| **OBJ-4:** Grounded Answers & Hallucination Prevention | FR-008, FR-010, FR-016 | NFR-008, NFR-010 | UC-02, UC-03, UC-10 | AC-008, AC-010, AC-016 |
| **OBJ-5:** Multi-Document & Comparative Analysis | FR-009, FR-011, FR-012 | NFR-001, NFR-009, NFR-010, NFR-011 | UC-04, UC-05, UC-08 | AC-009, AC-011, AC-012 |
| **OBJ-6:** Clear Summarization of Complex Sections | FR-013, FR-014 | NFR-006, NFR-010, NFR-011 | UC-06, UC-07 | AC-013, AC-014 |
| **OBJ-7:** Responsive & Usable Research Workflow | FR-001, FR-008, FR-015 | NFR-001, NFR-005, NFR-006 | UC-01–UC-10 | AC-001, AC-008, AC-015 |
