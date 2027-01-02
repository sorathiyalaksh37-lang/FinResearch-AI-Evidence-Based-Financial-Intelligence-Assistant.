"""Shared FastAPI dependencies and safe dependency probes."""

from __future__ import annotations

from functools import lru_cache

import httpx

from backend.app.core.config import Settings, get_settings
from backend.app.llm import LLMClient, create_llm_client
from backend.app.retrieval.query_preprocessor import COMPANY_REGISTRY
from backend.app.schemas.api import CompanySummary, HealthDependencyStatus


def get_app_settings() -> Settings:
    return get_settings()


@lru_cache(maxsize=4)
def _cached_llm_client(provider: str, base_url: str, ollama_model: str, openai_model: str) -> LLMClient:
    return create_llm_client(get_settings())


def get_llm_client_dependency(settings: Settings | None = None) -> LLMClient:
    """Return a cached LLMClient instance for API requests."""
    cfg = settings or get_settings()
    if settings is not None:
        return create_llm_client(cfg)
    return _cached_llm_client(
        cfg.llm_provider,
        cfg.ollama_base_url,
        cfg.ollama_model,
        cfg.openai_model,
    )


def build_company_summary(ticker: str) -> CompanySummary | None:
    """Resolve CompanySummary from COMPANY_REGISTRY without duplicating metadata."""
    norm = ticker.strip().upper()
    info = COMPANY_REGISTRY.get(norm)
    if info is None:
        return None
    return CompanySummary(
        ticker=norm,
        company_name=str(info["company_name"]),
        default_currency=str(info["default_currency"]),
        accounting_standard=str(info["accounting_standard"]),
        fiscal_year_rule=str(info["fiscal_year_rule"]),
        aliases=list(info["aliases"]),  # type: ignore[arg-type]
    )


def check_ollama_health(base_url: str, *, timeout_seconds: float = 2.0) -> HealthDependencyStatus:
    """Probe local Ollama /api/tags without confusing its status with PostgreSQL."""
    url = f"{base_url.rstrip('/')}/api/tags"
    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.get(url)
        if resp.status_code == 200:
            data = resp.json()
            models = [m.get("name") for m in data.get("models", []) if isinstance(m, dict) and m.get("name")]
            return HealthDependencyStatus(status="healthy", details={"available_models": models})
        return HealthDependencyStatus(
            status="unavailable",
            details={"http_status": resp.status_code},
        )
    except Exception:
        return HealthDependencyStatus(
            status="unavailable",
            details={"reason": "Ollama server unreachable"},
        )
