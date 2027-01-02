"""FastAPI application entry point and factory for FinResearch AI."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.api.routers import companies_router, health_router, metrics_router, research_router
from backend.app.core.config import Settings, get_settings
from backend.app.core.logging import get_logger
from backend.app.schemas.api import APIErrorResponse

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Graceful startup and shutdown without forcing heavy model loads at boot."""
    logger.info("finresearch_api_starting")
    yield
    logger.info("finresearch_api_stopping")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = settings or get_settings()

    application = FastAPI(
        title="FinResearch AI API",
        description="Evidence-grounded financial research assistant backend API.",
        version="0.7.2",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled_api_exception path=%s error_type=%s", request.url.path, type(exc).__name__)
        payload = APIErrorResponse(
            error_code="INTERNAL_SERVER_ERROR",
            message="An unexpected internal error occurred.",
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=payload.model_dump(),
        )

    application.include_router(health_router)
    application.include_router(companies_router)
    application.include_router(metrics_router)
    application.include_router(research_router)

    return application


app = create_app()
