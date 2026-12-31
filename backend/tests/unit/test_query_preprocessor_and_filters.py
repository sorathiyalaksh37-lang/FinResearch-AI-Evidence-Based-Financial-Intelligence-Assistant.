"""Unit tests for Phase 5 Step 5.3 query preprocessing, aliases, intent & shared filters."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.app.retrieval.metadata_filter import SharedMetadataFilter, build_metadata_filter_sql
from backend.app.retrieval.query_preprocessor import QueryIntent, preprocess_query


def test_company_and_ticker_extraction() -> None:
    p1 = preprocess_query("What was Apple Inc.'s revenue in FY2024?")
    assert p1.extracted_tickers == ["AAPL"]
    assert p1.extracted_companies == ["Apple Inc."]
    assert p1.fiscal_years == ["FY2024"]
    assert p1.query_intent == QueryIntent.METRIC_LOOKUP

    p2 = preprocess_query("Compare Reliance Industries and Tata Consultancy Services in FY2025")
    assert set(p2.extracted_tickers) == {"RELIANCE", "TCS"}
    assert p2.query_intent == QueryIntent.COMPANY_COMPARISON

    # Unsupported company must not silently fall back to all companies
    p_unk = preprocess_query("What was Alphabet revenue in FY2024?")
    assert p_unk.is_valid is False
    assert p_unk.unresolved_companies == ["Alphabet"]
    assert p_unk.query_intent == QueryIntent.AMBIGUOUS_QUERY


def test_fiscal_year_extraction_ranges_duplicates_and_ambiguity() -> None:
    p_range = preprocess_query("Compare Apple revenue from FY2024 to FY2026")
    assert p_range.fiscal_years == ["FY2024", "FY2025", "FY2026"]
    assert p_range.query_intent == QueryIntent.YEAR_COMPARISON

    p_dup = preprocess_query("Compare FY2024 and FY2024 for MSFT")
    assert p_dup.fiscal_years == ["FY2024"]
    assert any("Duplicate" in a for a in p_dup.ambiguity_flags)

    p_2d = preprocess_query("What was Apple revenue in FY24?")
    assert p_2d.fiscal_years == []
    assert any("two-digit" in a for a in p_2d.ambiguity_flags)

    p_unsup = preprocess_query("What was Apple revenue in FY2020?")
    assert p_unsup.is_valid is False
    assert p_unsup.unsupported_years == ["FY2020"]


def test_metric_aliases_and_distinct_metrics() -> None:
    p_rev = preprocess_query("Show Apple net sales and diluted earnings per share in FY2024")
    assert "REVENUE" in p_rev.financial_metrics
    assert "DILUTED_EPS" in p_rev.financial_metrics
    assert "net sales" in p_rev.metric_aliases

    p_op = preprocess_query("What was Microsoft operating profit and cash flow from operating activities?")
    assert "OPERATING_INCOME" in p_op.financial_metrics
    assert "OPERATING_CASH_FLOW" in p_op.financial_metrics
    assert "NET_INCOME" not in p_op.financial_metrics


def test_reporting_basis_currency_and_conflict_detection() -> None:
    p_cons = preprocess_query("What was Reliance consolidated revenue in FY2026?")
    assert p_cons.reporting_basis == "CONSOLIDATED"
    assert p_cons.metadata_filters.reporting_bases == ["CONSOLIDATED"]

    p_stnd = preprocess_query("Show TCS standalone revenue in FY2025 in INR under Ind AS")
    assert p_stnd.reporting_basis == "STANDALONE"
    assert p_stnd.currency == "INR"
    assert p_stnd.accounting_standard == "Ind AS"

    # Conflicting bases
    p_both_err = preprocess_query("Show consolidated and standalone revenue as one figure")
    assert p_both_err.is_valid is False
    assert p_both_err.query_intent == QueryIntent.AMBIGUOUS_QUERY

    # Conflicting currency across Apple (USD) and Reliance (INR)
    p_cur_err = preprocess_query("Compare Apple's revenue and Reliance's revenue in USD")
    assert p_cur_err.is_valid is False
    assert any("Currency" in e for e in p_cur_err.validation_errors)

    # Unspecified pronoun context
    p_pron = preprocess_query("What was its revenue?")
    assert p_pron.query_intent == QueryIntent.AMBIGUOUS_QUERY
    assert any("pronoun" in a.lower() for a in p_pron.ambiguity_flags)


def test_all_intents_and_shared_filter_validation() -> None:
    assert preprocess_query("Compare Reliance and TCS consolidated revenue for FY2025 and FY2026").query_intent == QueryIntent.MULTI_COMPANY_MULTI_YEAR_COMPARISON
    assert preprocess_query("Explain Microsoft's major business risks").query_intent == QueryIntent.RISK_DISCLOSURE
    assert preprocess_query("How does Microsoft recognize revenue under its accounting policy?").query_intent == QueryIntent.ACCOUNTING_POLICY
    assert preprocess_query("Show operating cash flows").query_intent == QueryIntent.FINANCIAL_STATEMENT_LOOKUP
    assert preprocess_query("Tell me about Apple FY2024").query_intent == QueryIntent.NARRATIVE_RESEARCH
    assert preprocess_query("annual report overview").query_intent == QueryIntent.GENERAL_DOCUMENT_SEARCH

    f = SharedMetadataFilter(ticker_symbols=["aapl", "msft"], fiscal_years=["FY2024", "FY2025"])
    sql, params = build_metadata_filter_sql(f, table_alias="dc")
    assert "dc.ticker_symbol = ANY(%s)" in sql
    assert "dc.fiscal_year = ANY(%s)" in sql
    assert params == [["AAPL", "MSFT"], ["FY2024", "FY2025"]]

    with pytest.raises(ValidationError):
        SharedMetadataFilter(ticker_symbols=["GOOG"])
    with pytest.raises(ValidationError):
        SharedMetadataFilter(reporting_currencies=["EUR"])
