"""Financial answer prompt engineering & template architecture (Phase 6, Step 6.4)."""

from backend.app.prompts.base import (
    MissingPromptVariableError,
    PromptTemplate,
    PromptTemplateError,
    RenderedPrompt,
    UnknownPromptError,
)
from backend.app.prompts.instructions import (
    CORE_SYSTEM_ROLE,
    EVIDENCE_GROUNDING_RULES,
    FINANCIAL_SCOPE_RULES,
    PROMPT_INJECTION_PROTECTION_RULES,
    compose_system_instructions,
)
from backend.app.prompts.structured_answer import (
    AnswerConfidence,
    CalculationStep,
    EvidenceReferenceItem,
    StructuredFinancialAnswer,
)
from backend.app.prompts.templates import (
    ACCOUNTING_EXPLANATION_TEMPLATE,
    ALL_TEMPLATES,
    COMPANY_COMPARISON_TEMPLATE,
    FINANCIAL_METRIC_TEMPLATE,
    FINANCIAL_SUMMARIZATION_TEMPLATE,
    GENERAL_RESEARCH_TEMPLATE,
    RISK_ANALYSIS_TEMPLATE,
    format_context_summary,
    render_prompt_from_context,
)
from backend.app.prompts.versioning import DEFAULT_PROMPT_REGISTRY, PromptRegistry

__all__ = [
    "ACCOUNTING_EXPLANATION_TEMPLATE",
    "ALL_TEMPLATES",
    "AnswerConfidence",
    "COMPANY_COMPARISON_TEMPLATE",
    "CORE_SYSTEM_ROLE",
    "CalculationStep",
    "DEFAULT_PROMPT_REGISTRY",
    "EVIDENCE_GROUNDING_RULES",
    "EvidenceReferenceItem",
    "FINANCIAL_METRIC_TEMPLATE",
    "FINANCIAL_SCOPE_RULES",
    "FINANCIAL_SUMMARIZATION_TEMPLATE",
    "GENERAL_RESEARCH_TEMPLATE",
    "MissingPromptVariableError",
    "PROMPT_INJECTION_PROTECTION_RULES",
    "PromptRegistry",
    "PromptTemplate",
    "PromptTemplateError",
    "RISK_ANALYSIS_TEMPLATE",
    "RenderedPrompt",
    "StructuredFinancialAnswer",
    "UnknownPromptError",
    "compose_system_instructions",
    "format_context_summary",
    "render_prompt_from_context",
]
