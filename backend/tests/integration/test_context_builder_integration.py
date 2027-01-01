"""Integration tests verifying Context Builder with live Phase 5 PostgreSQL outputs."""

from __future__ import annotations

import os

import psycopg2
import pytest

from backend.app.context import build_context
from backend.app.core.config import get_settings
from backend.app.retrieval.financial_metric_retrieval import retrieve_metrics_for_query
from backend.app.retrieval.fts_search import search_fts
from backend.app.retrieval.hybrid_rrf import compute_rrf_fusion, HybridSearchResponse, RRFConfigSummary
from backend.app.retrieval.query_preprocessor import preprocess_query
from backend.app.schemas.context import ContextBuildRequest, ContextBuildStatus

PROD_DB_URL = get_settings().database_url


def _prod_db_has_data(db_url: str) -> bool:
    try:
        conn = psycopg2.connect(db_url, connect_timeout=3)
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM financial_metrics;")
            fm_cnt = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM document_chunks;")
            dc_cnt = cur.fetchone()[0]
        conn.close()
        return fm_cnt > 0 and dc_cnt > 0
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _prod_db_has_data(PROD_DB_URL),
    reason="Production PostgreSQL database with populated Phase 5 data unavailable",
)


def test_context_builder_with_live_phase5_outputs() -> None:
    query = "What was Apple's revenue in FY2025?"
    pq = preprocess_query(query)
    metric_resp = retrieve_metrics_for_query(query, database_url=PROD_DB_URL)
    fts_hits = search_fts(pq.fts_query, filters=pq.metadata_filters, top_k=5, database_url=PROD_DB_URL)
    fused, uniq = compute_rrf_fusion([], fts_hits, k=20, final_top_k=5)

    hybrid_resp = HybridSearchResponse(
        original_query=pq.original_query,
        preprocessed_query=pq,
        metadata_filters=pq.metadata_filters,
        dense_status="OK",
        fts_status="OK",
        dense_candidate_count=0,
        fts_candidate_count=len(fts_hits),
        unique_candidate_count=uniq,
        final_candidate_count=len(fused),
        rrf_config=RRFConfigSummary(k=20, dense_weight=1.0, fts_weight=1.0, dense_top_k=40, fts_top_k=40, final_top_k=5),
        dense_latency_ms=0.0,
        fts_latency_ms=2.0,
        fusion_latency_ms=0.2,
        total_latency_ms=2.2,
        candidates=fused,
    )

    result = build_context(
        ContextBuildRequest(
            preprocessed_query=pq,
            hybrid_response=hybrid_resp,
            metric_response=metric_resp,
        )
    )
    assert result.status == ContextBuildStatus.READY
    assert result.metadata.sql_metric_count >= 1
    assert "AAPL" in result.metadata.companies_represented
    assert "FY2025" in result.metadata.fiscal_years_represented
    assert result.metadata.total_evidence_tokens <= result.metadata.evidence_budget_limit
    assert "<retrieved_evidence" in result.formatted_context
