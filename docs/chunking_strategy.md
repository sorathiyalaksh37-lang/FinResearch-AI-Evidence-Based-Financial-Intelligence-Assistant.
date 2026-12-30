# Financial-Aware Chunking Strategy

This document details the four specialized chunking strategies and the token-budget parameters for **FinResearch AI**, calibrated for `BAAI/bge-base-en-v1.5` (`512` max input tokens) and `BAAI/bge-reranker-base` (`512` max combined query+chunk tokens).

---

## 1. Token Budget & Size Recommendations

| Parameter | Recommended Value | Reasoning |
| :--- | :--- | :--- |
| **Target Chunk Size** | `300 – 380` tokens | Balances multi-sentence financial context with high embedding precision, while leaving `~130–210` tokens of typical headroom for queries inside `bge-reranker-base`'s `512`-token combined limit. |
| **Hard Maximum Chunk Size (Chunking/Embedding)** | `450` tokens | Chunking/embedding-stage ceiling that guarantees zero silent truncation by `BAAI/bge-base-en-v1.5` (`512` max tokens) even with prepended section/company/period headers. |
| **Reranker Input Budget** | `max_document_tokens = 512 - query_tokens - special_token_overhead` | `450` tokens is **not** an unconditional reranker limit; at query time, the reranker must tokenize the actual `(query, document)` pair and enforce `max_document_tokens` so long queries do not silently truncate relevant document content. |
| **Minimum Useful Chunk Size** | `40` tokens (narrative) | Prevents noisy `9–15` word fragments from dominating top-k retrieval; smaller blocks are merged within the same section/scope or retained only if they are standalone tables/notes. |
| **Narrative Overlap** | `50` tokens (~15%, sentence-aligned) | Preserves continuity across split paragraphs without inflating index size or duplicating entire tables. |
| **Table Chunking Limit** | `<= 420` tokens per row-group (`8–12` rows) | Keeps every table sub-chunk within token limits while repeating table caption, column headers, currency, and reporting scope on each split. |
| **iXBRL Fact Grouping** | `1` context group per chunk (`<= 12` facts / `<= 350` tokens) | Groups facts only when they share `(context_ref, dimensions, statement_scope)`, never mixing consolidated and segment facts. |

---

## 2. The Four Chunking Strategies

### Strategy A: Narrative Text Chunking (`chunk_type = "narrative"`)
- **Targets:** MD&A, Business Overview, Risk Factors, Financial Performance, Accounting Policies.
- **Logic:**
  1. Accumulate consecutive `TEXT_BLOCK`s sharing the same `(section_title, statement_scope)` up to `300–380` tokens.
  2. Prefix each chunk with a lightweight context header: `[Company | Fiscal Year | Scope | Section Title]`.
  3. Flush chunk at section boundaries, scope changes, or when adding the next block would exceed `450` tokens.
  4. If a single block exceeds `450` tokens (observed up to `534` words in SEC 10-Ks), split at sentence boundaries with `50`-token sentence overlap.

### Strategy B: Financial Table Chunking (`chunk_type = "table"`)
- **Targets:** All `content_type == "table"` blocks (Income Statement, Balance Sheet, Cash Flows, Segment Tables).
- **Logic:**
  1. Keep small/medium tables (`<= 420` tokens) intact as a single chunk.
  2. For large tables (`> 420` tokens, e.g., `45–48` row statements), split into row-groups of `8–12` rows.
  3. Repeat on **every** table chunk: `table_id`, `caption`/`section_title`, full column `headers`, `reporting_currency`, `reporting_period`, `statement_scope`, and source citation (`page_number` or `html_anchor`).
  4. Never apply narrative token-overlap to tables (which would corrupt row alignment).

### Strategy C: iXBRL Fact Chunking (`chunk_type = "ixbrl_fact_group"`)
- **Targets:** `ixbrl_facts` from SEC Form 10-K filings.
- **Logic:**
  1. Partition facts strictly by `(context_ref, statement_scope)` so `duration` vs. `instant`, current vs. comparative periods, and consolidated vs. segment `dimensions` are **never** mixed.
  2. Render each fact deterministically with `concept_name`, `raw_value`, `numeric_value`, `unit_measure`, `scale`, `sign`, `is_nil`, `period_start`/`period_end` or `instant_date`, `entity_identifier`, `dimensions`, `sec_accession_number`, and `html_anchor`.
  3. If a single `context_ref` has `> 12` facts (or `> 350` tokens), split into sub-groups preserving the shared context header on each chunk.

### Strategy D: Accounting Note Chunking (`chunk_type = "accounting_note"`)
- **Targets:** Notes to Consolidated/Standalone Financial Statements (e.g., `Note 14: Revenue`, `Note 8: Leases`).
- **Logic:**
  1. Detect Note boundaries (`Note \d+`, `Item 8` sub-notes) and preserve `note_number` and `note_heading` in `section_hierarchy`.
  2. Keep short notes + their small inline tables together if total tokens `<= 420` and `statement_scope` matches.
  3. For long notes, chunk narrative subsections using Strategy A (`300–380` tokens, `50`-token overlap) and keep large note tables as linked Strategy B chunks sharing `section_hierarchy` and `table_id` cross-references.
