"""Intent-driven prompt template selection using Step 6.4 PromptRegistry."""

from __future__ import annotations

from backend.app.prompts.base import PromptTemplate
from backend.app.prompts.versioning import DEFAULT_PROMPT_REGISTRY, PromptRegistry
from backend.app.retrieval.query_preprocessor import QueryIntent

_INTENT_TO_PROMPT: dict[QueryIntent, str] = {
    QueryIntent.METRIC_LOOKUP: "financial_metric_qa",
    QueryIntent.FINANCIAL_STATEMENT_LOOKUP: "financial_metric_qa",
    QueryIntent.COMPANY_COMPARISON: "company_comparison",
    QueryIntent.MULTI_COMPANY_MULTI_YEAR_COMPARISON: "company_comparison",
    QueryIntent.YEAR_COMPARISON: "financial_report_summarization",
    QueryIntent.NARRATIVE_RESEARCH: "financial_report_summarization",
    QueryIntent.ACCOUNTING_POLICY: "accounting_explanation",
    QueryIntent.RISK_DISCLOSURE: "risk_and_uncertainty_analysis",
    QueryIntent.GENERAL_DOCUMENT_SEARCH: "general_financial_research",
    QueryIntent.AMBIGUOUS_QUERY: "general_financial_research",
}


def select_prompt_template(
    intent: QueryIntent,
    *,
    registry: PromptRegistry = DEFAULT_PROMPT_REGISTRY,
) -> PromptTemplate:
    """Select the appropriate PromptTemplate for a QueryIntent with safe fallback."""
    name = _INTENT_TO_PROMPT.get(intent, "general_financial_research")
    return registry.get(name)
