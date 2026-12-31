# Hybrid Retrieval Strategy (Phase 5, Step 5.1)

This document specifies the design of each retrieval component in **FinResearch AI**: dense retrieval, PostgreSQL Full-Text Search (FTS), metadata filtering, Reciprocal Rank Fusion (RRF), cross-encoder reranking, and structured financial metric retrieval.

---

## 1. Dense Semantic Retrieval Strategy

- **Model & Preprocessing:** Reuse `BAAI/bge-base-en-v1.5` (`768` dims, L2-normalized `float32`, CLS pooling) via `CANDIDATE_MODELS["bge-base"]`, prepending `"Represent this sentence for searching relevant passages: "` to queries only.
- **Similarity & Filtering:** Query `chunk_embeddings` JOIN `document_chunks` using `<=>` cosine distance (`1.0 - (ce.embedding <=> %s::vector)`). When metadata filters are active, push `WHERE` predicates into the SQL query; for small filtered subsets, PostgreSQL may use B-tree index scans + exact distance sort, whereas unfiltered searches use `idx_chunk_embeddings_hnsw_cosine` as corpus size scales.
- **Candidate Count & Error Handling:** Retrieve `dense_top_k = 40` candidates. Reject empty/whitespace queries (`VectorSearchError`); if query embedding fails (device/model error), log redacted error and degrade gracefully to FTS-only retrieval rather than crashing.

---

## 2. PostgreSQL Full-Text Search (FTS) Strategy

### 2.1 Why Weighted `tsvector` + CamelCase Normalization
In Step 4.4, dense-only retrieval scored `0.0000` R@10 on `table` chunks and `0.0714` R@10 on `ixbrl_fact_group` chunks. Plain `to_tsvector('english', content)` alone misses camelCase XBRL tags (e.g., `EarningsPerShareDiluted` is indexed as one token) and under-weights section headings.

**Recommended Design (Planned Migration `002_add_fts_search.sql` — DO NOT EXECUTE IN STEP 5.1):**
- Add a stored generated (or trigger-maintained) `tsvector` column `search_tsv` on `document_chunks`:
  - **Weight `A`:** `section_title`, `ticker_symbol`, `fiscal_year`, `reporting_basis`
  - **Weight `B`:** `company_name`, `table_id`, and camelCase-split `ixbrl_fact_ids` / `content` headers
  - **Weight `C`:** `content` (with camelCase boundaries expanded, e.g., `EarningsPerShareDiluted` -> `Earnings Per Share Diluted` via a SQL `IMMUTABLE` helper `regexp_replace(text, '([a-z])([A-Z])', '\1 \2', 'g')`)
- **Index:** `CREATE INDEX idx_document_chunks_search_tsv ON document_chunks USING gin (search_tsv);`
- **Query Parsing & Ranking:** Use `websearch_to_tsquery('english', ...)` for safe user-input parsing (supports quoted phrases like `"operating income"` and `OR`), falling back to `plainto_tsquery('english', ...)` on syntax edge cases, and rank with `ts_rank_cd(search_tsv, query, 32)`.
- **Financial Abbreviations:** Expand common query abbreviations at preprocessing time (`EPS` -> `"earnings per share" OR EPS`, `R&D` -> `"research and development"`, `O2C` -> `"oil to chemicals"`) before building `websearch_to_tsquery`.
- **Backfill & Recovery:** Adding a `GENERATED ALWAYS AS (...) STORED` column backfills all `15,804` rows automatically in PostgreSQL 18.7; if migration `002` fails, transaction rollback leaves `document_chunks` untouched. Forward recovery: `003_drop_fts_search.sql` if needed.

---

## 3. Metadata Filtering & Reporting-Basis Rules

Filterable columns on `document_chunks`:
- `ticker_symbol`, `fiscal_year`, `reporting_currency`, `accounting_standard`, `reporting_basis`, `chunk_type`, `document_id`, `source_format`.

**Strict Financial Isolation Rules:**
1. **Document `BOTH` vs Chunk `reporting_basis`:** Indian annual reports (`RELIANCE`, `TCS`) have registry basis `BOTH`, but individual chunks in `document_chunks` carry `CONSOLIDATED`, `STANDALONE`, or `GENERAL`. Never treat `BOTH` as a single reporting basis.
2. **Default Basis:** For company-level or cross-company comparisons, default to `reporting_basis = 'CONSOLIDATED'` unless the user explicitly asks for `STANDALONE` or `GENERAL` disclosures.
3. **No Silent Mixing:** Never merge `USD` with `INR`, `U.S. GAAP` with `Ind AS`, or `CONSOLIDATED` with `STANDALONE` in a single unsegmented answer.
4. **Unspecified / Ambiguous Queries:** If company or fiscal year is omitted, retrieve across all eligible chunks and group results by `(ticker_symbol, fiscal_year, reporting_basis)` so downstream synthesis can surface the scope explicitly or ask for clarification.

---

## 4. Reciprocal Rank Fusion (RRF)

$$\text{RRF}(d) = \sum_{r \in \{\text{dense}, \text{fts}\}} \frac{w_r}{k + \text{rank}_r(d)}$$

- **Defaults:** $k = 60$, $w_{\text{dense}} = 1.0$, $w_{\text{fts}} = 1.0$, `dense_top_k = 40`, `fts_top_k = 40`, `rrf_top_k = 25`.
- **Rules:**
  - Deduplicate by `chunk_id`.
  - If a chunk appears in only one list, it receives $0$ from the missing list.
  - Tie-breaking: `(-rrf_score, min_best_rank, chunk_id)` for 100% deterministic ordering.
  - RRF scores are ordinal fusion scores, **not** calibrated probabilities.

### Worked Numerical Example ($k = 60, w = 1.0$)
Suppose chunk `C_tbl` ranks **#1** in FTS and **#18** in Dense; chunk `C_nar` ranks **#1** in Dense and is absent from FTS; chunk `C_both` ranks **#4** in Dense and **#5** in FTS:
- $\text{RRF}(C_{\text{tbl}}) = \frac{1}{60 + 1} + \frac{1}{60 + 18} = 0.016393 + 0.012821 = \mathbf{0.029214}$ (Rank 1)
- $\text{RRF}(C_{\text{both}}) = \frac{1}{60 + 4} + \frac{1}{60 + 5} = 0.015625 + 0.015385 = \mathbf{0.031010}$ (Actually Rank 1 overall: dual-evidence consensus wins!)
- $\text{RRF}(C_{\text{nar}}) = \frac{1}{60 + 1} + 0 = \mathbf{0.016393}$ (Rank 3)

---

## 5. Cross-Encoder Reranking Evaluation & Design

| Candidate Model | Backbone / Params | Max Tokens | CPU/MPS Feasibility | License | Assessment |
| :--- | :--- | :---: | :--- | :---: | :--- |
| **`BAAI/bge-reranker-base`** *(Recommended)* | XLM-RoBERTa-Base (~278M) | `512` | High (`float32` MPS/CPU, ~25 candidates in <0.5s est.) | MIT | Best balance of accuracy, `512`-token fit with `450`-token chunks, and local latency. |
| `BAAI/bge-reranker-large` | XLM-RoBERTa-Large (~560M) | `512` | Moderate (2x memory/latency on local MPS) | MIT | Higher compute cost for marginal gain; candidate if `base` underperforms. |
| `cross-encoder/ms-marco-MiniLM-L-6-v2` | MiniLM-L6 (~22M) | `512` | Very High | Apache 2.0 | Fast, but trained on web search (MS MARCO), weaker on financial terminology. |

- **Reranking Workflow:** Take top `rrf_top_k = 25` deduplicated candidates -> compute dynamic query-document budget `max_doc_tokens = 512 - query_tokens - 4` -> score `(query, chunk_content)` in batches (`batch_size = 16`) -> sort deterministically by `(-reranker_score, -rrf_score, chunk_id)`.
- **Note:** Cross-encoder logits are relative relevance scores, not calibrated probabilities. On reranker load/timeout failure, fall back to RRF ordering and log a warning.

---

## 6. Structured Financial Metric Retrieval Design

- **Current State:** `document_chunks` stores `chunk_type = 'ixbrl_fact_group'` (with `metadata` holding `context_ref`, `period_type`, `period_start`, `period_end`, `instant_date`, `dimensions`, `entity_identifier`) and `chunk_type = 'table'` (with `table_id`). No separate `financial_facts` SQL table exists yet.
- **Phase 5 Strategy:**
  1. For exact metric queries, combine FTS/RRF retrieval over `ixbrl_fact_group` and `table` chunks with structured metadata filtering (`ticker_symbol`, `fiscal_year`, `reporting_basis`, `reporting_currency`).
  2. Evaluate adding a normalized `financial_facts` table in a later step (preserving `concept_name`, `numeric_value`, `unit_measure`, `period_type`, `instant_date`, `period_start`, `period_end`, `dimensions`, `reporting_basis`, `source_reference`) when deterministic SQL aggregation/YoY arithmetic is required.
  3. **Arithmetic Rule:** All numeric calculations (YoY growth, margins, ratios) must execute in SQL/Python—never via LLM mental math.
