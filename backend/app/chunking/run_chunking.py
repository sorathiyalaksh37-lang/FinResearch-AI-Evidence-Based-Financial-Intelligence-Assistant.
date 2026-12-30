"""Unified financial-aware chunking pipeline orchestrator (Phase 4, Step 4.2)."""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

from backend.app.chunking.base import ChunkerDraft, UnchunkableRecord, finalize_drafts
from backend.app.chunking.chunk_writer import (
    is_chunk_output_current,
    write_chunks_atomically,
    write_diagnostics_atomically,
)
from backend.app.chunking.ixbrl_chunker import chunk_ixbrl_facts
from backend.app.chunking.narrative_chunker import chunk_narrative_blocks
from backend.app.chunking.note_chunker import chunk_accounting_notes, is_note_section
from backend.app.chunking.table_chunker import chunk_table_block
from backend.app.chunking.tokenizer import BGETokenizer, TokenizerInterface
from backend.app.core.logging import get_logger
from backend.app.schemas.chunk import DocumentChunk
from backend.app.schemas.normalized_document import ContentBlock, ContentType, NormalizedDocument

logger = get_logger("finresearch.chunking")

DEFAULT_NORMALIZED_DIR = Path("data/processed/normalized")
DEFAULT_CHUNKS_DIR = Path("data/processed/chunks")


def chunk_normalized_document(
    doc: NormalizedDocument,
    tokenizer: TokenizerInterface,
) -> tuple[list[DocumentChunk], list[UnchunkableRecord]]:
    """Apply all four financial-aware chunking strategies to a NormalizedDocument."""
    all_drafts: list[ChunkerDraft] = []
    all_unchunkable: list[UnchunkableRecord] = []

    # Partition content_blocks into non-note runs vs accounting-note runs in document order
    narrative_run: list[ContentBlock] = []
    note_run: list[ContentBlock] = []

    def _flush_narrative() -> None:
        if narrative_run:
            d, u = chunk_narrative_blocks(doc, narrative_run, tokenizer)
            all_drafts.extend(d)
            all_unchunkable.extend(u)
            narrative_run.clear()

    def _flush_notes() -> None:
        if note_run:
            d, u = chunk_accounting_notes(doc, note_run, tokenizer)
            all_drafts.extend(d)
            all_unchunkable.extend(u)
            note_run.clear()

    for blk in doc.content_blocks:
        if is_note_section(blk):
            _flush_narrative()
            note_run.append(blk)
        elif blk.content_type == ContentType.TABLE:
            _flush_notes()
            _flush_narrative()
            d, u = chunk_table_block(doc, blk, tokenizer)
            all_drafts.extend(d)
            all_unchunkable.extend(u)
        else:
            _flush_notes()
            narrative_run.append(blk)

    _flush_notes()
    _flush_narrative()

    # Strategy C: iXBRL fact groups (for HTML_IXBRL filings)
    ix_drafts, ix_unc = chunk_ixbrl_facts(doc, tokenizer)
    all_drafts.extend(ix_drafts)
    all_unchunkable.extend(ix_unc)

    chunks = finalize_drafts(doc, all_drafts)
    return chunks, all_unchunkable


def run_chunking_pipeline(
    normalized_dir: Path = DEFAULT_NORMALIZED_DIR,
    output_dir: Path = DEFAULT_CHUNKS_DIR,
    document_ids: list[str] | None = None,
    force: bool = False,
    tokenizer: TokenizerInterface | None = None,
) -> dict[str, Any]:
    """Chunk all (or selected) normalized JSONs and write validated JSONL outputs."""
    tok = tokenizer or BGETokenizer()
    json_files = sorted(normalized_dir.glob("*.json"))

    if document_ids:
        target_set = set(document_ids)
        selected_files = [p for p in json_files if p.stem in target_set]
        missing_ids = sorted(target_set - {p.stem for p in selected_files})
    else:
        selected_files = json_files
        missing_ids = []

    summary = {
        "total_discovered": len(selected_files),
        "completed": 0,
        "skipped": 0,
        "failed": len(missing_ids),
        "total_chunks": 0,
        "total_unchunkable": 0,
    }
    results: list[dict[str, Any]] = []

    for mid in missing_ids:
        results.append({"document_id": mid, "status": "FAILED", "error": f"Normalized JSON not found for '{mid}'"})

    for json_path in selected_files:
        t0 = time.perf_counter()
        doc_id = json_path.stem
        out_path = output_dir / f"{doc_id}.jsonl"
        diag_path = output_dir / f"{doc_id}.diagnostics.json"

        try:
            doc = NormalizedDocument.model_validate_json(json_path.read_text(encoding="utf-8"))
        except Exception as exc:
            summary["failed"] += 1
            results.append({"document_id": doc_id, "status": "FAILED", "error": f"Invalid normalized JSON: {exc}"})
            continue

        if not force and is_chunk_output_current(out_path, doc.metadata.source_sha256):
            summary["skipped"] += 1
            existing_chunks = [
                DocumentChunk.model_validate_json(ln)
                for ln in out_path.read_text(encoding="utf-8").splitlines()
                if ln.strip()
            ]
            type_counts = dict(Counter(c.chunk_type.value for c in existing_chunks))
            summary["total_chunks"] += len(existing_chunks)
            results.append(
                {
                    "document_id": doc_id,
                    "status": "SKIPPED_IDEMPOTENT",
                    "chunk_count": len(existing_chunks),
                    "chunk_types": type_counts,
                    "output_path": str(out_path),
                }
            )
            continue

        try:
            chunks, unchunkable = chunk_normalized_document(doc, tok)
            write_chunks_atomically(chunks, out_path)
            diag_payload = {
                "document_id": doc_id,
                "source_sha256": doc.metadata.source_sha256,
                "tokenizer": tok.model_name,
                "chunk_count": len(chunks),
                "unchunkable_count": len(unchunkable),
                "unchunkable_records": [vars(u) for u in unchunkable],
            }
            write_diagnostics_atomically(diag_payload, diag_path)

            type_counts = dict(Counter(c.chunk_type.value for c in chunks))
            summary["completed"] += 1
            summary["total_chunks"] += len(chunks)
            summary["total_unchunkable"] += len(unchunkable)
            duration_ms = int((time.perf_counter() - t0) * 1000)

            logger.info(
                "Completed document chunking",
                extra={
                    "document_id": doc_id,
                    "source_format": doc.source_format.value,
                    "pipeline": "chunking",
                    "event": "chunking_completed",
                    "duration_ms": duration_ms,
                    "blocks_extracted": len(chunks),
                },
            )
            results.append(
                {
                    "document_id": doc_id,
                    "status": "COMPLETED",
                    "chunk_count": len(chunks),
                    "chunk_types": type_counts,
                    "unchunkable_count": len(unchunkable),
                    "duration_ms": duration_ms,
                    "output_path": str(out_path),
                }
            )
        except Exception as exc:
            summary["failed"] += 1
            logger.error(f"Chunking failed for {doc_id}: {exc}", extra={"document_id": doc_id, "event": "chunking_failed"})
            results.append({"document_id": doc_id, "status": "FAILED", "error": str(exc)})

    return {"summary": summary, "results": results}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Phase 4, Step 4.2 financial-aware chunking pipeline.")
    parser.add_argument("--normalized-dir", type=Path, default=DEFAULT_NORMALIZED_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_CHUNKS_DIR)
    parser.add_argument("--document-id", action="append", dest="document_ids")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    report = run_chunking_pipeline(
        normalized_dir=args.normalized_dir,
        output_dir=args.output_dir,
        document_ids=args.document_ids,
        force=args.force,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
