# Phase 4 – Step 4.4: Embedding Model Benchmark Report

**Date:** 2026-12-31  
**Project:** FinResearch AI – Financial Research Assistant  
**Corpus:** `12` normalized financial documents, `15,804` validated chunks  
**Evaluation Set:** `48` verified queries (`data/metadata/embedding_benchmark_queries.jsonl`)

---

## 1. Objective, Methodology & Environment

This benchmark compares the two BGE candidate embedding models under identical corpus, query, normalization, and ranking conditions to inform model selection for Phase 5 vector indexing.

- **Operating System:** `macOS-26.5.2-arm64-arm-64bit-Mach-O`
- **Python / Libraries:** Python `3.13.9`, PyTorch `2.13.0`, Sentence-Transformers `5.6.1`, Transformers `5.14.1`
- **Inference Device & Precision:** `mps` (Apple Silicon Metal Performance Shaders), `float32`, `batch_size = 32`
- **Similarity & Tie-Breaking:** L2-normalized vectors with exact cosine similarity (`doc_vecs @ query_vec`), ranked deterministically by `(-score, chunk_id)`.
- **Fairness Controls:** Identical `15,804` chunk `content` strings and `48` queries; isolated per-model output directories under `data/processed/embedding_benchmark/`; zero cross-model vector comparison.

---

## 2. Candidate Model Details & Sequence-Length Audit

| Property | `BAAI/bge-base-en-v1.5` (`bge-base`) | `BAAI/bge-small-en-v1.5` (`bge-small`) |
| :--- | :---: | :---: |
| **Pinned Commit Revision** | `a5beb1e3e68b9ab74eb54cfd186867f64f240e1a` | `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` |
| **Verified Dimension** | `768` | `384` |
| **Parameters** | `109,482,240` (~109.5M) | `33,360,000` (~33.4M) |
| **Max Sequence Length** | `512` | `512` |
| **Pooling Mode** | `cls` | `cls` |
| **Query Instruction** | `"Represent this sentence for searching relevant passages: "` | `"Represent this sentence for searching relevant passages: "` |
| **Passage Prefix** | `""` (none) | `""` (none) |
| **Doc Tokens (min / med / p95 / max)** | `18 / 293.0 / 361 / 450` | `18 / 293.0 / 361 / 450` |
| **Query Tokens (min / med / p95 / max)** | `25 / 30.0 / 36 / 38` | `25 / 30.0 / 36 / 38` |
| **Truncated Docs / Queries** | **`0` (`0.0%`) / `0` (`0.0%`)** | **`0` (`0.0%`) / `0` (`0.0%`)** |

Zero silent truncation occurred in either model because the Step 4.2/4.3 `450`-token hard chunk cap fits cleanly within the `512`-token sequence limit.

---

## 3. Retrieval Quality Results

### 3.1 Overall Metrics (`48` Queries)
| Metric | `bge-base` (`768d`) | `bge-small` (`384d`) | Delta (`base - small`) |
| :--- | :---: | :---: | :---: |
| **Recall@5** | **`0.3229`** | `0.2708` | `+0.0521` |
| **Recall@10** | **`0.3646`** | `0.3125` | `+0.0521` |
| **MRR** | **`0.2875`** | `0.2707` | `+0.0168` |
| **nDCG@5** | **`0.2661`** | `0.2392` | `+0.0269` |
| **nDCG@10** | **`0.2827`** | `0.2554` | `+0.0273` |
| **Queries with >=1 Hit@10** | **`20 / 48`** | `17 / 48` | `+3` |

### 3.2 Breakdown by Company
| Company | `bge-base` R@10 / MRR / nDCG@10 | `bge-small` R@10 / MRR / nDCG@10 |
| :--- | :---: | :---: |
| Apple Inc. (`13`) | **`0.4231` / `0.4038` / `0.3628`** | `0.3077` / `0.3462` / `0.2958` |
| Microsoft Corporation (`13`) | `0.3077` / `0.3077` / `0.3077` | `0.3077` / `0.3077` / `0.3077` |
| Reliance Industries (`13`) | **`0.4231` / `0.2981` / `0.2893`** | `0.3462` / `0.2538` / `0.2442` |
| TCS (`13`) | **`0.1923`** / `0.0520` / **`0.0839`** | `0.1538` / **`0.0815`** / `0.0811` |

### 3.3 Breakdown by Chunk Type
| Chunk Type | `bge-base` R@5 / R@10 / nDCG@10 | `bge-small` R@5 / R@10 / nDCG@10 |
| :--- | :---: | :---: |
| `narrative` (`14`) | **`0.6786` / `0.7143` / `0.5502`** | `0.3929` / `0.5357` / `0.4451` |
| `accounting_note` (`12`) | `0.5833` / **`0.7083` / `0.5384`** | **`0.6667`** / `0.6667` / `0.5251` |
| `ixbrl_fact_group` (`7`) | `0.0714` / `0.0714` / `0.0876` | `0.0714` / `0.0714` / `0.0876` |
| `table` (`17`) | `0.0000` / `0.0000` / `0.0000` | `0.0000` / `0.0000` / `0.0000` |

### 3.4 Key Query Categories & Subsets
| Category / Subset | `bge-base` R@10 / nDCG@10 | `bge-small` R@10 / nDCG@10 |
| :--- | :---: | :---: |
| `footnote` (`4`) | **`1.0000` / `1.0000`** | **`1.0000` / `1.0000`** |
| `financial_period` (`4`) | **`0.7500` / `0.5044`** | `0.2500` / `0.2500` |
| `paraphrase_terminology` (`4`) | **`0.7500` / `0.5327`** | `0.5000` / `0.5000` |
| `risk_disclosure` (`4`) | **`0.7500` / `0.5482`** | `0.5000` / `0.4032` |
| `accounting_policy` (`4`) | `0.5000` / `0.3877` | **`0.7500` / `0.4955`** |
| `multi_evidence` category (`4`) | `0.6250` / **`0.4192`** | **`0.7500`** / `0.4156` |
| All `multi_evidence` (`16`) | `0.2812` / `0.1940` | **`0.3125` / `0.2150`** |
| `reporting_scope_sensitive` (`8`) | `0.2500` / `0.2500` | `0.2500` / `0.2500` |
| `multi_document` (`8`) | `0.0000` / `0.0000` | `0.0000` / `0.0000` |
| `exact_metric` (`4`), `financial_statement` (`4`), `revenue_profitability` (`4`), `reporting_scope` (`4`), `cross_company` (`4`), `multi_year` (`4`) | `0.0000` / `0.0000` | `0.0000` / `0.0000` |

---

## 4. Performance & Storage Comparison

| Measurement | `bge-base` (`768d`) | `bge-small` (`384d`) |
| :--- | :---: | :---: |
| **Model Load Time (measured)** | `6.665 s` | `6.146 s` |
| **Corpus Encoding Time (`15,804` chunks, measured)** | `537.648 s` (`~8.96 min`) | **`179.214 s` (`~2.99 min`)** |
| **Throughput (measured)** | `29.39 chunks/s` | **`88.18 chunks/s` (`3.0x` faster)** |
| **Query Latency Mean / Median / P95 (measured, `48` runs)** | `11.926 / 10.840 / 16.506 ms` | **`8.493 / 7.463 / 13.228 ms`** |
| **Process Max RSS (measured)** | `1105.39 MB` | `1105.39 MB` *(shared process peak)* |
| **Estimated Raw `float32` Storage (`15,804` vectors)** | `46.30 MB` (`48,549,888` bytes) | **`23.15 MB` (`24,274,944` bytes)** |
| **Isolated Benchmark Artifact Size (measured)** | `47.13 MB` | `23.98 MB` |

---

## 5. Retrieval Weaknesses & Architectural Implications

1. **Dense-Only Blind Spot on Pipe-Delimited Tables (`0.0000` R@10):** Financial statements across 12 reports share repetitive structural headers and numeric tokens. Without **PostgreSQL Full-Text Search (BM25/tsvector)** and **metadata filtering** (`company_name`, `fiscal_year`, `reporting_basis`), pure dense cosine similarity frequently ranks narrative summaries or neighboring periods above the exact table chunk.
2. **Dense-Only Blind Spot on iXBRL CamelCase Tags (`0.0714` R@10):** Natural-language queries (`"diluted earnings per share"`, `"operating income"`) poorly match camelCase taxonomy identifiers (`EarningsPerShareDiluted`, `OperatingIncomeLoss`) in pure semantic space, confirming the need for **hybrid lexical + SQL fact lookup** in Phase 5.
3. **Multi-Document Queries (`0.0000` R@10):** Cross-company and multi-year queries require **query decomposition** + per-company/per-period metadata filtering rather than a single global vector search.

---

## 6. Recommended Model & Justification

**Recommendation:** **`BAAI/bge-base-en-v1.5`** (`768` dimensions)

- **Why `bge-base`:** On the content types where dense embeddings are actually responsible for retrieval in a hybrid RAG system (`narrative`, `accounting_note`, `risk_disclosure`, `paraphrase_terminology`, and `financial_period`), `bge-base` outperforms `bge-small` by **`+5.21 pp` overall Recall@5 and Recall@10**, **`+17.86 pp` on `narrative` Recall@10** (`0.7143` vs `0.5357`), **`+50.00 pp` on `financial_period`**, **`+25.00 pp` on `risk_disclosure`**, and **`+25.00 pp` on `paraphrase_terminology`**.
- **Efficiency Trade-off:** `bge-small` is `3.0x` faster for offline corpus indexing (`179.2s` vs `537.6s`) and uses half the vector storage (`23.15 MB` vs `46.30 MB`). However, for `15,804` chunks, `46.30 MB` is trivial in `pgvector`, `~9` minutes of one-time indexing on MPS is practical, and `10.84 ms` median query latency easily meets interactive RAG targets.
- **Why not rely on `bge-base` alone:** Neither model solves `table` or `ixbrl_fact_group` retrieval alone; `bge-base` must be paired with **Phase 5 hybrid search (pgvector + PostgreSQL FTS), metadata filtering, SQL metric queries, and cross-encoder reranking**.

---

## 7. Fairness, Validity & Boundary Confirmation

- All `58` pytest unit/integration tests pass (`PYTHONPATH=. pytest -v backend/tests/`).
- Zero silent truncation (`0 / 15,804` chunks, `0 / 48` queries), zero NaN/Inf/zero-norm vectors, and all `15,804` original chunks, normalized JSONs, and raw files remain unmodified.
