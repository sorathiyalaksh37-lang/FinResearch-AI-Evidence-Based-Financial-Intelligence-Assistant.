"""Tests for structured SQL financial metric evaluation suite."""

from __future__ import annotations

from backend.app.retrieval.evaluation import evaluate_sql_metric_suite


def test_sql_metric_evaluation_suite_passes_all_cases() -> None:
    report = evaluate_sql_metric_suite()
    assert report["total_cases"] == 15
    assert report["passed_cases"] == 15
    assert report["accuracy"] == 1.0
    assert report["multi_year_aapl_revenue_count"] == 3
    assert len(report["cases"]) == 15
    assert all(c["passed"] for c in report["cases"])
