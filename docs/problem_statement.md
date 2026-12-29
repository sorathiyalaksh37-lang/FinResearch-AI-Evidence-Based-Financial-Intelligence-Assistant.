# Problem Statement

## Background

Financial decision-making depends on accurate information extracted from official corporate disclosures such as annual reports (e.g., Form 10-K), quarterly filings (e.g., Form 10-Q), earnings releases, and investor presentations. These documents are often hundreds of pages long and contain a mix of narrative commentary, legal disclosures, footnotes, and financial tables.

---

## Real-World Difficulties Faced by Financial Analysts

### 1. Time-Consuming Manual Search
Analysts frequently spend hours scrolling through PDF documents or using basic keyword search (`Ctrl+F`) to locate specific metrics, revenue breakdowns, or risk disclosures. Keyword search often fails when companies use different terminology across reporting periods or industries.

### 2. Information Overload and Document Length
A single annual report can exceed 100 to 300 pages. When researching a sector or comparing multiple companies, an analyst must cross-reference thousands of pages of dense text and tables, increasing fatigue and slowing down research turnaround.

### 3. Difficulty Comparing Companies and Reporting Periods
Comparing two companies—or tracking a single company across multiple quarters or fiscal years—requires manually aligning definitions, accounting notes, and segment descriptions scattered across separate files.

### 4. Risk of Missing Critical Context in Footnotes
Important caveats, one-time adjustments, debt covenants, and accounting policy changes are often buried in footnotes or Management's Discussion and Analysis (MD&A) sections. Missing these details can lead to flawed conclusions.

### 5. Lack of Traceability in Traditional Summaries
Generic AI chatbots or ungrounded summaries often generate plausible-sounding financial answers without citing exact document names or page numbers. In financial research, unverified outputs cannot be trusted for investment memos, audits, or executive reporting.

### 6. Hallucination Risk When Evidence Is Missing
When a question cannot be answered from the available filings, standard language models may fabricate numbers or extrapolate trends. Financial professionals require a system that clearly states when supporting evidence is not present in the source documents.

---

## Summary of the Problem

There is a clear need for an evidence-based financial research assistant that combines semantic search, structured data querying, and grounded language generation—delivering fast, verifiable answers with exact page-level citations while refusing to speculate when evidence is missing.
