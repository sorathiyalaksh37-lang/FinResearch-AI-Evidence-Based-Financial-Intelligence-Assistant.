"""Unit tests for retrieval evaluation metrics and aggregation helpers."""

from __future__ import annotations

import math

from backend.app.retrieval.evaluation import (
    aggregate_metric_rows,
    compute_metrics_at_cutoffs,
    round_robin_baseline_merge,
    summarize_latencies,
)


def test_compute_metrics_at_cutoffs_exact_match() -> None:
    ranked = ["c1", "c2", "c3", "c4", "c5"]
    grades = {"c1": 2, "c3": 1}
    m = compute_metrics_at_cutoffs(ranked, grades)

    assert m["recall_at_5"] == 1.0
    assert m["recall_at_10"] == 1.0
    assert m["recall_at_25"] == 1.0
    assert m["precision_at_5"] == 0.4
    assert m["mrr"] == 1.0
    assert m["hit_at_5"] == 1.0
    assert 0.0 < m["ndcg_at_5"] <= 1.0


def test_compute_metrics_at_cutoffs_empty_and_no_hits() -> None:
    grades = {"c10": 2}
    m_empty = compute_metrics_at_cutoffs([], grades)
    assert m_empty["recall_at_5"] == 0.0
    assert m_empty["mrr"] == 0.0
    assert m_empty["ndcg_at_10"] == 0.0

    m_miss = compute_metrics_at_cutoffs(["c1", "c2", "c3"], grades)
    assert m_miss["recall_at_25"] == 0.0
    assert m_miss["hit_at_25"] == 0.0
    assert m_miss["mrr"] == 0.0


def test_compute_metrics_mrr_second_rank() -> None:
    ranked = ["x1", "c2", "x3"]
    grades = {"c2": 1}
    m = compute_metrics_at_cutoffs(ranked, grades)
    assert math.isclose(m["mrr"], 0.5, rel_tol=1e-4)
    assert m["hit_at_5"] == 1.0
    assert m["recall_at_5"] == 1.0


def test_aggregate_metric_rows() -> None:
    rows = [
        compute_metrics_at_cutoffs(["c1", "c2"], {"c1": 1}),
        compute_metrics_at_cutoffs(["x1", "c2"], {"c2": 1}),
    ]
    agg = aggregate_metric_rows(rows)
    assert agg["count"] == 2
    assert agg["recall_at_5"] == 1.0
    assert agg["mrr"] == 0.75
    assert aggregate_metric_rows([]) == {"count": 0}


def test_round_robin_baseline_merge_deduplicates_and_limits() -> None:
    merged = round_robin_baseline_merge(["a", "b", "c"], ["b", "d", "e"], limit=4)
    assert merged == ["a", "b", "d", "c"]


def test_summarize_latencies() -> None:
    s = summarize_latencies([10.0, 20.0, 30.0, 40.0])
    assert s["count"] == 4
    assert s["min_ms"] == 10.0
    assert s["max_ms"] == 40.0
    assert s["mean_ms"] == 25.0
    assert s["median_ms"] == 25.0
    assert summarize_latencies([]) == {
        "count": 0,
        "mean_ms": 0.0,
        "median_ms": 0.0,
        "p95_ms": 0.0,
        "min_ms": 0.0,
        "max_ms": 0.0,
    }
