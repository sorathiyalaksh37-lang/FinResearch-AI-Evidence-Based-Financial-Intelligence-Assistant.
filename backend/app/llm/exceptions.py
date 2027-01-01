"""Provider-independent LLM exception hierarchy with secret redaction."""

from __future__ import annotations

import re

_SECRET_PATTERNS = re.compile(r"(sk-[A-Za-z0-9_\-]{8,}|Bearer\s+[A-Za-z0-9._\-]{8,})", re.IGNORECASE)


def redact_secrets(text: str) -> str:
    """Redact API keys or Bearer tokens from diagnostic messages."""
    if not text:
        return ""
    return _SECRET_PATTERNS.sub("***REDACTED***", text)


class LLMError(RuntimeError):
    """Base normalized exception for all LLM provider failures."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        retryable: bool = False,
        status_code: int | None = None,
        request_id: str | None = None,
    ) -> None:
        super().__init__(redact_secrets(message))
        self.provider = provider
        self.retryable = retryable
        self.status_code = status_code
        self.request_id = request_id


class LLMConfigurationError(LLMError):
    """Invalid or unsupported LLM provider/client configuration."""

    def __init__(self, message: str, *, provider: str = "unknown") -> None:
        super().__init__(message, provider=provider, retryable=False)


class LLMMissingAPIKeyError(LLMConfigurationError):
    """API key is missing or blank."""


class LLMAuthenticationError(LLMError):
    """Authentication failed (HTTP 401)."""

    def __init__(self, message: str, *, provider: str = "unknown", request_id: str | None = None) -> None:
        super().__init__(message, provider=provider, retryable=False, status_code=401, request_id=request_id)


class LLMPermissionError(LLMError):
    """Permission denied (HTTP 403)."""

    def __init__(self, message: str, *, provider: str = "unknown", request_id: str | None = None) -> None:
        super().__init__(message, provider=provider, retryable=False, status_code=403, request_id=request_id)


class LLMInvalidModelError(LLMConfigurationError):
    """Model identifier is missing, invalid, or not found."""


class LLMInvalidRequestError(LLMError):
    """Malformed or rejected request payload (HTTP 400/422)."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        status_code: int | None = 400,
        request_id: str | None = None,
    ) -> None:
        super().__init__(message, provider=provider, retryable=False, status_code=status_code, request_id=request_id)


class LLMRateLimitError(LLMError):
    """Provider rate-limit exceeded (HTTP 429)."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        retry_after_seconds: float | None = None,
        request_id: str | None = None,
    ) -> None:
        super().__init__(message, provider=provider, retryable=True, status_code=429, request_id=request_id)
        self.retry_after_seconds = retry_after_seconds


class LLMTimeoutError(LLMError):
    """Request timed out."""

    def __init__(self, message: str, *, provider: str = "unknown", request_id: str | None = None) -> None:
        super().__init__(message, provider=provider, retryable=True, request_id=request_id)


class LLMConnectionError(LLMError):
    """Network or transport connection failure."""

    def __init__(self, message: str, *, provider: str = "unknown", request_id: str | None = None) -> None:
        super().__init__(message, provider=provider, retryable=True, request_id=request_id)


class LLMServerError(LLMError):
    """Provider server-side failure (HTTP 5xx)."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        status_code: int | None = 500,
        request_id: str | None = None,
    ) -> None:
        super().__init__(message, provider=provider, retryable=True, status_code=status_code, request_id=request_id)


class LLMInvalidResponseError(LLMError):
    """Provider returned an empty, malformed, or unparseable response."""

    def __init__(self, message: str, *, provider: str = "unknown", request_id: str | None = None) -> None:
        super().__init__(message, provider=provider, retryable=False, request_id=request_id)


class LLMResponseTruncatedError(LLMError):
    """Output was truncated due to max_output_tokens limit."""

    def __init__(self, message: str, *, provider: str = "unknown", request_id: str | None = None) -> None:
        super().__init__(message, provider=provider, retryable=False, request_id=request_id)
