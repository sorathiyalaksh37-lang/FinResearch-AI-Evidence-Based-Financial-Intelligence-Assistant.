# Financial Data Sources

This document catalogs the official public financial data sources researched for **FinResearch AI – Financial Research Assistant**, covering both U.S. and Indian regulatory portals and corporate Investor Relations (IR) websites.

> **Verification Status:** Source portals, tickers, CIKs, scrip codes, and fiscal-year conventions listed below were verified against official websites. Individual filing PDFs have **not** been downloaded yet.

---

## 1. Regulatory & Exchange Portals

### United States — SEC EDGAR
- **Portal:** U.S. Securities and Exchange Commission (SEC) EDGAR Database
- **Main Search URL:** [https://www.sec.gov/edgar/searchedgar/companysearch](https://www.sec.gov/edgar/searchedgar/companysearch)
- **Role:** Primary authoritative repository for U.S. public company filings, including Form 10-K (annual reports), Form 10-Q (quarterly reports), and Form 8-K (current reports).
- **Notes:** Filings are indexed by Central Index Key (CIK) and ticker symbol. Official SEC filings are authoritative for U.S. GAAP financial statements and footnote disclosures.

### India — NSE India (National Stock Exchange of India)
- **Portal:** NSE India
- **Main URL:** [https://www.nseindia.com/](https://www.nseindia.com/)
- **Role:** Primary exchange disclosure portal for Indian listed companies, hosting corporate announcements, quarterly/annual financial results, shareholding patterns, and annual reports submitted under SEBI (LODR) Regulations.

### India — BSE India (Bombay Stock Exchange)
- **Portal:** BSE India
- **Main URL:** [https://www.bseindia.com/](https://www.bseindia.com/)
- **Role:** Major Indian stock exchange archiving official corporate filings, standalone and consolidated financial results, board meeting outcomes, and annual reports indexed by Scrip Code.

---

## 2. Corporate Investor Relations (IR) Portals

Company IR portals provide clean, downloadable PDFs of Annual Reports / Integrated Annual Reports, quarterly financial statements, earnings releases, and investor presentations.

| Company | Market | Official Investor Relations URL | Regulatory / Exchange Identifiers |
| :--- | :--- | :--- | :--- |
| **Apple Inc.** | US | [https://investor.apple.com/investor-relations/sec-filings/default.aspx](https://investor.apple.com/investor-relations/sec-filings/default.aspx) | Ticker: `AAPL` \| SEC CIK: `0000320193` \| [SEC EDGAR Page](https://www.sec.gov/edgar/browse/?CIK=0000320193) |
| **Microsoft Corporation** | US | [https://www.microsoft.com/investor](https://www.microsoft.com/investor) | Ticker: `MSFT` \| SEC CIK: `0000789019` \| [SEC EDGAR Page](https://www.sec.gov/edgar/browse/?CIK=0000789019) |
| **Reliance Industries Limited** | India | [https://www.ril.com/investor-relations](https://www.ril.com/investor-relations) | NSE: `RELIANCE` \| BSE Scrip: `500325` |
| **Tata Consultancy Services (TCS)** | India | [https://www.tcs.com/investor-relations](https://www.tcs.com/investor-relations) | NSE: `TCS` \| BSE Scrip: `532540` \| ISIN: `INE467B01029` \| [BSE TCS Page](https://www.bseindia.com/stock-share-price/tata-consultancy-services-ltd/tcs/532540/) |

---

## 3. Target Document Types

FinResearch AI will prioritize machine-readable PDF versions of the following official document types:

1. **Annual Reports (Integrated Annual Reports):** Comprehensive yearly reports published by Indian and global companies (e.g., Reliance Industries, TCS) covering financial statements, management discussion, business segments, and governance.
2. **Form 10-K Filings:** Official U.S. annual reports filed with the SEC containing audited financial statements, Risk Factors (Item 1A), and Management's Discussion and Analysis (Item 7).
3. **Form 10-Q Filings:** Unaudited U.S. quarterly financial reports filed with the SEC for Q1, Q2, and Q3 (Q4 is covered within the annual Form 10-K).
4. **Quarterly Financial Results:** Official quarterly financial statements and press releases filed with NSE/BSE and published on IR portals (especially for Indian companies).
5. **Investor Presentations:** Official earnings or annual investor slide decks summarizing segment performance, strategic priorities, and key operational metrics.

---

## 4. Source Selection Policy

- **Authoritative First:** Only official regulatory portals (SEC EDGAR, NSE, BSE) and official company Investor Relations websites may be used as primary sources.
- **No Third-Party Scrapers or Blogs:** Unverified third-party PDF mirrors, analyst blogs, or user-uploaded study sites must not be ingested into the benchmark dataset.
- **Machine-Readable PDFs Only:** In accordance with `CON-001` in [System Constraints](system_constraints.md), downloaded files must be native machine-readable PDFs rather than scanned images.
