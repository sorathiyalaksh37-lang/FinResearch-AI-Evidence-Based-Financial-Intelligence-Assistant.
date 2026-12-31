"""Production embedding generator for FinResearch AI using BAAI/bge-base-en-v1.5."""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

import numpy as np

from backend.app.core.config import get_settings
from backend.app.core.logging import get_logger
from backend.app.embeddings.benchmark.embedding_encoder import (
    EmbeddingValidationError,
    audit_sequence_lengths,
    encode_texts,
    validate_embedding_matrix,
)
from backend.app.embeddings.benchmark.model_config import CANDIDATE_MODELS, CandidateModelSpec
from backend.app.embeddings.benchmark.model_loader import ModelLoadError, load_candidate_model
from backend.app.schemas.chunk import DocumentChunk

logger = get_logger(__name__)

DEFAULT_CHUNKS_DIR = "data/processed/chunks"
DEFAULT_PRODUCTION_EMBEDDINGS_DIR = "data/processed/embeddings/bge-base-en-v1.5"


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def load_validated_chunks(chunks_dir: str = DEFAULT_CHUNKS_DIR) -> tuple[list[DocumentChunk], list[dict[str, str]]]:
    """Load and validate all production DocumentChunk records, detecting duplicates."""
    chunks: list[DocumentChunk] = []
    seen_ids: set[str] = set()
    failed_records: list[dict[str, str]] = []

    paths = sorted(glob.glob(os.path.join(chunks_dir, "*.jsonl")))
    if not paths:
        raise FileNotFoundError(f"No chunk JSONL files found in '{chunks_dir}'")

    for path in paths:
        with open(path, encoding="utf-8") as f:
            for line_no, line in enumerate(f, start=1):
                if not line.strip():
                    continue
                try:
                    raw = json.loads(line)
                    chunk = DocumentChunk.model_validate(raw)
                except Exception as exc:
                    failed_records.append({
                        "chunk_id": str(raw.get("chunk_id", f"{Path(path).name}:{line_no}")) if isinstance(raw, dict) else f"{Path(path).name}:{line_no}",
                        "reason": f"Schema validation error: {exc}",
                    })
                    continue

                if chunk.chunk_id in seen_ids:
                    failed_records.append({
                        "chunk_id": chunk.chunk_id,
                        "reason": "Duplicate chunk_id encountered across chunk files",
                    })
                    continue

                seen_ids.add(chunk.chunk_id)
                chunks.append(chunk)

    return chunks, failed_records


def generate_production_embeddings(
    *,
    chunks_dir: str = DEFAULT_CHUNKS_DIR,
    output_dir: str = DEFAULT_PRODUCTION_EMBEDDINGS_DIR,
    batch_size: int | None = None,
    device: str | None = None,
    spec: CandidateModelSpec | None = None,
) -> dict[str, Any]:
    """Generate and persist permanent 768-d BGE Base embeddings for all validated chunks."""
    settings = get_settings()
    model_spec = spec or CANDIDATE_MODELS["bge-base"]
    resolved_batch_size = batch_size or settings.embedding_batch_size
    resolved_device = device or settings.embedding_device

    chunks, failed_records = load_validated_chunks(chunks_dir)
    if not chunks:
        raise ValueError("No valid chunks available for embedding generation")

    loaded = load_candidate_model(model_spec, device=resolved_device)
    texts = [c.content for c in chunks]
    seq_audit = audit_sequence_lengths(
        texts,
        loaded.tokenizer,
        loaded.max_seq_length,
        prefix=model_spec.passage_prefix,
    )
    if seq_audit.truncated_count > 0:
        logger.warning(
            "Detected %d chunks exceeding max_seq_length=%d (%.2f%%)",
            seq_audit.truncated_count,
            loaded.max_seq_length,
            seq_audit.truncated_pct,
        )

    # Encode in streaming batches so large failures isolate cleanly
    t0 = time.perf_counter()
    vectors = np.zeros((len(chunks), loaded.actual_dimension), dtype=np.float32)
    for start in range(0, len(chunks), resolved_batch_size):
        end = min(start + resolved_batch_size, len(chunks))
        batch_texts = texts[start:end]
        batch_vecs = encode_texts(
            loaded.model,
            model_spec,
            batch_texts,
            is_query=False,
            batch_size=resolved_batch_size,
        )
        vectors[start:end] = batch_vecs
    encode_time_sec = time.perf_counter() - t0

    validate_embedding_matrix(
        vectors,
        expected_dim=loaded.actual_dimension,
        expected_count=len(chunks),
        require_normalized=model_spec.normalize_embeddings,
    )

    os.makedirs(output_dir, exist_ok=True)
    vectors_tmp = os.path.join(output_dir, "vectors.npy.tmp")
    vectors_path = os.path.join(output_dir, "vectors.npy")
    with open(vectors_tmp, "wb") as vf:
        np.save(vf, vectors)
    os.replace(vectors_tmp, vectors_path)

    records_tmp = os.path.join(output_dir, "records.jsonl.tmp")
    records_path = os.path.join(output_dir, "records.jsonl")
    with open(records_tmp, "w", encoding="utf-8") as rf:
        for idx, chunk in enumerate(chunks):
            record = {
                **chunk.model_dump(mode="json"),
                "vector_index": idx,
                "model_name": model_spec.model_id,
                "model_revision": loaded.revision,
                "embedding_dimension": loaded.actual_dimension,
            }
            rf.write(json.dumps(record, ensure_ascii=False) + "\n")
    os.replace(records_tmp, records_path)

    manifest = {
        "status": "COMPLETED" if not failed_records else "COMPLETED_WITH_WARNINGS",
        "model_name": model_spec.model_id,
        "model_revision": loaded.revision,
        "embedding_dimension": loaded.actual_dimension,
        "normalize_embeddings": model_spec.normalize_embeddings,
        "pooling_mode": model_spec.pooling_mode,
        "precision": model_spec.precision,
        "device": loaded.device,
        "batch_size": resolved_batch_size,
        "eligible_chunks": len(chunks) + len(failed_records),
        "generated_embeddings": len(chunks),
        "failed_count": len(failed_records),
        "failed_records": failed_records,
        "sequence_length_audit": seq_audit.__dict__,
        "encode_time_sec": round(encode_time_sec, 3),
        "chunks_per_sec": round(len(chunks) / encode_time_sec, 2) if encode_time_sec > 0 else 0.0,
        "vectors_file": "vectors.npy",
        "vectors_sha256": _sha256_file(vectors_path),
        "records_file": "records.jsonl",
        "records_sha256": _sha256_file(records_path),
    }
    manifest_tmp = os.path.join(output_dir, "manifest.json.tmp")
    manifest_path = os.path.join(output_dir, "manifest.json")
    with open(manifest_tmp, "w", encoding="utf-8") as mf:
        json.dump(manifest, mf, indent=2)
    os.replace(manifest_tmp, manifest_path)

    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate production BGE Base embeddings.")
    parser.add_argument("--chunks-dir", default=DEFAULT_CHUNKS_DIR)
    parser.add_argument("--output-dir", default=DEFAULT_PRODUCTION_EMBEDDINGS_DIR)
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--device", default=None)
    args = parser.parse_args()

    manifest = generate_production_embeddings(
        chunks_dir=args.chunks_dir,
        output_dir=args.output_dir,
        batch_size=args.batch_size,
        device=args.device,
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
