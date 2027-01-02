"""Deterministic SQL financial metric grounding and response merging (Step 6.5 Remediation)."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from pydantic import BaseModel, Field

from backend.app.prompts.structured_answer import (
    AnswerConfidence,
    CalculationStep,
    EvidenceReferenceItem,
    StructuredFinancialAnswer,
)
from backend.app.retrieval.query_preprocessor import PreprocessedQuery, QueryIntent
from backend.app.schemas.context import FinancialMetricEvidence

_METRIC_EXACT_INTENTS = {
    QueryIntent.METRIC_LOOKUP,
    QueryIntent.FINANCIAL_STATEMENT_LOOKUP,
}
_COMPARISON_INTENTS = {
    QueryIntent.COMPANY_COMPARISON,
    QueryIntent.YEAR_COMPARISON,
    QueryIntent.MULTI_COMPANY_MULTI_YEAR_COMPARISON,
}


class AuthoritativeMetricSummary(BaseModel):
    """Validated, non-conflicting SQL metric records matched to the query scope."""

    matched_metrics: list[FinancialMetricEvidence] = Field(default_factory=list)
    conflicting_scope_keys: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    def format_prompt_block(self) -> str:
        """Render a concise authoritative SQL reference block for the LLM prompt."""
        if not self.matched_metrics:
            return ""
        lines = [
            "[AUTHORITATIVE SQL FINANCIAL METRICS]",
            "Use these exact SQL values as the authoritative figures. Do NOT replace, recalculate, or contradict them, and cite their exact evidence IDs:",
        ]
        for m in self.matched_metrics:
            lines.append(
                f"- [{m.evidence_id}] {m.scope.company_name} ({m.scope.ticker_symbol}) | "
                f"{m.metric_name} ({m.metric_code}) | {m.scope.fiscal_year} | "
                f"basis={m.scope.reporting_basis} | standard={m.scope.accounting_standard or 'N/A'} | "
                f"raw_value={m.raw_value} | normalized_value={m.normalized_value} {m.currency} "
                f"(unit={m.unit}, scale={m.scale_multiplier})"
            )
        return "\n".join(lines)


def _format_metric_finding(m: FinancialMetricEvidence) -> str:
    return (
        f"{m.scope.company_name} ({m.scope.ticker_symbol}) reported {m.metric_name} of "
        f"{m.normalized_value} {m.currency} (raw: {m.raw_value}, unit: {m.unit}) for "
        f"{m.scope.fiscal_year} ({m.scope.reporting_basis}, {m.scope.accounting_standard or 'N/A'}) "
        f"[{m.evidence_id}]."
    )


def select_authoritative_sql_metrics(
    *,
    preprocessed_query: PreprocessedQuery,
    metric_items: list[FinancialMetricEvidence],
) -> AuthoritativeMetricSummary:
    """Filter SQL metrics by exact query scope and reject any conflicting groups."""
    if not metric_items:
        return AuthoritativeMetricSummary()

    warnings: list[str] = []
    # 1. Group all metrics by (ticker, metric_code, fy, basis, currency) to detect conflicts
    conflict_groups: dict[tuple[str, str, str, str, str], set[Decimal]] = defaultdict(set)
    for m in metric_items:
        key = (
            m.scope.ticker_symbol,
            m.metric_code,
            m.scope.fiscal_year,
            m.scope.reporting_basis,
            m.currency,
        )
        conflict_groups[key].add(m.normalized_value)

    conflicted_keys = {k for k, vals in conflict_groups.items() if len(vals) > 1}
    conflicting_labels = [
        f"{k[0]} {k[1]} ({k[2]}, {k[3]}, {k[4]})" for k in sorted(conflicted_keys)
    ]
    if conflicting_labels:
        warnings.append(
            "SQL_METRIC_CONFLICT_UNRESOLVED: Conflicting SQL values detected for "
            + ", ".join(conflicting_labels)
            + "; refusing to silently pick one."
        )

    # 2. Scope filtering (never silently substitute wrong company, year, basis, or currency)
    requested_tickers = set(preprocessed_query.extracted_tickers)
    requested_fys = set(preprocessed_query.fiscal_years)
    requested_metrics = set(preprocessed_query.financial_metrics)
    requested_basis = preprocessed_query.reporting_basis
    requested_currencies = set(preprocessed_query.metadata_filters.reporting_currencies)

    matched: list[FinancialMetricEvidence] = []
    for m in metric_items:
        gkey = (
            m.scope.ticker_symbol,
            m.metric_code,
            m.scope.fiscal_year,
            m.scope.reporting_basis,
            m.currency,
        )
        if gkey in conflicted_keys:
            continue
        if requested_tickers and m.scope.ticker_symbol not in requested_tickers:
            continue
        if requested_fys and m.scope.fiscal_year not in requested_fys:
            continue
        if requested_metrics and m.metric_code not in requested_metrics:
            continue
        if requested_basis and m.scope.reporting_basis != requested_basis:
            continue
        if requested_currencies and m.currency not in requested_currencies:
            continue
        matched.append(m)

    # If no explicit basis was requested and both CONSOLIDATED & STANDALONE exist for same (ticker, metric, fy),
    # prefer CONSOLIDATED without mixing them silently.
    if not requested_basis and matched:
        has_cons_by_key = {
            (m.scope.ticker_symbol, m.metric_code, m.scope.fiscal_year)
            for m in matched
            if m.scope.reporting_basis == "CONSOLIDATED"
        }
        matched = [
            m
            for m in matched
            if m.scope.reporting_basis == "CONSOLIDATED"
            or (m.scope.ticker_symbol, m.metric_code, m.scope.fiscal_year) not in has_cons_by_key
        ]

    return AuthoritativeMetricSummary(
        matched_metrics=matched,
        conflicting_scope_keys=conflicting_labels,
        warnings=warnings,
    )


def merge_sql_grounded_answer(
    *,
    llm_answer: StructuredFinancialAnswer,
    preprocessed_query: PreprocessedQuery,
    summary: AuthoritativeMetricSummary,
    calc_steps: list[CalculationStep],
) -> StructuredFinancialAnswer:
    """Merge deterministic SQL-backed findings with LLM explanation without overriding SQL truth."""
    intent = preprocessed_query.query_intent
    merged = llm_answer.model_copy(deep=True)

    # Always preserve deterministic Python calculations if LLM omitted them
    if calc_steps and not merged.calculations:
        merged.calculations = calc_steps

    # Force is_verified=False before Step 6.6 citation verification runs
    for ref in merged.evidence_references:
        ref.is_verified = False

    if summary.warnings:
        for w in summary.warnings:
            if w not in merged.warnings:
                merged.warnings.append(w)

    if not summary.matched_metrics:
        if summary.conflicting_scope_keys:
            merged.confidence = AnswerConfidence.LOW
            if not any("conflict" in lim.lower() for lim in merged.limitations):
                merged.limitations.append(
                    "Conflicting SQL metric values exist for: " + ", ".join(summary.conflicting_scope_keys)
                )
        return merged

    sql_findings = [_format_metric_finding(m) for m in summary.matched_metrics]
    existing_ref_ids = {r.evidence_id for r in merged.evidence_references}
    sql_refs = [
        EvidenceReferenceItem(
            evidence_id=m.evidence_id,
            claim_summary=_format_metric_finding(m),
            is_verified=False,
        )
        for m in summary.matched_metrics
        if m.evidence_id not in existing_ref_ids
    ]

    # Route by question type:
    # A. Exact metric lookup -> SQL finding is authoritative lead even if LLM returned empty/insufficient
    if intent in _METRIC_EXACT_INTENTS:
        sql_summary_text = " ".join(sql_findings)
        merged.key_findings = [*sql_findings, *[f for f in merged.key_findings if f not in sql_findings]]
        merged.evidence_references = [*sql_refs, *merged.evidence_references]
        if (
            merged.confidence == AnswerConfidence.INSUFFICIENT_EVIDENCE
            or not llm_answer.key_findings
            or not llm_answer.evidence_references
        ):
            merged.answer_text = (
                f"{sql_summary_text}\n\nSupporting context: {llm_answer.answer_text.strip()}"
                if llm_answer.answer_text.strip()
                else sql_summary_text
            )
            merged.confidence = (
                AnswerConfidence.MEDIUM if summary.conflicting_scope_keys else AnswerConfidence.HIGH
            )
        else:
            merged.answer_text = f"{sql_summary_text}\n\n{merged.answer_text}"
        return merged

    # C. Comparison questions -> combine deterministic SQL findings & calculations with LLM explanation
    if intent in _COMPARISON_INTENTS:
        merged.key_findings = [*sql_findings, *[f for f in merged.key_findings if f not in sql_findings]]
        merged.evidence_references = [*sql_refs, *merged.evidence_references]
        if merged.confidence == AnswerConfidence.INSUFFICIENT_EVIDENCE:
            merged.answer_text = " ".join(sql_findings) + (
                f"\n\n{llm_answer.answer_text.strip()}" if llm_answer.answer_text.strip() else ""
            )
            merged.confidence = AnswerConfidence.MEDIUM
        return merged

    # B & D. Explanatory / narrative questions -> preserve LLM explanation and attach supporting SQL refs
    if sql_refs:
        merged.evidence_references = [*merged.evidence_references, *sql_refs]
    return merged
