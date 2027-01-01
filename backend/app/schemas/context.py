"""Pydantic schemas for RAG Context Construction (Phase 6, Step 6.2)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any, Literal, Union

from pydantic import BaseModel, Field, model_validator

from backend.app.retrieval.cross_encoder_reranker import RerankingResponse
from backend.app.retrieval.financial_metric_retrieval import FinancialMetricRetrievalResponse
from backend.app.retrieval.hybrid_rrf import HybridSearchResponse
from backend.app.retrieval.query_preprocessor import PreprocessedQuery, QueryIntent


class EvidenceType(str, Enum):
    NARRATIVE_CHUNK = "NARRATIVE_CHUNK"
    SQL_METRIC = "SQL_METRIC"


class ContextBuildStatus(str, Enum):
    READY = "READY"
    PARTIAL_EVIDENCE = "PARTIAL_EVIDENCE"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    NO_EVIDENCE = "NO_EVIDENCE"
    FAILED = "FAILED"


class ContextWarningCode(str, Enum):
    MISSING_SQL_METRIC = "MISSING_SQL_METRIC"
    METRIC_VALUE_CONFLICT = "METRIC_VALUE_CONFLICT"
    REPORTING_BASIS_MIXED = "REPORTING_BASIS_MIXED"
    CURRENCY_MISMATCH = "CURRENCY_MISMATCH"
    ACCOUNTING_STANDARD_MISMATCH = "ACCOUNTING_STANDARD_MISMATCH"
    UNRESOLVED_COMPANY = "UNRESOLVED_COMPANY"
    MISSING_FISCAL_YEAR = "MISSING_FISCAL_YEAR"
    PARTIAL_RETRIEVAL_FAILURE = "PARTIAL_RETRIEVAL_FAILURE"
    EVIDENCE_TRUNCATED = "EVIDENCE_TRUNCATED"
    EVIDENCE_DROPPED_BUDGET = "EVIDENCE_DROPPED_BUDGET"
    TOKENIZER_FALLBACK = "TOKENIZER_FALLBACK"
    EMPTY_RETRIEVAL = "EMPTY_RETRIEVAL"
    NO_NARRATIVE_EVIDENCE = "NO_NARRATIVE_EVIDENCE"
    INVALID_METADATA = "INVALID_METADATA"


class ContextBudgetConfig(BaseModel):
    """Configurable token-budget limits (validated against target LLM window in Step 6.2+)."""

    max_total_context_tokens: int = Field(default=8192, ge=512)
    reserved_system_tokens: int = Field(default=800, ge=0)
    reserved_query_tokens: int = Field(default=400, ge=0)
    reserved_answer_tokens: int = Field(default=1800, ge=0)
    evidence_token_budget: int = Field(default=4800, ge=64)
    max_evidence_items: int = Field(default=15, ge=1, le=100)
    max_sql_metric_items: int = Field(default=12, ge=0, le=100)
    max_narrative_items: int = Field(default=10, ge=0, le=100)
    max_tokens_per_narrative_item: int = Field(default=520, ge=64)
    max_tokens_per_metric_item: int = Field(default=260, ge=32)
    min_body_tokens_for_truncation: int = Field(default=40, ge=16)

    @model_validator(mode="after")
    def validate_budget_consistency(self) -> "ContextBudgetConfig":
        total_allocated = (
            self.reserved_system_tokens
            + self.reserved_query_tokens
            + self.reserved_answer_tokens
            + self.evidence_token_budget
        )
        if total_allocated > self.max_total_context_tokens:
            raise ValueError(
                f"Sum of reserved + evidence budgets ({total_allocated}) exceeds "
                f"max_total_context_tokens ({self.max_total_context_tokens})"
            )
        return self


class ContextBuildRequest(BaseModel):
    """Input contract to build_context()."""

    preprocessed_query: PreprocessedQuery
    hybrid_response: HybridSearchResponse | None = None
    rerank_response: RerankingResponse | None = None
    metric_response: FinancialMetricRetrievalResponse | None = None
    budget_config: ContextBudgetConfig = Field(default_factory=ContextBudgetConfig)


class CitationReference(BaseModel):
    """Immutable source provenance for citation generation."""

    document_id: str = Field(min_length=1)
    citation_reference_type: str = Field(min_length=1)
    page_number: int | None = None
    page_numbers: list[int] = Field(default_factory=list)
    html_anchor: str | None = None
    sec_accession_number: str | None = None
    table_id: str | None = None
    source_fact_identifier: str | None = None
    metric_id: int | None = None


class FinancialScope(BaseModel):
    """Financial comparability guardrails."""

    company_name: str = Field(min_length=1)
    ticker_symbol: str = Field(min_length=1)
    fiscal_year: str = Field(min_length=1)
    reporting_basis: str = Field(min_length=1)
    reporting_period: str | None = None
    reporting_currency: str | None = None
    accounting_standard: str | None = None


class ContextEvidence(BaseModel):
    """Shared envelope for all evidence items."""

    evidence_id: str = Field(min_length=1)
    evidence_type: EvidenceType
    scope: FinancialScope
    citation: CitationReference
    priority_rank: int = Field(ge=1)
    token_count: int = Field(ge=0)
    was_truncated: bool = False
    truncation_note: str | None = None


class NarrativeEvidence(ContextEvidence):
    """Document-chunk evidence from hybrid/reranked retrieval."""

    evidence_type: Literal[EvidenceType.NARRATIVE_CHUNK] = EvidenceType.NARRATIVE_CHUNK
    chunk_id: str = Field(min_length=1)
    chunk_type: str = Field(min_length=1)
    section_title: str
    content: str
    rrf_score: float | None = None
    reranker_score: float | None = None
    dense_rank: int | None = None
    fts_rank: int | None = None


class FinancialMetricEvidence(ContextEvidence):
    """Structured SQL financial metric evidence."""

    evidence_type: Literal[EvidenceType.SQL_METRIC] = EvidenceType.SQL_METRIC
    metric_id: int
    metric_code: str = Field(min_length=1)
    metric_name: str = Field(min_length=1)
    raw_value: str
    normalized_value: Decimal
    scale_multiplier: Decimal
    currency: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    period_type: str = Field(min_length=1)
    period_start: date | None = None
    period_end: date | None = None
    validation_status: str = Field(min_length=1)
    is_restated: bool = False


EvidenceItem = Union[NarrativeEvidence, FinancialMetricEvidence]


class ContextBuildWarning(BaseModel):
    """Structured non-fatal diagnostic warning."""

    code: ContextWarningCode
    message: str
    affected_evidence_ids: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)


class ContextExclusionRecord(BaseModel):
    """Audit log for evidence excluded during deduplication, validation, or budgeting."""

    source_id: str
    evidence_type: EvidenceType
    reason: Literal["BUDGET_EXCEEDED", "MAX_ITEMS_EXCEEDED", "DUPLICATE", "INVALID_METADATA"]
    token_count: int = Field(ge=0)
    company_name: str | None = None
    fiscal_year: str | None = None


class ContextMetadata(BaseModel):
    """Summary of token usage, counts, and represented financial scopes."""

    total_evidence_tokens: int = Field(ge=0)
    evidence_budget_limit: int = Field(ge=0)
    included_count: int = Field(ge=0)
    excluded_count: int = Field(ge=0)
    sql_metric_count: int = Field(ge=0)
    narrative_chunk_count: int = Field(ge=0)
    companies_represented: list[str] = Field(default_factory=list)
    fiscal_years_represented: list[str] = Field(default_factory=list)
    currencies_represented: list[str] = Field(default_factory=list)
    reporting_bases_represented: list[str] = Field(default_factory=list)
    accounting_standards_represented: list[str] = Field(default_factory=list)
    tokenizer_name: str
    intent: QueryIntent | None = None


class ContextBuildResult(BaseModel):
    """Validated LLM-ready context output."""

    status: ContextBuildStatus
    original_query: str
    formatted_context: str
    metadata: ContextMetadata
    evidence_items: list[EvidenceItem] = Field(default_factory=list)
    exclusions: list[ContextExclusionRecord] = Field(default_factory=list)
    warnings: list[ContextBuildWarning] = Field(default_factory=list)
    build_latency_ms: float = Field(default=0.0, ge=0.0)
