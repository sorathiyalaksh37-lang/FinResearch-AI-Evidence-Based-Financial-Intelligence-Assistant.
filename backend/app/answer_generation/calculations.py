"""Deterministic Python financial calculations preserving scope and evidence IDs."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from backend.app.prompts.structured_answer import CalculationStep
from backend.app.schemas.context import FinancialMetricEvidence


def compute_deterministic_calculations(
    metrics: list[FinancialMetricEvidence],
) -> tuple[list[CalculationStep], list[str]]:
    """Compute deterministic YoY changes/growth strictly within matching scope.

    Never mixes CONSOLIDATED and STANDALONE, and never converts currencies.
    """
    steps: list[CalculationStep] = []
    notes: list[str] = []

    if not metrics:
        return steps, notes

    grouped: dict[tuple[str, str, str, str], list[FinancialMetricEvidence]] = defaultdict(list)
    for m in metrics:
        grouped[(m.scope.ticker_symbol, m.metric_code, m.scope.reporting_basis, m.currency)].append(m)

    for (ticker, metric_code, basis, currency), items in sorted(grouped.items()):
        # Keep one representative per fiscal year if non-conflicting
        by_fy: dict[str, list[FinancialMetricEvidence]] = defaultdict(list)
        for item in items:
            by_fy[item.scope.fiscal_year].append(item)

        distinct_fys = sorted(by_fy.keys())
        if len(distinct_fys) < 2:
            continue

        # Skip if any fiscal year has conflicting values
        if any(len({x.normalized_value for x in by_fy[fy]}) > 1 for fy in distinct_fys):
            notes.append(
                f"Skipped YoY calculation for {ticker} {metric_code} ({basis}, {currency}) due to conflicting values."
            )
            continue

        ordered_items = [by_fy[fy][0] for fy in distinct_fys]
        for prev_m, curr_m in zip(ordered_items, ordered_items[1:]):
            diff = (curr_m.normalized_value - prev_m.normalized_value).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            steps.append(
                CalculationStep(
                    label=f"{ticker} {metric_code} change ({prev_m.scope.fiscal_year} -> {curr_m.scope.fiscal_year}, {basis})",
                    formula=f"{curr_m.normalized_value} - {prev_m.normalized_value}",
                    result_value=str(diff),
                    unit=currency,
                    input_evidence_ids=[prev_m.evidence_id, curr_m.evidence_id],
                )
            )
            if prev_m.normalized_value != Decimal("0"):
                pct = (
                    ((curr_m.normalized_value - prev_m.normalized_value) / prev_m.normalized_value)
                    * Decimal("100")
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                steps.append(
                    CalculationStep(
                        label=f"{ticker} {metric_code} YoY growth % ({prev_m.scope.fiscal_year} -> {curr_m.scope.fiscal_year}, {basis})",
                        formula=f"(({curr_m.normalized_value} - {prev_m.normalized_value}) / {prev_m.normalized_value}) * 100",
                        result_value=f"{pct}%",
                        unit="percent",
                        input_evidence_ids=[prev_m.evidence_id, curr_m.evidence_id],
                    )
                )

    return steps, notes
