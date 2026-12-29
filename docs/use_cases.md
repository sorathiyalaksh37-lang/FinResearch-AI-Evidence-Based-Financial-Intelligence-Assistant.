# Use Cases

This document outlines 10 realistic use cases illustrating how **FinResearch AI** will support evidence-based financial research using RAG, embeddings, SQL, and LLMs.

---

## Use Case 1: Searching Annual Reports
- **User:** Financial Analyst
- **Goal:** Quickly locate specific operational or strategic disclosures inside a lengthy annual report without manual scrolling.
- **Workflow:** The user asks a natural-language question (e.g., *"What did management say about supply chain disruptions in the latest annual report?"*). The system embeds the query, retrieves the most relevant sections, and returns a concise answer with exact page references.

---

## Use Case 2: Finding Revenue Information
- **User:** Business Analyst
- **Goal:** Retrieve total revenue and segment-level revenue breakdowns for a target company.
- **Workflow:** The user asks for revenue figures by business unit or geography for a specific fiscal year. The system queries structured SQL data (where available) and retrieves supporting narrative passages from the financial statements, presenting the figures with page-level citations.

---

## Use Case 3: Extracting Financial Metrics
- **User:** Investment Researcher
- **Goal:** Pull key financial metrics (such as operating margin, net income, capital expenditures, or debt levels) from indexed filings.
- **Workflow:** The user requests specific metrics for a company and period. The system retrieves the relevant financial statement passages or structured SQL records and returns the extracted values alongside their source document and page number.

---

## Use Case 4: Comparing Two Companies
- **User:** Business Analyst / Equity Analyst
- **Goal:** Compare business performance, revenue drivers, or risk exposure between two competing companies.
- **Workflow:** The user asks a comparative question (e.g., *"How do Company A and Company B describe their cloud segment growth and margin pressures?"*). The system retrieves relevant chunks from both companies' reports, synthesizes a structured side-by-side comparison, and cites each company's respective pages.

---

## Use Case 5: Comparing Multiple Reporting Periods
- **User:** Financial Analyst
- **Goal:** Track how a company's performance, guidance, or tone changed across multiple quarters or fiscal years.
- **Workflow:** The user asks how a metric or strategic priority evolved between two or more reporting periods (e.g., FY2023 vs. FY2024). The system filters by company and reporting period, retrieves passages from each filing, and summarizes the period-over-period changes with citations.

---

## Use Case 6: Finding Financial Risks
- **User:** Investment Researcher
- **Goal:** Identify key financial, operational, regulatory, or market risks disclosed by a company.
- **Workflow:** The user asks for the primary risks related to debt, currency exposure, or customer concentration. The system searches the Risk Factors and footnote sections, groups the key risks clearly, and links each point to its source page.

---

## Use Case 7: Summarizing Management Discussions
- **User:** Finance Student / Research Team
- **Goal:** Obtain a clear, plain-English summary of lengthy Management's Discussion and Analysis (MD&A) sections.
- **Workflow:** The user requests a summary of management's commentary on performance drivers and outlook. The system retrieves the relevant MD&A passages and generates a structured summary highlighting key drivers, challenges, and cited pages.

---

## Use Case 8: Retrieving Evidence from Multiple Documents
- **User:** Research Team
- **Goal:** Synthesize an answer that requires combining information spread across multiple filings (e.g., an annual report, a quarterly update, and an earnings release).
- **Workflow:** The user asks a broad question spanning recent developments. The system retrieves top-matching passages across all relevant indexed documents, combines the evidence coherently, and attributes each fact to its specific document and page.

---

## Use Case 9: Answering Questions with Page-Level Citations
- **User:** Financial Analyst / Auditor
- **Goal:** Verify every statement in an AI-generated answer directly against the original source filing.
- **Workflow:** For any query, the system formats its response with inline or structured citations (e.g., `[Document Name, Page X]`) and displays the supporting context so the user can immediately audit the source without guessing where the information came from.

---

## Use Case 10: Handling Questions When Supporting Evidence Is Unavailable
- **User:** Any User
- **Goal:** Prevent misleading or fabricated answers when the indexed documents do not contain the requested information.
- **Workflow:** The user asks about a metric, event, or period not present in the indexed reports (e.g., a competitor not in the database or an undisclosed forecast). When retrieval yields no sufficient supporting evidence, the system clearly informs the user that the answer cannot be verified from the available documents rather than inventing a response.
