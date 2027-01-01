"""Provider-independent LLM client package (Phase 6, Step 6.3)."""

from backend.app.llm.base import LLMClient
from backend.app.llm.exceptions import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMConnectionError,
    LLMError,
    LLMInvalidModelError,
    LLMInvalidRequestError,
    LLMInvalidResponseError,
    LLMMissingAPIKeyError,
    LLMPermissionError,
    LLMRateLimitError,
    LLMResponseTruncatedError,
    LLMServerError,
    LLMTimeoutError,
)
from backend.app.llm.factory import create_llm_client
from backend.app.llm.ollama_client import OllamaClient
from backend.app.llm.openai_client import OpenAIClient
from backend.app.llm.schemas import (
    LLMCompletionStatus,
    LLMMessage,
    LLMModelInfo,
    LLMRequest,
    LLMRequestMetadata,
    LLMResponse,
    LLMUsage,
)

__all__ = [
    "LLMAuthenticationError",
    "LLMClient",
    "LLMCompletionStatus",
    "LLMConfigurationError",
    "LLMConnectionError",
    "LLMError",
    "LLMInvalidModelError",
    "LLMInvalidRequestError",
    "LLMInvalidResponseError",
    "LLMMessage",
    "LLMMissingAPIKeyError",
    "LLMModelInfo",
    "LLMPermissionError",
    "LLMRateLimitError",
    "LLMRequest",
    "LLMRequestMetadata",
    "LLMResponse",
    "LLMResponseTruncatedError",
    "LLMServerError",
    "LLMTimeoutError",
    "LLMUsage",
    "OllamaClient",
    "OpenAIClient",
    "create_llm_client",
]
