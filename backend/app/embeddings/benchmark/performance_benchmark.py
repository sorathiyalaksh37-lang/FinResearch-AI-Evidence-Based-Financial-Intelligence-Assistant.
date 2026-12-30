"""Performance, latency, memory, and storage benchmarking utilities."""

from __future__ import annotations

import os
import resource
import sys
import time
from typing import Any, Sequence

import numpy as np

from backend.app.embeddings.benchmark.embedding_encoder import encode_texts
from backend.app.embeddings.benchmark.model_config import CandidateModelSpec


def get_process_rss_mb() -> float:
    """Return current process max RSS in MB (macOS ru_maxrss is bytes; Linux is KB)."""
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return rss / (1024.0 * 1024.0)
    return rss / 1024.0


def estimate_raw_float32_storage_bytes(num_vectors: int, dim: int) -> int:
    """Exact raw float32 vector storage size in bytes."""
    return int(num_vectors) * int(dim) * 4


def measure_query_latency(
    model: Any,
    spec: CandidateModelSpec,
    queries: Sequence[str],
    *,
    warmup_runs: int = 3,
    repeats: int = 1,
) -> dict[str, float]:
    """Measure per-query embedding latency (ms) after warm-up."""
    if not queries:
        return {"mean_ms": 0.0, "median_ms": 0.0, "p95_ms": 0.0}

    for i in range(warmup_runs):
        encode_texts(model, spec, [queries[i % len(queries)]], is_query=True, batch_size=1)

    latencies_ms: list[float] = []
    for _ in range(repeats):
        for q in queries:
            t0 = time.perf_counter()
            encode_texts(model, spec, [q], is_query=True, batch_size=1)
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    arr = np.array(latencies_ms, dtype=np.float64)
    return {
        "mean_ms": round(float(np.mean(arr)), 3),
        "median_ms": round(float(np.median(arr)), 3),
        "p95_ms": round(float(np.percentile(arr, 95)), 3),
        "samples": len(latencies_ms),
    }


def dir_size_bytes(path: str) -> int:
    """Total size of files in a directory in bytes."""
    total = 0
    if not os.path.isdir(path):
        return 0
    for entry in os.scandir(path):
        if entry.is_file():
            total += entry.stat().st_size
    return total
