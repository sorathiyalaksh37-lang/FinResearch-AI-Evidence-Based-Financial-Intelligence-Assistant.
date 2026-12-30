"""Safe/atomic JSONL chunk persistence and idempotency checks."""

from __future__ import annotations

import json
import os
from pathlib import Path

from backend.app.schemas.chunk import DocumentChunk

CHUNKING_CONFIG_VERSION = "step4.2-v1"


def is_chunk_output_current(chunks_path: Path, source_sha256: str) -> bool:
    """Return True if chunks_path exists, is non-empty, valid, and matches source_sha256."""
    if not chunks_path.exists() or chunks_path.stat().st_size == 0:
        return False
    try:
        with chunks_path.open("r", encoding="utf-8") as f:
            first_line = f.readline().strip()
            if not first_line:
                return False
            first_chunk = DocumentChunk.model_validate_json(first_line)
            return first_chunk.source_sha256.lower() == source_sha256.lower()
    except Exception:
        return False


def write_chunks_atomically(chunks: list[DocumentChunk], output_path: Path) -> None:
    """Validate and atomically write DocumentChunks to JSONL via .tmp + os.replace."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".jsonl.tmp")
    try:
        lines = [c.model_dump_json() for c in chunks]
        # Validate each serialized line before committing
        for ln in lines:
            DocumentChunk.model_validate_json(ln)
        tmp_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        os.replace(tmp_path, output_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def write_diagnostics_atomically(diagnostics: dict, output_path: Path) -> None:
    """Write per-document chunking diagnostics JSON atomically."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".diag.json.tmp")
    try:
        tmp_path.write_text(json.dumps(diagnostics, indent=2), encoding="utf-8")
        os.replace(tmp_path, output_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
