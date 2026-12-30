# Phase 4 – Step 4.3: Deterministic Sample Inspection Report

**Date:** 2026-12-30  
**Selection Method:** Deterministic middle-index sampling (`build_deterministic_samples` in [run_validation.py](../backend/app/chunking/validation/run_validation.py)) across all 4 companies (`AAPL`, `MSFT`, `RELIANCE`, `TCS` — FY2025) and all 4 chunk types (`14` samples total).  
**Note:** Automated tooling extracted these samples; findings below reflect direct inspection of the actual serialized chunk payloads.

---

## Sample Inspection Table

| # | `document_id` | `chunk_id` | `chunk_type` | Tokens | Scope | Citation | Readability & Context Assessment | Detected Issue |
| :---: | :--- | :--- | :--- | :---: | :--- | :--- | :--- | :--- |
| 1 | `aapl-10k-fy2025` | `aapl-10k-fy2025:narrative:00085:ed60f747ab41` | `narrative` | 314 | `CONSOLIDATED` | `#dom_block_280` (`0000320193-25-000079`) | Clear MD&A prose with product & fiscal-calendar context. | None |
| 2 | `aapl-10k-fy2025` | `aapl-10k-fy2025:table:00173:56fe2c7def84` | `table` | 152 | `CONSOLIDATED` | `#f-691` (`0000320193-25-000079`) | Preserves USD, period, `table_id`, and year columns (`2025/2024/2023`). | Minor empty ` \| ` padding cells from HTML `colspan`. |
| 3 | `aapl-10k-fy2025` | `aapl-10k-fy2025:ixbrl_fact_group:00512:7f67f9e5aa47` | `ixbrl_fact_group` | 321 | `CONSOLIDATED` | `#f-396` (`0000320193-25-000079`) | Clean context `c-18`, duration dates, `iso4217:USD`, `scale=6`, normalized value. | None |
| 4 | `aapl-10k-fy2025` | `aapl-10k-fy2025:accounting_note:00170:f37da9289a71` | `accounting_note` | 25 | `CONSOLIDATED` | `#dom_block_510` (`0000320193-25-000079`) | Heading-only chunk (`Note 7 – Income Taxes`). | **WARNING:** Body paragraphs of Note 7 were routed to `narrative` because `is_note_section` only matched the heading block. |
| 5 | `msft-10k-fy2025` | `msft-10k-fy2025:narrative:00132:18230acf8f90` | `narrative` | 340 | `CONSOLIDATED` | `#dom_block_526` (`0000950170-25-100235`) | High-quality MD&A gross-margin & AI infrastructure commentary. | None |
| 6 | `msft-10k-fy2025` | `msft-10k-fy2025:table:00258:342a864e3e51` | `table` | 171 | `CONSOLIDATED` | `#F_192909a3-639d-4f1d-b0b8-a95ad30c5fb1_1` | Clear balance sheet items, `(In millions)`, negative parens preserved. | None |
| 7 | `msft-10k-fy2025` | `msft-10k-fy2025:ixbrl_fact_group:01101:4e869cb81b4e` | `ixbrl_fact_group` | 333 | `CONSOLIDATED` | `#F_28a877af-c2ab-4cd0-bace-51ae00d7ebbe` | Preserves explicit equity dimension `CommonStockIncludingAdditionalPaidInCapitalMember`. | None |
| 8 | `msft-10k-fy2025` | `msft-10k-fy2025:accounting_note:00276:e1aff923fa27` | `accounting_note` | 22 | `CONSOLIDATED` | `#F_fb6bb846-3f5c-458c-a8a1-10c727a2d867` | Heading-only chunk (`NOTE 10 — DEBT`). | **WARNING:** Same `is_note_section` limitation as Sample 4. |
| 9 | `reliance-ar-fy2025` | `reliance-ar-fy2025:narrative:00488:d4b6d1b77d00` | `narrative` | 273 | `STANDALONE` | `p. 72` | Clear debt covenant & interest rate note; `STANDALONE` scope accurate. | **WARNING:** PDF font glyph mapping renders `₹` as `C` / `H` in source text. |
| 10 | `reliance-ar-fy2025` | `reliance-ar-fy2025:table:00630:4285f91389f7` | `table` | 350 | `STANDALONE` | `p. 87` | Multi-level fair-value hierarchy headers (`Level 1/2/3`) & dates preserved. | None |
| 11 | `reliance-ar-fy2025` | `reliance-ar-fy2025:accounting_note:01164:bb189c236966` | `accounting_note` | 85 | `CONSOLIDATED` | `p. 143` | Clear subsidiary liquidation note with `CONSOLIDATED` scope & page citation. | None |
| 12 | `tcs-ar-fy2025` | `tcs-ar-fy2025:narrative:00621:94c4d58c594e` | `narrative` | 307 | `GENERAL` | `p. 148` | BRSR human-rights training disclosure; `GENERAL` scope accurate. | Minor PDF spaced-glyph artifact (`Bu s in es s`). |
| 13 | `tcs-ar-fy2025` | `tcs-ar-fy2025:table:00904:ed8fd2711a8c` | `table` | 324 | `CONSOLIDATED` | `p. 213` | `CONSOLIDATED` P&L table with `INR` & `2024-04-01 to 2025-03-31` header. | **WARNING:** Upstream `pdfplumber` `(cid:1008)` glyph artifact in numeric cells. |
| 14 | `tcs-ar-fy2025` | `tcs-ar-fy2025:accounting_note:00283:e0b97e0570bc` | `accounting_note` | 89 | `GENERAL` | `p. 67` | AGM e-voting instruction text is readable and properly cited. | **WARNING:** Misclassified as `accounting_note` because `1. Members...` matched `^\d+\.\s+[A-Z]`. |
