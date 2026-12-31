"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from urllib.parse import urlparse, urlunparse

from pydantic import Field, field_validator, model_validator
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
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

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
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return Settings()
