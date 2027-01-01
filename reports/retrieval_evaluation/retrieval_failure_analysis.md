# Phase 5 Step 5.7 – Retrieval Failure Analysis

## 1. Overview

This analysis examines failure modes across all 48 verified queries (`Q-001`–`Q-048`, SHA-256 `da50c81813637f233762b38d19fc425251c0ce6d963c4dd184114ad3e3a239fb`) evaluated against the 15,804 production chunks in PostgreSQL (`finresearch`).

## 2. Failure Mode 1: FTS Zero-Hit Queries (`27 / 48` Queries)

- **Observed metric:** `FTS_ONLY` achieved `Recall@5 = 0.0625`, `Recall@10 = 0.1250`, `Recall@25 = 0.1806`, `MRR = 0.0467`, and returned **0 hits on 27 of 48 queries** (`56.25%`), including `Q-001`, `Q-013`, `Q-014`, `Q-015`, `Q-017`, `Q-019`, `Q-021`, `Q-022`, `Q-023`, `Q-024`, etc.
- **Root cause:** `search_fts()` passes `_build_fts_query()` output to PostgreSQL `websearch_to_tsquery('english', ...)`, which joins all space-separated tokens with logical `AND`. If any single content word in the query (e.g., `"percentage"`, `"disclosures"`, `"consolidated"`) is absent or differently phrased in the target chunk, the entire `AND` query returns zero rows.
- **Category impact:** `accounting_note` queries (`n=12`) had `0.0000` across all `FTS_ONLY` metrics because descriptive note queries rarely match every query keyword verbatim in a single short note chunk.

## 3. Failure Mode 2: Dense-Only Weakness on Tables and iXBRL Facts

- **Observed metric (`DENSE_ONLY`):**
  - `table` (`n=17`): `Recall@5 = 0.0000`, `Recall@10 = 0.0000`, `Recall@25 = 0.0588`, `MRR = 0.0042`
  - `ixbrl_fact_group` (`n=7`): `Recall@5 = 0.0714`, `Recall@10 = 0.0714`, `Recall@25 = 0.2143`, `MRR = 0.1548`
  - `narrative` (`n=14`): `Recall@5 = 0.6429`, `Recall@10 = 0.7500`, `Recall@25 = 0.8214`, `MRR = 0.6310`
  - `accounting_note` (`n=12`): `Recall@5 = 0.7917`, `Recall@10 = 0.8750`, `Recall@25 = 0.8750`, `MRR = 0.6521`
- **Root cause:** Dense semantic embeddings (`BAAI/bge-base-en-v1.5`) capture prose semantics well (`narrative` and `accounting_note`), but struggle to distinguish pipe-delimited table rows and structured iXBRL tag/context blocks across fiscal years when queries ask for specific numeric line items.
- **Hybrid mitigation:** Adding FTS via RRF (`DENSE_FTS_RRF`, `k=20`) lifted `table` `Recall@25` from `0.0588` to `0.2941` and `ixbrl_fact_group` `Recall@10` from `0.0714` to `0.2143`, while `SQL_FINANCIAL_METRICS` achieved `1.0000` (`15/15`) accuracy on structured metric queries.

## 4. Failure Mode 3: Cross-Encoder Reranker Demotion (`22 / 48` Queries Dropped in MRR)

- **Observed metric (`DENSE_FTS_RRF_RERANK` vs `DENSE_FTS_RRF`):**
  - Overall `Recall@5`: `0.3646 -> 0.2500` (`-0.1146`)
  - Overall `Recall@10`: `0.4375 -> 0.3021` (`-0.1354`)
  - Overall `MRR`: `0.3365 -> 0.1684` (`-0.1681`)
  - Overall `nDCG@10`: `0.3309 -> 0.1959` (`-0.1350`)
  - `accounting_note` `MRR` dropped sharply from `0.6521` to `0.1521` (`Recall@5`: `0.7917 -> 0.2083`).
  - `22 / 48` queries experienced an MRR drop after reranking (`Q-005`, `Q-006`, `Q-010`, `Q-013`, `Q-014`, `Q-016`, `Q-019`, `Q-020`, `Q-021`, `Q-022`, `Q-023`, `Q-024`, `Q-025`, `Q-028`, `Q-035`, `Q-040`, `Q-041`, `Q-043`, `Q-044`, `Q-046`, `Q-047`, `Q-048`).
- **Root causes:**
  1. **Domain mismatch on structured/short chunks:** `BAAI/bge-reranker-base` (general-domain XLM-RoBERTa) assigns lower relevance logits to concise accounting note headings, iXBRL fact groups, and pipe-delimited tables than to verbose narrative paragraphs.
  2. **Output cutoff truncation (`final_top_k=8`):** Returning only 8 candidates caps `Recall@10` and `Recall@25` at 8 items, preventing any item ranked 9–25 from contributing to `Recall@10` or `Recall@25`.
  3. **Latency overhead:** Reranking added `863.183 ms` mean (`932.057 ms` median) per query on `mps`, increasing end-to-end latency from `44.925 ms` (`DENSE_FTS_RRF`) to `908.109 ms`.

## 5. Remaining RRF Misses at Cutoff 25 (`18 / 48` Queries)

- **Queries with `Recall@25 = 0.0` under `DENSE_FTS_RRF`:** `Q-001`, `Q-002`, `Q-003`, `Q-007`, `Q-008`, `Q-011`, `Q-012`, `Q-017`, `Q-029`, `Q-031`, `Q-032`, `Q-033`, `Q-034`, `Q-036`, `Q-037`, `Q-038`, `Q-039`, `Q-045`.
- **Primary composition:** Predominantly `table` and `ixbrl_fact_group` queries (e.g., TCS and Reliance PDF tables with repeated multi-year headers or split table parts), which are best served by the deterministic `SQL_FINANCIAL_METRICS` path (`15/15` = `1.0` accuracy) for numeric financial metrics.
