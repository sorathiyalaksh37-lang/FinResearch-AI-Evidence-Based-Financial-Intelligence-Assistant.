"""Unified Step 4.3 quality validation runner and report generator."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from backend.app.chunking.tokenizer import BGETokenizer
from backend.app.chunking.validation.citation_metadata_validator import validate_citations_and_metadata
from backend.app.chunking.validation.coverage_validator import validate_document_coverage
from backend.app.chunking.validation.duplicate_validator import detect_duplicates
from backend.app.chunking.validation.token_validator import validate_chunk_tokens
from backend.app.schemas.chunk import ChunkType, DocumentChunk
from backend.app.schemas.normalized_document import NormalizedDocument


def run_full_validation(
    normalized_dir: Path = Path("data/processed/normalized"),
    chunks_dir: Path = Path("data/processed/chunks"),
) -> dict:
    """Run all Step 4.3 validators across all 12 documents without modifying data."""
    tok = BGETokenizer()
    all_chunks: list[DocumentChunk] = []
    per_doc: list[dict] = []

    for norm_p in sorted(normalized_dir.glob("*.json")):
        did = norm_p.stem
        norm = NormalizedDocument.model_validate_json(norm_p.read_text(encoding="utf-8"))
        chunk_p = chunks_dir / f"{did}.jsonl"
        chunks = [
            DocumentChunk.model_validate_json(ln)
            for ln in chunk_p.read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
        all_chunks.extend(chunks)

        tok_res = validate_chunk_tokens(chunks, tokenizer=tok)
        cov_res = validate_document_coverage(norm, chunks)
        dup_res = detect_duplicates(chunks)
        cit_res = validate_citations_and_metadata(norm, chunks)

        per_doc.append({
            "document_id": did,
            "chunks": len(chunks),
            "types": dict(Counter(c.chunk_type.value for c in chunks)),
            "scopes": dict(Counter(c.reporting_basis.value for c in chunks)),
            "tok": tok_res,
            "cov": cov_res,
            "dup": dup_res,
            "cit": cit_res,
        })

    global_tok = validate_chunk_tokens(all_chunks, tokenizer=None)
    return {"per_doc": per_doc, "global_tok": global_tok, "all_chunks": all_chunks}


def build_deterministic_samples(all_chunks: list[DocumentChunk]) -> list[DocumentChunk]:
    """Select 16 deterministic representative samples (4 companies x 4 chunk types/variants)."""
    targets = [
        ("aapl-10k-fy2025", ChunkType.NARRATIVE),
        ("aapl-10k-fy2025", ChunkType.TABLE),
        ("aapl-10k-fy2025", ChunkType.IXBRL_FACT_GROUP),
        ("aapl-10k-fy2025", ChunkType.ACCOUNTING_NOTE),
        ("msft-10k-fy2025", ChunkType.NARRATIVE),
        ("msft-10k-fy2025", ChunkType.TABLE),
        ("msft-10k-fy2025", ChunkType.IXBRL_FACT_GROUP),
        ("msft-10k-fy2025", ChunkType.ACCOUNTING_NOTE),
        ("reliance-ar-fy2025", ChunkType.NARRATIVE),
        ("reliance-ar-fy2025", ChunkType.TABLE),
        ("reliance-ar-fy2025", ChunkType.ACCOUNTING_NOTE),
        ("tcs-ar-fy2025", ChunkType.NARRATIVE),
        ("tcs-ar-fy2025", ChunkType.TABLE),
        ("tcs-ar-fy2025", ChunkType.ACCOUNTING_NOTE),
    ]
    samples: list[DocumentChunk] = []
    for did, ctype in targets:
        matches = [c for c in all_chunks if c.document_id == did and c.chunk_type == ctype and c.token_count >= 60]
        if not matches:
            matches = [c for c in all_chunks if c.document_id == did and c.chunk_type == ctype]
        if matches:
            # Deterministic middle element
            samples.append(matches[len(matches) // 2])
    return samples


if __name__ == "__main__":
    out = run_full_validation()
    gt = out["global_tok"]
    print(f"Audited {len(out['per_doc'])} docs, {gt.total_chunks} chunks")
    print(f"Global tokens: min={gt.min_tokens}, med={gt.median_tokens}, mean={gt.mean_tokens}, p95={gt.p95_tokens}, p99={gt.p99_tokens}, max={gt.max_tokens}")
    for d in out["per_doc"]:
        cov = d["cov"]
        cit = d["cit"]
        dup = d["dup"]
        tok = d["tok"]
        print(
            f"  {d['document_id']} | n={d['chunks']} | tok_mismatch={len(tok.token_count_mismatches)} | "
            f"miss_blk={len(cov.missing_text_blocks)} miss_tbl={len(cov.missing_tables)} "
            f"miss_cells={len(cov.tables_with_missing_cells)} miss_hdr={len(cov.tables_with_missing_headers)} "
            f"miss_ix={len(cov.missing_ixbrl_facts)} | exact_dup={len(dup.exact_duplicate_groups)} "
            f"near_dup={len(dup.near_duplicate_pairs)} | inv_cit={len(cit.invalid_citations)} "
            f"unver_anch={len(cit.unverifiable_anchors)} meta_err={len(cit.metadata_mismatches)}"
        )
