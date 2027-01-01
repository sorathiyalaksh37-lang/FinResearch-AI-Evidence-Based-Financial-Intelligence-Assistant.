"""Unit tests for Phase 5 Step 5.6 iXBRL and PDF financial metric extraction."""

from __future__ import annotations

from decimal import Decimal

from backend.app.db.financial_metric_extractor import (
    extract_ixbrl_metrics,
    extract_pdf_summary_metrics,
)


def test_ixbrl_extraction_handles_valid_nil_dimensional_and_duplicate_facts() -> None:
    doc = {
        "document_id": "aapl-10k-fy2024",
        "ticker_symbol": "AAPL",
        "company_name": "Apple Inc.",
        "fiscal_year": "FY2024",
        "source_format": "HTML_IXBRL",
        "metadata": {
            "accounting_standard": "U.S. GAAP",
            "reporting_currency": "USD",
            "sec_accession_number": "0000320193-24-000123",
        },
        "ixbrl_facts": [
            # Valid Revenue
            {
                "fact_id": "f-1",
                "concept_name": "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
                "raw_value": "391,035",
                "numeric_value": 391035000000.0,
                "is_nil": False,
                "unit_ref": "usd",
                "unit_measure": "iso4217:USD",
                "scale": 6,
                "context_ref": "c-1",
                "period_type": "duration",
                "period_start": "2023-10-01",
                "period_end": "2024-09-28",
                "instant_date": None,
                "dimensions": {},
                "source_reference": {"html_anchor": "#f-1"},
            },
            # Duplicate identical Revenue -> deduplicated
            {
                "fact_id": "f-1b",
                "concept_name": "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
                "raw_value": "391,035",
                "numeric_value": 391035000000.0,
                "is_nil": False,
                "unit_ref": "usd",
                "unit_measure": "iso4217:USD",
                "scale": 6,
                "context_ref": "c-1",
                "period_type": "duration",
                "period_start": "2023-10-01",
                "period_end": "2024-09-28",
                "instant_date": None,
                "dimensions": {},
                "source_reference": {"html_anchor": "#f-1b"},
            },
            # Dimensional segment fact -> rejected
            {
                "fact_id": "f-2",
                "concept_name": "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
                "raw_value": "201,183",
                "numeric_value": 201183000000.0,
                "is_nil": False,
                "unit_measure": "iso4217:USD",
                "scale": 6,
                "period_type": "duration",
                "period_start": "2023-10-01",
                "period_end": "2024-09-28",
                "dimensions": {"srt:ProductOrServiceAxis": "aapl:IPhoneMember"},
            },
            # Nil fact -> rejected
            {
                "fact_id": "f-3",
                "concept_name": "us-gaap:NetIncomeLoss",
                "raw_value": "—",
                "numeric_value": None,
                "is_nil": True,
                "unit_measure": "iso4217:USD",
                "period_type": "duration",
                "period_start": "2023-10-01",
                "period_end": "2024-09-28",
                "dimensions": {},
            },
            # Instant Assets fact -> valid
            {
                "fact_id": "f-4",
                "concept_name": "us-gaap:Assets",
                "raw_value": "364,980",
                "numeric_value": 364980000000.0,
                "is_nil": False,
                "unit_measure": "iso4217:USD",
                "scale": 6,
                "period_type": "instant",
                "instant_date": "2024-09-28",
                "dimensions": {},
                "source_reference": {"html_anchor": "#f-4"},
            },
        ],
    }

    recs, rej = extract_ixbrl_metrics(doc)
    assert rej == 2
    assert len(recs) == 2
    rev = next(r for r in recs if r["metric_code"] == "REVENUE")
    assert rev["normalized_value"] == Decimal("391035000000.0")
    assert rev["source_page_number"] is None
    assert rev["source_html_anchor"] == "#f-1"


def test_pdf_summary_table_extraction_preserves_bases_and_units() -> None:
    doc = {
        "document_id": "tcs-ar-fy2024",
        "ticker_symbol": "TCS",
        "company_name": "Tata Consultancy Services Limited",
        "fiscal_year": "FY2024",
        "source_format": "PDF",
        "metadata": {
            "accounting_standard": "Ind AS",
            "reporting_currency": "INR",
        },
        "content_blocks": [
            {
                "block_id": "b1",
                "content_type": "text_block",
                "text": "1. Financial results (₹ crore)",
                "source_reference": {"page_number": 55},
            },
            {
                "block_id": "tcs-ar-fy2024_p0055_t000",
                "content_type": "table",
                "statement_scope": "GENERAL",
                "section_title": "Directors Report",
                "source_reference": {"page_number": 55},
                "table_data": {
                    "headers": [["", "Standalone", "Consolidated"]],
                    "rows": [
                        ["", "Financial Year 2023-24 (FY 2024)", "Financial Year 2023-24 (FY 2024)"],
                        ["Revenue from operations", "2,02,359", "2,40,893"],
                        ["Profit for the year", "43,559", "46,099"],
                    ],
                },
            },
        ],
    }

    recs, rej = extract_pdf_summary_metrics(doc)
    assert rej == 0
    assert len(recs) == 4
    cons_rev = next(r for r in recs if r["metric_code"] == "REVENUE" and r["reporting_basis"] == "CONSOLIDATED")
    stnd_rev = next(r for r in recs if r["metric_code"] == "REVENUE" and r["reporting_basis"] == "STANDALONE")
    assert cons_rev["normalized_value"] == Decimal("240893")
    assert stnd_rev["normalized_value"] == Decimal("202359")
    assert cons_rev["unit"] == "INR crores"
    assert cons_rev["source_page_number"] == 55
    assert cons_rev["source_html_anchor"] is None
