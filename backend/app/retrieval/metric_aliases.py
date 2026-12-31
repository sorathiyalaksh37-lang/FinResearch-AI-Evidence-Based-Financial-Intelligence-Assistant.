"""Maintainable financial metric alias dictionary & deterministic extractor (Phase 5, Step 5.3)."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class MetricMatch:
    canonical_metric: str
    matched_alias: str


# Ordered from more specific phrases to broader phrases to avoid partial mis-matches.
METRIC_ALIAS_CATALOG: list[tuple[str, tuple[str, ...]]] = [
    ("DILUTED_EPS", ("diluted earnings per share", "diluted eps")),
    ("BASIC_EPS", ("basic earnings per share", "basic eps")),
    ("EARNINGS_PER_SHARE", ("earnings per share", "eps")),
    ("OPERATING_CASH_FLOW", (
        "cash flow from operating activities",
        "cash flows from operating activities",
        "operating cash flow",
        "operating cash flows",
        "cash provided by operating activities",
    )),
    ("INVESTING_CASH_FLOW", (
        "cash flow from investing activities",
        "cash flows from investing activities",
        "investing cash flow",
    )),
    ("FINANCING_CASH_FLOW", (
        "cash flow from financing activities",
        "cash flows from financing activities",
        "financing cash flow",
    )),
    ("FREE_CASH_FLOW", ("free cash flow", "free cash flows")),
    ("OPERATING_INCOME", ("operating income", "operating profit", "income from operations")),
    ("NET_INCOME", ("net income", "net profit", "profit after tax", "net earnings")),
    ("GROSS_PROFIT", ("gross profit", "gross margin")),
    ("EBITDA", ("ebitda",)),
    ("INCOME_TAX_EXPENSE", ("income tax expense", "provision for income taxes", "income taxes", "tax expense")),
    ("CAPITAL_EXPENDITURE", ("capital expenditure", "capital expenditures", "capex")),
    ("TOTAL_ASSETS", ("total assets",)),
    ("TOTAL_LIABILITIES", ("total liabilities",)),
    ("TOTAL_EQUITY", ("total equity", "shareholders' equity", "stockholders' equity")),
    ("REVENUE", ("revenue from operations", "total revenue", "net sales", "total sales", "revenue", "turnover")),
]


def extract_financial_metrics(query_text: str) -> list[MetricMatch]:
    """Extract canonical financial metrics using non-overlapping longest-phrase matching."""
    lowered = query_text.lower()
    occupied_spans: list[tuple[int, int]] = []
    matches: list[MetricMatch] = []
    seen_metrics: set[str] = set()

    for canonical, aliases in METRIC_ALIAS_CATALOG:
        for alias in sorted(aliases, key=len, reverse=True):
            pattern = re.compile(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])")
            for m in pattern.finditer(lowered):
                span = m.span()
                if any(not (span[1] <= s[0] or span[0] >= s[1]) for s in occupied_spans):
                    continue
                occupied_spans.append(span)
                if canonical not in seen_metrics:
                    seen_metrics.add(canonical)
                    matches.append(MetricMatch(canonical_metric=canonical, matched_alias=m.group(0)))
                break

    return matches
