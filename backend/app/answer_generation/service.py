"""End-to-end grounded financial answer generation service (Phase 6, Step 6.5)."""

from __future__ import annotations

import json
import time
from typing import Any, Callable

from backend.app.answer_generation.calculations import compute_deterministic_calculations
from backend.app.answer_generation.metric_grounding import (
    merge_sql_grounded_answer,
    select_authoritative_sql_metrics,
)
from backend.app.answer_generation.prompt_selector import select_prompt_template
from backend.app.answer_generation.response_parser import parse_structured_answer
from backend.app.answer_generation.safety import (
    EvidenceSufficiencyResult,
    check_user_safety_boundaries,
    enforce_post_llm_safety,
    evaluate_evidence_sufficiency,
)
from backend.app.answer_generation.schemas import (
    AnswerGenerationStatus,
    FinancialAnswerRequest,
    FinancialAnswerResponse,
)
from backend.app.citations import verify_citations
from backend.app.context import build_context
from backend.app.core.config import get_settings
from backend.app.embeddings.benchmark.model_config import CANDIDATE_MODELS
from backend.app.embeddings.benchmark.model_loader import LoadedCandidateModel, load_candidate_model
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


_CACHED_BGE_MODEL: LoadedCandidateModel | None = None


def _get_cached_bge_model(device: str) -> LoadedCandidateModel:
    """Lazy-cache the BGE embedding model across answer-generation calls to avoid 6s reloads."""
    global _CACHED_BGE_MODEL
    if _CACHED_BGE_MODEL is None:
        _CACHED_BGE_MODEL = load_candidate_model(CANDIDATE_MODELS["bge-base"], device=device)
    return _CACHED_BGE_MODEL


def _insufficient_response(
    *,
    question: str,
    reason: str,
    t0: float,
    ctx: ContextBuildResult | None = None,
    sufficiency: EvidenceSufficiencyResult | None = None,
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
        sufficiency=sufficiency,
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

    # 0. Pre-retrieval safety boundary check (predictions, advice, prompt-injection exfiltration)
    safety_block = check_user_safety_boundaries(request.question)
    if safety_block is not None:
        return _insufficient_response(
            question=request.question,
            reason=safety_block.explanation,
            t0=t0,
            sufficiency=safety_block,
            warnings=safety_block.warnings,
        )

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
        if hybrid_fn is hybrid_search:
            loaded_emb = _get_cached_bge_model(settings.embedding_device)
            hybrid_resp = hybrid_fn(request.question, database_url=database_url, loaded_model=loaded_emb)
        else:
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

    # 3 & 4. Authoritative SQL metric selection & deterministic Evidence Sufficiency Gate
    metric_items = [i for i in ctx.evidence_items if isinstance(i, FinancialMetricEvidence)]
    sql_summary = select_authoritative_sql_metrics(preprocessed_query=pq, metric_items=metric_items)
    warnings.extend(sql_summary.warnings)

    sufficiency = evaluate_evidence_sufficiency(
        preprocessed_query=pq,
        context_result=ctx,
        sql_summary=sql_summary,
        metric_response=metric_resp,
        retrieval_errors=retrieval_errors,
    )
    if not sufficiency.is_sufficient:
        return _insufficient_response(
            question=request.question,
            reason=sufficiency.explanation,
            t0=t0,
            ctx=ctx,
            sufficiency=sufficiency,
            warnings=warnings,
        )

    calc_steps = []
    if request.include_calculations:
        calc_steps, calc_notes = compute_deterministic_calculations(
            sql_summary.matched_metrics if sql_summary.matched_metrics else metric_items
        )
        warnings.extend(calc_notes)

    # 5. Prompt selection & rendering
    template = select_prompt_template(pq.query_intent, registry=prompt_registry)
    rendered = render_prompt_from_context(template, ctx, question=request.question)
    user_prompt = rendered.user_prompt
    auth_block = sql_summary.format_prompt_block()
    if auth_block:
        user_prompt = f"{auth_block}\n\n{user_prompt}"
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

    # Merge deterministic SQL-backed findings & calculations without overriding SQL truth
    parsed_answer = merge_sql_grounded_answer(
        llm_answer=parsed_answer,
        preprocessed_query=pq,
        summary=sql_summary,
        calc_steps=calc_steps,
    )

    # 7. Citation verification (strictly scoped to this request's ContextBuildResult)
    citation_ver = verify_citations(
        CitationVerificationRequest(
            answer=parsed_answer,
            context_result=ctx,
            preprocessed_query=pq,
        )
    )
    warnings.extend(f"{w.code}: {w.message}" for w in citation_ver.warnings)

    # 8. Final safety & confidence enforcement
    parsed_answer = enforce_post_llm_safety(
        answer=parsed_answer,
        sufficiency=sufficiency,
        citation_ver=citation_ver,
    )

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
        sufficiency=sufficiency,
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
