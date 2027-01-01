"""End-to-end grounded financial answer generation service (Phase 6, Step 6.5)."""

from __future__ import annotations

import json
import time
from typing import Any, Callable

from backend.app.answer_generation.calculations import compute_deterministic_calculations
from backend.app.answer_generation.prompt_selector import select_prompt_template
from backend.app.answer_generation.response_parser import parse_structured_answer
from backend.app.answer_generation.schemas import (
    AnswerGenerationStatus,
    FinancialAnswerRequest,
    FinancialAnswerResponse,
)
from backend.app.citations import verify_citations
from backend.app.context import build_context
from backend.app.core.config import get_settings
from backend.app.llm import LLMClient, LLMError, LLMRequest, LLMRequestMetadata, create_llm_client
from backend.app.prompts import (
    DEFAULT_PROMPT_REGISTRY,
    AnswerConfidence,
    PromptRegistry,
    StructuredFinancialAnswer,
    render_prompt_from_context,
)
from backend.app.retrieval.cross_encoder_reranker import rerank_rrf_candidates
from backend.app.retrieval.financial_metric_retrieval import (
    FinancialMetricRetrievalStatus,
    retrieve_metrics_for_query,
)
from backend.app.retrieval.hybrid_rrf import hybrid_search
from backend.app.retrieval.query_preprocessor import QueryIntent, preprocess_query
from backend.app.schemas.citation import CitationVerificationRequest
from backend.app.schemas.context import (
    ContextBudgetConfig,
    ContextBuildRequest,
    ContextBuildResult,
    ContextBuildStatus,
    ContextWarningCode,
    FinancialMetricEvidence,
)


def _insufficient_response(
    *,
    question: str,
    reason: str,
    t0: float,
    ctx: ContextBuildResult | None = None,
    warnings: list[str] | None = None,
    prompt_name: str | None = None,
    prompt_version: str | None = None,
) -> FinancialAnswerResponse:
    answer = StructuredFinancialAnswer(
        answer_text=f"Insufficient evidence to answer the question reliably: {reason}",
        key_findings=[],
        evidence_references=[],
        calculations=[],
        limitations=[reason],
        warnings=list(warnings or []),
        confidence=AnswerConfidence.INSUFFICIENT_EVIDENCE,
    )
    return FinancialAnswerResponse(
        original_question=question,
        status=AnswerGenerationStatus.INSUFFICIENT_EVIDENCE,
        prompt_name=prompt_name,
        prompt_version=prompt_version,
        answer=answer,
        context_metadata=ctx.metadata if ctx else None,
        total_latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        warnings=list(warnings or []),
        insufficient_evidence_reason=reason,
    )


def generate_financial_answer(
    request: FinancialAnswerRequest,
    *,
    llm_client: LLMClient | None = None,
    prompt_registry: PromptRegistry = DEFAULT_PROMPT_REGISTRY,
    database_url: str | None = None,
    hybrid_fn: Callable[..., Any] = hybrid_search,
    rerank_fn: Callable[..., Any] = rerank_rrf_candidates,
    metric_fn: Callable[..., Any] = retrieve_metrics_for_query,
) -> FinancialAnswerResponse:
    """Orchestrate retrieval -> context building -> prompt selection -> local LLM -> validation."""
    t0 = time.perf_counter()
    settings = get_settings()
    pq = preprocess_query(request.question)

    warnings: list[str] = []
    if not pq.is_valid:
        reason = "; ".join(pq.validation_errors) or "Invalid or empty financial query."
        return _insufficient_response(question=request.question, reason=reason, t0=t0, warnings=pq.validation_errors)

    # 1. Retrieval (hybrid + optional rerank + SQL financial metrics)
    hybrid_resp = None
    rerank_resp = None
    metric_resp = None
    retrieval_errors: list[str] = []

    try:
        hybrid_resp = hybrid_fn(request.question, database_url=database_url)
    except Exception as exc:
        retrieval_errors.append(f"Hybrid retrieval failed: {exc}")

    if request.enable_rerank and hybrid_resp is not None and hybrid_resp.candidates:
        try:
            rerank_resp = rerank_fn(hybrid_resp, final_top_k=settings.reranker_final_top_k)
        except Exception as exc:
            warnings.append(f"Reranker skipped due to error: {exc}")

    try:
        metric_resp = metric_fn(request.question, database_url=database_url)
    except Exception as exc:
        retrieval_errors.append(f"SQL metric retrieval failed: {exc}")

    warnings.extend(retrieval_errors)

    # 2. Context Builder
    ctx_req = ContextBuildRequest(
        preprocessed_query=pq,
        hybrid_response=hybrid_resp,
        rerank_response=rerank_resp,
        metric_response=metric_resp,
        budget_config=request.budget_config or ContextBudgetConfig(),
    )
    ctx = build_context(ctx_req)
    warnings.extend(f"{w.code.value}: {w.message}" for w in ctx.warnings)

    # 3. Generation-time insufficient-evidence checks
    if ctx.status == ContextBuildStatus.NO_EVIDENCE or not ctx.evidence_items:
        reason = (
            "; ".join(retrieval_errors)
            if retrieval_errors
            else "No supporting financial evidence was retrieved from indexed filings or SQL metrics."
        )
        return _insufficient_response(question=request.question, reason=reason, t0=t0, ctx=ctx, warnings=warnings)

    if pq.unresolved_companies and not pq.extracted_tickers:
        return _insufficient_response(
            question=request.question,
            reason=f"Unsupported or unresolved company: {', '.join(pq.unresolved_companies)}",
            t0=t0,
            ctx=ctx,
            warnings=warnings,
        )

    if (
        pq.query_intent == QueryIntent.METRIC_LOOKUP
        and metric_resp is not None
        and metric_resp.status == FinancialMetricRetrievalStatus.NOT_FOUND
        and ctx.metadata.narrative_chunk_count == 0
    ):
        return _insufficient_response(
            question=request.question,
            reason="Requested structured financial metric was not found and no supporting chunks exist.",
            t0=t0,
            ctx=ctx,
            warnings=warnings,
        )

    # 4. Deterministic Python calculations (when SQL metrics support them)
    calc_steps = []
    if request.include_calculations:
        metric_items = [i for i in ctx.evidence_items if isinstance(i, FinancialMetricEvidence)]
        calc_steps, calc_notes = compute_deterministic_calculations(metric_items)
        warnings.extend(calc_notes)

    # 5. Prompt selection & rendering
    template = select_prompt_template(pq.query_intent, registry=prompt_registry)
    rendered = render_prompt_from_context(template, ctx, question=request.question)
    user_prompt = rendered.user_prompt
    if calc_steps:
        calc_json = json.dumps([c.model_dump() for c in calc_steps], indent=2)
        user_prompt += f"\n\nPre-Computed Deterministic Calculations (Verified Python Math):\n{calc_json}"

    schema_hint = json.dumps(StructuredFinancialAnswer.model_json_schema(), indent=2)
    system_prompt = (
        rendered.system_instructions
        + "\n\n[OUTPUT FORMAT CONTRACT]\n"
        + "Return ONLY a valid JSON object conforming strictly to this JSON schema:\n"
        + schema_hint
    )

    # 6. LLM call
    client = llm_client or create_llm_client(settings)
    llm_req = LLMRequest(
        model=request.model,
        system_instructions=system_prompt,
        user_input=user_prompt,
        response_format=StructuredFinancialAnswer.model_json_schema(),
        metadata=LLMRequestMetadata(
            request_tag="grounded_financial_answer",
            query_intent=pq.query_intent.value,
            trace_id=request.trace_id,
        ),
    )

    try:
        llm_resp = client.generate(llm_req)
        supplied_ids = {item.evidence_id for item in ctx.evidence_items}
        parsed_answer, parse_warnings = parse_structured_answer(llm_resp.text, supplied_evidence_ids=supplied_ids)
        warnings.extend(parse_warnings)
    except LLMError as exc:
        return FinancialAnswerResponse(
            original_question=request.question,
            status=AnswerGenerationStatus.FAILED,
            prompt_name=template.name,
            prompt_version=template.version,
            provider=client.provider_name,
            model=request.model or client.model_info().model,
            context_metadata=ctx.metadata,
            total_latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            warnings=warnings,
            error_message=str(exc),
        )

    # Preserve deterministic calculations if LLM omitted them
    if calc_steps and not parsed_answer.calculations:
        parsed_answer.calculations = calc_steps

    # 7. Citation verification (strictly scoped to this request's ContextBuildResult)
    citation_ver = verify_citations(
        CitationVerificationRequest(
            answer=parsed_answer,
            context_result=ctx,
            preprocessed_query=pq,
        )
    )
    warnings.extend(f"{w.code}: {w.message}" for w in citation_ver.warnings)

    final_status = (
        AnswerGenerationStatus.INSUFFICIENT_EVIDENCE
        if parsed_answer.confidence == AnswerConfidence.INSUFFICIENT_EVIDENCE
        else AnswerGenerationStatus.SUCCESS
    )

    return FinancialAnswerResponse(
        original_question=request.question,
        status=final_status,
        prompt_name=template.name,
        prompt_version=template.version,
        provider=llm_resp.provider,
        model=llm_resp.model,
        answer=parsed_answer,
        citation_verification=citation_ver,
        context_metadata=ctx.metadata,
        llm_usage=llm_resp.usage,
        total_latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        llm_latency_ms=llm_resp.latency_ms,
        warnings=warnings,
        insufficient_evidence_reason=(
            "; ".join(parsed_answer.limitations)
            if final_status == AnswerGenerationStatus.INSUFFICIENT_EVIDENCE and parsed_answer.limitations
            else None
        ),
    )
