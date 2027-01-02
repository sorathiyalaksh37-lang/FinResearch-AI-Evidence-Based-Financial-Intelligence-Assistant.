"""Unit tests for FastAPI core app, CORS, /health, /companies, and /metrics (Step 7.2)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.retrieval.financial_metric_retrieval import (
    FinancialMetricQuery,
    FinancialMetricRecord,
    FinancialMetricRetrievalResponse,
    FinancialMetricRetrievalStatus,
)
from backend.app.schemas.api import HealthDependencyStatus


def test_app_creation_openapi_and_cors() -> None:
    cfg = Settings(CORS_ORIGINS="http://localhost:5173, https://app.example.com")
    assert cfg.cors_origins == ["http://localhost:5173", "https://app.example.com"]
    application = create_app(cfg)
    client = TestClient(application)

    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    paths = openapi.json()["paths"]
    assert "/health" in paths
    assert "/api/v1/companies" in paths
    assert "/api/v1/companies/{ticker}" in paths
    assert "/api/v1/metrics/{ticker}" in paths

    cors_resp = client.options(
        "/api/v1/companies",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert cors_resp.status_code == 200
    assert cors_resp.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_cors_wildcard_rejected() -> None:
    cfg = Settings(CORS_ORIGINS="*")
    with pytest.raises(ValueError, match="Wildcard"):
        _ = cfg.cors_origins


def test_health_healthy_and_ollama_degraded(monkeypatch: pytest.MonkeyPatch) -> None:
    import backend.app.api.routers.health as health_mod

    monkeypatch.setattr(
        health_mod,
        "check_database_health",
        lambda *a, **kw: {
            "status": "HEALTHY",
            "connected": True,
            "pgvector_installed": True,
            "pgvector_version": "1.0.0",
            "record_counts": {"document_chunks": 15804},
        },
    )
    monkeypatch.setattr(
        health_mod,
        "check_ollama_health",
        lambda *a, **kw: HealthDependencyStatus(status="unavailable", details={"reason": "Ollama server unreachable"}),
    )

    client = TestClient(create_app(Settings(LLM_PROVIDER="ollama")))
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "degraded"
    assert data["database"]["status"] == "healthy"
    assert data["ollama"]["status"] == "unavailable"


def test_health_database_unavailable_returns_503_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    import backend.app.api.routers.health as health_mod

    def fail_db(*a: Any, **kw: Any) -> Any:
        raise RuntimeError("postgresql://secret_user:secret_pass@localhost:5432/finresearch")

    monkeypatch.setattr(health_mod, "check_database_health", fail_db)
    monkeypatch.setattr(
        health_mod,
        "check_ollama_health",
        lambda *a, **kw: HealthDependencyStatus(status="healthy"),
    )

    client = TestClient(create_app(Settings(LLM_PROVIDER="ollama")))
    resp = client.get("/health")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "unhealthy"
    assert body["database"]["status"] == "unhealthy"
    assert "secret_pass" not in resp.text


def test_companies_list_ordering_and_lookup() -> None:
    client = TestClient(create_app())
    resp = client.get("/api/v1/companies")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 4
    tickers = [c["ticker"] for c in data["companies"]]
    assert tickers == ["AAPL", "MSFT", "RELIANCE", "TCS"]

    # Case-insensitive lookup
    aapl = client.get("/api/v1/companies/aapl")
    assert aapl.status_code == 200
    assert aapl.json()["company_name"] == "Apple Inc."
    assert aapl.json()["default_currency"] == "USD"

    # Unknown ticker -> 404
    missing = client.get("/api/v1/companies/UNKNOWN")
    assert missing.status_code == 404


def test_metrics_endpoint_success_filters_empty_and_db_error(monkeypatch: pytest.MonkeyPatch) -> None:
    import backend.app.api.routers.metrics as metrics_mod

    sample_rec = FinancialMetricRecord(
        metric_id=1,
        document_id="aapl-10k-fy2025",
        ticker_symbol="AAPL",
        company_name="Apple Inc.",
        metric_code="REVENUE",
        metric_name="Revenue / Net Sales",
        source_concept="us-gaap:Revenues",
        raw_value="416,161",
        normalized_value=Decimal("416161000000.000000"),
        currency="USD",
        unit="USD",
        scale_multiplier=Decimal("1000000"),
        fiscal_year="FY2025",
        period_type="DURATION",
        reporting_basis="CONSOLIDATED",
        accounting_standard="U.S. GAAP",
        source_format="HTML_IXBRL",
        source_html_anchor="stmt",
        accession_number="0000320193-25-000079",
        source_fact_identifier="f-1",
        validation_status="VERIFIED",
    )

    captured_queries: list[FinancialMetricQuery] = []

    def fake_retrieve(query: FinancialMetricQuery, *, database_url: str | None = None) -> FinancialMetricRetrievalResponse:
        captured_queries.append(query)
        return FinancialMetricRetrievalResponse(
            status=FinancialMetricRetrievalStatus.FOUND,
            applied_query=query,
            record_count=1,
            records=[sample_rec],
        )

    monkeypatch.setattr(metrics_mod, "retrieve_financial_metrics", fake_retrieve)
    client = TestClient(create_app())

    r_ok = client.get("/api/v1/metrics/aapl?fiscal_year=fy2025&reporting_basis=consolidated")
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["record_count"] == 1
    assert body["records"][0]["accession_number"] == "0000320193-25-000079"
    assert captured_queries[-1].ticker_symbols == ["AAPL"]
    assert captured_queries[-1].fiscal_years == ["FY2025"]
    assert captured_queries[-1].reporting_bases == ["CONSOLIDATED"]

    # Unknown ticker -> 404
    assert client.get("/api/v1/metrics/UNKNOWN").status_code == 404

    # Invalid fiscal year -> 422
    assert client.get("/api/v1/metrics/AAPL?fiscal_year=FY2099").status_code == 422

    # Empty result
    monkeypatch.setattr(
        metrics_mod,
        "retrieve_financial_metrics",
        lambda q, database_url=None: FinancialMetricRetrievalResponse(
            status=FinancialMetricRetrievalStatus.NOT_FOUND, applied_query=q, record_count=0, records=[]
        ),
    )
    r_empty = client.get("/api/v1/metrics/AAPL")
    assert r_empty.status_code == 200
    assert r_empty.json()["record_count"] == 0

    # DB error -> 503
    monkeypatch.setattr(
        metrics_mod,
        "retrieve_financial_metrics",
        lambda q, database_url=None: FinancialMetricRetrievalResponse(
            status=FinancialMetricRetrievalStatus.DB_ERROR, applied_query=q, record_count=0, records=[]
        ),
    )
    assert client.get("/api/v1/metrics/AAPL").status_code == 503
