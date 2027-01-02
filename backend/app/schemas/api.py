"""API-specific request/response schemas (Phase 7, Step 7.2)."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.answer_generation.safety import EvidenceSufficiencyResult
from backend.app.answer_generation.schemas import AnswerGenerationStatus
from backend.app.llm.schemas import LLMUsage
from backend.app.prompts.structured_answer import StructuredFinancialAnswer
from backend.app.retrieval.metadata_filter import ALLOWED_FISCAL_YEARS
from backend.app.retrieval.query_preprocessor import COMPANY_REGISTRY
from backend.app.schemas.citation import CitationVerificationResult
from backend.app.schemas.context import ContextMetadata


class APIErrorResponse(BaseModel):
    """Consistent safe error payload without stack traces or secrets."""

    error_code: str
    message: str
    details: dict[str, Any] | None = None


class HealthDependencyStatus(BaseModel):
    """Status of an individual backend dependency."""

    status: str
    details: dict[str, Any] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    """Structured health check response separating app, DB, and Ollama."""

    status: str
    application: str
    version: str
    environment: str
    database: HealthDependencyStatus
    ollama: HealthDependencyStatus


class CompanySummary(BaseModel):
    """Verified company metadata sourced directly from COMPANY_REGISTRY."""

    ticker: str
    company_name: str
    default_currency: str
    accounting_standard: str
    fiscal_year_rule: str
    aliases: list[str] = Field(default_factory=list)


class CompanyListResponse(BaseModel):
    """Deterministic list of supported companies."""

    count: int
    companies: list[CompanySummary]


class ResearchOutcomeCategory(str, Enum):
    GROUNDED_ANSWER = "GROUNDED_ANSWER"
    PARTIALLY_VERIFIED_ANSWER = "PARTIALLY_VERIFIED_ANSWER"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    SAFETY_REJECTED = "SAFETY_REJECTED"


class ResearchQueryAPIRequest(BaseModel):
    """Validated API request for POST /api/v1/research/query."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=1000)
    company_tickers: list[str] = Field(default_factory=list, max_length=4)
    fiscal_years: list[str] = Field(default_factory=list, max_length=3)
    reporting_basis: str | None = None
    include_calculations: bool = True
    enable_rerank: bool = False
    trace_id: str | None = Field(default=None, max_length=128)

    @field_validator("question")
    @classmethod
    def validate_question_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("question must not be blank.")
        return cleaned

    @field_validator("company_tickers")
    @classmethod
    def validate_tickers(cls, values: list[str]) -> list[str]:
        out: list[str] = []
        for raw in values:
            norm = raw.strip().upper()
            if not norm:
                continue
            if norm not in COMPANY_REGISTRY:
                raise ValueError(
                    f"Unsupported ticker '{raw}'. Allowed: {sorted(COMPANY_REGISTRY.keys())}"
                )
            if norm not in out:
                out.append(norm)
        return out

    @field_validator("fiscal_years")
    @classmethod
    def validate_fiscal_years(cls, values: list[str]) -> list[str]:
        out: list[str] = []
        for raw in values:
            norm = raw.strip().upper()
            if not norm:
                continue
            if norm not in ALLOWED_FISCAL_YEARS:
                raise ValueError(
                    f"Unsupported fiscal year '{raw}'. Allowed: {sorted(ALLOWED_FISCAL_YEARS)}"
                )
            if norm not in out:
                out.append(norm)
        return out

    @field_validator("reporting_basis")
    @classmethod
    def validate_reporting_basis(cls, value: str | None) -> str | None:
        if value is None:
            return None
        norm = value.strip().upper()
        if not norm:
            return None
        if norm not in {"CONSOLIDATED", "STANDALONE"}:
            raise ValueError("reporting_basis must be 'CONSOLIDATED' or 'STANDALONE'.")
        return norm


class ResearchQueryAPIResponse(BaseModel):
    """API response exposing grounded Phase 6 results without altering verification statuses."""

    original_question: str
    status: AnswerGenerationStatus
    outcome_category: ResearchOutcomeCategory
    prompt_name: str | None = None
    prompt_version: str | None = None
    provider: str | None = None
    model: str | None = None
    answer: StructuredFinancialAnswer | None = None
    citation_verification: CitationVerificationResult | None = None
    sufficiency: EvidenceSufficiencyResult | None = None
    context_metadata: ContextMetadata | None = None
    llm_usage: LLMUsage | None = None
    total_latency_ms: float = Field(ge=0.0)
    llm_latency_ms: float | None = None
    warnings: list[str] = Field(default_factory=list)
    insufficient_evidence_reason: str | None = None
