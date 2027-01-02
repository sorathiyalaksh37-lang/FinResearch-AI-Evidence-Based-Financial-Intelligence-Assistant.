"""Deterministic source resolution for metric and narrative evidence."""

from __future__ import annotations

from backend.app.schemas.citation import CitationVerificationStatus, VerifiedCitation
from backend.app.schemas.context import EvidenceItem, FinancialMetricEvidence, NarrativeEvidence


def resolve_evidence_item(
    item: EvidenceItem,
    *,
    scope_warnings: list[str] | None = None,
) -> tuple[VerifiedCitation | None, str | None]:
    """Resolve an EvidenceItem to a VerifiedCitation without inventing missing fields.

    Returns (VerifiedCitation, None) on success or (None, error_reason) if critical source metadata is missing.
    """
    cit = item.citation
    sc = item.scope
    if not cit.document_id.strip() or not cit.citation_reference_type.strip():
        return None, f"Missing document_id or citation_reference_type on {item.evidence_id}."

    warnings = list(scope_warnings or [])
    has_location = any(
        [
            cit.page_number is not None,
            bool(cit.page_numbers),
            bool(cit.table_id),
            bool(cit.html_anchor),
            bool(cit.sec_accession_number),
            bool(cit.source_fact_identifier),
        ]
    )
    if not has_location:
        warnings.append(f"MISSING_SOURCE_LOCATION: No page, table, or HTML anchor recorded on {item.evidence_id}.")

    if any("MISMATCH" in w for w in warnings):
        status = CitationVerificationStatus.SCOPE_MISMATCH
    elif warnings:
        status = CitationVerificationStatus.PARTIALLY_VERIFIED
    else:
        status = CitationVerificationStatus.VERIFIED

    if isinstance(item, FinancialMetricEvidence):
        return (
            VerifiedCitation(
                evidence_id=item.evidence_id,
                evidence_type=item.evidence_type,
                document_id=cit.document_id,
                citation_reference_type=cit.citation_reference_type,
                ticker_symbol=sc.ticker_symbol,
                company_name=sc.company_name,
                fiscal_year=sc.fiscal_year,
                reporting_period=sc.reporting_period,
                currency=item.currency,
                accounting_standard=sc.accounting_standard,
                reporting_basis=sc.reporting_basis,
                page_number=cit.page_number,
                page_numbers=list(cit.page_numbers),
                table_id=cit.table_id,
                sec_accession_number=cit.sec_accession_number,
                html_anchor=cit.html_anchor,
                source_fact_identifier=cit.source_fact_identifier,
                metric_id=item.metric_id,
                metric_name=item.metric_name,
                chunk_id=None,
                status=status,
                scope_warnings=warnings,
            ),
            None,
        )

    assert isinstance(item, NarrativeEvidence)
    return (
        VerifiedCitation(
            evidence_id=item.evidence_id,
            evidence_type=item.evidence_type,
            document_id=cit.document_id,
            citation_reference_type=cit.citation_reference_type,
            ticker_symbol=sc.ticker_symbol,
            company_name=sc.company_name,
            fiscal_year=sc.fiscal_year,
            reporting_period=sc.reporting_period,
            currency=sc.reporting_currency,
            accounting_standard=sc.accounting_standard,
            reporting_basis=sc.reporting_basis,
            page_number=cit.page_number,
            page_numbers=list(cit.page_numbers),
            table_id=cit.table_id,
            sec_accession_number=cit.sec_accession_number,
            html_anchor=cit.html_anchor,
            source_fact_identifier=None,
            metric_id=None,
            metric_name=None,
            chunk_id=item.chunk_id,
            status=status,
            scope_warnings=warnings,
        ),
        None,
    )
