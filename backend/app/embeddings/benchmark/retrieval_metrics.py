"""Deterministic information retrieval metrics (Recall@K, Precision@K, MRR, graded nDCG@K)."""

from __future__ import annotations

import math
from typing import Mapping, Sequence


def recall_at_k(ranked_ids: Sequence[str], relevant_ids: set[str], k: int) -> float:
    """Fraction of relevant items retrieved in top-k."""
    if not relevant_ids or k <= 0:
        return 0.0
    hits = sum(1 for cid in ranked_ids[:k] if cid in relevant_ids)
    return hits / len(relevant_ids)


def precision_at_k(ranked_ids: Sequence[str], relevant_ids: set[str], k: int) -> float:
    """Fraction of top-k retrieved items that are relevant."""
    if k <= 0:
        return 0.0
    top_k = ranked_ids[:k]
    if not top_k:
        return 0.0
    hits = sum(1 for cid in top_k if cid in relevant_ids)
    return hits / k


def reciprocal_rank(ranked_ids: Sequence[str], relevant_ids: set[str]) -> float:
    """1 / rank of the first relevant item (1-indexed), or 0.0 if none."""
    if not relevant_ids:
        return 0.0
    for idx, cid in enumerate(ranked_ids, start=1):
        if cid in relevant_ids:
            return 1.0 / idx
    return 0.0


def ndcg_at_k(
    ranked_ids: Sequence[str],
    relevance_grades: Mapping[str, int | float],
    k: int,
) -> float:
    """Normalized Discounted Cumulative Gain at K using exponential gain (2^rel - 1)."""
    if k <= 0 or not relevance_grades:
        return 0.0

    def _dcg(grades: Sequence[int | float]) -> float:
        total = 0.0
        for idx, rel in enumerate(grades[:k]):
            if rel > 0:
                total += (math.pow(2.0, float(rel)) - 1.0) / math.log2(idx + 2.0)
        return total

    actual_grades = [relevance_grades.get(cid, 0) for cid in ranked_ids[:k]]
    ideal_grades = sorted((g for g in relevance_grades.values() if g > 0), reverse=True)[:k]
    idcg = _dcg(ideal_grades)
    if idcg <= 0.0:
        return 0.0
    return _dcg(actual_grades) / idcg


def compute_query_metrics(
    ranked_ids: Sequence[str],
    relevance_grades: Mapping[str, int | float],
) -> dict[str, float]:
    """Compute full metric suite for a single query."""
    rel_set = {cid for cid, g in relevance_grades.items() if g > 0}
    return {
        "recall_at_5": recall_at_k(ranked_ids, rel_set, 5),
        "recall_at_10": recall_at_k(ranked_ids, rel_set, 10),
        "precision_at_5": precision_at_k(ranked_ids, rel_set, 5),
        "precision_at_10": precision_at_k(ranked_ids, rel_set, 10),
        "mrr": reciprocal_rank(ranked_ids, rel_set),
        "ndcg_at_5": ndcg_at_k(ranked_ids, relevance_grades, 5),
        "ndcg_at_10": ndcg_at_k(ranked_ids, relevance_grades, 10),
    }


def mean_metrics(rows: Sequence[Mapping[str, float]]) -> dict[str, float]:
    """Macro-average metrics over a list of per-query metric dicts."""
    if not rows:
        return {
            "count": 0,
            "recall_at_5": 0.0,
            "recall_at_10": 0.0,
            "precision_at_5": 0.0,
            "precision_at_10": 0.0,
            "mrr": 0.0,
            "ndcg_at_5": 0.0,
            "ndcg_at_10": 0.0,
        }
    keys = ["recall_at_5", "recall_at_10", "precision_at_5", "precision_at_10", "mrr", "ndcg_at_5", "ndcg_at_10"]
    out: dict[str, float] = {"count": len(rows)}
    for k in keys:
        out[k] = round(sum(r[k] for r in rows) / len(rows), 4)
    return out
