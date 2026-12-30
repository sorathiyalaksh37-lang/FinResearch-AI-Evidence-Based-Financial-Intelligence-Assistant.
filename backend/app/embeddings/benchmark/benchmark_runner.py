"""CLI orchestrator for Phase 4 Step 4.4 embedding model benchmarking."""

from __future__ import annotations

import argparse
import glob
import json
import os
import platform
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

from backend.app.embeddings.benchmark.embedding_encoder import (
    audit_sequence_lengths,
    encode_texts,
    validate_embedding_matrix,
)
from backend.app.embeddings.benchmark.model_config import CANDIDATE_MODELS, CandidateModelSpec
from backend.app.embeddings.benchmark.model_loader import ModelLoadError, load_candidate_model
from backend.app.embeddings.benchmark.performance_benchmark import (
    dir_size_bytes,
    estimate_raw_float32_storage_bytes,
    get_process_rss_mb,
    measure_query_latency,
)
from backend.app.embeddings.benchmark.retrieval_evaluator import (
    evaluate_retrieval,
    validate_ground_truth_queries,
)

DEFAULT_CHUNKS_DIR = "data/processed/chunks"
DEFAULT_QUERIES_PATH = "data/metadata/embedding_benchmark_queries.jsonl"
DEFAULT_OUTPUT_DIR = "data/processed/embedding_benchmark"


def load_corpus_chunks(chunks_dir: str = DEFAULT_CHUNKS_DIR) -> tuple[list[str], list[str]]:
    """Load all chunk_ids and contents in deterministic file/line order."""
    chunk_ids: list[str] = []
    contents: list[str] = []
    for path in sorted(glob.glob(os.path.join(chunks_dir, "*.jsonl"))):
        with open(path, encoding="utf-8") as f:
            for line in f:
                rec = json.loads(line)
                chunk_ids.append(rec["chunk_id"])
                contents.append(rec["content"])
    return chunk_ids, contents


def load_benchmark_queries(queries_path: str = DEFAULT_QUERIES_PATH) -> list[dict[str, Any]]:
    """Load ground-truth queries from JSONL."""
    queries: list[dict[str, Any]] = []
    with open(queries_path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                queries.append(json.loads(line))
    return queries


def collect_environment_info() -> dict[str, Any]:
    import sentence_transformers
    import torch
    import transformers

    return {
        "os": platform.platform(),
        "python_version": sys.version.split()[0],
        "torch_version": torch.__version__,
        "sentence_transformers_version": sentence_transformers.__version__,
        "transformers_version": transformers.__version__,
        "cuda_available": torch.cuda.is_available(),
        "mps_available": torch.backends.mps.is_available(),
    }


def benchmark_single_model(
    spec: CandidateModelSpec,
    chunk_ids: list[str],
    chunk_texts: list[str],
    queries: list[dict[str, Any]],
    *,
    output_dir: str,
    batch_size: int = 32,
    device: str = "auto",
) -> dict[str, Any]:
    """Benchmark one candidate model end-to-end and write isolated artifacts."""
    model_dir = os.path.join(output_dir, spec.model_key)
    os.makedirs(model_dir, exist_ok=True)

    try:
        loaded = load_candidate_model(spec, device=device)
    except ModelLoadError as exc:
        err_result = {
            "model_key": spec.model_key,
            "model_id": spec.model_id,
            "status": "FAILED",
            "error": str(exc),
        }
        with open(os.path.join(model_dir, "metadata.json"), "w", encoding="utf-8") as f:
            json.dump(err_result, f, indent=2)
        return err_result

    # Sequence-length audit (no silent truncation)
    query_texts = [q["query_text"] for q in queries]
    doc_seq_audit = audit_sequence_lengths(
        chunk_texts, loaded.tokenizer, loaded.max_seq_length, prefix=spec.passage_prefix
    )
    query_seq_audit = audit_sequence_lengths(
        query_texts, loaded.tokenizer, loaded.max_seq_length, prefix=spec.query_prefix
    )

    # Warm-up before corpus encoding
    _ = encode_texts(loaded.model, spec, chunk_texts[:min(8, len(chunk_texts))], is_query=False, batch_size=batch_size)

    t0 = time.perf_counter()
    doc_vecs = encode_texts(loaded.model, spec, chunk_texts, is_query=False, batch_size=batch_size)
    corpus_encode_sec = time.perf_counter() - t0
    chunks_per_sec = len(chunk_texts) / corpus_encode_sec if corpus_encode_sec > 0 else 0.0

    query_vecs = encode_texts(loaded.model, spec, query_texts, is_query=True, batch_size=batch_size)
    latency = measure_query_latency(loaded.model, spec, query_texts, warmup_runs=3, repeats=1)

    # Fairness & validity checks
    validate_embedding_matrix(
        doc_vecs,
        expected_dim=loaded.actual_dimension,
        expected_count=len(chunk_texts),
        require_normalized=spec.normalize_embeddings,
    )
    validate_embedding_matrix(
        query_vecs,
        expected_dim=loaded.actual_dimension,
        expected_count=len(query_texts),
        require_normalized=spec.normalize_embeddings,
    )

    eval_out = evaluate_retrieval(queries, query_vecs, doc_vecs, chunk_ids)

    # Save isolated artifacts
    np.save(os.path.join(model_dir, "embeddings.npy"), doc_vecs)
    with open(os.path.join(model_dir, "chunk_ids.json"), "w", encoding="utf-8") as f:
        json.dump(chunk_ids, f)
    with open(os.path.join(model_dir, "per_query_results.json"), "w", encoding="utf-8") as f:
        json.dump(eval_out["per_query"], f, indent=2)

    raw_storage_bytes = estimate_raw_float32_storage_bytes(len(chunk_texts), loaded.actual_dimension)
    metrics_payload = {
        "overall": eval_out["overall"],
        "by_company": eval_out["by_company"],
        "by_chunk_type": eval_out["by_chunk_type"],
        "by_category": eval_out["by_category"],
        "subsets": eval_out["subsets"],
    }
    with open(os.path.join(model_dir, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics_payload, f, indent=2)

    metadata_payload = {
        "model_key": spec.model_key,
        "model_id": spec.model_id,
        "revision": loaded.revision,
        "status": "VALID",
        "device": loaded.device,
        "precision": spec.precision,
        "batch_size": batch_size,
        "dimension": loaded.actual_dimension,
        "max_seq_length": loaded.max_seq_length,
        "parameter_count": loaded.parameter_count,
        "query_prefix": spec.query_prefix,
        "passage_prefix": spec.passage_prefix,
        "normalize_embeddings": spec.normalize_embeddings,
        "pooling_mode": spec.pooling_mode,
        "corpus_chunks": len(chunk_texts),
        "benchmark_queries": len(queries),
        "doc_sequence_audit": doc_seq_audit.__dict__,
        "query_sequence_audit": query_seq_audit.__dict__,
        "performance": {
            "load_time_sec": round(loaded.load_time_sec, 3),
            "corpus_encode_time_sec": round(corpus_encode_sec, 3),
            "chunks_per_sec": round(chunks_per_sec, 2),
            "query_latency_ms": latency,
            "process_max_rss_mb": round(get_process_rss_mb(), 2),
            "estimated_raw_float32_bytes": raw_storage_bytes,
            "estimated_raw_float32_mb": round(raw_storage_bytes / (1024 * 1024), 2),
        },
        "fairness_checks": {
            "same_corpus_count": len(chunk_texts) == 15804,
            "same_query_count": len(queries),
            "dimension_verified": doc_vecs.shape[1] == spec.expected_dimension,
            "finite_values": bool(np.all(np.isfinite(doc_vecs)) and np.all(np.isfinite(query_vecs))),
            "normalized": spec.normalize_embeddings,
            "truncation_reported": True,
        },
    }
    with open(os.path.join(model_dir, "metadata.json"), "w", encoding="utf-8") as f:
        json.dump(metadata_payload, f, indent=2)

    metadata_payload["performance"]["artifact_dir_bytes"] = dir_size_bytes(model_dir)
    metadata_payload["performance"]["artifact_dir_mb"] = round(
        metadata_payload["performance"]["artifact_dir_bytes"] / (1024 * 1024), 2
    )
    with open(os.path.join(model_dir, "metadata.json"), "w", encoding="utf-8") as f:
        json.dump(metadata_payload, f, indent=2)

    return {"metadata": metadata_payload, "metrics": metrics_payload}


def run_benchmark(
    model_keys: list[str],
    *,
    chunks_dir: str = DEFAULT_CHUNKS_DIR,
    queries_path: str = DEFAULT_QUERIES_PATH,
    output_dir: str = DEFAULT_OUTPUT_DIR,
    batch_size: int = 32,
    device: str = "auto",
) -> dict[str, Any]:
    os.makedirs(output_dir, exist_ok=True)
    chunk_ids, chunk_texts = load_corpus_chunks(chunks_dir)
    queries = load_benchmark_queries(queries_path)
    validate_ground_truth_queries(queries, set(chunk_ids))

    summary: dict[str, Any] = {
        "environment": collect_environment_info(),
        "corpus_chunks": len(chunk_ids),
        "benchmark_queries": len(queries),
        "batch_size": batch_size,
        "models": {},
    }

    for key in model_keys:
        if key not in CANDIDATE_MODELS:
            raise ValueError(f"Unknown candidate model key '{key}'")
        spec = CANDIDATE_MODELS[key]
        print(f"=== Benchmarking {spec.model_key} ({spec.model_id}) ===", flush=True)
        res = benchmark_single_model(
            spec,
            chunk_ids,
            chunk_texts,
            queries,
            output_dir=output_dir,
            batch_size=batch_size,
            device=device,
        )
        summary["models"][key] = res

    with open(os.path.join(output_dir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run FinResearch AI Step 4.4 embedding benchmark.")
    parser.add_argument(
        "--models",
        nargs="+",
        default=list(CANDIDATE_MODELS.keys()),
        help="Candidate model keys to benchmark.",
    )
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--device", type=str, default="auto")
    parser.add_argument("--output-dir", type=str, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    summary = run_benchmark(
        args.models,
        output_dir=args.output_dir,
        batch_size=args.batch_size,
        device=args.device,
    )
    for k, v in summary["models"].items():
        if "metrics" in v:
            ov = v["metrics"]["overall"]
            perf = v["metadata"]["performance"]
            print(
                f"{k}: R@5={ov['recall_at_5']} R@10={ov['recall_at_10']} "
                f"MRR={ov['mrr']} nDCG@10={ov['ndcg_at_10']} | "
                f"{perf['chunks_per_sec']} chunks/s | med_lat={perf['query_latency_ms']['median_ms']}ms"
            )
        else:
            print(f"{k}: FAILED - {v.get('error')}")


if __name__ == "__main__":
    main()
