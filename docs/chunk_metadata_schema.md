# Common Chunk Metadata Schema

This document defines the proposed Pydantic schema (`DocumentChunk`) for chunks produced by the Phase 4 chunking pipeline, supporting PostgreSQL + `pgvector` storage, SQL metadata filtering, and verified citations.

---

## 1. Proposed `DocumentChunk` Schema

| Field | Type | Required | Applicability & Notes |
| :--- | :--- | :---: | :--- |
| `chunk_id` | `str` | Yes | Deterministic ID (see Section 2). |
| `document_id` | `str` | Yes | Canonical ID from `financial_document_registry.csv`. |
| `source_sha256` | `str` | Yes | Raw source SHA-256; prevents stale chunk reuse when source changes. |
| `company_name` | `str` | Yes | Official company name. |
| `ticker_symbol` | `str` | Yes | `AAPL`, `MSFT`, `RELIANCE`, or `TCS`. |
| `fiscal_year` | `str` | Yes | `FY2024`, `FY2025`, or `FY2026`. |
| `chunk_type` | `enum` | Yes | `narrative`, `table`, `ixbrl_fact_group`, or `accounting_note`. |
| `chunk_index` | `int` | Yes | `0`-indexed sequential position within `document_id`. |
| `content` | `str` | Yes | Final text passed to `BAAI/bge-base-en-v1.5` and FTS `tsvector`. |
| `token_count` | `int` | Yes | Exact tokenizer count (`<= 450` hard cap). |
| `section_title` | `str` | Yes | Enclosing heading or Note title. |
| `section_hierarchy` | `list[str]` | Yes | Breadcrumb path (e.g., `["CONSOLIDATED", "Note 14"]`). |
| `reporting_period` | `str` | Yes | Explicit period range (e.g., `2024-04-01 to 2025-03-31`). |
| `reporting_currency` | `str` | Yes | `USD` or `INR`. |
| `accounting_standard` | `str` | Yes | `U.S. GAAP` or `Ind AS`. |
| `reporting_basis` | `str` | Yes | `CONSOLIDATED`, `STANDALONE`, or `GENERAL`. |
| `source_format` | `enum` | Yes | `PDF` or `HTML_IXBRL`. |
| `citation_reference_type` | `enum` | Yes | `PAGE_NUMBER` (PDF) or `SECTION_AND_HTML_ANCHOR` (HTML). |
| `page_number` | `int \| None` | Conditional | Required (`>= 1`) for `PDF`; **always `None`** for `HTML_IXBRL`. |
| `page_numbers` | `list[int]` | Conditional | All physical pages spanned by a merged `PDF` narrative/note chunk (`[]` for HTML). |
| `html_anchor` | `str \| None` | Conditional | Required for `HTML_IXBRL`; **always `None`** for `PDF`. |
| `sec_accession_number` | `str \| None` | Conditional | Required for `HTML_IXBRL`; `None` for `PDF`. |
| `table_id` | `str \| None` | Conditional | Required for `table` chunks (e.g., `reliance-ar-fy2025_p088_t001`); `None` otherwise. |
| `ixbrl_fact_ids` | `list[str]` | Conditional | Populated for `ixbrl_fact_group` chunks; `[]` otherwise. |
| `metadata` | `dict[str, Any]` | Optional | Extensible attributes (`note_number`, `context_ref`, `dimensions`, `unit_measure`, `sub_table_part`). |

---

## 2. Deterministic Chunk ID & Duplicate Prevention Strategy

```text
chunk_id = "{document_id}:{chunk_type}:{chunk_index:05d}:{short_sha12}"
```
Where `short_sha12 = sha256(f"{source_sha256}|{chunk_type}|{page_or_anchor}|{content}")[:12]` (a 12-character SHA-256 prefix providing deterministic, highly collision-resistant IDs).

- **Reproducibility:** Reprocessing an unchanged document produces identical `chunk_id`s.
- **Stale Chunk Prevention:** Embedding `source_sha256` inside the hash ensures any updated source filing generates new IDs and invalidates old chunks.
- **Cross-Type Separation:** Including `chunk_type` and `chunk_index` prevents cross-type collisions between narrative, table, and iXBRL chunks—even if a table and a narrative paragraph share identical text (legitimate repeated disclosures on different pages/sections remain distinct).

---

## 3. Citation & Traceability Rules

- **PDF Chunks:** Always retain `document_id`, `page_number` (start page), and `page_numbers` (spanned pages).
- **HTML/iXBRL Chunks:** Always retain `document_id`, `sec_accession_number`, `section_title`, and `html_anchor` (`page_number = None`).
- **Table Chunks:** Retain `table_id` plus `page_number` or `html_anchor` on every split part.
- **iXBRL Fact Chunks:** Retain `ixbrl_fact_ids`, `context_ref`, `dimensions`, `sec_accession_number`, and `html_anchor`.
