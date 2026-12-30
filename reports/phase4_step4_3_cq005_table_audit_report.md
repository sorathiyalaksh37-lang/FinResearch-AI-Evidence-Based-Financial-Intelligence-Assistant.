# Phase 4 – Step 4.3: CQ-005 Table Integrity Follow-up Audit Report

**Date:** 2026-12-30  
**Scope:** Cell-by-cell reconstruction audit of all `10` tables flagged in `tables_with_missing_cells` (`5` in `tcs-ar-fy2024`, `5` in `tcs-ar-fy2026`) plus the header mismatch in `tcs-ar-fy2024_p0041_t000`.  
**Data Policy:** Original normalized JSONs and chunk JSONL outputs were **not** modified during this audit; genuine defects discovered are reported below with proposed remediations.

---

## 1. Per-Table Cell Reconstruction Results

| `table_id` | Orig Cells | Mapped / Reconstructed | Missing / Truncated | Split Cells | Citations Valid | Final Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `tcs-ar-fy2024_p0041_t000` | 2 | 2 | 0 | 1 | `true` | **WARNING** (header transformation) |
| `tcs-ar-fy2024_p0042_t000` | 4 | 4 | 0 | 1 | `true` | **PASS** |
| `tcs-ar-fy2024_p0051_t000` | 16 | 16 | 0 | 1 | `true` | **PASS** |
| `tcs-ar-fy2024_p0247_t000` | 5 | 4 exact + 1 overlap-expanded | 0 lost (10-tok overlap) | 1 | `true` | **WARNING** (10-token split overlap) |
| `tcs-ar-fy2024_p0323_t000` | 4 | 4 | 0 | 1 | `true` | **PASS** |
| `tcs-ar-fy2026_p0030_t000` | 3 | 2 | **1** (`col 0`, 1,252 chars → 120) | 0 | `true` | **FAIL** (genuine `col 0` truncation) |
| `tcs-ar-fy2026_p0158_t000` | 5 | 4 | **1** (`col 0`, 1,148 chars → 120) | 1 | `true` | **FAIL** (genuine `col 0` truncation) |
| `tcs-ar-fy2026_p0240_t000` | 5 | 4 | **1** (`col 0`, 1,154 chars → 120) | 1 | `true` | **FAIL** (genuine `col 0` truncation) |
| `tcs-ar-fy2026_p0330_t000` | 3 | 2 | **1** (`col 0`, 1,719 chars → 120) | 0 | `true` | **FAIL** (genuine `col 0` truncation) |
| `tcs-ar-fy2026_p0334_t000` | 16 | 16 | 0 | 1 | `true` | **PASS** |

---

## 2. Detailed Findings & Root Causes

### 2.1 Header Mismatch (`tcs-ar-fy2024_p0041_t000`) — **Intentional Structural Transformation (with Minor Metadata Loss)**
- **Original Header:** `['Type of shareholders', 'Login Method']`
- **Generated Chunk Header:** `Row: Individual Shareholders holding securities in dematerialized mode with NSDL | Column: Login Method (Part 1/2)`
- **Classification:** **Intentional structural transformation** by Fallback 2 (`_split_long_cells_in_row`), which converts `col 0 | col 1` headers into `Row: <row_label> | Column: <col_1_header>`. However, because `col 0` (`Type of shareholders`) was omitted from `col_indices`, its header label was not preserved in the chunk.

### 2.2 Genuine Defect Found: `col 0` Truncation in 4 `tcs-ar-fy2026` Tables (**FAIL**)
- **Root Cause:** In [table_chunker.py](../backend/app/chunking/table_chunker.py), `_split_wide_row_by_columns` passed `cols if len(cols) == 1 else [0] + cols` to `_split_long_cells_in_row`. For 2-column tables (`cols = [1]`), column `0` (`c_i = 0`) was never passed to `_split_long_cells_in_row` and only appeared in `Row: {row_label[:120]}`.
- **Impact:** In `tcs-ar-fy2026_p0030_t000` (1,252 chars), `p0158_t000` (1,148 chars), `p0240_t000` (1,154 chars), and `p0330_t000` (1,719 chars), `col 0` exceeded 120 characters and was genuinely truncated (`1,028–1,599` characters lost per cell).

### 2.3 Token-Overlap Expansion (`tcs-ar-fy2024_p0247_t000`, `col 3`) — **WARNING**
- A single 1,084-char cell without sentence punctuation fell back to `_split_long_sentence_by_tokens(..., step=max_body_tokens - 10)`, introducing a 10-token overlap between `Part 1/2` and `Part 2/2` (`1,276` reconstructed chars vs. `1,084` original). Zero content was lost, though strict byte-for-byte table cell reconstruction requires zero overlap (`step=max_body_tokens`).

---

## 3. Proposed Remediation (Awaiting Approval Before Editing Chunker)

1. Always include `[0] + cols` (or include `0` when `len(row[0]) > 120`) in `_split_wide_row_by_columns` → `_split_long_cells_in_row` so long `col 0` cells are never truncated to 120 characters and `col 0` headers are preserved.
2. Add an `overlap_tokens: int = 10` parameter to `_split_long_sentence_by_tokens` and pass `overlap_tokens=0` for table cells so split table cells reconstruct cleanly without duplicated boundary tokens.

---

## 4. Regression Tests Added

Added `test_split_cell_reconstruction_and_header_mismatch_detection` to [test_chunk_validation.py](../backend/tests/unit/test_chunk_validation.py) verifying strict `1..N` part ordering, exact split-cell text reconstruction, and header-mismatch flagging.  
**Full `pytest` Result:** `PYTHONPATH=. pytest -v backend/tests/` → **`50 passed in 8.80s`**.

---

## 5. Remediation Outcome (2026-12-30)

All defects identified above have been resolved and verified in [phase4_step4_3_cq005_remediation_report.md](phase4_step4_3_cq005_remediation_report.md):
- `10 / 10` previously flagged tables now **PASS** with `0` missing cells, `0` missing headers, and `0`-token table-cell overlap.
- Targeted regeneration updated only `tcs-ar-fy2024.jsonl` (`1,402` chunks) and `tcs-ar-fy2026.jsonl` (`1,464` chunks), leaving all 10 other chunk files byte-identical (`15,804` total chunks, `51/51` `pytest` tests passing).
