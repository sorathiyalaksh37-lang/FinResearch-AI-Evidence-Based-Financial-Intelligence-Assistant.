"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
import math
from urllib.parse import urlparse, urlunparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def redact_database_url(url: str) -> str:
    """Redact username/password from a PostgreSQL DSN before logging or reporting."""
    try:
        parsed = urlparse(url)
        if parsed.password or parsed.username:
            host = parsed.hostname or "localhost"
            port = f":{parsed.port}" if parsed.port else ""
            netloc = f"***@{host}{port}"
            return urlunparse(parsed._replace(netloc=netloc))
    except Exception:
        pass
    return url


class Settings(BaseSettings):
    """Runtime settings for FinResearch AI."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(
        default="postgresql://localhost:5432/finresearch",
        alias="DATABASE_URL",
    )
    test_database_url: str = Field(
        default="postgresql://localhost:5432/finresearch_test",
        alias="TEST_DATABASE_URL",
    )
    db_connect_timeout_sec: int = Field(
        default=5, ge=1, le=60, alias="DB_CONNECT_TIMEOUT_SEC"
    )
    db_pool_min_conn: int = Field(default=1, ge=1, le=20, alias="DB_POOL_MIN_CONN")
    db_pool_max_conn: int = Field(default=5, ge=1, le=100, alias="DB_POOL_MAX_CONN")

    embedding_model_name: str = Field(
        default="BAAI/bge-base-en-v1.5",
        alias="EMBEDDING_MODEL_NAME",
    )
    embedding_dimension: int = Field(default=768, alias="EMBEDDING_DIMENSION")
    embedding_batch_size: int = Field(default=32, alias="EMBEDDING_BATCH_SIZE")
    embedding_device: str = Field(default="auto", alias="EMBEDDING_DEVICE")

    fts_top_k: int = Field(default=40, ge=1, le=200, alias="FTS_TOP_K")
    fts_max_top_k: int = Field(default=200, ge=1, le=500, alias="FTS_MAX_TOP_K")
    fts_query_timeout_ms: int = Field(default=5000, ge=100, le=60000, alias="FTS_QUERY_TIMEOUT_MS")
    fts_max_query_length: int = Field(default=1000, ge=10, le=5000, alias="FTS_MAX_QUERY_LENGTH")
    fts_text_search_config: str = Field(default="english", alias="FTS_TEXT_SEARCH_CONFIG")

    dense_top_k: int = Field(default=40, ge=1, le=200, alias="DENSE_TOP_K")
    rrf_k: int = Field(default=20, ge=1, le=500, alias="RRF_K")
    rrf_dense_weight: float = Field(default=1.0, ge=0.0, alias="RRF_DENSE_WEIGHT")
    rrf_fts_weight: float = Field(default=1.0, ge=0.0, alias="RRF_FTS_WEIGHT")
    rrf_final_top_k: int = Field(default=25, ge=1, alias="RRF_FINAL_TOP_K")
    rrf_max_final_top_k: int = Field(default=100, ge=1, le=500, alias="RRF_MAX_FINAL_TOP_K")

    reranker_model_name: str = Field(default="BAAI/bge-reranker-base", alias="RERANKER_MODEL_NAME")
    reranker_revision: str | None = Field(default=None, alias="RERANKER_REVISION")
    reranker_batch_size: int = Field(default=16, ge=1, le=64, alias="RERANKER_BATCH_SIZE")
    reranker_max_length: int = Field(default=512, ge=64, le=8192, alias="RERANKER_MAX_LENGTH")
    reranker_final_top_k: int = Field(default=8, ge=1, le=100, alias="RERANKER_FINAL_TOP_K")
    reranker_device: str = Field(default="auto", alias="RERANKER_DEVICE")
    reranker_cache_dir: str | None = Field(default=None, alias="RERANKER_CACHE_DIR")
    reranker_fallback_on_error: bool = Field(default=True, alias="RERANKER_FALLBACK_ON_ERROR")

    llm_provider: str = Field(default="ollama", alias="LLM_PROVIDER")
    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str = Field(default="", alias="OLLAMA_MODEL")
    openai_api_key: SecretStr | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="", alias="OPENAI_MODEL")
    llm_timeout_seconds: float = Field(default=30.0, ge=1.0, le=300.0, alias="LLM_TIMEOUT_SECONDS")
    llm_max_output_tokens: int = Field(default=1800, ge=1, le=32768, alias="LLM_MAX_OUTPUT_TOKENS")
    llm_max_retries: int = Field(default=2, ge=0, le=5, alias="LLM_MAX_RETRIES")
    llm_temperature: float | None = Field(default=0.0, ge=0.0, le=2.0, alias="LLM_TEMPERATURE")

    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    app_env: str = Field(default="development", alias="APP_ENV")
    cors_origins_raw: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )

    @property
    def cors_origins(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins_raw.split(",") if o.strip()]
        for origin in origins:
            if origin == "*":
                raise ValueError("Wildcard '*' is not allowed in CORS_ORIGINS.")
            if not (origin.startswith("http://") or origin.startswith("https://")):
                raise ValueError(f"Invalid CORS origin '{origin}'. Must start with http:// or https://.")
        return origins

    @field_validator("database_url", "test_database_url")
    @classmethod
    def validate_postgres_dsn(cls, value: str) -> str:
        v = value.strip()
        if not v or not (v.startswith("postgresql://") or v.startswith("postgres://")):
            raise ValueError("Database URL must start with 'postgresql://' or 'postgres://'")
        return v

    @model_validator(mode="after")
    def validate_pool_bounds(self) -> "Settings":
        if self.db_pool_min_conn > self.db_pool_max_conn:
            raise ValueError("DB_POOL_MIN_CONN must be <= DB_POOL_MAX_CONN")
        if self.fts_top_k > self.fts_max_top_k:
            raise ValueError("FTS_TOP_K must be <= FTS_MAX_TOP_K")
        if self.fts_text_search_config not in {"english", "simple"}:
            raise ValueError("FTS_TEXT_SEARCH_CONFIG must be 'english' or 'simple'")
        if not (math.isfinite(self.rrf_dense_weight) and math.isfinite(self.rrf_fts_weight)):
            raise ValueError("RRF weights must be finite numbers")
        if self.rrf_dense_weight + self.rrf_fts_weight <= 0.0:
            raise ValueError("At least one RRF weight must be > 0")
        if self.rrf_final_top_k > self.rrf_max_final_top_k:
            raise ValueError("RRF_FINAL_TOP_K must be <= RRF_MAX_FINAL_TOP_K")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return Settings()
