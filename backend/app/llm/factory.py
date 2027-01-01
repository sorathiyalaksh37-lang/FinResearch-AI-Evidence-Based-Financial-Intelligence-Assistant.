"""Provider factory for constructing configured LLMClient instances."""

from __future__ import annotations

from typing import Any

from backend.app.core.config import Settings, get_settings
from backend.app.llm.base import LLMClient
from backend.app.llm.exceptions import LLMConfigurationError
from backend.app.llm.ollama_client import OllamaClient
from backend.app.llm.openai_client import OpenAIClient


def create_llm_client(
    settings: Settings | None = None,
    *,
    sdk_client: Any = None,
    http_client: Any = None,
) -> LLMClient:
    """Instantiate the configured LLM provider client (ollama or openai)."""
    cfg = settings or get_settings()
    provider = (cfg.llm_provider or "").strip().lower()
    if provider == "ollama":
        return OllamaClient(
            base_url=cfg.ollama_base_url,
            default_model=cfg.ollama_model,
            timeout_seconds=cfg.llm_timeout_seconds,
            max_output_tokens=cfg.llm_max_output_tokens,
            max_retries=cfg.llm_max_retries,
            temperature=cfg.llm_temperature,
            http_client=http_client,
        )
    if provider == "openai":
        raw_key = cfg.openai_api_key.get_secret_value() if cfg.openai_api_key is not None else None
        return OpenAIClient(
            api_key=raw_key,
            default_model=cfg.openai_model,
            timeout_seconds=cfg.llm_timeout_seconds,
            max_output_tokens=cfg.llm_max_output_tokens,
            max_retries=cfg.llm_max_retries,
            temperature=cfg.llm_temperature,
            sdk_client=sdk_client,
        )
    raise LLMConfigurationError(
        f"Unsupported LLM_PROVIDER '{cfg.llm_provider}'. Supported providers: ['ollama', 'openai'].",
        provider=cfg.llm_provider or "unknown",
    )
