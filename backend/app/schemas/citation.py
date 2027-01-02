"""Pydantic schemas for Citation Generation, Resolution & Verification (Step 6.6)."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from backend.app.prompts.structured_answer import StructuredFinancialAnswer
from backend.app.retrieval.query_preprocessor import PreprocessedQuery
from backend.app.schemas.context import ContextBuildResult, EvidenceType


class CitationVerificationStatus(str, Enum):
    VERIFIED = "VERIFIED"
    PARTIALLY_VERIFIED = "PARTIALLY_VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    CONFLICT = "CONFLICT"
    INVALID_REFERENCE = "INVALID_REFERENCE"
    SCOPE_MISMATCH = "SCOPE_MISMATCH"


class CitationVerificationWarning(BaseModel):
    """Structured warning produced during citation verification."""

    code: str
    message: str
    evidence_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class VerifiedCitation(BaseModel):
    """Resolved citation preserving authentic document provenance without fabrication."""

    evidence_id: str
    evidence_type: EvidenceType
    document_id: str
    citation_reference_type: str
    ticker_symbol: str
    company_name: str
    fiscal_year: str
    reporting_period: str | None = None
    currency: str | None = None
    accounting_standard: str | None = None
    reporting_basis: str
    page_number: int | None = None
    page_numbers: list[int] = Field(default_factory=list)
    table_id: str | None = None
    sec_accession_number: str | None = None
    html_anchor: str | None = None
    source_fact_identifier: str | None = None
    metric_id: int | None = None
    metric_name: str | None = None
    chunk_id: str | None = None
    status: CitationVerificationStatus = CitationVerificationStatus.VERIFIED
    verification_reason: str | None = None
    scope_warnings: list[str] = Field(default_factory=list)


class UnverifiedCitation(BaseModel):
    """Citation reference that failed existence, metadata, or scope checks."""

    evidence_id: str
    claim_summary: str | None = None
    status: CitationVerificationStatus
    reason: str


class ClaimCitationMapping(BaseModel):
    """Per-claim traceability separating ID existence, resolution, scope, and numeric support."""

    claim_text: str
    referenced_evidence_ids: list[str] = Field(default_factory=list)
    id_exists: bool
    source_resolved: bool
    scope_compatible: bool
    numeric_supported: bool | None = None
    status: CitationVerificationStatus
    warnings: list[str] = Field(default_factory=list)


class CitationVerificationRequest(BaseModel):
    """Input to deterministic citation verification (strictly scoped to one request context)."""

    answer: StructuredFinancialAnswer
    context_result: ContextBuildResult
    preprocessed_query: PreprocessedQuery | None = None


class CitationVerificationResult(BaseModel):
    """Complete citation verification report."""

    overall_status: CitationVerificationStatus
    total_references: int = Field(ge=0)
    verified_count: int = Field(ge=0)
    unverified_count: int = Field(ge=0)
    verified_citations: list[VerifiedCitation] = Field(default_factory=list)
    unverified_citations: list[UnverifiedCitation] = Field(default_factory=list)
    claim_mappings: list[ClaimCitationMapping] = Field(default_factory=list)
    warnings: list[CitationVerificationWarning] = Field(default_factory=list)
    uncited_material_claims: list[str] = Field(default_factory=list)
