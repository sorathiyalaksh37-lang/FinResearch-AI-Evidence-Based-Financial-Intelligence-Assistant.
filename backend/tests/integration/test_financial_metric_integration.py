"""Isolated PostgreSQL integration tests for Phase 5 Step 5.6 financial_metrics."""

from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import Path

import psycopg2
import pytest

from backend.app.core.config import get_settings
from backend.app.db.financial_metric_extractor import ingest_financial_metrics
from backend.app.db.migrator import DEFAULT_MIGRATIONS_DIR, apply_migrations
from backend.app.db.session import get_connection, transaction
from backend.app.retrieval.financial_metric_retrieval import (
    FinancialMetricQuery,
    FinancialMetricRetrievalStatus,
    retrieve_financial_metrics,
    retrieve_metrics_for_query,
)

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", get_settings().test_database_url)


def _pg_available(db_url: str) -> bool:
    try:
        conn = psycopg2.connect(db_url, connect_timeout=3)
        conn.close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _pg_available(TEST_DB_URL),
    reason=f"PostgreSQL test database unavailable at {TEST_DB_URL}",
)


@pytest.fixture(autouse=True)
def _reset_fm_test_db():
    apply_migrations(database_url=TEST_DB_URL, migrations_dir=DEFAULT_MIGRATIONS_DIR)
    conn = get_connection(TEST_DB_URL)
    try:
        with transaction(conn):
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE financial_metrics RESTART IDENTITY CASCADE;")
    finally:
        conn.close()


def test_financial_metrics_ingestion_idempotency_and_sql_retrieval(tmp_path: Path) -> None:
    norm_dir = tmp_path / "norm"
    norm_dir.mkdir()

    aapl_doc = {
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
            {
                "fact_id": "f-100",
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
                "dimensions": {},
                "source_reference": {"html_anchor": "#f-100"},
            }
        ],
    }
    tcs_doc = {
        "document_id": "tcs-ar-fy2025",
        "ticker_symbol": "TCS",
        "company_name": "Tata Consultancy Services Limited",
        "fiscal_year": "FY2025",
        "source_format": "PDF",
        "metadata": {"accounting_standard": "Ind AS", "reporting_currency": "INR"},
        "content_blocks": [
            {
                "block_id": "p35_txt",
                "content_type": "text_block",
                "text": "Financial results (₹ crore)",
                "source_reference": {"page_number": 35},
            },
            {
                "block_id": "tcs-ar-fy2025_p0035_t000",
                "content_type": "table",
                "statement_scope": "CONSOLIDATED",
                "section_title": "Board Report",
                "source_reference": {"page_number": 35},
                "table_data": {
                    "headers": [["Particulars", "Standalone", "Consolidated"]],
                    "rows": [
                        ["", "Financial Year 2024-25 (FY 2025)", "Financial Year 2024-25 (FY 2025)"],
                        ["Revenue from operations", "2,14,853", "2,55,324"],
                    ],
                },
            },
        ],
    }
    (norm_dir / "aapl-10k-fy2024.json").write_text(json.dumps(aapl_doc), encoding="utf-8")
    (norm_dir / "tcs-ar-fy2025.json").write_text(json.dumps(tcs_doc), encoding="utf-8")

    # 1. Insert & idempotent rerun
    r1 = ingest_financial_metrics(normalized_dir=str(norm_dir), database_url=TEST_DB_URL)
    assert r1["inserted"] == 3 and r1["skipped"] == 0
    r2 = ingest_financial_metrics(normalized_dir=str(norm_dir), database_url=TEST_DB_URL)
    assert r2["inserted"] == 0 and r2["skipped"] == 3

    # 2. NL query retrieval for AAPL
    nl_aapl = retrieve_metrics_for_query("What was Apple's revenue in FY2024?", database_url=TEST_DB_URL)
    assert nl_aapl.status == FinancialMetricRetrievalStatus.FOUND
    assert nl_aapl.record_count == 1
    assert nl_aapl.records[0].normalized_value == Decimal("391035000000.000000")
    assert nl_aapl.records[0].source_html_anchor == "#f-100"
    assert nl_aapl.records[0].source_page_number is None

    # 3. NL query retrieval for TCS standalone vs consolidated
    nl_tcs_stnd = retrieve_metrics_for_query("Show TCS standalone revenue in FY2025", database_url=TEST_DB_URL)
    assert nl_tcs_stnd.status == FinancialMetricRetrievalStatus.FOUND
    assert nl_tcs_stnd.records[0].normalized_value == Decimal("214853.000000")
    assert nl_tcs_stnd.records[0].reporting_basis == "STANDALONE"
    assert nl_tcs_stnd.records[0].source_page_number == 35
    assert nl_tcs_stnd.records[0].source_html_anchor is None

    # 4. Not found for unsupported company/year combo
    nf = retrieve_financial_metrics(
        FinancialMetricQuery(ticker_symbols=["MSFT"], metric_codes=["REVENUE"], fiscal_years=["FY2024"]),
        database_url=TEST_DB_URL,
    )
    assert nf.status == FinancialMetricRetrievalStatus.NOT_FOUND
