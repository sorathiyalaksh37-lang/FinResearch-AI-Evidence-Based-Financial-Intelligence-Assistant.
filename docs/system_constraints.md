# System Constraints

This document outlines the technical, operational, and domain constraints governing the design and initial implementation of **FinResearch AI – Financial Research Assistant**, in alignment with [Project Scope](project_scope.md).

---

## CON-001: PDF-Based Initial Ingestion
- **Constraint:** The initial version supports **machine-readable PDF documents** only.
- **Implications:**
  - Scanned image-based PDFs without an embedded text layer, handwritten notes, Word documents (`.docx`), spreadsheets (`.xlsx`), and HTML filings are outside the initial ingestion pipeline.
  - Complex visual charts or embedded images inside PDFs are not digitized in the initial release.

---

## CON-002: Publicly Available Financial Reports
- **Constraint:** The platform is designed to process **publicly available corporate financial reports** (such as annual reports, Form 10-K, Form 10-Q, and public earnings releases) uploaded by the user.
- **Implications:**
  - The system does not integrate with paid proprietary financial data terminals (e.g., Bloomberg, FactSet, S&P Capital IQ).
  - Automated live crawling or scraping of external websites or regulatory portals is excluded from the initial version.

---

## CON-003: No Real-Time Stock Trading or Market Data
- **Constraint:** FinResearch AI is strictly an offline/indexed document research assistant and does **not** support real-time stock prices, intraday market feeds, or trade execution.
- **Implications:**
  - Queries asking for current stock prices, live market capitalization, or real-time trading volume cannot be answered unless those figures appear as historical data inside an indexed report.

---

## CON-004: No Investment Recommendations or Financial Advice
- **Constraint:** The platform must **not** provide personalized investment advice, buy/sell/hold recommendations, or portfolio allocation directives.
- **Implications:**
  - Prompts and system instructions must restrict the LLM to summarizing, extracting, and comparing factual evidence from source documents.
  - Any user query asking "Should I buy this stock?" must be handled by presenting relevant factual evidence/risks from filings (if available) along with a clear statement that the system does not provide investment advice.

---

## CON-005: Initial Application Scope Constraints
- **Constraint:** The initial version targets a focused single-workspace research workflow rather than a multi-tenant enterprise SaaS platform.
- **Implications:**
  - Enterprise Single Sign-On (SSO), Role-Based Access Control (RBAC), multi-tenant billing, and real-time multi-user collaboration are excluded from the initial release.
  - Research history and document metadata are persisted locally/within the application's configured SQL database.

---

## CON-006: External LLM and Embedding API Dependencies
- **Constraint:** If the system relies on external/hosted LLM or embedding APIs, its availability, latency, cost, and rate limits depend on third-party providers.
- **Implications:**
  - Network outages, API rate limits, or provider downtime can temporarily block embedding generation or answer synthesis.
  - Document chunks sent to external LLM APIs are subject to the provider's data-handling policies; sensitive non-public documents should not be processed unless an approved or local model configuration is used.
  - The architecture should abstract LLM and embedding clients behind clean interfaces to allow switching providers or using local models in the future.
