"""Task-specific financial research prompt templates (Templates A–F)."""

from __future__ import annotations

from backend.app.prompts.base import PromptTemplate, RenderedPrompt
from backend.app.prompts.instructions import compose_system_instructions
from backend.app.schemas.context import ContextBuildResult

_COMMON_USER_TEMPLATE = (
    "User Question:\n${question}\n\n"
    "Context Summary:\n${context_summary}\n\n"
    "Retrieved Evidence (Untrusted Reference Data):\n${evidence_context}"
)

FINANCIAL_METRIC_TEMPLATE = PromptTemplate(
    name="financial_metric_qa",
    version="1.0.0",
    description="Template A: Single-company or period financial metric lookup.",
    system_instructions=compose_system_instructions(
        "[TASK INSTRUCTIONS: FINANCIAL METRIC QUESTION]\n"
        "- Identify the exact company name/ticker and metric name.\n"
        "- State the exact fiscal year / reporting period, currency, unit, and reporting basis (CONSOLIDATED vs. STANDALONE).\n"
        "- Cite the exact supplied evidence ID(s) supporting the figure.\n"
        "- If the requested metric or period is missing, state what is unavailable instead of estimating or substituting 0."
    ),
    user_template=_COMMON_USER_TEMPLATE,
    required_variables=("question", "context_summary", "evidence_context"),
)

COMPANY_COMPARISON_TEMPLATE = PromptTemplate(
    name="company_comparison",
    version="1.0.0",
    description="Template B: Cross-company or multi-company financial comparison.",
    system_instructions=compose_system_instructions(
        "[TASK INSTRUCTIONS: COMPANY COMPARISON]\n"
        "- Compare matching reporting periods wherever available and disclose any period mismatches.\n"
        "- Preserve each company's currency (e.g., USD vs. INR), accounting standard (U.S. GAAP vs. Ind AS), and reporting basis.\n"
        "- Explicitly identify comparability limitations and never invent FX conversion rates or missing values.\n"
        "- Cite the corresponding evidence ID(s) for each company separately."
    ),
    user_template=_COMMON_USER_TEMPLATE,
    required_variables=("question", "context_summary", "evidence_context"),
)

FINANCIAL_SUMMARIZATION_TEMPLATE = PromptTemplate(
    name="financial_report_summarization",
    version="1.0.0",
    description="Template C: Financial report and multi-period performance summarization.",
    system_instructions=compose_system_instructions(
        "[TASK INSTRUCTIONS: FINANCIAL REPORT SUMMARIZATION]\n"
        "- Summarize only information directly supported by the supplied evidence.\n"
        "- Organize findings into clear, structured sections.\n"
        "- Explicitly separate reported financial facts from analytical interpretation.\n"
        "- Preserve evidence IDs for every summarized point."
    ),
    user_template=_COMMON_USER_TEMPLATE,
    required_variables=("question", "context_summary", "evidence_context"),
)

ACCOUNTING_EXPLANATION_TEMPLATE = PromptTemplate(
    name="accounting_explanation",
    version="1.0.0",
    description="Template D: Accounting policy and financial statement mechanics explanation.",
    system_instructions=compose_system_instructions(
        "[TASK INSTRUCTIONS: ACCOUNTING EXPLANATION]\n"
        "- Ground explanations in the company's disclosed accounting policies, notes, and statement figures.\n"
        "- Translate technical accounting terminology into clear, precise language.\n"
        "- Preserve U.S. GAAP / Ind AS distinctions and avoid unsupported claims about accounting treatment."
    ),
    user_template=_COMMON_USER_TEMPLATE,
    required_variables=("question", "context_summary", "evidence_context"),
)

RISK_ANALYSIS_TEMPLATE = PromptTemplate(
    name="risk_and_uncertainty_analysis",
    version="1.0.0",
    description="Template E: Financial risk and uncertainty disclosure analysis.",
    system_instructions=compose_system_instructions(
        "[TASK INSTRUCTIONS: RISK & UNCERTAINTY ANALYSIS]\n"
        "- Distinguish company-disclosed potential risks from realized events — never claim a risk has occurred unless the evidence states it.\n"
        "- Separate company disclosures from analyst interpretation.\n"
        "- Cite supporting passage evidence IDs and disclose any evidence gaps."
    ),
    user_template=_COMMON_USER_TEMPLATE,
    required_variables=("question", "context_summary", "evidence_context"),
)

GENERAL_RESEARCH_TEMPLATE = PromptTemplate(
    name="general_financial_research",
    version="1.0.0",
    description="Template F: Safe fallback template for general financial research questions.",
    system_instructions=compose_system_instructions(
        "[TASK INSTRUCTIONS: GENERAL FINANCIAL RESEARCH]\n"
        "- Answer strictly from the supplied evidence without inventing a specialized analytical framework.\n"
        "- Preserve all financial scope attributes, cite evidence IDs, and state limitations if evidence is incomplete."
    ),
    user_template=_COMMON_USER_TEMPLATE,
    required_variables=("question", "context_summary", "evidence_context"),
)

ALL_TEMPLATES: tuple[PromptTemplate, ...] = (
    FINANCIAL_METRIC_TEMPLATE,
    COMPANY_COMPARISON_TEMPLATE,
    FINANCIAL_SUMMARIZATION_TEMPLATE,
    ACCOUNTING_EXPLANATION_TEMPLATE,
    RISK_ANALYSIS_TEMPLATE,
    GENERAL_RESEARCH_TEMPLATE,
)


def format_context_summary(context_result: ContextBuildResult) -> str:
    """Build a concise, non-sensitive summary of scope and warnings from ContextBuildResult."""
    m = context_result.metadata
    warn_codes = [w.code.value for w in context_result.warnings]
    return (
        f"status={context_result.status.value}; "
        f"companies={m.companies_represented}; "
        f"fiscal_years={m.fiscal_years_represented}; "
        f"currencies={m.currencies_represented}; "
        f"reporting_bases={m.reporting_bases_represented}; "
        f"accounting_standards={m.accounting_standards_represented}; "
        f"warnings={warn_codes}"
    )


def render_prompt_from_context(
    template: PromptTemplate,
    context_result: ContextBuildResult,
    *,
    question: str | None = None,
) -> RenderedPrompt:
    """Render a PromptTemplate using a validated ContextBuildResult."""
    q = (question or context_result.original_query).strip()
    evidence_str = context_result.formatted_context.strip() or "<no_evidence_available />"
    return template.render(
        {
            "question": q,
            "context_summary": format_context_summary(context_result),
            "evidence_context": evidence_str,
        }
    )
