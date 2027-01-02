"""Financial metrics router (GET /api/v1/metrics/{ticker})."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.app.api.dependencies import build_company_summary, get_app_settings
from backend.app.core.config import Settings
from backend.app.retrieval.financial_metric_retrieval import (
    FinancialMetricQuery,
    FinancialMetricRetrievalResponse,
    FinancialMetricRetrievalStatus,
    retrieve_financial_metrics,
)
from backend.app.retrieval.metadata_filter import ALLOWED_BASES, ALLOWED_FISCAL_YEARS

router = APIRouter(prefix="/api/v1/metrics", tags=["metrics"])


@router.get("/{ticker}", response_model=FinancialMetricRetrievalResponse)
def get_company_metrics(
    ticker: str,
    fiscal_year: str | None = Query(default=None, description="Optional fiscal year filter (e.g. FY2025)"),
    reporting_basis: str | None = Query(default=None, description="CONSOLIDATED or STANDALONE"),
    metric_code: str | None = Query(default=None, description="Canonical metric code (e.g. REVENUE)"),
    limit: int = Query(default=50, ge=1, le=200),
    settings: Settings = Depends(get_app_settings),
) -> FinancialMetricRetrievalResponse:
    """Retrieve structured SQL financial metrics for a supported company."""
    summary = build_company_summary(ticker)
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unsupported company ticker '{ticker.strip().upper()}'.",
        )

    fiscal_years: list[str] = []
    if fiscal_year is not None:
        fy_norm = fiscal_year.strip().upper()
        if fy_norm not in ALLOWED_FISCAL_YEARS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unsupported fiscal_year '{fiscal_year}'. Allowed: {sorted(ALLOWED_FISCAL_YEARS)}",
            )
        fiscal_years = [fy_norm]

    reporting_bases: list[str] = []
    if reporting_basis is not None:
        basis_norm = reporting_basis.strip().upper()
        if basis_norm not in ALLOWED_BASES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unsupported reporting_basis '{reporting_basis}'. Allowed: {sorted(ALLOWED_BASES)}",
            )
        reporting_bases = [basis_norm]

    metric_codes = [metric_code.strip().upper()] if metric_code and metric_code.strip() else []

    query = FinancialMetricQuery(
        ticker_symbols=[summary.ticker],
        fiscal_years=fiscal_years,
        reporting_bases=reporting_bases,
        metric_codes=metric_codes,
        limit=limit,
    )
    resp = retrieve_financial_metrics(query, database_url=settings.database_url)
    if resp.status == FinancialMetricRetrievalStatus.DB_ERROR:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Financial metrics database query failed.",
        )
    if resp.status == FinancialMetricRetrievalStatus.UNSUPPORTED_METRIC:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=resp.warnings[0] if resp.warnings else "Unsupported metric code.",
        )
    return resp
