# Phase 4 – Step 4.2: Unchunkable Record Audit & Remediation Report

**Date:** 2026-12-30  
**Scope:** Investigation and remediation of all `169` unchunkable records (`133` oversized `ix:nonNumeric` iXBRL facts + `36` oversized financial table records across `35` unique tables) logged during the initial Step 4.2 chunking run.

---

## 1. Audit Findings

### 1.1 The 133 Oversized `ix:nonNumeric` iXBRL Facts
- All `133` records were multi-paragraph SEC Form 10-K `TextBlock` disclosures (e.g., `us-gaap:BasisOfPresentationAndSignificantAccountingPoliciesTextBlock`, `us-gaap:RevenueRecognitionPolicyTextBlock`, `us-gaap:IncomeTaxDisclosureTextBlock`) ranging from `2,000` to `7,800+` characters.
- Although much of their prose appeared in narrative `content_blocks`, `ixbrl_chunker.py` previously dropped these `133` `fact_id`s from `ixbrl_fact_group` chunks, breaking direct traceability from `fact_id` / `concept_name` / `context_ref` to chunks.

### 1.2 The 36 Oversized Financial Table Records (`35` Unique Tables)
Root-cause audit revealed three distinct patterns:
1. **Part-Suffix Budget Miss (`18` records):** `table_chunker.py` grouped rows against `420` tokens without reserving headroom for the `" (Part X/Y)"` header suffix, pushing chunks slightly over `450` tokens (e.g., `451` tokens).
2. **Wide Multi-Column Financial Tables (`8` records, `15–35` columns):** Genuine subsidiary/segment/AOC-1 tables (e.g., `reliance-ar-fy2026_p0107_t000` with `35` columns, `tcs-ar-fy2024_p0232_t000` with `25` columns) where a single row exceeded `450` tokens.
3. **Header-Only Narrative Boxes & Long-Cell Narrative Tables (`10` records, `2–4` columns):** `pdfplumber` boxes with `row_count=0` and `2,199–4,102` chars in headers, or BRSR/Board's Report Q&A tables with `1,412–3,366` chars in a single cell.

---

## 2. Remediations Implemented

1. **Sentence-Aligned Splitting for Oversized `ix:nonNumeric` Facts ([ixbrl_chunker.py](../backend/app/chunking/ixbrl_chunker.py)):**
   - Splits oversized `ix:nonNumeric` `TextBlock`s at sentence boundaries (`<= 350` tokens per part) while preserving `fact_id`, `concept_name`, `context_ref`, `period`, `dimensions`, `html_anchor`, `sec_accession_number`, and `reporting_basis` in every sub-part (`fact_part` / `fact_total_parts`).
2. **Three-Tier Table Fallback ([table_chunker.py](../backend/app/chunking/table_chunker.py)):**
   - **Budget Reserve:** Reserves `15` tokens for `" (Part X/Y)"` during row-group splitting.
   - **Fallback 1 — Column-Group Splitting:** Splits wide multi-column rows into column groups while repeating column `0` (row label / entity name), table metadata, and matching column headers on every chunk.
   - **Fallback 2 — Cell Sentence Serialization:** Splits header-only narrative boxes and ultra-long narrative cells at sentence boundaries while repeating `table_id`, row label, truncated column header, currency, period, scope, and `page_number`.

---

## 3. Before / After Chunking Results (`12 / 12` Documents)

| Metric | Before Remediation | After Remediation |
| :--- | :---: | :---: |
| **Total Chunks** | `14,895` | **`15,794`** (`+899`) |
| **Unchunkable iXBRL Facts** | `133` | **`0`** (`133 / 133` recovered) |
| **Unchunkable Table Records** | `36` (`35` unique tables) | **`0`** (`35 / 35` unique tables recovered) |
| **Total Unchunkable Records** | `169` | **`0`** |
| **Oversized Chunks (`> 450` tokens)** | `0` | **`0`** |
| **Missing Citations** | `0` | **`0`** (`100%` complete) |
| **Token Distribution (`min / med / p95 / max`)** | `18 / 289 / 362 / 450` | **`18 / 293 / 361 / 450`** |

---

## 4. Test Results & Immutability Confirmation

- **Full `pytest` Suite:** `PYTHONPATH=. pytest -v backend/tests/` → **`45 passed in 6.11s`** (including `test_oversized_ixbrl_nonnumeric_fact_splitting` and `test_wide_table_column_group_and_long_cell_fallbacks`).
- **Immutability Confirmation:** Phase 3 normalized JSON files (`data/processed/normalized/`) and raw source files (`data/raw/`) remain completely unchanged; no embeddings, PostgreSQL/`pgvector` tables, or RAG components were created.
