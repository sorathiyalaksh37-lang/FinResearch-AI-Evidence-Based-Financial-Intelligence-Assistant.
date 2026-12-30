# Chunking Architecture

This document defines the financial-aware chunking architecture for **FinResearch AI** (Phase 4, Step 4.1). It transforms the `12` validated `NormalizedDocument` JSONs (`6` PDFs and `6` HTML/iXBRL filings) into retrieval-ready, citation-preserving chunks sized for `BAAI/bge-base-en-v1.5` (`512` max tokens).

> **Status:** Design specification only. No chunking code, embeddings, or PostgreSQL tables have been implemented yet.

---

## 1. End-to-End Chunking Pipeline

```mermaid
flowchart TB
    Norm[(NormalizedDocument JSONs<br/>data/processed/normalized/*.json)] --> Loader[Normalized Document Loader<br/>& Checksum Gate]
    Loader --> Router{Block & Fact Router}

    Router -->|Narrative text_block| Narr[Strategy A: Heading-Aware<br/>Narrative Chunker]
    Router -->|Note sections| Note[Strategy D: Accounting Note<br/>Hierarchy Chunker]
    Router -->|content_type == table| Tbl[Strategy B: Table-Aware<br/>Row-Group Chunker]
    Router -->|ixbrl_facts| Fact[Strategy C: Context-Grouped<br/>iXBRL Fact Chunker]

    Narr --> Meta[Metadata & Citation Enricher<br/>Deterministic Chunk IDs]
    Note --> Meta
    Tbl --> Meta
    Fact --> Meta

    Meta --> QA[Chunk Quality Validator<br/>Token, Citation & Scope Gates]
    QA --> Out[(Chunk Artifacts<br/>data/processed/chunks/*.jsonl)]
```

---

## 2. Empirical Findings from Normalized Data Audit

Inspection of representative normalized JSONs (`reliance-ar-fy2025`, `tcs-ar-fy2025`, `aapl-10k-fy2025`, `msft-10k-fy2025`) revealed four critical design constraints:
1. **Granular Layout Blocks:** Median `text_block` length is only `9–15` words (`PyMuPDF` layout blocks and HTML `<p>`/`<div>` elements). Embedding raw blocks unmerged would destroy narrative context.
2. **Oversized Narrative Blocks:** Maximum `text_block` length reaches `439–534` words (~`580–710` tokens), exceeding `BAAI/bge-base-en-v1.5`'s `512`-token ceiling. Sentence-boundary splitting is required.
3. **Oversized Financial Tables:** While median tables are `3–7` rows (`28–212` words), large statements reach `45–48` rows (`695–1,315` words). Large tables require header-preserving row-group splitting.
4. **Structured iXBRL Facts:** SEC filings contain `1,127–1,869` inline facts per filing across `instant`/`duration` periods and `explicit`/`typed` dimensions, requiring context-isolated grouping.

---

## 3. Core Architectural Principles

1. **Never Mix Formats or Scopes:** `CONSOLIDATED`, `STANDALONE`, and `GENERAL` blocks are never merged into the same chunk.
2. **Never Mix Unrelated Sections:** Chunks break cleanly at `section_title` / `section_hierarchy` transitions.
3. **Format-Native Citations Preserved:**
   - `PDF` chunks carry `page_number` (and `page_numbers` list if a narrative chunk spans adjacent pages within the same section).
   - `HTML_IXBRL` chunks carry `html_anchor` and `sec_accession_number` with `page_number = null`.
4. **Deterministic, Collision-Resistant Chunk IDs:** Every chunk receives a reproducible, highly collision-resistant ID keyed by `document_id`, `chunk_type`, `chunk_index`, and a 12-character SHA-256 prefix covering `source_sha256`, `chunk_type`, `page_or_anchor`, and `content`.
