"""Financial research query router (POST /api/v1/research/query)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool

from backend.app.answer_generation import (
    AnswerGenerationStatus,
    FinancialAnswerRequest,
    FinancialAnswerResponse,
    SufficiencyDecision,
    generate_financial_answer,
)
from backend.app.api.dependencies import get_app_settings, get_llm_client_dependency
from backend.app.core.config import Settings
from backend.app.core.logging import get_logger
from backend.app.llm import LLMClient, LLMConfigurationError, LLMError
from backend.app.schemas.api import (
    ResearchOutcomeCategory,
    ResearchQueryAPIRequest,
    ResearchQueryAPIResponse,
)
from backend.app.schemas.citation import CitationVerificationStatus

logger = get_logger(__name__)
router = APIRouter(prefix="/api/v1/research", tags=["research"])


def _apply_explicit_scope_hints(req: ResearchQueryAPIRequest) -> str:
    """Append validated API scope filters only if not already present in question text."""
    hints: list[str] = []
    q_upper = req.question.upper()
    for t in req.company_tickers:
        if t not in q_upper:
            hints.append(t)
    for fy in req.fiscal_years:
        if fy not in q_upper:
            hints.append(fy)
    if req.reporting_basis and req.reporting_basis not in q_upper:
        hints.append(req.reporting_basis)
    if not hints:
        return req.question
    return f"{req.question} ({' '.join(hints)})"


def _classify_outcome(resp: FinancialAnswerResponse) -> ResearchOutcomeCategory:
    if resp.sufficiency and resp.sufficiency.decision == SufficiencyDecision.REJECT_UNSUPPORTED:
        return ResearchOutcomeCategory.SAFETY_REJECTED
    if resp.status == AnswerGenerationStatus.INSUFFICIENT_EVIDENCE:
        return ResearchOutcomeCategory.INSUFFICIENT_EVIDENCE
    if resp.citation_verification and resp.citation_verification.overall_status in {
        CitationVerificationStatus.PARTIALLY_VERIFIED,
        CitationVerificationStatus.UNVERIFIED,
        CitationVerificationStatus.CONFLICT,
        CitationVerificationStatus.SCOPE_MISMATCH,
        CitationVerificationStatus.INVALID_REFERENCE,
    }:
        return ResearchOutcomeCategory.PARTIALLY_VERIFIED_ANSWER
    return ResearchOutcomeCategory.GROUNDED_ANSWER


def _map_backend_failure(resp: FinancialAnswerResponse) -> None:
    """Raise appropriate HTTP 503/504 when backend retrieval or LLM failed."""
    if resp.status == AnswerGenerationStatus.INSUFFICIENT_EVIDENCE and any(
        "retrieval failed" in w.lower() for w in resp.warnings
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Required financial database or retrieval service is unavailable.",
        )

    if resp.status != AnswerGenerationStatus.FAILED:
        return

    err_low = (resp.error_message or "").lower()
    if "timed out" in err_low or "timeout" in err_low:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="LLM generation timed out.",
        )
    if any(k in err_low for k in ("connection", "ollama", "not found", "api_key", "model")):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Configured LLM service is unavailable or not ready.",
        )
    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="LLM generation failed.",
    )


@router.post("/query", response_model=ResearchQueryAPIResponse)
async def research_query(
    payload: ResearchQueryAPIRequest,
    settings: Settings = Depends(get_app_settings),
) -> ResearchQueryAPIResponse:
    """Execute the Phase 6 grounded financial research pipeline offloaded to threadpool."""
    try:
        llm_client: LLMClient = get_llm_client_dependency(settings)
    except LLMConfigurationError as exc:
        logger.warning("llm_client_configuration_error provider=%s", exc.provider)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Configured LLM provider is not ready.",
        ) from exc

    effective_question = _apply_explicit_scope_hints(payload)
    service_req = FinancialAnswerRequest(
        question=effective_question,
        enable_rerank=payload.enable_rerank,
        include_calculations=payload.include_calculations,
        trace_id=payload.trace_id,
    )

    try:
        service_resp: FinancialAnswerResponse = await run_in_threadpool(
            generate_financial_answer,
            service_req,
            llm_client=llm_client,
            database_url=settings.database_url,
        )
    except LLMError as exc:
        logger.warning("research_query_llm_error error_type=%s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Configured LLM service is unavailable.",
        ) from exc

    _map_backend_failure(service_resp)

    outcome = _classify_outcome(service_resp)
    logger.info(
        "research_query_completed status=%s outcome=%s latency_ms=%.3f trace_id=%s",
        service_resp.status.value,
        outcome.value,
        service_resp.total_latency_ms,
        payload.trace_id,
    )

    return ResearchQueryAPIResponse(
        original_question=payload.question,
        status=service_resp.status,
        outcome_category=outcome,
        prompt_name=service_resp.prompt_name,
        prompt_version=service_resp.prompt_version,
        provider=service_resp.provider,
        model=service_resp.model,
        answer=service_resp.answer,
        citation_verification=service_resp.citation_verification,
        sufficiency=service_resp.sufficiency,
        context_metadata=service_resp.context_metadata,
        llm_usage=service_resp.llm_usage,
        total_latency_ms=service_resp.total_latency_ms,
        llm_latency_ms=service_resp.llm_latency_ms,
        warnings=service_resp.warnings,
        insufficient_evidence_reason=service_resp.insufficient_evidence_reason,
    )
