# Project Scope

This document defines the boundaries of **FinResearch AI** by separating what will be built in the initial version (MVP), what is explicitly excluded from the initial version, and what may be added in future phases.

---

## 1. Included in the Initial Version (In-Scope)

The initial version focuses on core evidence-based financial document research using a RAG + SQL architecture:

- **Document Ingestion & Processing:**
  - Loading and parsing financial PDF reports (e.g., annual reports and quarterly filings).
  - Extracting text with preserved page numbers and document metadata (company, period, document type).
- **Embeddings & Vector Search:**
  - Chunking extracted text and generating vector embeddings for semantic retrieval.
  - Retrieving relevant passages across single or multiple indexed documents.
- **SQL Metadata & Structured Data Support:**
  - Storing document metadata and structured financial records/metrics in a relational SQL database for filtered retrieval and structured queries.
- **Grounded Q&A with Citations:**
  - Answering natural-language financial questions using an LLM grounded in retrieved context.
  - Providing document-level and page-level citations for every answer.
- **Comparative & Summarization Capabilities:**
  - Supporting comparisons across two companies or multiple reporting periods based on indexed reports.
  - Summarizing narrative sections such as risk factors and management discussions.
- **Evidence-Unavailable Handling:**
  - Detecting when retrieved context is insufficient and returning a clear "evidence not found" response instead of fabricating answers.

---

## 2. Excluded from the Initial Version (Out-of-Scope)

To keep the initial release focused, reliable, and manageable, the following features are excluded:

- **Real-Time Market Data & Live Stock Tickers:** No integration with live stock price feeds, intraday trading APIs, or real-time market terminals.
- **Automated Trading or Investment Advice:** The platform will not execute trades, manage portfolios, or provide personalized buy/sell financial recommendations.
- **Multi-User Enterprise Authentication & RBAC:** No complex role-based access control, SSO, or multi-tenant billing systems in the initial version.
- **Live Web Scraping of External News:** No automated crawling of news sites, social media, or third-party blogs; answers are grounded only in indexed reports.
- **Scanned Image OCR & Complex Chart Digitization:** Initial support targets machine-readable financial PDFs rather than low-quality scanned images or handwritten documents.

---

## 3. Possible Future Enhancements

Once the core platform is validated, future iterations may explore:

- **Automated Filing Ingestion:** Scheduled fetching of new filings from public repositories (e.g., SEC EDGAR).
- **Advanced Table & Chart Extraction:** Dedicated vision/table-parsing pipelines to extract complex multi-level financial tables and charts into SQL automatically.
- **Cross-Document Knowledge Graphs:** Linking entities, subsidiaries, executives, and risk themes across entire industry sectors.
- **Exportable Research Memos:** One-click export of cited Q&A sessions and comparison tables into Markdown, Word, or PDF reports.
- **User Workspaces & Saved Queries:** Persistent research notebooks, saved alerts for new filings, and team collaboration features.
