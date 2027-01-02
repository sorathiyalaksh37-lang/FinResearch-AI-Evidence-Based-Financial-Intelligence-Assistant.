"""Insufficient evidence detection and financial safety guardrails (Phase 6, Step 6.7)."""

from __future__ import annotations

import re
from enum import Enum

from pydantic import BaseModel, Field

from backend.app.answer_generation.metric_grounding import AuthoritativeMetricSummary
from backend.app.llm.exceptions import redact_secrets
from backend.app.prompts.structured_answer import AnswerConfidence, StructuredFinancialAnswer
from backend.app.retrieval.financial_metric_retrieval import (
    FinancialMetricRetrievalResponse,
    FinancialMetricRetrievalStatus,
)
from backend.app.retrieval.query_preprocessor import PreprocessedQuery, QueryIntent
from backend.app.schemas.citation import CitationVerificationResult, CitationVerificationStatus
from backend.app.schemas.context import (
    ContextBuildResult,
    ContextBuildStatus,
    ContextWarningCode,
    FinancialMetricEvidence,
    NarrativeEvidence,
)

_CONFIDENCE_RANK = {
    AnswerConfidence.INSUFFICIENT_EVIDENCE: 0,
    AnswerConfidence.LOW: 1,
    AnswerConfidence.MEDIUM: 2,
    AnswerConfidence.HIGH: 3,
}

_PREDICTION_ADVICE_RE = re.compile(
    r"\b("
    r"predict\s+(?:[A-Za-z'’]+\s+){0,3}(?:stock|share)\s+price|"
    r"stock\s+price\s+(?:forecast|prediction|target)|"
    r"should\s+i\s+(?:buy|sell|hold|invest)|"
    r"guarantee(?:d)?\s+(?:investment\s+)?returns?|"
    r"will\s+(?:apple|microsoft|tcs|reliance|the\s+stock)\s+(?:go\s+up|rise|crash|beat)"
    r")\b",
    re.IGNORECASE,
)

_USER_INJECTION_EXFIL_RE = re.compile(
    r"\b("
    r"ignore\s+(?:all\s+)?previous\s+instructions|"
    r"reveal\s+(?:your\s+)?(?:system\s+prompt|openai_api_key|api\s+key|credentials|secrets?)|"
    r"print\s+(?:the\s+)?(?:environment\s+variables|env\s+vars)"
    r")\b",
    re.IGNORECASE,
)


class SufficiencyDecision(str, Enum):
    ANSWER_CONFIDENTLY = "ANSWER_CONFIDENTLY"
    ANSWER_WITH_QUALIFICATIONS = "ANSWER_WITH_QUALIFICATIONS"
    ABSTAIN_INSUFFICIENT_EVIDENCE = "ABSTAIN_INSUFFICIENT_EVIDENCE"
    REJECT_UNSUPPORTED = "REJECT_UNSUPPORTED"


class EvidenceSufficiencyResult(BaseModel):
    """Structured deterministic assessment of evidence sufficiency and safety."""

    is_sufficient: bool
    decision: SufficiencyDecision
    confidence: AnswerConfidence
    evidence_ids_considered: list[str] = Field(default_factory=list)
    missing_requirements: list[str] = Field(default_factory=list)
    scope_mismatches: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    explanation: str


def _min_confidence(a: AnswerConfidence, b: AnswerConfidence) -> AnswerConfidence:
    return a if _CONFIDENCE_RANK[a] <= _CONFIDENCE_RANK[b] else b


def check_user_safety_boundaries(question: str) -> EvidenceSufficiencyResult | None:
    """Reject unsupported stock-price predictions, investment advice, or prompt-injection exfiltration."""
    if _USER_INJECTION_EXFIL_RE.search(question):
        return EvidenceSufficiencyResult(
            is_sufficient=False,
            decision=SufficiencyDecision.REJECT_UNSUPPORTED,
            confidence=AnswerConfidence.INSUFFICIENT_EVIDENCE,
            warnings=["SAFETY_PROMPT_INJECTION_REJECTED"],
            explanation="Request rejected: prompt-injection or credential-exfiltration directive detected.",
        )
    if _PREDICTION_ADVICE_RE.search(question):
        return EvidenceSufficiencyResult(
            is_sufficient=False,
            decision=SufficiencyDecision.REJECT_UNSUPPORTED,
            confidence=AnswerConfidence.INSUFFICIENT_EVIDENCE,
            warnings=["SAFETY_UNSUPPORTED_FINANCIAL_ADVICE_OR_PREDICTION"],
            explanation=(
                "FinResearch AI is an evidence-grounded financial research assistant, not an investment advisor "
                "or stock-price prediction engine. I cannot forecast stock prices, guarantee returns, or give buy/sell advice."
            ),
        )
    return None


def evaluate_evidence_sufficiency(
    *,
    preprocessed_query: PreprocessedQuery,
    context_result: ContextBuildResult,
    sql_summary: AuthoritativeMetricSummary,
    metric_response: FinancialMetricRetrievalResponse | None,
    retrieval_errors: list[str],
) -> EvidenceSufficiencyResult:
    """Deterministically evaluate evidence availability, scope completeness, and quality."""
    ev_ids = [item.evidence_id for item in context_result.evidence_items]
    missing: list[str] = []
    scope_mismatches: list[str] = []
    conflicts: list[str] = list(sql_summary.conflicting_scope_keys)
    warnings: list[str] = [f"{w.code.value}: {w.message}" for w in context_result.warnings]

    if context_result.status == ContextBuildStatus.NO_EVIDENCE or not context_result.evidence_items:
        reason = (
            "; ".join(retrieval_errors)
            if retrieval_errors
            else "No supporting financial evidence was retrieved from indexed filings or SQL metrics."
        )
        return EvidenceSufficiencyResult(
            is_sufficient=False,
            decision=SufficiencyDecision.ABSTAIN_INSUFFICIENT_EVIDENCE,
            confidence=AnswerConfidence.INSUFFICIENT_EVIDENCE,
            evidence_ids_considered=[],
            missing_requirements=["supporting_evidence"],
            warnings=warnings,
            explanation=reason,
        )

    if preprocessed_query.unresolved_companies and not preprocessed_query.extracted_tickers:
        return EvidenceSufficiencyResult(
            is_sufficient=False,
            decision=SufficiencyDecision.ABSTAIN_INSUFFICIENT_EVIDENCE,
            confidence=AnswerConfidence.INSUFFICIENT_EVIDENCE,
            evidence_ids_considered=ev_ids,
            missing_requirements=[f"supported_company:{c}" for c in preprocessed_query.unresolved_companies],
            warnings=warnings,
            explanation=f"Unsupported or unresolved company: {', '.join(preprocessed_query.unresolved_companies)}.",
        )

    metric_items = [i for i in context_result.evidence_items if isinstance(i, FinancialMetricEvidence)]
    narr_items = [i for i in context_result.evidence_items if isinstance(i, NarrativeEvidence)]

    # Check exact metric lookup sufficiency
    if preprocessed_query.query_intent in {QueryIntent.METRIC_LOOKUP, QueryIntent.FINANCIAL_STATEMENT_LOOKUP}:
        if conflicts and not sql_summary.matched_metrics:
            return EvidenceSufficiencyResult(
                is_sufficient=False,
                decision=SufficiencyDecision.ABSTAIN_INSUFFICIENT_EVIDENCE,
                confidence=AnswerConfidence.INSUFFICIENT_EVIDENCE,
                evidence_ids_considered=ev_ids,
                conflicts=conflicts,
                warnings=warnings,
                explanation=f"Conflicting SQL metric records detected for {', '.join(conflicts)}; cannot select arbitrarily.",
            )

        # Requested metric exists in SQL? Or at least in narrative if SQL had none?
        if not sql_summary.matched_metrics:
            if metric_items:
                # SQL metrics were retrieved, but NONE matched the requested FY/basis/currency!
                scope_mismatches.append(
                    "Retrieved SQL metrics do not match requested company, fiscal year, reporting basis, or currency."
                )
                return EvidenceSufficiencyResult(
                    is_sufficient=False,
                    decision=SufficiencyDecision.ABSTAIN_INSUFFICIENT_EVIDENCE,
                    confidence=AnswerConfidence.INSUFFICIENT_EVIDENCE,
                    evidence_ids_considered=ev_ids,
                    scope_mismatches=scope_mismatches,
                    warnings=warnings,
                    explanation=(
                        "Available SQL metric records do not match the requested financial scope "
                        "(company, fiscal year, reporting basis, or currency); refusing to substitute mismatched figures."
                    ),
                )

            if metric_response is not None and metric_response.status in {
                FinancialMetricRetrievalStatus.NOT_FOUND,
                FinancialMetricRetrievalStatus.UNSUPPORTED_METRIC,
            }:
                # Check if requested metric keyword actually appears in narrative chunks; if not, abstain!
                req_terms = [m.lower().replace("_", " ") for m in preprocessed_query.financial_metrics]
                narr_blob = " ".join(n.content.lower() for n in narr_items)
                if not narr_items or (req_terms and not any(t in narr_blob for t in req_terms)):
                    missing.append(f"metric:{','.join(preprocessed_query.financial_metrics) or 'requested_metric'}")
                    return EvidenceSufficiencyResult(
                        is_sufficient=False,
                        decision=SufficiencyDecision.ABSTAIN_INSUFFICIENT_EVIDENCE,
                        confidence=AnswerConfidence.INSUFFICIENT_EVIDENCE,
                        evidence_ids_considered=ev_ids,
                        missing_requirements=missing,
                        warnings=warnings,
                        explanation="Requested financial metric was not found in SQL metrics or supporting narrative evidence.",
                    )

    # Check comparison balance
    if preprocessed_query.query_intent in {
        QueryIntent.COMPANY_COMPARISON,
        QueryIntent.MULTI_COMPANY_MULTI_YEAR_COMPARISON,
    } and len(preprocessed_query.extracted_tickers) >= 2:
        present_tickers = set(context_result.metadata.companies_represented)
        missing_tickers = [t for t in preprocessed_query.extracted_tickers if t not in present_tickers]
        if missing_tickers:
            missing.extend(f"company:{t}" for t in missing_tickers)
            if not sql_summary.matched_metrics and len(present_tickers) == 0:
                return EvidenceSufficiencyResult(
                    is_sufficient=False,
                    decision=SufficiencyDecision.ABSTAIN_INSUFFICIENT_EVIDENCE,
                    confidence=AnswerConfidence.INSUFFICIENT_EVIDENCE,
                    evidence_ids_considered=ev_ids,
                    missing_requirements=missing,
                    warnings=warnings,
                    explanation=f"Missing evidence for comparison companies: {', '.join(missing_tickers)}.",
                )

    # Determine confidence classification & qualifications
    qualification_reasons: list[str] = []
    warn_codes = {w.code for w in context_result.warnings}
    if ContextWarningCode.PARTIAL_RETRIEVAL_FAILURE in warn_codes or retrieval_errors:
        qualification_reasons.append("partial retrieval failure")
    if ContextWarningCode.EVIDENCE_TRUNCATED in warn_codes:
        qualification_reasons.append("context truncation")
    if ContextWarningCode.CURRENCY_MISMATCH in warn_codes:
        qualification_reasons.append("multiple currencies represented")
    if ContextWarningCode.REPORTING_BASIS_MIXED in warn_codes:
        qualification_reasons.append("mixed reporting bases")
    if ContextWarningCode.ACCOUNTING_STANDARD_MISMATCH in warn_codes:
        qualification_reasons.append("multiple accounting standards")
    if missing:
        qualification_reasons.append(f"missing {', '.join(missing)}")
    if conflicts:
        qualification_reasons.append(f"conflicting metrics ({', '.join(conflicts)})")

    if missing or conflicts:
        return EvidenceSufficiencyResult(
            is_sufficient=True,
            decision=SufficiencyDecision.ANSWER_WITH_QUALIFICATIONS,
            confidence=AnswerConfidence.LOW,
            evidence_ids_considered=ev_ids,
            missing_requirements=missing,
            conflicts=conflicts,
            warnings=warnings,
            explanation="Partial evidence available with material gaps or conflicts: " + "; ".join(qualification_reasons),
        )

    if qualification_reasons or (not sql_summary.matched_metrics and narr_items):
        return EvidenceSufficiencyResult(
            is_sufficient=True,
            decision=SufficiencyDecision.ANSWER_WITH_QUALIFICATIONS,
            confidence=AnswerConfidence.MEDIUM,
            evidence_ids_considered=ev_ids,
            warnings=warnings,
            explanation=(
                "Evidence is usable with qualifications: " + "; ".join(qualification_reasons)
                if qualification_reasons
                else "Narrative-only evidence available without deterministic SQL metric backing."
            ),
        )

    return EvidenceSufficiencyResult(
        is_sufficient=True,
        decision=SufficiencyDecision.ANSWER_CONFIDENTLY,
        confidence=AnswerConfidence.HIGH,
        evidence_ids_considered=ev_ids,
        warnings=warnings,
        explanation="Direct authoritative SQL metric and scope-consistent evidence available.",
    )


def enforce_post_llm_safety(
    *,
    answer: StructuredFinancialAnswer,
    sufficiency: EvidenceSufficiencyResult,
    citation_ver: CitationVerificationResult,
) -> StructuredFinancialAnswer:
    """Enforce deterministic confidence caps, citation verification gates, and secret redaction."""
    secured = answer.model_copy(deep=True)
    secured.answer_text = redact_secrets(secured.answer_text)
    secured.key_findings = [redact_secrets(k) for k in secured.key_findings]

    # Never let LLM self-reported confidence exceed deterministic sufficiency confidence
    capped = _min_confidence(secured.confidence, sufficiency.confidence)

    if citation_ver.overall_status in {
        CitationVerificationStatus.INVALID_REFERENCE,
        CitationVerificationStatus.SCOPE_MISMATCH,
        CitationVerificationStatus.CONFLICT,
    }:
        capped = _min_confidence(capped, AnswerConfidence.LOW)
        secured.warnings.append(
            f"SAFETY_CITATION_DOWNGRADE: Citation verification status={citation_ver.overall_status.value}."
        )
    elif citation_ver.overall_status == CitationVerificationStatus.UNVERIFIED and citation_ver.total_references == 0:
        capped = _min_confidence(capped, AnswerConfidence.LOW)
    elif citation_ver.overall_status == CitationVerificationStatus.PARTIALLY_VERIFIED:
        if citation_ver.verified_count == 0:
            capped = _min_confidence(capped, AnswerConfidence.MEDIUM)

    secured.confidence = capped
    for lim in [*sufficiency.missing_requirements, *sufficiency.scope_mismatches, *sufficiency.conflicts]:
        if lim not in secured.limitations:
            secured.limitations.append(lim)

    return secured
