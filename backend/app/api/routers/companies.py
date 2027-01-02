"""Company metadata routers (GET /api/v1/companies, GET /api/v1/companies/{ticker})."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from backend.app.api.dependencies import build_company_summary
from backend.app.retrieval.query_preprocessor import COMPANY_REGISTRY
from backend.app.schemas.api import CompanyListResponse, CompanySummary

router = APIRouter(prefix="/api/v1/companies", tags=["companies"])


@router.get("", response_model=CompanyListResponse)
def list_companies() -> CompanyListResponse:
    """Return supported companies deterministically from COMPANY_REGISTRY."""
    summaries = [
        build_company_summary(ticker)
        for ticker in sorted(COMPANY_REGISTRY.keys())
    ]
    valid = [s for s in summaries if s is not None]
    return CompanyListResponse(count=len(valid), companies=valid)


@router.get("/{ticker}", response_model=CompanySummary)
def get_company(ticker: str) -> CompanySummary:
    """Return metadata for a single company (case-insensitive ticker lookup)."""
    summary = build_company_summary(ticker)
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unsupported company ticker '{ticker.strip().upper()}'.",
        )
    return summary
