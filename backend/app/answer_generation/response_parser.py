"""StructuredFinancialAnswer parser and unverified-citation guard."""

from __future__ import annotations

import json
import re

from pydantic import ValidationError

from backend.app.llm.exceptions import LLMInvalidResponseError
from backend.app.prompts.structured_answer import StructuredFinancialAnswer

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)


def _strip_code_fences(raw_text: str) -> str:
    stripped = raw_text.strip()
    m = _CODE_FENCE_RE.match(stripped)
    return m.group(1).strip() if m else stripped


def parse_structured_answer(
    raw_text: str,
    *,
    supplied_evidence_ids: set[str],
) -> tuple[StructuredFinancialAnswer, list[str]]:
    """Parse and validate StructuredFinancialAnswer without marking citations verified."""
    cleaned = _strip_code_fences(raw_text)
    try:
        json.loads(cleaned)
    except Exception as exc:
        raise LLMInvalidResponseError(f"Model output is not valid JSON: {exc}") from exc

    try:
        parsed = StructuredFinancialAnswer.model_validate_json(cleaned)
    except ValidationError as exc:
        raise LLMInvalidResponseError(
            f"Model JSON failed StructuredFinancialAnswer validation: {exc}"
        ) from exc

    warnings: list[str] = []
    unknown_ids: list[str] = []
    for ref in parsed.evidence_references:
        # Citation verification belongs to Step 6.6; never accept model output as verified.
        ref.is_verified = False
        if ref.evidence_id not in supplied_evidence_ids:
            unknown_ids.append(ref.evidence_id)

    if unknown_ids:
        warnings.append(
            f"UNKNOWN_EVIDENCE_ID_REFERENCED: Model referenced evidence ID(s) not in context: {sorted(set(unknown_ids))}"
        )

    return parsed, warnings
