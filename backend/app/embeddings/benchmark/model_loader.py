"""Safe model loading, device selection, and metadata verification."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import torch

from backend.app.embeddings.benchmark.model_config import CandidateModelSpec


class ModelLoadError(RuntimeError):
    """Raised when a candidate embedding model fails to load or validate."""


@dataclass
class LoadedCandidateModel:
    model_key: str
    model_id: str
    model: Any
    tokenizer: Any
    revision: str
    actual_dimension: int
    max_seq_length: int
    parameter_count: int | None
    device: str
    load_time_sec: float


def resolve_device(requested: str = "auto") -> str:
    """Resolve inference device deterministically."""
    if requested != "auto":
        return requested
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def _extract_revision(st_model: Any) -> str:
    try:
        first_mod = st_model._first_module()
        cfg = getattr(getattr(first_mod, "auto_model", None), "config", None)
        commit_hash = getattr(cfg, "_commit_hash", None)
        if commit_hash:
            return str(commit_hash)
    except Exception:
        pass
    return "unknown"


def _count_parameters(st_model: Any) -> int | None:
    try:
        return int(sum(p.numel() for p in st_model.parameters()))
    except Exception:
        return None


def load_candidate_model(
    spec: CandidateModelSpec,
    device: str = "auto",
) -> LoadedCandidateModel:
    """Load a SentenceTransformer model, verify dimension, and record metadata."""
    resolved_device = resolve_device(device)
    start = time.perf_counter()
    try:
        from sentence_transformers import SentenceTransformer

        st_model = SentenceTransformer(spec.model_id, device=resolved_device)
    except Exception as exc:
        raise ModelLoadError(
            f"Failed to load model '{spec.model_id}' on '{resolved_device}': {exc}"
        ) from exc
    load_time_sec = time.perf_counter() - start

    actual_dim = st_model.get_sentence_embedding_dimension()
    if actual_dim != spec.expected_dimension:
        raise ModelLoadError(
            f"Model '{spec.model_id}' dimension mismatch: expected {spec.expected_dimension}, got {actual_dim}"
        )

    max_seq_len = int(getattr(st_model, "max_seq_length", spec.declared_max_seq_length))
    tokenizer = getattr(st_model, "tokenizer", None)
    revision = _extract_revision(st_model)
    param_count = _count_parameters(st_model)

    return LoadedCandidateModel(
        model_key=spec.model_key,
        model_id=spec.model_id,
        model=st_model,
        tokenizer=tokenizer,
        revision=revision,
        actual_dimension=int(actual_dim),
        max_seq_length=max_seq_len,
        parameter_count=param_count,
        device=resolved_device,
        load_time_sec=load_time_sec,
    )
