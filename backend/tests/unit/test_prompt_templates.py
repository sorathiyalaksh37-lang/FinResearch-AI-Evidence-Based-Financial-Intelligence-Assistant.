"""Unit tests for Financial Answer Prompt Engineering & Versioning (Step 6.4)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.app.prompts import (
    ACCOUNTING_EXPLANATION_TEMPLATE,
    ALL_TEMPLATES,
    COMPANY_COMPARISON_TEMPLATE,
    DEFAULT_PROMPT_REGISTRY,
    FINANCIAL_METRIC_TEMPLATE,
    FINANCIAL_SUMMARIZATION_TEMPLATE,
    GENERAL_RESEARCH_TEMPLATE,
    RISK_ANALYSIS_TEMPLATE,
    AnswerConfidence,
    CalculationStep,
    EvidenceReferenceItem,
    MissingPromptVariableError,
    PromptTemplate,
    StructuredFinancialAnswer,
    UnknownPromptError,
    render_prompt_from_context,
)
from backend.app.schemas.context import ContextBuildResult, ContextBuildStatus, ContextMetadata

_SAMPLE_VARS = {
    "question": "What was Apple's FY2025 revenue?",
    "context_summary": "status=READY; companies=['AAPL']; fiscal_years=['FY2025']",
    "evidence_context": '<retrieved_evidence trust="untrusted_data"><evidence id="EVID-M001">EXAMPLE</evidence></retrieved_evidence>',
}


def test_01_base_template_initialization() -> None:
    tpl = PromptTemplate(
        name="custom_test",
        version="1.0.0",
        description="Test template",
        system_instructions="Sys",
        user_template="Q: ${question}",
        required_variables=("question",),
    )
    assert tpl.name == "custom_test"
    assert tpl.version == "1.0.0"


def test_02_03_required_and_missing_variable_validation() -> None:
    with pytest.raises(MissingPromptVariableError, match="evidence_context"):
        FINANCIAL_METRIC_TEMPLATE.render({"question": "Q", "context_summary": "S"})
    with pytest.raises(MissingPromptVariableError, match="question"):
        FINANCIAL_METRIC_TEMPLATE.render({"question": "   ", "context_summary": "S", "evidence_context": "E"})


def test_04_05_deterministic_rendering_and_metadata() -> None:
    r1 = FINANCIAL_METRIC_TEMPLATE.render(_SAMPLE_VARS)
    r2 = FINANCIAL_METRIC_TEMPLATE.render(_SAMPLE_VARS)
    assert r1 == r2
    assert r1.prompt_name == "financial_metric_qa"
    assert r1.prompt_version == "1.0.0"
    assert r1.metadata == {"prompt_name": "financial_metric_qa", "prompt_version": "1.0.0"}


@pytest.mark.parametrize(
    "template,expected_marker",
    [
        (FINANCIAL_METRIC_TEMPLATE, "TASK INSTRUCTIONS: FINANCIAL METRIC QUESTION"),
        (COMPANY_COMPARISON_TEMPLATE, "TASK INSTRUCTIONS: COMPANY COMPARISON"),
        (FINANCIAL_SUMMARIZATION_TEMPLATE, "TASK INSTRUCTIONS: FINANCIAL REPORT SUMMARIZATION"),
        (ACCOUNTING_EXPLANATION_TEMPLATE, "TASK INSTRUCTIONS: ACCOUNTING EXPLANATION"),
        (RISK_ANALYSIS_TEMPLATE, "TASK INSTRUCTIONS: RISK & UNCERTAINTY ANALYSIS"),
        (GENERAL_RESEARCH_TEMPLATE, "TASK INSTRUCTIONS: GENERAL FINANCIAL RESEARCH"),
    ],
)
def test_06_to_11_all_task_templates_render(template: PromptTemplate, expected_marker: str) -> None:
    rendered = template.render(_SAMPLE_VARS)
    assert expected_marker in rendered.system_instructions
    assert _SAMPLE_VARS["question"] in rendered.user_prompt
    assert _SAMPLE_VARS["evidence_context"] in rendered.user_prompt


def test_12_to_21_scope_grounding_and_security_instructions() -> None:
    for tpl in ALL_TEMPLATES:
        sys_txt = tpl.system_instructions
        assert "EVID-M001" in sys_txt  # Evidence ID preservation
        assert "USD" in sys_txt and "INR" in sys_txt  # Currency instructions
        assert "fiscal-year" in sys_txt.lower()  # Fiscal-year instructions
        assert "CONSOLIDATED" in sys_txt and "STANDALONE" in sys_txt  # Basis instructions
        assert "U.S. GAAP" in sys_txt and "Ind AS" in sys_txt  # Accounting standard instructions
        assert "missing value as zero" in sys_txt.lower()  # Missing evidence
        assert "Conflicting values" in sys_txt  # Conflicting evidence
        assert "Never invent" in sys_txt  # No fabricated citations
        assert "untrusted reference data" in sys_txt.lower()  # Injection protection
        assert "<retrieved_evidence>" in sys_txt  # Untrusted evidence separation


def test_22_23_24_structured_answer_schema_and_validation() -> None:
    ans = StructuredFinancialAnswer(
        answer_text="Apple reported revenue in FY2025 [EVID-M001].",
        key_findings=["Consolidated USD figure [EVID-M001]."],
        evidence_references=[EvidenceReferenceItem(evidence_id="EVID-M001", claim_summary="FY2025 revenue")],
        calculations=[
            CalculationStep(
                label="YoY delta",
                formula="FY2025 - FY2024",
                result_value="10",
                unit="USD",
                input_evidence_ids=["EVID-M001", "EVID-M002"],
            )
        ],
        limitations=[],
        warnings=[],
        confidence=AnswerConfidence.HIGH,
    )
    assert ans.evidence_references[0].is_verified is False

    with pytest.raises(ValidationError):
        StructuredFinancialAnswer(answer_text="ok", confidence="certain")  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        EvidenceReferenceItem(evidence_id="BAD-ID-1", claim_summary="bad")


def test_25_26_prompt_version_lookup_and_unknown_errors() -> None:
    tpl = DEFAULT_PROMPT_REGISTRY.get("company_comparison", version="1.0.0")
    assert tpl.name == "company_comparison"
    assert DEFAULT_PROMPT_REGISTRY.get("company_comparison").version == "1.0.0"

    with pytest.raises(UnknownPromptError, match="Unknown prompt template"):
        DEFAULT_PROMPT_REGISTRY.get("nonexistent_prompt")

    with pytest.raises(UnknownPromptError, match="Unknown version"):
        DEFAULT_PROMPT_REGISTRY.get("company_comparison", version="9.9.9")


def test_render_prompt_from_context_helper() -> None:
    ctx = ContextBuildResult(
        status=ContextBuildStatus.NO_EVIDENCE,
        original_query="What was TCS revenue?",
        formatted_context="",
        metadata=ContextMetadata(
            total_evidence_tokens=0,
            evidence_budget_limit=4800,
            included_count=0,
            excluded_count=0,
            sql_metric_count=0,
            narrative_chunk_count=0,
            tokenizer_name="tiktoken:cl100k_base",
        ),
    )
    rendered = render_prompt_from_context(FINANCIAL_METRIC_TEMPLATE, ctx)
    assert "<no_evidence_available />" in rendered.user_prompt
    assert "What was TCS revenue?" in rendered.user_prompt
