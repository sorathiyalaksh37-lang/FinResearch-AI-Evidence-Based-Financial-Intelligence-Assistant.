# Phase 4 – Step 4.4: Embedding Benchmark Dataset Report

**Date:** 2026-12-31  
**Dataset Path:** `data/metadata/embedding_benchmark_queries.jsonl`  
**Source Corpus:** `data/processed/chunks/*.jsonl` (`12` documents, `15,804` validated chunks)

---

## 1. Construction Methodology

- **Zero-Fabrication Ground Truth:** Every `chunk_id` in `embedding_benchmark_queries.jsonl` was queried directly from the `15,804` validated chunks produced in Step 4.3 (`CQ-005`-remediated corpus) and verified against the normalized source metadata (`document_id`, `company_name`, `fiscal_year`, `reporting_basis`, `section_title`, and `chunk_type`).
- **Deterministic IDs & Validation:** Queries use deterministic IDs `Q-001` through `Q-048` and are validated automatically by `validate_ground_truth_queries` and `test_real_benchmark_queries_file_is_valid` before any benchmark run.
- **Graded Relevance:** Each relevant chunk carries a relevance grade (`2` = primary/direct answer evidence; `1` = supporting/contextual evidence) and a short provenance explanation.
- **No Leakage:** Queries were authored from the target financial research use cases without tuning embedding weights or chunk contents on the evaluation set.

---

## 2. Dataset Coverage Summary

- **Total Queries:** `48` (`review_status = "verified"`)
- **Multi-Evidence Queries (`>1` relevant chunk):** `16` (`33.3%`)
- **Multi-Document Queries (`>1` relevant document):** `8` (`16.7%`)

### 2.1 Coverage by Company
| Company | Queries |
| :--- | :---: |
| Apple Inc. (`AAPL`) | `13` |
| Microsoft Corporation (`MSFT`) | `13` |
| Reliance Industries Limited (`RELIANCE`) | `13` |
| Tata Consultancy Services Limited (`TCS`) | `13` |

*(Note: Multi-company comparison queries count toward each participating company.)*

### 2.2 Coverage by Chunk Type (Relevant Chunk References)
| Chunk Type | Relevant Chunk References |
| :--- | :---: |
| `table` | `25` |
| `narrative` | `20` |
| `accounting_note` | `13` |
| `ixbrl_fact_group` | `8` |

### 2.3 Coverage by Query Category (`12` Categories × `4` Queries = `48`)
- `exact_metric`: `4`
- `financial_statement`: `4`
- `revenue_profitability`: `4`
- `risk_disclosure`: `4`
- `accounting_policy`: `4`
- `footnote`: `4`
- `financial_period`: `4`
- `cross_company_comparison`: `4`
- `multi_year_comparison`: `4`
- `reporting_scope`: `4`
- `multi_evidence`: `4`
- `paraphrase_terminology`: `4`

---

## 3. Known Limitations

1. **Sample Size:** `48` queries (`4` per category) provide directional signal across all 12 categories and 4 companies, but per-category confidence intervals are wide; small differences within a single 4-query category should not be over-interpreted.
2. **Primary-Chunk Granularity:** In multi-page financial statements or split tables, ground truth labels the primary target chunk(s) rather than exhaustively annotating every adjacent contextual chunk in the 15,804-chunk corpus.
3. **Unfiltered Dense Evaluation:** Because Step 4.4 evaluates pure semantic retrieval without metadata pre-filtering (`company_name`, `fiscal_year`, `reporting_basis`) or keyword/SQL hybrid matching, queries targeting structured tables or camelCase iXBRL tags test the limits of dense embeddings alone.
