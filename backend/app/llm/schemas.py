"""Provider-independent Pydantic request and response schemas for LLMClient."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class LLMCompletionStatus(str, Enum):
    COMPLETED = "COMPLETED"
    INCOMPLETE = "INCOMPLETE"
    FAILED = "FAILED"


class LLMMessage(BaseModel):
    """Normalized chat message."""

    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1)


class LLMRequestMetadata(BaseModel):
    """Non-sensitive request tracing metadata."""

    request_tag: str | None = None
    query_intent: str | None = None
    trace_id: str | None = None


class LLMRequest(BaseModel):
    """Normalized LLM generation request."""

    model: str | None = None
    system_instructions: str | None = None
    user_input: str | None = None
    messages: list[LLMMessage] = Field(default_factory=list)
    max_output_tokens: int | None = Field(default=None, ge=1, le=32768)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    timeout_seconds: float | None = Field(default=None, ge=1.0, le=300.0)
    response_format: dict[str, Any] | None = None
    raise_on_truncation: bool = False
    metadata: LLMRequestMetadata = Field(default_factory=LLMRequestMetadata)

    @model_validator(mode="after")
    def validate_prompt_present(self) -> "LLMRequest":
        has_user = bool(self.user_input and self.user_input.strip())
        has_messages = bool(self.messages)
        if not has_user and not has_messages:
            raise ValueError("LLMRequest must provide either non-empty user_input or non-empty messages.")
        return self


class LLMUsage(BaseModel):
    """Normalized token usage; fields remain None if omitted by provider."""

    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)


class LLMModelInfo(BaseModel):
    """Configured provider and model metadata."""

    provider: str
    model: str
    api_interface: str


class LLMResponse(BaseModel):
    """Normalized provider-independent LLM response."""

    text: str
    model: str
    provider: str
    request_id: str | None = None
    usage: LLMUsage = Field(default_factory=LLMUsage)
    status: LLMCompletionStatus
    finish_reason: str | None = None
    latency_ms: float = Field(ge=0.0)
    attempts: int = Field(ge=1)
    metadata: dict[str, Any] = Field(default_factory=dict)
