# Phase 3 – Step 3.3: HTML/iXBRL Parser Quality Validation & Test Hardening Report

**Date:** 2026-12-29  
**Scope:** Quality audit of Pipeline B (`HTML_IXBRL` via `lxml` + `BeautifulSoup` + `ixbrl_extractor.py`), numeric/context/unit/dimension/continuation verification across all 6 SEC Form 10-K filings, and full regression testing across all 12 normalized documents.

---

## 1. Test Coverage Matrix

| Requirement | Test Function(s) | Status |
| :--- | :--- | :---: |
| HTML loading, SHA-256 & company/accession checks | `test_html_ixbrl_parsing_facts_contexts_tables_and_citations`, `test_invalid_and_malformed_html_handling` | **PASS** |
| HTML heading, paragraph & `rowspan`/`colspan` table extraction | `test_html_ixbrl_parsing_facts_contexts_tables_and_citations` | **PASS** |
| HTML anchor preservation & deterministic fallback | `test_html_ixbrl_parsing_facts_contexts_tables_and_citations` | **PASS** |
| Numeric (`ix:nonFraction`), non-numeric (`ix:nonNumeric`), `ix:fraction` | `test_html_ixbrl_parsing_facts_contexts_tables_and_citations` | **PASS** |
| `scale`, `sign`, grouping/decimal separators, `ixt:fixed-zero`, nil, unsupported word formats | `test_ixbrl_numeric_transformations` (6 parametrized cases) | **PASS** |
| Instant vs. duration contexts, entity ID, invalid `contextRef` | `test_html_ixbrl_parsing_facts_contexts_tables_and_citations` | **PASS** |
| Simple & compound units (`USD / shares`) | `test_html_ixbrl_parsing_facts_contexts_tables_and_citations`, `test_typed_dimension_compound_unit_and_missing_continuation` | **PASS** |
| Explicit & typed dimensions | `test_html_ixbrl_parsing_facts_contexts_tables_and_citations`, `test_typed_dimension_compound_unit_and_missing_continuation` | **PASS** |
| Continuation (`continuedAt`) & missing continuation warnings | `test_html_ixbrl_parsing_facts_contexts_tables_and_citations`, `test_typed_dimension_compound_unit_and_missing_continuation` | **PASS** |
| Citation validation (`SECTION_AND_HTML_ANCHOR`, `page_number=None`) | `test_html_ixbrl_parsing_facts_contexts_tables_and_citations`, `test_pydantic_citation_validation` | **PASS** |
| Idempotency & atomic `.tmp` + `os.replace` writes | `test_html_pipeline_idempotency_and_atomic_write` | **PASS** |
| Malformed HTML recovery | `test_invalid_and_malformed_html_handling` | **PASS** |
| PDF backward-compatibility regression | `test_existing_pdf_normalized_outputs_still_validate` + 16 PDF tests | **PASS** |

**Full Test Suite Result:** `PYTHONPATH=. pytest -v backend/tests/unit/test_html_ixbrl_parser.py backend/tests/unit/test_pdf_parser.py` → **`27 passed`** (`11` HTML/iXBRL + `16` PDF).

---

## 2. Numeric Transformation Validation

- **Verified transformations across `7,712` `ix:nonFraction` facts:**
  - `ixt:num-dot-decimal` (`6,645` facts): Grouping commas and decimal points parsed accurately; `scale` (`10**scale`) applied once; `sign="-"` and parenthesized values `(x)` mapped to negative (`600` negative numeric facts verified).
  - `ixt:fixed-zero` (`174` dash `—` cells): Previously returned `numeric_value = None`; **fixed** to return `0.0` when `is_nil=False`, while keeping `xsi:nil="true"` as `None`.
  - `ixt-sec:numwordsen` (`28` spelled-out numbers such as `"two"`): Intentionally preserved with `raw_value` and `numeric_value = None` rather than guessing word-to-number conversions.

---

## 3. Context Resolution Statistics

- **Total facts audited:** `9,054` (`4,758` `duration` + `4,296` `instant`).
- **Unresolved / missing `contextRef`:** **`0`** (`100%` resolution rate).
- Every resolved context preserves `entity_identifier`, `period_type`, `period_start`/`period_end` or `instant_date`, distinguishing current-year, prior-year comparative, and point-in-time balance sheet facts.

---

## 4. Unit Resolution Statistics

- **Total `ix:nonFraction` facts:** `7,712` — **all `7,712` (`100%`)** resolved to an explicit `<xbrli:unit>` in `<ix:resources>` (`0` defaulted to USD).
- **Observed unit distribution:**
  - `iso4217:USD`: `6,753`
  - `xbrli:pure`: `405`
  - `xbrli:shares`: `320`
  - `iso4217:USD / xbrli:shares` (compound per-share): `213`
  - `iso4217:EUR`: `8`
  - Custom entity/count units (`aapl:Vendor`, `aapl:Subsidiary`, `aapl:Customer`, `msft:Segment`): `13`

---

## 5. Dimension, Continuation, and Citation Validation

- **Dimensions:** `4,298` facts carry explicit segment/axis dimensions attached via their `contextRef`, keeping segment/product/geographic breakdowns separate from consolidated totals. Typed dimensions (`xbrldi:typedMember`) are also supported and verified via unit test.
- **Continuations:** `continuedAt` chains resolve in order with cycle protection; missing continuation targets now emit an explicit extraction warning (verified via unit test; `0` missing in the 6 SEC filings).
- **Citations & Anchors:** `100%` of `6,075` content blocks and `9,054` iXBRL facts use `SECTION_AND_HTML_ANCHOR`, `page_number = null`, and exact `sec_accession_number`.

---

## 6. Output Integrity & Idempotency Results

- **12 / 12 Normalized JSONs Validated:** All 6 PDFs and all 6 HTML/iXBRL outputs under `data/processed/normalized/` passed `NormalizedDocument` Pydantic validation, matched registry `document_id` and `source_sha256`, and had zero cross-document leakage.
- **Idempotency Re-run:** `python3 -m backend.app.ingestion.html_pipeline` returned `SKIPPED_IDEMPOTENT` for all 6 SEC filings after `--force` reprocessing.

---

## 7. Defects Identified & Fixed

1. **`ixt:fixed-zero` Numeric Handling:** Updated `_parse_numeric_value` in [ixbrl_extractor.py](../backend/app/ingestion/ixbrl_extractor.py) to return `0.0` for `ixt:fixed-zero` when `is_nil=False` (affecting `174` zero-dash cells across the 6 SEC filings).
2. **Missing `continuedAt` Warning:** Added explicit warning tracking when a `continuedAt` target ID is absent from `ix:continuation` definitions.

---

## 8. Remaining Limitations & Final Recommendation

- **Known Limitations:** `ixt-sec:numwordsen` (`28` spelled-out narrative numbers) leaves `numeric_value = None` with `raw_value` preserved; `ixbrl_facts` store `section_title = "iXBRL Inline Fact"` rather than inheriting the enclosing Item heading.
- **Final Recommendation:** **APPROVED / READY FOR PHASE 4 (Chunking, Embeddings & SQL Ingestion).** Both Pipeline A (PDF) and Pipeline B (HTML/iXBRL) are validated, idempotent, and citation-preserving across all 12 filings.
