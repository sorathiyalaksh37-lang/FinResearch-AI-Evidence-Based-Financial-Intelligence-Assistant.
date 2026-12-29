# Common Normalized Document Schema

This document defines the unified JSON/Pydantic schema emitted by both **Pipeline A (PDF)** and **Pipeline B (HTML/iXBRL)**. By normalizing both formats into this single contract, downstream chunking, SQL ingestion, and embedding pipelines operate uniformly without losing format-specific citations.

---

## 1. Top-Level `NormalizedDocument` Schema

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `document_id` | `string` | Yes | Canonical ID from `financial_document_registry.csv` (e.g., `aapl-10k-fy2025`, `reliance-ar-fy2025`) |
| `company_name` | `string` | Yes | Official company name |
| `ticker_symbol` | `string` | Yes | Exchange ticker (`AAPL`, `MSFT`, `RELIANCE`, `TCS`) |
| `fiscal_year` | `string` | Yes | Fiscal year label (`FY2024`, `FY2025`, `FY2026`) |
| `source_format` | `enum` | Yes | `PDF` or `HTML_IXBRL` |
| `extraction_status` | `enum` | Yes | `COMPLETED`, `COMPLETED_WITH_WARNINGS`, or `FAILED` |
| `metadata` | `DocumentMetadata` | Yes | Country, industry, currency, accounting standard, reporting basis, period dates, `source_url`, `source_sha256`, `sec_accession_number`, `page_count`, `publication_date` |
| `content_blocks` | `list[ContentBlock]` | Yes | Ordered list of extracted narrative text blocks and structured tables |
| `ixbrl_facts` | `list[IXBRLFact]` | Optional | Extracted structured iXBRL facts (`[]` for PDFs) |
| `extraction_warnings` | `list[string]` | Yes | Non-fatal warnings encountered during parsing |

---

## 2. `ContentBlock` & `SourceReference` Schema

Each item in `content_blocks` represents either a narrative passage (`content_type = "text_block"`) or a financial table (`content_type = "table"`):

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `block_id` | `string` | Yes | Deterministic ID (e.g., `reliance-ar-fy2025_p042_b003`) |
| `content_type` | `enum` | Yes | `text_block` or `table` |
| `section_title` | `string` | Yes | Enclosing section heading (e.g., `Item 1A. Risk Factors`, `Consolidated Balance Sheet`) |
| `section_hierarchy` | `list[string]` | Yes | Breadcrumb path of headings |
| `statement_scope` | `enum` | Yes | `CONSOLIDATED`, `STANDALONE`, or `GENERAL` |
| `text` | `string` | Yes | Extracted text (or linearized readable summary for tables) |
| `table_data` | `TableData \| null` | Conditional | Present when `content_type == "table"`: `{headers: list[list[str]], rows: list[list[str]], row_count: int, col_count: int}` |
| `source_reference` | `SourceReference` | Yes | Format-specific citation object |

### `SourceReference` Object
- `citation_reference_type`: `PAGE_NUMBER` (PDF) or `SECTION_AND_HTML_ANCHOR` (HTML/iXBRL)
- `page_number`: `int | null` (Required for `PDF`; `null` for `HTML_IXBRL`)
- `html_anchor`: `string | null` (Required for `HTML_IXBRL`; `null` for `PDF`)
- `sec_accession_number`: `string | null`

---

## 3. `IXBRLFact` Schema (Pipeline B Only)

| Field | Type | Description |
| :--- | :--- | :--- |
| `fact_id` | `string` | Deterministic fact identifier |
| `concept_name` | `string` | XBRL tag (e.g., `us-gaap:Revenues`) |
| `value` | `string` | Raw displayed value (and normalized numeric value if numeric) |
| `unit` | `string \| null` | Resolved unit (e.g., `USD`) |
| `scale` | `int \| null` | Power-of-10 scale factor (e.g., `6` = millions) |
| `period_start` / `period_end` / `instant_date` | `string \| null` | Resolved ISO dates from `contextRef` |
| `dimensions` | `dict[string, string]` | Segment/axis dimensions from `contextRef` |
| `context_ref` | `string` | Original `contextRef` ID |
| `source_reference` | `SourceReference` | `SECTION_AND_HTML_ANCHOR` pointing to the fact's location |

---

## 4. Example Normalized Payloads

### PDF Example (`reliance-ar-fy2025`)
```json
{
  "block_id": "reliance-ar-fy2025_p088_t001",
  "content_type": "table",
  "section_title": "Consolidated Statement of Profit and Loss",
  "section_hierarchy": ["Financial Statements", "Consolidated Financial Statements", "Statement of Profit and Loss"],
  "statement_scope": "CONSOLIDATED",
  "text": "Consolidated Statement of Profit and Loss for FY2024-25 (in INR Crore)...",
  "table_data": {
    "headers": [["Particulars", "FY2024-25", "FY2023-24"]],
    "rows": [["Revenue from Operations", "...", "..."]],
    "row_count": 25,
    "col_count": 3
  },
  "source_reference": {
    "citation_reference_type": "PAGE_NUMBER",
    "page_number": 88,
    "html_anchor": null,
    "sec_accession_number": null
  }
}
```

### HTML/iXBRL Example (`aapl-10k-fy2025`)
```json
{
  "block_id": "aapl-10k-fy2025_b0142",
  "content_type": "text_block",
  "section_title": "Item 7. Management's Discussion and Analysis",
  "section_hierarchy": ["Part II", "Item 7. Management's Discussion and Analysis"],
  "statement_scope": "CONSOLIDATED",
  "text": "Total net sales increased during 2025 compared to 2024...",
  "table_data": null,
  "source_reference": {
    "citation_reference_type": "SECTION_AND_HTML_ANCHOR",
    "page_number": null,
    "html_anchor": "#f10k_item7_mda",
    "sec_accession_number": "0000320193-25-000079"
  }
}
```
