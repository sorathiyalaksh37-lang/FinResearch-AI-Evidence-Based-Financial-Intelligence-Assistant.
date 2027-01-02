"""Grounded financial answer generation package (Phase 6, Step 6.5)."""

from backend.app.answer_generation.calculations import compute_deterministic_calculations
from backend.app.answer_generation.metric_grounding import (
    AuthoritativeMetricSummary,
    merge_sql_grounded_answer,
    select_authoritative_sql_metrics,
)
from backend.app.answer_generation.prompt_selector import select_prompt_template
from backend.app.answer_generation.response_parser import parse_structured_answer
from backend.app.answer_generation.safety import (
    EvidenceSufficiencyResult,
    SufficiencyDecision,
    check_user_safety_boundaries,
    enforce_post_llm_safety,
    evaluate_evidence_sufficiency,
)
from backend.app.answer_generation.schemas import (
    AnswerGenerationStatus,
    FinancialAnswerRequest,
    FinancialAnswerResponse,
)
from backend.app.answer_generation.service import generate_financial_answer

__all__ = [
    "AnswerGenerationStatus",
    "AuthoritativeMetricSummary",
    "EvidenceSufficiencyResult",
    "FinancialAnswerRequest",
    "FinancialAnswerResponse",
    "SufficiencyDecision",
    "check_user_safety_boundaries",
    "compute_deterministic_calculations",
    "enforce_post_llm_safety",
    "evaluate_evidence_sufficiency",
    "generate_financial_answer",
    "merge_sql_grounded_answer",
    "parse_structured_answer",
    "select_authoritative_sql_metrics",
    "select_prompt_template",
]
