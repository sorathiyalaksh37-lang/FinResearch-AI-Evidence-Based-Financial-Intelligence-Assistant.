"""Deterministic financial scope validation for claims and citations."""

from __future__ import annotations

import re

from backend.app.retrieval.query_preprocessor import COMPANY_REGISTRY, FY_EXPLICIT_RE
from backend.app.schemas.context import EvidenceItem

_USD_RE = re.compile(r"(\bUSD\b|\$)", re.IGNORECASE)
_INR_RE = re.compile(r"(\bINR\b|₹|\bRs\.?\b)", re.IGNORECASE)
_STANDALONE_RE = re.compile(r"\bstandalone\b", re.IGNORECASE)
_CONSOLIDATED_RE = re.compile(r"\bconsolidated\b", re.IGNORECASE)
_USGAAP_RE = re.compile(r"\bU\.?S\.?\s*GAAP\b", re.IGNORECASE)
_INDAS_RE = re.compile(r"\bInd\s*AS\b", re.IGNORECASE)
_METRIC_CUES: dict[str, tuple[str, ...]] = {
    "REVENUE": ("revenue", "net sales", "turnover"),
    "NET_INCOME": ("net income", "net profit", "profit after tax"),
    "OPERATING_INCOME": ("operating income", "operating profit", "ebit"),
    "EBITDA": ("ebitda",),
    "EPS_DILUTED": ("diluted eps", "diluted earnings per share"),
}


def _extract_tickers_in_text(text: str) -> set[str]:
    low = text.lower()
    found: set[str] = set()
    for ticker, info in COMPANY_REGISTRY.items():
        aliases = info["aliases"]  # type: ignore[index]
        for alias in aliases:  # type: ignore[attr-defined]
            if re.search(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])", low):
                found.add(ticker)
                break
    return found


def check_claim_scope_compatibility(claim_text: str, item: EvidenceItem) -> list[str]:
    """Verify company, fiscal year, currency, reporting basis, and accounting standard compatibility."""
    warnings: list[str] = []
    if not claim_text.strip():
        return warnings

    sc = item.scope
    mentioned_tickers = _extract_tickers_in_text(claim_text)
    if mentioned_tickers and sc.ticker_symbol not in mentioned_tickers:
        warnings.append(
            f"COMPANY_SCOPE_MISMATCH: Claim mentions {sorted(mentioned_tickers)} but {item.evidence_id} belongs to {sc.ticker_symbol}."
        )

    mentioned_fys = {f"FY{m}" for m in FY_EXPLICIT_RE.findall(claim_text)}
    if mentioned_fys and sc.fiscal_year not in mentioned_fys:
        warnings.append(
            f"FISCAL_YEAR_MISMATCH: Claim mentions {sorted(mentioned_fys)} but {item.evidence_id} is {sc.fiscal_year}."
        )

    has_usd = bool(_USD_RE.search(claim_text))
    has_inr = bool(_INR_RE.search(claim_text))
    if sc.reporting_currency == "USD" and has_inr and not has_usd:
        warnings.append(
            f"CURRENCY_SCOPE_MISMATCH: Claim uses INR but {item.evidence_id} is denominated in USD."
        )
    elif sc.reporting_currency == "INR" and has_usd and not has_inr:
        warnings.append(
            f"CURRENCY_SCOPE_MISMATCH: Claim uses USD but {item.evidence_id} is denominated in INR."
        )

    has_stand = bool(_STANDALONE_RE.search(claim_text))
    has_cons = bool(_CONSOLIDATED_RE.search(claim_text))
    if sc.reporting_basis == "CONSOLIDATED" and has_stand and not has_cons:
        warnings.append(
            f"REPORTING_BASIS_MISMATCH: Claim specifies STANDALONE but {item.evidence_id} is CONSOLIDATED."
        )
    elif sc.reporting_basis == "STANDALONE" and has_cons and not has_stand:
        warnings.append(
            f"REPORTING_BASIS_MISMATCH: Claim specifies CONSOLIDATED but {item.evidence_id} is STANDALONE."
        )

    has_gaap = bool(_USGAAP_RE.search(claim_text))
    has_indas = bool(_INDAS_RE.search(claim_text))
    if sc.accounting_standard == "U.S. GAAP" and has_indas and not has_gaap:
        warnings.append(
            f"ACCOUNTING_STANDARD_MISMATCH: Claim specifies Ind AS but {item.evidence_id} is U.S. GAAP."
        )
    elif sc.accounting_standard == "Ind AS" and has_gaap and not has_indas:
        warnings.append(
            f"ACCOUNTING_STANDARD_MISMATCH: Claim specifies U.S. GAAP but {item.evidence_id} is Ind AS."
        )

    from backend.app.schemas.context import FinancialMetricEvidence
    if isinstance(item, FinancialMetricEvidence):
        low = claim_text.lower()
        mentioned_metrics = {
            code for code, cues in _METRIC_CUES.items()
            if any(re.search(r"\b" + re.escape(c) + r"\b", low) for c in cues)
        }
        if mentioned_metrics and item.metric_code not in mentioned_metrics:
            warnings.append(
                f"METRIC_IDENTITY_MISMATCH: Claim mentions {sorted(mentioned_metrics)} but {item.evidence_id} is {item.metric_code}."
            )

    return warnings
