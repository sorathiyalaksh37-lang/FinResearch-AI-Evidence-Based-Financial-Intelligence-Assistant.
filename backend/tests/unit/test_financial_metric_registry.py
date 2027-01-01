"""Unit tests for Phase 5 Step 5.6 canonical financial metric registry."""

from __future__ import annotations

from backend.app.retrieval.financial_metric_registry import (
    CANONICAL_METRICS,
    map_ixbrl_concept,
    map_pdf_row_label,
)


def test_ixbrl_concept_mappings_and_eps_separation() -> None:
    rev = map_ixbrl_concept("us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax")
    assert rev is not None and rev.metric_code == "REVENUE"

    dil = map_ixbrl_concept("us-gaap:EarningsPerShareDiluted")
    bas = map_ixbrl_concept("us-gaap:EarningsPerShareBasic")
    assert dil is not None and bas is not None
    assert dil.metric_code == "DILUTED_EPS"
    assert bas.metric_code == "BASIC_EPS"

    assert map_ixbrl_concept("us-gaap:UnknownCustomConcept") is None


def test_pdf_row_label_mappings_exclude_ambiguous_labels() -> None:
    assert map_pdf_row_label("Revenue from operations").metric_code == "REVENUE"  # type: ignore[union-attr]
    assert map_pdf_row_label("Profit for the year").metric_code == "NET_INCOME"  # type: ignore[union-attr]
    assert map_pdf_row_label("Tax expense").metric_code == "INCOME_TAX_EXPENSE"  # type: ignore[union-attr]
    # 'Total income' and 'Other income' must NOT map to REVENUE
    assert map_pdf_row_label("Total income") is None
    assert map_pdf_row_label("Other income") is None
    assert map_pdf_row_label("Profit before finance costs, exceptional items and tax") is None
    assert "FREE_CASH_FLOW" in CANONICAL_METRICS
