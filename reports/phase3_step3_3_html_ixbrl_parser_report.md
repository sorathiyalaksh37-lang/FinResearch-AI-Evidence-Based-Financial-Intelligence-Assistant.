# Phase 3 – Step 3.3: HTML/iXBRL Parser Implementation Report

**Date:** 2026-12-29  
**Pipeline:** Pipeline B (`HTML_IXBRL` via `lxml` + `BeautifulSoup` + custom iXBRL extractor + `Pydantic`)  
**Documents Processed:** 6 / 6 SEC Form 10-K filings (`Apple Inc.` & `Microsoft Corporation`, `FY2024–FY2026`)

---

## 1. Files Created and Modified

**Created:**
- [backend/app/ingestion/html_validator.py](../backend/app/ingestion/html_validator.py) — Pre-flight existence, SHA-256, HTML structure, company, and SEC accession validator
- [backend/app/ingestion/ixbrl_extractor.py](../backend/app/ingestion/ixbrl_extractor.py) — Context (`xbrli:context`), unit (`xbrli:unit`), dimension, continuation (`continuedAt`), nil, scale/sign, and inline fact (`ix:nonFraction`, `ix:nonNumeric`, `ix:fraction`) extractor
- [backend/app/ingestion/html_ixbrl_parser.py](../backend/app/ingestion/html_ixbrl_parser.py) — `lxml` + `BeautifulSoup` parser extracting headings, paragraphs, `rowspan`/`colspan` tables, and `SECTION_AND_HTML_ANCHOR` citations
- [backend/app/ingestion/html_pipeline.py](../backend/app/ingestion/html_pipeline.py) — Registry-driven orchestrator with SHA-256 idempotency, `--force`, and atomic `.tmp` + `os.replace` writes
- [backend/tests/unit/test_html_ixbrl_parser.py](../backend/tests/unit/test_html_ixbrl_parser.py) — Unit and backward-compatibility regression tests
- `data/processed/normalized/{aapl,msft}-10k-fy202*.json` — 6 validated normalized JSON outputs

**Modified:**
- [backend/app/schemas/normalized_document.py](../backend/app/schemas/normalized_document.py) — Added backward-compatible `caption` field on `TableData` and `IXBRLFact` model
- [backend/requirements.txt](../backend/requirements.txt) — Added `beautifulsoup4>=4.12.0` and `lxml>=5.0.0`
- [README.md](../README.md) — Updated status to Phase 3, Step 3.3 and linked this report

---

## 2. Six Filing Processing Results

| `document_id` | Status | Text Blocks | Tables | Total Blocks | iXBRL Facts | Output Size (KB) | Warnings |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `aapl-10k-fy2024` | `COMPLETED` | 654 | 55 | 709 | 1,127 | 2,038 | 0 |
| `aapl-10k-fy2025` | `COMPLETED` | 644 | 54 | 698 | 1,131 | 2,056 | 0 |
| `aapl-10k-fy2026` | `COMPLETED` | 668 | 60 | 728 | 1,242 | 2,225 | 0 |
| `msft-10k-fy2024` | `COMPLETED` | 1,310 | 92 | 1,402 | 1,856 | 3,568 | 0 |
| `msft-10k-fy2025` | `COMPLETED` | 1,187 | 85 | 1,272 | 1,829 | 3,414 | 0 |
| `msft-10k-fy2026` | `COMPLETED` | 1,178 | 88 | 1,266 | 1,869 | 3,478 | 0 |
| **Total** | **6 / 6** | **5,641** | **434** | **6,075** | **9,054** | **16,779** | **0** |

---

## 3. iXBRL Fact, Context, and Unit Resolution Statistics

| `document_id` | `ix:nonFraction` | `ix:nonNumeric` | `duration` Contexts | `instant` Contexts | Facts with Resolved Unit | Facts with Segment/Axis Dimensions |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `aapl-10k-fy2024` | 963 | 164 | 592 | 535 | 963 | 471 |
| `aapl-10k-fy2025` | 969 | 162 | 622 | 509 | 969 | 460 |
| `aapl-10k-fy2026` | 1,068 | 174 | 702 | 540 | 1,068 | 513 |
| `msft-10k-fy2024` | 1,578 | 278 | 935 | 921 | 1,578 | 951 |
| `msft-10k-fy2025` | 1,551 | 278 | 937 | 892 | 1,551 | 937 |
| `msft-10k-fy2026` | 1,583 | 286 | 970 | 899 | 1,583 | 966 |
| **Total** | **7,712** | **1,342** | **4,758** | **4,296** | **7,712** | **4,298** |

---

## 4. Citation and Anchor Statistics

All 6,075 content blocks and 9,054 iXBRL facts carry `citation_reference_type = SECTION_AND_HTML_ANCHOR`, `page_number = null`, and `sec_accession_number` matching the registry:

| `document_id` | Explicit HTML `id=` Anchors | Deterministic Fallback (`#dom_block_*`) |
| :--- | :---: | :---: |
| `aapl-10k-fy2024` | 152 | 557 |
| `aapl-10k-fy2025` | 157 | 541 |
| `aapl-10k-fy2026` | 172 | 556 |
| `msft-10k-fy2024` | 450 | 952 |
| `msft-10k-fy2025` | 369 | 903 |
| `msft-10k-fy2026` | 368 | 898 |

---

## 5. Warnings, Failures & Idempotency

- **Failures & Warnings:** `0` document failures and `0` extraction warnings across all 6 SEC filings. (Note: BeautifulSoup emitted a harmless `XMLParsedAsHTMLWarning` on XHTML-flavored 10-Ks parsed with `"lxml"` HTML mode.)
- **Idempotency Check:** Re-running `PYTHONPATH=. python3 -m backend.app.ingestion.html_pipeline` immediately returned `SKIPPED_IDEMPOTENT` for all 6 filings.

---

## 6. Test Results (`pytest`)

Command: `PYTHONPATH=. pytest -v backend/tests/unit/test_html_ixbrl_parser.py backend/tests/unit/test_pdf_parser.py`
- **HTML/iXBRL tests:** `4 / 4` passed (including iXBRL facts, `duration`/`instant` contexts, units, `scale`/`sign`, `xsi:nil`, `continuedAt`, `ix:fraction`, `rowspan`/`colspan`, malformed HTML recovery, idempotency, atomic writes, and PDF backward-compatibility regression).
- **Existing PDF tests:** `16 / 16` passed.
- **Combined Result:** **`20 passed in 0.94s`**.

---

## 7. Output File Locations & Known Limitations

- **Outputs:** `data/processed/normalized/{aapl-10k-fy2024,aapl-10k-fy2025,aapl-10k-fy2026,msft-10k-fy2024,msft-10k-fy2025,msft-10k-fy2026}.json`
- **Known Limitations:**
  - Inline `ixbrl_facts` record `section_title = "iXBRL Inline Fact"` rather than inheriting the enclosing Item heading from the BeautifulSoup pass; downstream metric extraction can join facts by `html_anchor` or `concept_name` + `contextRef` period/dimensions.
  - Elements without an explicit `id`/`name` attribute in the SEC HTML use deterministic `#dom_block_<n>` fallback anchors.
