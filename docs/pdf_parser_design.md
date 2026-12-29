# Pipeline A – PDF Parser Design

This document specifies the architecture for **Pipeline A**, responsible for ingesting the 6 Indian Integrated Annual Report PDFs (Reliance Industries and TCS `FY2024–FY2026`, `1,488` total pages).

---

## 1. Assigned Libraries & Responsibilities

| Library | Responsibility |
| :--- | :--- |
| **PyMuPDF (`fitz`)** | Open PDF read-only, validate page count & encryption, extract page-by-page text blocks with reading order, detect empty/image-only pages, and inspect PDF document metadata. |
| **`pdfplumber`** | Analyze page layout lines/characters to extract structured financial tables (rows, headers, numeric cells) with bounding-box coordinates. |

---

## 2. Step-by-Step PDF Processing Flow

1. **Pre-Flight Check:** Verify file exists, matches registry `sha256_checksum`, opens unencrypted in `fitz.open(path)`, and matches registry `page_count`.
2. **Page-Wise Iteration (`1` to `page_count`):**
   - **Text Extraction (`fitz`):** Extract text blocks per physical page (`page_number` 1-indexed). Preserve reading order and strip redundant soft hyphens/whitespace without altering numeric values, minus signs, parentheses `(1,234)`, or currency symbols (`₹`, `Crore`).
   - **Empty / Unreadable Page Detection:** If a page yields zero non-whitespace characters, log a `WARNING` and record `is_empty_page = true` in page metadata (never silently drop the page index).
   - **Table Extraction (`pdfplumber`):** Detect tables on the page. Normalize extracted rows into structured 2D arrays (`headers` + `rows`) and flag malformed/jagged rows for review.
   - **Duplicate Text/Table Suppression:** Where `pdfplumber` extracts a table, record both the structured table object and its page-level provenance so downstream chunking does not double-count raw table text unnecessarily.
3. **Section & Statement Scope Detection (`ISS-002`):**
   - Track active section headings across pages (e.g., `Management Discussion and Analysis`, `Board's Report`, `Business Responsibility and Sustainability Report`, `Independent Auditor's Report`, `Consolidated Financial Statements`, `Standalone Financial Statements`).
   - Assign `statement_scope` to every text block and table:
     - `CONSOLIDATED` when inside Consolidated Financial Statements.
     - `STANDALONE` when inside Standalone Financial Statements.
     - `GENERAL` for narrative sections (MD&A, Risk, Governance).
4. **Publication Date Candidate Extraction (`ISS-001`):**
   - Scan front-matter / Board's Report / Auditor's Report signature dates for candidate `publication_date` metadata and record in `extracted_metadata` for verification.
5. **Syntax-Resilient Handling (`ISS-004`):**
   - Wrap per-page `fitz` and `pdfplumber` calls in isolated `try/except` blocks so non-fatal PDF object warnings (observed on `tcs-ar-fy2024`/`tcs-ar-fy2025`) are logged without aborting the entire document.

---

## 3. Citation Preservation Rules (`PAGE_NUMBER`)

- Every extracted `text_block` and `table` **must** carry:
  - `citation_type = "PAGE_NUMBER"`
  - `page_number` (exact 1-indexed physical PDF page integer, `1 <= page_number <= page_count`)
  - `section_title` and `statement_scope`
- Page numbers are **never** renumbered to printed footer numbers (which often start with Roman numerals `i, ii, iii`); physical PDF page numbers are the canonical citation key so users can jump directly to the exact PDF page.
