"""Unit tests for Phase 5 Step 5.6 SQL financial metric retrieval & conflict detection."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

from backend.app.retrieval.financial_metric_retrieval import (
    FinancialMetricQuery,
    FinancialMetricRetrievalStatus,
    retrieve_financial_metrics,
    retrieve_metrics_for_query,
)


def _db_row(
    metric_id: int = 1,
    doc_id: str = "aapl-10k-fy2024",
    ticker: str = "AAPL",
    code: str = "REVENUE",
    fy: str = "FY2024",
    val: Decimal = Decimal("391035000000"),
    basis: str = "CONSOLIDATED",
) -> tuple:
    return (
        metric_id, doc_id, ticker, "Apple Inc.", code, "Revenue / Net Sales",
        "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax", "391,035", val,
        "USD", "USD", Decimal("1000000"), fy, date(2023, 10, 1), date(2024, 9, 28),
        "duration", basis, "U.S. GAAP", "HTML_IXBRL", None, None, "#f-1",
        "0000320193-24-000123", "f-1", "VERIFIED", False,
    )


def test_unsupported_metric_and_ambiguous_nl_query() -> None:
    res = retrieve_financial_metrics(FinancialMetricQuery(metric_codes=["UNKNOWN_METRIC"]))
    assert res.status == FinancialMetricRetrievalStatus.UNSUPPORTED_METRIC

    amb = retrieve_metrics_for_query("What was its revenue?")
    assert amb.status == FinancialMetricRetrievalStatus.AMBIGUOUS_QUERY

    unsup_nl = retrieve_metrics_for_query("Explain Apple's supply chain risks in FY2024")
    assert unsup_nl.status == FinancialMetricRetrievalStatus.UNSUPPORTED_METRIC


def test_conflict_detection_and_db_error_handling() -> None:
    mock_cur = MagicMock()
    mock_cur.fetchall.return_value = [
        _db_row(1, val=Decimal("391035000000")),
        _db_row(2, val=Decimal("392000000000")),
    ]
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur

    with patch("backend.app.retrieval.financial_metric_retrieval.get_pooled_connection") as gp:
        gp.return_value.__enter__.return_value = mock_conn
        res = retrieve_financial_metrics(FinancialMetricQuery(ticker_symbols=["AAPL"], metric_codes=["REVENUE"]))
    assert res.status == FinancialMetricRetrievalStatus.CONFLICT_DETECTED
    assert len(res.conflicts) == 1

    with patch("backend.app.retrieval.financial_metric_retrieval.get_pooled_connection", side_effect=RuntimeError("db down")):
        err = retrieve_financial_metrics(FinancialMetricQuery(ticker_symbols=["AAPL"], metric_codes=["REVENUE"]))
    assert err.status == FinancialMetricRetrievalStatus.DB_ERROR
