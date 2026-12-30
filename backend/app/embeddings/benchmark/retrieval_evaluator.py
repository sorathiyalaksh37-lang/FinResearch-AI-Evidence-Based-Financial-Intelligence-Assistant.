"""Semantic retrieval evaluator with cosine similarity and deterministic tie-breaking."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Mapping, Sequence

import numpy as np

from backend.app.embeddings.benchmark.retrieval_metrics import compute_query_metrics, mean_metrics


class GroundTruthValidationError(ValueError):
    """Raised when ground-truth query references unknown chunk IDs or invalid grades."""


def validate_ground_truth_queries(
    queries: Sequence[Mapping[str, Any]],
    corpus_chunk_ids: set[str],
) -> None:
    """Verify every ground-truth chunk_id exists in the corpus and has positive relevance."""
    for q in queries:
        qid = q.get("query_id", "<unknown>")
        rel_chunks = q.get("relevant_chunks", [])
        if not rel_chunks:
            raise GroundTruthValidationError(f"Query {qid} has no relevant_chunks")
        for item in rel_chunks:
            cid = item["chunk_id"]
            if cid not in corpus_chunk_ids:
                raise GroundTruthValidationError(
                    f"Query {qid} references unknown chunk_id '{cid}'"
                )
            if item.get("relevance_grade", 0) <= 0:
                raise GroundTruthValidationError(
                    f"Query {qid} chunk '{cid}' has non-positive relevance_grade"
                )


def rank_corpus(
    query_vec: np.ndarray,
    doc_vecs: np.ndarray,
    doc_ids: Sequence[str],
    top_k: int | None = None,
) -> list[tuple[str, float]]:
    """Rank corpus chunks by cosine similarity with deterministic (-score, chunk_id) tie-breaking."""
    if len(doc_ids) != doc_vecs.shape[0]:
        raise ValueError("doc_ids length must match doc_vecs rows")
    scores = doc_vecs @ query_vec
    order = sorted(
        range(len(doc_ids)),
        key=lambda i: (-float(scores[i]), doc_ids[i]),
    )
    if top_k is not None:
        order = order[:top_k]
    return [(doc_ids[i], float(scores[i])) for i in order]


def evaluate_retrieval(
    queries: Sequence[Mapping[str, Any]],
    query_vecs: np.ndarray,
    doc_vecs: np.ndarray,
    doc_ids: Sequence[str],
) -> dict[str, Any]:
    """Run full retrieval evaluation and aggregate overall + breakdown metrics."""
    corpus_set = set(doc_ids)
    validate_ground_truth_queries(queries, corpus_set)

    if query_vecs.shape[0] != len(queries):
        raise ValueError("query_vecs row count must match queries length")
    if query_vecs.shape[1] != doc_vecs.shape[1]:
        raise ValueError(
            f"Vector dimension mismatch: query {query_vecs.shape[1]} vs doc {doc_vecs.shape[1]}"
        )

    per_query_results: list[dict[str, Any]] = []
    by_company: dict[str, list[dict[str, float]]] = defaultdict(list)
    by_chunk_type: dict[str, list[dict[str, float]]] = defaultdict(list)
    by_category: dict[str, list[dict[str, float]]] = defaultdict(list)
    multi_evidence_rows: list[dict[str, float]] = []
    multi_doc_rows: list[dict[str, float]] = []
    scope_sensitive_rows: list[dict[str, float]] = []

    for idx, q in enumerate(queries):
        ranked = rank_corpus(query_vecs[idx], doc_vecs, doc_ids, top_k=10)
        ranked_ids = [cid for cid, _ in ranked]
        grades = {item["chunk_id"]: item["relevance_grade"] for item in q["relevant_chunks"]}
        metrics = compute_query_metrics(ranked_ids, grades)

        per_query_results.append({
            "query_id": q["query_id"],
            "query_category": q["query_category"],
            "companies": q["companies"],
            "expected_reporting_basis": q.get("expected_reporting_basis"),
            "multi_evidence": q.get("multi_evidence", False),
            "multi_document": q.get("multi_document", False),
            "top_10": [{"chunk_id": cid, "score": round(score, 6)} for cid, score in ranked],
            "metrics": metrics,
        })

        by_category[q["query_category"]].append(metrics)
        for comp in q["companies"]:
            by_company[comp].append(metrics)
        seen_types = {item["chunk_type"] for item in q["relevant_chunks"]}
        for ct in seen_types:
            by_chunk_type[ct].append(metrics)

        if q.get("multi_evidence"):
            multi_evidence_rows.append(metrics)
        if q.get("multi_document"):
            multi_doc_rows.append(metrics)
        if q["query_category"] == "reporting_scope" or q.get("expected_reporting_basis") in {"STANDALONE", "MIXED"}:
            scope_sensitive_rows.append(metrics)

    all_metrics = [r["metrics"] for r in per_query_results]
    return {
        "overall": mean_metrics(all_metrics),
        "by_company": {k: mean_metrics(v) for k, v in sorted(by_company.items())},
        "by_chunk_type": {k: mean_metrics(v) for k, v in sorted(by_chunk_type.items())},
        "by_category": {k: mean_metrics(v) for k, v in sorted(by_category.items())},
        "subsets": {
            "exact_metric": mean_metrics(by_category.get("exact_metric", [])),
            "multi_evidence": mean_metrics(multi_evidence_rows),
            "multi_document": mean_metrics(multi_doc_rows),
            "reporting_scope_sensitive": mean_metrics(scope_sensitive_rows),
        },
        "per_query": per_query_results,
    }
