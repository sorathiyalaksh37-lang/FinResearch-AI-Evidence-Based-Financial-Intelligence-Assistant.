"""Model-specific preprocessing, sequence-length auditing, and validated batch encoding."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np

from backend.app.embeddings.benchmark.model_config import CandidateModelSpec


class EmbeddingValidationError(ValueError):
    """Raised when generated embedding vectors fail validity checks."""


@dataclass
class SequenceLengthAudit:
    total_texts: int
    effective_max_seq_length: int
    min_tokens: int
    median_tokens: float
    p95_tokens: int
    max_tokens: int
    truncated_count: int
    truncated_pct: float


def prepare_inputs(
    texts: Sequence[str],
    spec: CandidateModelSpec,
    *,
    is_query: bool = False,
) -> list[str]:
    """Apply model-specific query or passage prefix without altering source text."""
    prefix = spec.query_prefix if is_query else spec.passage_prefix
    if not prefix:
        return list(texts)
    return [f"{prefix}{t}" for t in texts]


def audit_sequence_lengths(
    texts: Sequence[str],
    tokenizer: Any,
    max_seq_length: int,
    prefix: str = "",
) -> SequenceLengthAudit:
    """Measure exact model-specific token lengths and count inputs exceeding max_seq_length."""
    if not texts:
        return SequenceLengthAudit(0, max_seq_length, 0, 0.0, 0, 0, 0, 0.0)

    lengths: list[int] = []
    for text in texts:
        full_text = f"{prefix}{text}" if prefix else text
        ids = tokenizer.encode(full_text, add_special_tokens=True, truncation=False)
        lengths.append(len(ids))

    arr = np.array(lengths, dtype=np.int64)
    truncated = int(np.sum(arr > max_seq_length))
    return SequenceLengthAudit(
        total_texts=len(lengths),
        effective_max_seq_length=max_seq_length,
        min_tokens=int(np.min(arr)),
        median_tokens=float(np.median(arr)),
        p95_tokens=int(np.percentile(arr, 95)),
        max_tokens=int(np.max(arr)),
        truncated_count=truncated,
        truncated_pct=round((truncated / len(lengths)) * 100.0, 4),
    )


def validate_embedding_matrix(
    vectors: np.ndarray,
    *,
    expected_dim: int,
    expected_count: int,
    require_normalized: bool = True,
) -> None:
    """Verify embedding matrix shape, finiteness, non-zero norms, and L2 normalization."""
    if vectors.ndim != 2:
        raise EmbeddingValidationError(f"Expected 2D matrix, got shape {vectors.shape}")
    if vectors.shape[0] != expected_count:
        raise EmbeddingValidationError(
            f"Row count mismatch: expected {expected_count}, got {vectors.shape[0]}"
        )
    if vectors.shape[1] != expected_dim:
        raise EmbeddingValidationError(
            f"Dimension mismatch: expected {expected_dim}, got {vectors.shape[1]}"
        )
    if not np.all(np.isfinite(vectors)):
        raise EmbeddingValidationError("Embedding matrix contains NaN or Inf values")

    norms = np.linalg.norm(vectors, axis=1)
    if np.any(norms <= 1e-8):
        raise EmbeddingValidationError("Embedding matrix contains zero-norm (empty) vectors")

    if require_normalized:
        max_err = float(np.max(np.abs(norms - 1.0)))
        if max_err > 1e-3:
            raise EmbeddingValidationError(
                f"Vectors are not L2-normalized (max |norm - 1| = {max_err:.6f})"
            )


def encode_texts(
    model: Any,
    spec: CandidateModelSpec,
    texts: Sequence[str],
    *,
    is_query: bool = False,
    batch_size: int = 32,
) -> np.ndarray:
    """Encode texts in batches with model-specific prefixes and strict validation."""
    if not texts:
        raise EmbeddingValidationError("Cannot encode empty input list")
    if any(not isinstance(t, str) or not t.strip() for t in texts):
        raise EmbeddingValidationError("All input texts must be non-empty strings")

    prepared = prepare_inputs(texts, spec, is_query=is_query)
    vectors = model.encode(
        prepared,
        batch_size=batch_size,
        normalize_embeddings=spec.normalize_embeddings,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    arr = np.asarray(vectors, dtype=np.float32)
    if spec.normalize_embeddings:
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        if np.any(norms <= 1e-8):
            raise EmbeddingValidationError("Model produced zero-norm vectors")
        arr = arr / norms

    validate_embedding_matrix(
        arr,
        expected_dim=spec.expected_dimension,
        expected_count=len(texts),
        require_normalized=spec.normalize_embeddings,
    )
    return arr
