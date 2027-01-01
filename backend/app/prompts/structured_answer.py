"""Structured financial answer contract for future grounded generation (Step 6.5+)."""

from __future__ import annotations

import re
from enum import Enum

from pydantic import BaseModel, Field, field_validator

_EVIDENCE_ID_RE = re.compile(r"^EVID-[A-Z0-9][A-Z0-9_-]*$")


class AnswerConfidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class EvidenceReferenceItem(BaseModel):
    """Reference to a ContextBuilder evidence_id (unverified until citation check in Step 6.6+)."""

    evidence_id: str = Field(min_length=1)
    claim_summary: str = Field(min_length=1)
    is_verified: bool = False

    @field_validator("evidence_id")
    @classmethod
    def validate_evidence_id_format(cls, value: str) -> str:
        v = value.strip()
        if not _EVIDENCE_ID_RE.match(v):
            raise ValueError(
                f"Invalid evidence_id '{value}'. Must match '^EVID-[A-Z0-9][A-Z0-9_-]*$'."
            )
        return v


class CalculationStep(BaseModel):
    """Transparent calculation derived strictly from supplied evidence."""

    label: str = Field(min_length=1)
    formula: str = Field(min_length=1)
    result_value: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    input_evidence_ids: list[str] = Field(min_length=1)

    @field_validator("input_evidence_ids")
    @classmethod
    def validate_input_ids(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for val in values:
            v = val.strip()
            if not _EVIDENCE_ID_RE.match(v):
                raise ValueError(f"Invalid input evidence_id '{val}'.")
            cleaned.append(v)
        return cleaned


class StructuredFinancialAnswer(BaseModel):
    """Application-level structured answer contract separate from LLMResponse transport."""

    answer_text: str = Field(min_length=1)
    key_findings: list[str] = Field(default_factory=list)
    evidence_references: list[EvidenceReferenceItem] = Field(default_factory=list)
    calculations: list[CalculationStep] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    confidence: AnswerConfidence
