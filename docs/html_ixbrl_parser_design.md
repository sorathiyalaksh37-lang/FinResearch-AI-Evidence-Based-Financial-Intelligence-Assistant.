# Pipeline B – HTML/iXBRL Parser Design

This document specifies the architecture for **Pipeline B**, responsible for ingesting the 6 U.S. SEC EDGAR Form 10-K filings (Apple and Microsoft `FY2024–FY2026`) in their native `HTML_IXBRL` format.

> **Core Rule:** SEC HTML/iXBRL filings are **never** converted to PDF, and `PyMuPDF`/`pdfplumber` are **never** used on HTML files.

---

## 1. Assigned Libraries & Responsibilities

| Library | Responsibility |
| :--- | :--- |
| **`lxml`** | High-speed HTML/XML DOM parsing (`lxml.html` / `lxml` XML mode) capable of handling multi-megabyte SEC filings (`1.5 MB – 8.6 MB`) and XML namespaces (`ix:`, `xbrli:`). |
| **BeautifulSoup (`beautifulsoup4`)** | Clean DOM traversal, removal of non-content tags, and extraction of structured headings, paragraphs, and HTML tables. |
| **Custom iXBRL Extractor** | Parses `<ix:header>` context definitions and inline `<ix:nonFraction>` / `<ix:nonNumeric>` tags to preserve structured financial facts, units, periods, and dimensions. |

---

## 2. Step-by-Step HTML/iXBRL Processing Flow

1. **Pre-Flight Check:** Verify file exists, matches registry `sha256_checksum`, and contains valid `<html>` / iXBRL structure.
2. **iXBRL Context & Unit Extraction (Before DOM Stripping):**
   - Parse `<ix:header>` -> `<ix:resources>` -> `<xbrli:context>` and `<xbrli:unit>` elements.
   - Build a lookup map keyed by `contextRef` (e.g., `c-1`) containing:
     - `period_type` (`instant` vs. `duration`)
     - `start_date`, `end_date`, or `instant_date`
     - `dimensions` (explicit segment/axis members, e.g., `ProductAxis: iPhoneMember` or `GeographicAxis: AmericasMember`)
   - Build a lookup map keyed by `unitRef` (e.g., `usd`, `shares`).
3. **Inline iXBRL Fact Extraction:**
   - Locate `<ix:nonFraction>` and `<ix:nonNumeric>` tags throughout the body.
   - Record each fact's `concept_name` (`name` attribute, e.g., `us-gaap:Revenues`), displayed value, `scale` attribute (e.g., `6` for millions), `sign` attribute (e.g., `-`), `unitRef`, `contextRef` (resolved to period & dimensions), nearest parent section, and nearest HTML `id` anchor.
4. **Non-Content Cleanup (Preserving Financial Content):**
   - Remove `<script>`, `<style>`, `<noscript>`, `<meta>`, `<link>`, and hidden `<ix:header>` blocks *after* Step 2 has extracted all contexts/units.
   - Do **not** strip `<span>`, `<div>`, or `<ix:*>` wrapper text inside visible financial tables or paragraphs.
5. **Section Hierarchy & Anchor Extraction:**
   - Traverse headings and Form 10-K Item markers (`Item 1. Business`, `Item 1A. Risk Factors`, `Item 7. MD&A`, `Item 8. Financial Statements and Supplementary Data`).
   - Preserve `id=` and `<a name="...">` attributes on sections, headings, paragraphs, and tables as `html_anchor`.
6. **Table & Narrative Extraction:**
   - Extract HTML `<table>` elements into structured 2D arrays (`headers` + `rows`), resolving `colspan`/`rowspan` attributes so financial statement columns align accurately.
   - Extract narrative paragraphs outside tables as `text_block` items linked to their enclosing `section_title` and `html_anchor`.

---

## 3. Citation Preservation Rules (`SECTION_AND_HTML_ANCHOR`)

- Every extracted `text_block`, `table`, and `ixbrl_fact` **must** carry:
  - `citation_type = "SECTION_AND_HTML_ANCHOR"`
  - `section_title` (e.g., `Item 7. Management's Discussion and Analysis`)
  - `html_anchor` (nearest enclosing or element `id=` attribute, e.g., `#i1234567890_Item7`, or deterministic structural path if an element lacks an explicit `id`)
  - `sec_accession_number` (e.g., `0000320193-25-000079`)
- Artificial PDF page numbers are **never** generated or stored.
