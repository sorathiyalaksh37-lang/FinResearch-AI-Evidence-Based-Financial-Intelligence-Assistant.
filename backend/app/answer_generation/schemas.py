"""Application-level request and response schemas for grounded answer generation."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from backend.app.answer_generation.safety import EvidenceSufficiencyResult
from backend.app.llm.schemas import LLMUsage
from backend.app.prompts.structured_answer import StructuredFinancialAnswer
from backend.app.schemas.citation import CitationVerificationResult
from backend.app.schemas.context import ContextBudgetConfig, ContextMetadata


class AnswerGenerationStatus(str, Enum):
    SUCCESS = "SUCCESS"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    FAILED = "FAILED"


class FinancialAnswerRequest(BaseModel):
    """Input request for end-to-end grounded financial answer generation."""

    question: str = Field(min_length=1)
    enable_rerank: bool = False
    model: str | None = None
    include_calculations: bool = True
    budget_config: ContextBudgetConfig | None = None
    trace_id: str | None = None


class FinancialAnswerResponse(BaseModel):
    """Application-facing response separate from provider transport LLMResponse."""

    original_question: str
    status: AnswerGenerationStatus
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
    error_message: str | None = None
