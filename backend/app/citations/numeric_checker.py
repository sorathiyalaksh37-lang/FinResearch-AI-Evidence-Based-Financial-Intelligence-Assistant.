"""Deterministic numerical claim verification against supplied evidence."""

from __future__ import annotations

import re
from decimal import Decimal

from backend.app.schemas.context import EvidenceItem, FinancialMetricEvidence, NarrativeEvidence

_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_-])(\d+(?:,\d{3})*(?:\.\d+)?)\b")
_FY_YEAR_RE = re.compile(r"\bFY\s*(20\d{2})\b", re.IGNORECASE)


def _extract_claim_numbers(claim_text: str) -> list[str]:
    # Strip FY2024/FY2025/EVID-M001 tokens before extracting numeric figures
    cleaned = _FY_YEAR_RE.sub(" ", claim_text)
    cleaned = re.sub(r"\bEVID-[A-Z0-9_-]+\b", " ", cleaned)
    return [m.replace(",", "") for m in _NUMBER_RE.findall(cleaned)]


def _metric_candidate_strings(m: FinancialMetricEvidence) -> set[str]:
    candidates = {
        m.raw_value.replace(",", "").strip(),
        str(m.normalized_value),
        str(m.normalized_value.normalize()),
    }
    if m.scale_multiplier and m.scale_multiplier > Decimal("1"):
        scaled = (m.normalized_value / m.scale_multiplier).normalize()
        candidates.add(str(scaled))
    # Also allow billion/million shorthand comparisons
    for div in (Decimal("1000000"), Decimal("1000000000")):
        val = (m.normalized_value / div).quantize(Decimal("0.01"))
        candidates.add(str(val))
        candidates.add(str(val.normalize()))
    return candidates


def check_numeric_claim_support(
    claim_text: str,
    items: list[EvidenceItem],
) -> tuple[bool | None, list[str]]:
    """Verify explicit numeric figures in a claim against referenced evidence.

    Returns (None, []) when the claim contains no numeric figures.
    """
    nums = _extract_claim_numbers(claim_text)
    if not nums or not items:
        return None, []

    supported_pool: set[str] = set()
    narrative_blobs: list[str] = []
    for item in items:
        if isinstance(item, FinancialMetricEvidence):
            supported_pool |= _metric_candidate_strings(item)
        elif isinstance(item, NarrativeEvidence):
            narrative_blobs.append(item.content.replace(",", ""))

    unsupported: list[str] = []
    for num in nums:
        in_metric = num in supported_pool or any(
            Decimal(num) == Decimal(s)
            for s in supported_pool
            if re.fullmatch(r"-?\d+(?:\.\d+)?", s)
        )
        in_narrative = any(num in blob for blob in narrative_blobs)
        if not in_metric and not in_narrative:
            unsupported.append(num)

    if unsupported:
        return False, [f"UNSUPPORTED_NUMERIC_CLAIM: Number(s) {unsupported} not found in referenced evidence."]
    return True, []
