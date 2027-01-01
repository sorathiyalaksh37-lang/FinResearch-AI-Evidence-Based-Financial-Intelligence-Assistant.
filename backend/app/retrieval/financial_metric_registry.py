"""Deterministic canonical financial metric registry & concept/row-label mappings (Phase 5, Step 5.6)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CanonicalMetricSpec:
    metric_code: str
    display_name: str
    required_period_type: str  # "duration" | "instant"
    expected_unit_type: str    # "monetary" | "per_share"
    ixbrl_concepts: tuple[str, ...]
    pdf_row_labels: tuple[str, ...]
    applicable_formats: tuple[str, ...]
    mapping_rule: str
    known_ambiguity: str | None = None


CANONICAL_METRICS: dict[str, CanonicalMetricSpec] = {
    "REVENUE": CanonicalMetricSpec(
        metric_code="REVENUE",
        display_name="Revenue / Net Sales",
        required_period_type="duration",
        expected_unit_type="monetary",
        ixbrl_concepts=(
            "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
            "us-gaap:Revenues",
            "us-gaap:SalesRevenueNet",
        ),
        pdf_row_labels=("revenue from operations",),
        applicable_formats=("HTML_IXBRL", "PDF"),
        mapping_rule="Maps primary operating revenue / net sales; excludes 'Other income' and 'Total income'.",
        known_ambiguity="Indian Ind AS reports distinguish 'Revenue from operations' from 'Total income'; only 'Revenue from operations' maps to REVENUE.",
    ),
    "COST_OF_REVENUE": CanonicalMetricSpec(
        metric_code="COST_OF_REVENUE",
        display_name="Cost of Revenue / Cost of Sales",
        required_period_type="duration",
        expected_unit_type="monetary",
        ixbrl_concepts=(
            "us-gaap:CostOfGoodsAndServicesSold",
            "us-gaap:CostOfRevenue",
        ),
        pdf_row_labels=(),
        applicable_formats=("HTML_IXBRL",),
        mapping_rule="Maps primary US GAAP cost of goods and services sold / cost of revenue.",
    ),
    "GROSS_PROFIT": CanonicalMetricSpec(
        metric_code="GROSS_PROFIT",
        display_name="Gross Profit",
        required_period_type="duration",
        expected_unit_type="monetary",
        ixbrl_concepts=("us-gaap:GrossProfit",),
        pdf_row_labels=(),
        applicable_formats=("HTML_IXBRL",),
        mapping_rule="Maps US GAAP GrossProfit duration facts.",
    ),
    "OPERATING_EXPENSES": CanonicalMetricSpec(
        metric_code="OPERATING_EXPENSES",
        display_name="Operating / Total Expenses",
        required_period_type="duration",
        expected_unit_type="monetary",
        ixbrl_concepts=("us-gaap:OperatingExpenses",),
        pdf_row_labels=("total expenses",),
        applicable_formats=("HTML_IXBRL", "PDF"),
        mapping_rule="Maps US GAAP OperatingExpenses and Ind AS summary 'Total expenses'.",
    ),
    "OPERATING_INCOME": CanonicalMetricSpec(
        metric_code="OPERATING_INCOME",
        display_name="Operating Income",
        required_period_type="duration",
        expected_unit_type="monetary",
        ixbrl_concepts=("us-gaap:OperatingIncomeLoss",),
        pdf_row_labels=(),
        applicable_formats=("HTML_IXBRL",),
        mapping_rule="Maps US GAAP OperatingIncomeLoss; does not blindly map Ind AS PBT before finance costs.",
        known_ambiguity="Indian Ind AS summaries report 'Profit before finance costs, exceptional items and tax' rather than US GAAP operating income; kept distinct.",
    ),
    "NET_INCOME": CanonicalMetricSpec(
        metric_code="NET_INCOME",
        display_name="Net Income / Profit for the Year",
        required_period_type="duration",
        expected_unit_type="monetary",
        ixbrl_concepts=("us-gaap:NetIncomeLoss",),
        pdf_row_labels=("profit for the year",),
        applicable_formats=("HTML_IXBRL", "PDF"),
        mapping_rule="Maps US GAAP NetIncomeLoss and Ind AS 'Profit for the year'.",
    ),
    "DILUTED_EPS": CanonicalMetricSpec(
        metric_code="DILUTED_EPS",
        display_name="Diluted Earnings Per Share",
        required_period_type="duration",
        expected_unit_type="per_share",
        ixbrl_concepts=("us-gaap:EarningsPerShareDiluted",),
        pdf_row_labels=(),
        applicable_formats=("HTML_IXBRL",),
        mapping_rule="Strictly separate from BASIC_EPS; requires per-share unit.",
    ),
    "BASIC_EPS": CanonicalMetricSpec(
        metric_code="BASIC_EPS",
        display_name="Basic Earnings Per Share",
        required_period_type="duration",
        expected_unit_type="per_share",
        ixbrl_concepts=("us-gaap:EarningsPerShareBasic",),
        pdf_row_labels=(),
        applicable_formats=("HTML_IXBRL",),
        mapping_rule="Strictly separate from DILUTED_EPS; requires per-share unit.",
    ),
    "TOTAL_ASSETS": CanonicalMetricSpec(
        metric_code="TOTAL_ASSETS",
        display_name="Total Assets",
        required_period_type="instant",
        expected_unit_type="monetary",
        ixbrl_concepts=("us-gaap:Assets",),
        pdf_row_labels=(),
        applicable_formats=("HTML_IXBRL",),
        mapping_rule="Instant balance-sheet total assets.",
    ),
    "TOTAL_LIABILITIES": CanonicalMetricSpec(
        metric_code="TOTAL_LIABILITIES",
        display_name="Total Liabilities",
        required_period_type="instant",
        expected_unit_type="monetary",
        ixbrl_concepts=("us-gaap:Liabilities",),
        pdf_row_labels=(),
        applicable_formats=("HTML_IXBRL",),
        mapping_rule="Instant balance-sheet total liabilities.",
    ),
    "TOTAL_EQUITY": CanonicalMetricSpec(
        metric_code="TOTAL_EQUITY",
        display_name="Total Stockholders' Equity",
        required_period_type="instant",
        expected_unit_type="monetary",
        ixbrl_concepts=("us-gaap:StockholdersEquity",),
        pdf_row_labels=(),
        applicable_formats=("HTML_IXBRL",),
        mapping_rule="Instant balance-sheet stockholders' equity.",
    ),
    "OPERATING_CASH_FLOW": CanonicalMetricSpec(
        metric_code="OPERATING_CASH_FLOW",
        display_name="Cash Flow from Operating Activities",
        required_period_type="duration",
        expected_unit_type="monetary",
        ixbrl_concepts=("us-gaap:NetCashProvidedByUsedInOperatingActivities",),
        pdf_row_labels=(),
        applicable_formats=("HTML_IXBRL",),
        mapping_rule="Duration operating cash flow from consolidated cash flow statement.",
    ),
    "CAPITAL_EXPENDITURE": CanonicalMetricSpec(
        metric_code="CAPITAL_EXPENDITURE",
        display_name="Capital Expenditure",
        required_period_type="duration",
        expected_unit_type="monetary",
        ixbrl_concepts=("us-gaap:PaymentsToAcquirePropertyPlantAndEquipment",),
        pdf_row_labels=(),
        applicable_formats=("HTML_IXBRL",),
        mapping_rule="Duration payments to acquire property, plant and equipment.",
    ),
    "FREE_CASH_FLOW": CanonicalMetricSpec(
        metric_code="FREE_CASH_FLOW",
        display_name="Free Cash Flow",
        required_period_type="duration",
        expected_unit_type="monetary",
        ixbrl_concepts=(),
        pdf_row_labels=(),
        applicable_formats=(),
        mapping_rule="Not directly reported as a standardized US GAAP/Ind AS primary tag; unavailable without explicit derivation.",
    ),
    "INCOME_TAX_EXPENSE": CanonicalMetricSpec(
        metric_code="INCOME_TAX_EXPENSE",
        display_name="Income Tax Expense",
        required_period_type="duration",
        expected_unit_type="monetary",
        ixbrl_concepts=("us-gaap:IncomeTaxExpenseBenefit",),
        pdf_row_labels=("tax expense",),
        applicable_formats=("HTML_IXBRL", "PDF"),
        mapping_rule="Maps US GAAP IncomeTaxExpenseBenefit and Ind AS 'Tax expense'.",
    ),
    "INTEREST_EXPENSE": CanonicalMetricSpec(
        metric_code="INTEREST_EXPENSE",
        display_name="Interest Expense / Finance Costs",
        required_period_type="duration",
        expected_unit_type="monetary",
        ixbrl_concepts=("us-gaap:InterestExpense",),
        pdf_row_labels=("finance costs",),
        applicable_formats=("HTML_IXBRL", "PDF"),
        mapping_rule="Maps US GAAP InterestExpense and Ind AS 'Finance costs'.",
    ),
}

_IXBRL_LOOKUP: dict[str, CanonicalMetricSpec] = {
    concept: spec
    for spec in CANONICAL_METRICS.values()
    for concept in spec.ixbrl_concepts
}

_PDF_LABEL_LOOKUP: dict[str, CanonicalMetricSpec] = {
    lbl.lower(): spec
    for spec in CANONICAL_METRICS.values()
    for lbl in spec.pdf_row_labels
}


def map_ixbrl_concept(concept_name: str) -> CanonicalMetricSpec | None:
    """Return CanonicalMetricSpec for an exact US GAAP concept name, or None."""
    return _IXBRL_LOOKUP.get(concept_name.strip())


def map_pdf_row_label(row_label: str) -> CanonicalMetricSpec | None:
    """Return CanonicalMetricSpec for an exact normalized PDF row label, or None."""
    cleaned = " ".join(row_label.strip().lower().split())
    return _PDF_LABEL_LOOKUP.get(cleaned)
