# Phase 4 – Step 4.3: CQ-005 Final Remediation Report

**Date:** 2026-12-30  
**Scope:** Minimal remediation for `col 0` truncation (`4` tables), `1`-column oversized row omission (`tcs-ar-fy2026_p0330_t000`), `10`-token table-cell overlap (`tcs-ar-fy2024_p0247_t000`), and `col 0` header preservation (`tcs-ar-fy2024_p0041_t000`).

---

## 1. Root Causes & Code Changes

1. **`col 0` Truncation & Header Loss ([table_chunker.py](../backend/app/chunking/table_chunker.py)):**
   - `_split_wide_row_by_columns` previously passed `cols if len(cols) == 1 else [0] + cols` to `_split_long_cells_in_row`, omitting `col 0` on 2-column rows (`cols = [1]`) and leaving only `Row: {row_label[:120]}`.
   - Additionally, `for c_i in range(1, len(row))` produced an empty `col_groups` list for `1`-column tables (`len(row) == 1`, e.g., `tcs-ar-fy2026_p0330_t000`).
   - **Fix:** Added `if len(row) <= 1: return _split_long_cells_in_row(..., [0], ...)` and tracked `emitted_col0` across `col_groups` so `[0] + cols` is passed on the first Fallback 2 split; updated `_split_long_cells_in_row` to include `{row_hdr}: {row_label[:120]} | Column: {col_hdr}` so original `col 0` headers (e.g., `Type of shareholders`) are retained alongside `Login Method`.
2. **Table-Cell Token Overlap ([narrative_chunker.py](../backend/app/chunking/narrative_chunker.py) & [table_chunker.py](../backend/app/chunking/table_chunker.py)):**
   - Added `overlap_tokens: int = 10` to `_split_long_sentence_by_tokens`. When `overlap_tokens == 0`, splits on word boundaries up to `max_body_tokens`, preserving original casing and hyphenated fiscal years without duplicated boundary tokens. Callers in `narrative_chunker.py` and `ixbrl_chunker.py` retain `overlap_tokens=10`; `table_chunker.py` passes `overlap_tokens=0`.
3. **Validator Alignment ([coverage_validator.py](../backend/app/chunking/validation/coverage_validator.py)):**
   - Updated `validate_document_coverage` to reconstruct `cell_sentence_split` chunks by `(col_index, table_part)` before verifying cell coverage.

---

## 2. Targeted Regeneration & Byte-Identity Verification

Only the two affected documents were regenerated (`--document-id tcs-ar-fy2024 --document-id tcs-ar-fy2026 --force`):
- `tcs-ar-fy2024.jsonl`: `1,398` → **`1,402`** chunks (`+4` chunks for recovered `col 0` cells)
- `tcs-ar-fy2026.jsonl`: `1,458` → **`1,464`** chunks (`+6` chunks for recovered `col 0` cells + 1-column row)
- **All 10 other chunk JSONL files** (`aapl-10k-fy2024..2026`, `msft-10k-fy2024..2026`, `reliance-ar-fy2024..2026`, `tcs-ar-fy2025`): verified **byte-for-byte identical** via SHA-256.
- **Total Chunks Across 12 Documents:** `15,794` → **`15,804`** (`+10`).

---

## 3. Updated Results for All 10 CQ-005 Flagged Tables

| `table_id` | Before Status | After Status (`miss_cells` / `miss_hdr`) |
| :--- | :---: | :---: |
| `tcs-ar-fy2024_p0041_t000` | WARNING (header mismatch) | **PASS** (`0` missing cells, `0` missing headers) |
| `tcs-ar-fy2024_p0042_t000` | PASS | **PASS** (`0` missing cells) |
| `tcs-ar-fy2024_p0051_t000` | PASS | **PASS** (`0` missing cells) |
| `tcs-ar-fy2024_p0247_t000` | WARNING (10-tok overlap) | **PASS** (`0` missing cells, `0`-token overlap) |
| `tcs-ar-fy2024_p0323_t000` | PASS | **PASS** (`0` missing cells) |
| `tcs-ar-fy2026_p0030_t000` | FAIL (`col 0` truncated) | **PASS** (`0` missing cells, full 1,252 chars preserved) |
| `tcs-ar-fy2026_p0158_t000` | FAIL (`col 0` truncated) | **PASS** (`0` missing cells, full 1,148 chars preserved) |
| `tcs-ar-fy2026_p0240_t000` | FAIL (`col 0` truncated) | **PASS** (`0` missing cells, full 1,154 chars preserved) |
| `tcs-ar-fy2026_p0330_t000` | FAIL (`col 0` truncated) | **PASS** (`0` missing cells, full 1,719 chars preserved) |
| `tcs-ar-fy2026_p0334_t000` | PASS | **PASS** (`0` missing cells) |

---

## 4. Full Verification Results

- **Full `pytest` Suite:** `PYTHONPATH=. pytest -v backend/tests/` → **`51 passed in 7.65s`** (`0` failures).
- **Full Step 4.3 Validation (`12` docs, `15,804` chunks):**
  - `tok_mismatch = 0`, `miss_blk = 0`, `miss_tbl = 0`, `miss_cells = 0`, `miss_hdr = 0`, `miss_ix = 0`, `inv_cit = 0`, `unver_anch = 0`, `meta_err = 0`.
  - Global token distribution: `min = 18`, `median = 293.0`, `mean = 251.4`, `p95 = 361`, `p99 = 405`, `max = 450`.
- **Immutability Confirmed:** Original normalized JSONs (`data/processed/normalized/`) and raw files (`data/raw/`) remain unmodified.
