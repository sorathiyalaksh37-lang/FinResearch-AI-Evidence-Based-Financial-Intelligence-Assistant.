"""Unit tests for Phase 5 Step 5.2 FTS query normalization, filters, config, and validation."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings
from backend.app.retrieval.fts_search import (
    FTSSearchError,
    FTSSearchFilters,
    _build_filter_sql,
    normalize_fts_query,
    search_fts,
)


def test_fts_query_normalization_and_unusable_inputs() -> None:
    assert normalize_fts_query("operating income") == "operating income"
    assert normalize_fts_query('  "net sales" AAPL  ') == '"net sales" AAPL'
    assert normalize_fts_query("") is None
    assert normalize_fts_query("   \t\n  ") is None
    assert normalize_fts_query("!!! --- ???") is None
    assert normalize_fts_query("a" * 1001, max_length=1000) is None
    assert normalize_fts_query(None) is None
    # SQL injection string stays safely treated as plain query text (never concatenated)
    inj = "revenue'; DROP TABLE document_chunks; --"
    assert normalize_fts_query(inj) == inj


def test_fts_filter_sql_builder_and_parameterization() -> None:
    sql, params = _build_filter_sql(None)
    assert sql == "" and params == []

    f = FTSSearchFilters(
        ticker_symbol="AAPL",
        fiscal_year="FY2024",
        reporting_currency="USD",
        accounting_standard="U.S. GAAP",
        reporting_basis="CONSOLIDATED",
        chunk_type="table",
        document_id="aapl-10k-fy2024",
    )
    sql2, params2 = _build_filter_sql(f)
    assert sql2.count("%s") == 7
    assert "AAPL" not in sql2
    assert params2 == [
        "AAPL",
        "FY2024",
        "USD",
        "U.S. GAAP",
        "CONSOLIDATED",
        "table",
        "aapl-10k-fy2024",
    ]


def test_fts_settings_validation_and_top_k_bounds() -> None:
    s = Settings(FTS_TOP_K=40, FTS_MAX_TOP_K=200, FTS_TEXT_SEARCH_CONFIG="english")
    assert s.fts_top_k == 40

    with pytest.raises(ValidationError, match="FTS_TOP_K"):
        Settings(FTS_TOP_K=250, FTS_MAX_TOP_K=200)
    with pytest.raises(ValidationError, match="FTS_TEXT_SEARCH_CONFIG"):
        Settings(FTS_TEXT_SEARCH_CONFIG="invalid_cfg")

    with pytest.raises(FTSSearchError, match="top_k"):
        search_fts("revenue", top_k=0)
    with pytest.raises(FTSSearchError, match="top_k"):
        search_fts("revenue", top_k=999)


def test_unusable_query_returns_empty_without_db_call() -> None:
    with patch("backend.app.retrieval.fts_search.get_pooled_connection") as gp:
        assert search_fts("   ") == []
        assert search_fts("!!!") == []
        gp.assert_not_called()


def test_search_fts_maps_result_and_preserves_null_citations() -> None:
    mock_cur = MagicMock()
    mock_cur.fetchall.return_value = [
        (
            "aapl-10k-fy2024:table:00108:a046c45fb5a8",
            "aapl-10k-fy2024",
            0.421234,
            "Products and Services net sales",
            "Item 8. Financial Statements",
            "AAPL",
            "FY2024",
            "USD",
            "U.S. GAAP",
            "CONSOLIDATED",
            "table",
            "2023-10-01 to 2024-09-28",
            "Apple Inc.",
            "SECTION_AND_HTML_ANCHOR",
            None,
            [],
            "#dom_block_300",
            "0000320193-24-000123",
            "aapl-10k-fy2024_t0015",
        )
    ]
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur

    with patch("backend.app.retrieval.fts_search.get_pooled_connection") as gp:
        gp.return_value.__enter__.return_value = mock_conn
        res = search_fts('"net sales"', filters=FTSSearchFilters(ticker_symbol="AAPL"), top_k=5)

    assert len(res) == 1
    assert res[0].fts_rank == 0.421234
    assert res[0].page_number is None
    assert res[0].html_anchor == "#dom_block_300"
    mock_conn.commit.assert_called_once()
