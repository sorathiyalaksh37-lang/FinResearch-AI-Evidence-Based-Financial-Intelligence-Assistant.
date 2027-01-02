"""Health check router (GET /health)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from backend.app.api.dependencies import check_ollama_health, get_app_settings
from backend.app.core.config import Settings
from backend.app.db.health import check_database_health
from backend.app.schemas.api import HealthDependencyStatus, HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    response: Response,
    settings: Settings = Depends(get_app_settings),
) -> HealthResponse:
    """Check application, PostgreSQL + pgvector, and local Ollama dependency health."""
    try:
        db_report = check_database_health(
            settings.database_url,
            connect_timeout=settings.db_connect_timeout_sec,
        )
        db_healthy = db_report.get("status") == "HEALTHY"
        db_status = HealthDependencyStatus(
            status="healthy" if db_healthy else "unhealthy",
            details={
                "connected": bool(db_report.get("connected")),
                "pgvector_installed": bool(db_report.get("pgvector_installed")),
                "pgvector_version": db_report.get("pgvector_version"),
                "record_counts": db_report.get("record_counts", {}),
            },
        )
    except Exception:
        db_healthy = False
        db_status = HealthDependencyStatus(
            status="unhealthy",
            details={"connected": False},
        )

    if settings.llm_provider.strip().lower() == "ollama":
        ollama_status = check_ollama_health(settings.ollama_base_url)
    else:
        ollama_status = HealthDependencyStatus(
            status="not_configured",
            details={"active_provider": settings.llm_provider},
        )

    if not db_healthy:
        overall = "unhealthy"
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    elif settings.llm_provider.strip().lower() == "ollama" and ollama_status.status != "healthy":
        overall = "degraded"
    else:
        overall = "healthy"

    return HealthResponse(
        status=overall,
        application="FinResearch AI",
        version="0.7.2",
        environment=settings.app_env,
        database=db_status,
        ollama=ollama_status,
    )
