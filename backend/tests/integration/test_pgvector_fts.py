"""Isolated PostgreSQL integration tests for Phase 5 Step 5.2 FTS."""

from __future__ import annotations

import os

import psycopg2
import pytest

from backend.app.core.config import get_settings
from backend.app.db.migrator import DEFAULT_MIGRATIONS_DIR, apply_migrations
from backend.app.db.session import get_connection, transaction
from backend.app.retrieval.fts_search import FTSSearchFilters, search_fts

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
def _setup_fts_test_db():
    apply_migrations(database_url=TEST_DB_URL, migrations_dir=DEFAULT_MIGRATIONS_DIR)
    conn = get_connection(TEST_DB_URL)
    try:
        with transaction(conn):
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE chunk_embeddings, document_chunks RESTART IDENTITY CASCADE;")
                rows = [
                    (
                        "aapl-10k-fy2024:narrative:00001:aaaaaaaaaaaa",
                        "aapl-10k-fy2024",
                        "a" * 64,
                        "1" * 64,
                        "Apple Inc.",
                        "AAPL",
                        "FY2024",
                        "narrative",
                        1,
                        "Consolidated operating income increased during fiscal 2024. EarningsPerShareDiluted rose.",
                        15,
                        "Item 7. Operating Income",
                        "2023-10-01 to 2024-09-28",
                        "USD",
                        "U.S. GAAP",
                        "CONSOLIDATED",
                        "HTML_IXBRL",
                        "SECTION_AND_HTML_ANCHOR",
                        None,
                        "#item7_opinc",
                        "0000320193-24-000123",
                        None,
                    ),
                    (
                        "msft-10k-fy2025:table:00002:bbbbbbbbbbbb",
                        "msft-10k-fy2025",
                        "b" * 64,
                        "2" * 64,
                        "Microsoft Corporation",
                        "MSFT",
                        "FY2025",
                        "table",
                        2,
                        "Revenue and operating income summary table for Intelligent Cloud.",
                        12,
                        "Item 7. Segment Results",
                        "2024-07-01 to 2025-06-30",
                        "USD",
                        "U.S. GAAP",
                        "CONSOLIDATED",
                        "HTML_IXBRL",
                        "SECTION_AND_HTML_ANCHOR",
                        None,
                        "#item7_seg",
                        "0000950170-25-100235",
                        "msft-10k-fy2025_t0014",
                    ),
                    (
                        "tcs-ar-fy2025:table:00003:cccccccccccc",
                        "tcs-ar-fy2025",
                        "c" * 64,
                        "3" * 64,
                        "Tata Consultancy Services Limited",
                        "TCS",
                        "FY2025",
                        "table",
                        3,
                        "Standalone revenue from operations and profit before tax.",
                        10,
                        "Standalone Financial Statements",
                        "2024-04-01 to 2025-03-31",
                        "INR",
                        "Ind AS",
                        "STANDALONE",
                        "PDF",
                        "PAGE_NUMBER",
                        304,
                        None,
                        None,
                        "tcs-ar-fy2025_p0304_t000",
                    ),
                    (
                        "reliance-ar-fy2026:accounting_note:00004:dddddddddddd",
                        "reliance-ar-fy2026",
                        "d" * 64,
                        "4" * 64,
                        "Reliance Industries Limited",
                        "RELIANCE",
                        "FY2026",
                        "accounting_note",
                        4,
                        "Consolidated accounting policy for property, plant and equipment.",
                        11,
                        "Note 2. Accounting Policies",
                        "2025-04-01 to 2026-03-31",
                        "INR",
                        "Ind AS",
                        "CONSOLIDATED",
                        "PDF",
                        "PAGE_NUMBER",
                        101,
                        None,
                        None,
                        None,
                    ),
                ]
                for r in rows:
                    cur.execute(
                        """
                        INSERT INTO document_chunks (
                            chunk_id, document_id, source_sha256, content_hash,
                            company_name, ticker_symbol, fiscal_year, chunk_type, chunk_index,
                            content, token_count, section_title, reporting_period,
                            reporting_currency, accounting_standard, reporting_basis,
                            source_format, citation_reference_type, page_number,
                            html_anchor, sec_accession_number, table_id
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s);
                        """,
                        r,
                    )
    finally:
        conn.close()


def test_fts_weighting_camelcase_filters_and_citations() -> None:
    # 1. Weight A priority: Apple has 'Operating Income' in section_title (A) vs MSFT in content (C)
    hits = search_fts('"operating income"', top_k=5, database_url=TEST_DB_URL)
    assert len(hits) == 2
    assert hits[0].chunk_id == "aapl-10k-fy2024:narrative:00001:aaaaaaaaaaaa"
    assert hits[0].page_number is None
    assert hits[0].html_anchor == "#item7_opinc"

    # 2. CamelCase expansion: 'diluted' matches EarningsPerShareDiluted
    camel_hits = search_fts("diluted", top_k=5, database_url=TEST_DB_URL)
    assert len(camel_hits) == 1
    assert camel_hits[0].ticker_symbol == "AAPL"

    # 3. Company, currency, accounting_standard & reporting_basis isolation
    tcs_stnd = search_fts(
        "revenue",
        filters=FTSSearchFilters(
            ticker_symbol="TCS",
            reporting_currency="INR",
            accounting_standard="Ind AS",
            reporting_basis="STANDALONE",
        ),
        database_url=TEST_DB_URL,
    )
    assert len(tcs_stnd) == 1
    assert tcs_stnd[0].page_number == 304
    assert tcs_stnd[0].html_anchor is None

    # Requesting CONSOLIDATED for TCS must NOT return STANDALONE
    assert (
        search_fts(
            "revenue",
            filters=FTSSearchFilters(ticker_symbol="TCS", reporting_basis="CONSOLIDATED"),
            database_url=TEST_DB_URL,
        )
        == []
    )

    # 4. SQL injection attempt returns empty safely
    assert search_fts("'; DROP TABLE document_chunks; --", database_url=TEST_DB_URL) == []


def test_fts_automatic_update_and_delete_maintenance() -> None:
    conn = get_connection(TEST_DB_URL)
    try:
        with transaction(conn):
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE document_chunks SET content = 'Goodwill impairment testing' WHERE chunk_id = %s;",
                    ("reliance-ar-fy2026:accounting_note:00004:dddddddddddd",),
                )
        hits = search_fts("goodwill", database_url=TEST_DB_URL)
        assert len(hits) == 1 and hits[0].ticker_symbol == "RELIANCE"

        with transaction(conn):
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM document_chunks WHERE chunk_id = %s;",
                    ("reliance-ar-fy2026:accounting_note:00004:dddddddddddd",),
                )
        assert search_fts("goodwill", database_url=TEST_DB_URL) == []
    finally:
        conn.close()
