# Chunk Quality Validation Plan

This document defines automated quality gates and measurable metrics to validate generated chunks before embedding or SQL ingestion (`NFR-007`, `NFR-009`, `NFR-011`).

---

## 1. Automated Validation Checks

| Check ID | Defect Targeted | Validation Rule | Action on Failure |
| :--- | :--- | :--- | :--- |
| `CQ-001` | **Empty Chunks** | `len(content.strip()) > 0` and `token_count >= 1` | Reject chunk (`FAIL`). |
| `CQ-002` | **Oversized Chunks** | `token_count <= 450` (chunking/embedding-stage hard cap below `512`-token `bge-base-en-v1.5` limit; reranker stage separately enforces `max_document_tokens = 512 - query_tokens - special_token_overhead`) | Reject / require split (`FAIL`). |
| `CQ-003` | **Duplicate Chunk IDs** | `len(chunk_ids) == len(set(chunk_ids))` per document | Reject (`FAIL`). |
| `CQ-004` | **Missing Headings** | `section_title` is non-empty and `len(section_hierarchy) >= 1` | Flag `WARNING`. |
| `CQ-005` | **Missing Table Headers** | Every `table` chunk `content` includes non-empty header row(s) and `table_id` | Reject (`FAIL`). |
| `CQ-006` | **Missing Units / Periods** | Every `table` and `ixbrl_fact_group` chunk has non-empty `reporting_currency` and `reporting_period` | Reject (`FAIL`). |
| `CQ-007` | **Missing Citations** | `PDF` chunks have `1 <= page_number <= page_count`; `HTML_IXBRL` chunks have `html_anchor`, `sec_accession_number`, and `page_number is None` | Reject (`FAIL`). |
| `CQ-008` | **Mixed Reporting Bases** | No chunk merges `CONSOLIDATED` and `STANDALONE` blocks; `reporting_basis` is a single enum value | Reject (`FAIL`). |
| `CQ-009` | **Incorrect Fiscal Year** | Chunk `fiscal_year` and `reporting_period` match `financial_document_registry.csv` | Reject (`FAIL`). |
| `CQ-010` | **Lost iXBRL Context/Dims** | Every `ixbrl_fact_group` preserves `context_ref`, `period_type`, `ixbrl_fact_ids`, and `dimensions` (no mixing of consolidated & segment facts) | Reject (`FAIL`). |

---

## 2. Measurable Quality Metrics (Proposed Benchmarks)

- **Hard-Gate Pass Rate:** `100%` of persisted chunks must pass `CQ-001`–`CQ-003` and `CQ-005`–`CQ-010`.
- **Oversized Rate:** `0%` chunks `> 450` tokens.
- **Undersized Narrative Rate:** `< 5%` of `narrative` chunks `< 40` tokens (typically isolated section titles/closing lines).
- **Citation Completeness:** `100%` of chunks traceable to an exact PDF `page_number` or HTML `html_anchor` + `sec_accession_number`.
