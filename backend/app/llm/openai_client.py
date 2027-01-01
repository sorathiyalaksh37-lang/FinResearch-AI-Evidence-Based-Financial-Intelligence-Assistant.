"""OpenAI provider adapter using the official Python SDK (chat.completions)."""

from __future__ import annotations

import random
import time
from typing import Any, Callable

import openai

from backend.app.core.logging import get_logger
from backend.app.llm.base import LLMClient
from backend.app.llm.exceptions import (
    LLMAuthenticationError,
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
from backend.app.llm.schemas import (
    LLMCompletionStatus,
    LLMModelInfo,
    LLMRequest,
    LLMResponse,
    LLMUsage,
)

logger = get_logger(__name__)


def _extract_request_id(obj: Any) -> str | None:
    req_id = getattr(obj, "_request_id", None) or getattr(obj, "request_id", None)
    if req_id:
        return str(req_id)
    resp = getattr(obj, "response", None)
    headers = getattr(resp, "headers", None)
    if headers and hasattr(headers, "get"):
        return headers.get("x-request-id")
    return None


def _extract_retry_after(exc: Any) -> float | None:
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", None)
    if headers and hasattr(headers, "get"):
        raw = headers.get("retry-after")
        if raw is not None:
            try:
                val = float(raw)
                return val if val >= 0 else None
            except ValueError:
                return None
    return None


class OpenAIClient(LLMClient):
    """OpenAI adapter owning bounded retries, timeout enforcement, and usage logging."""

    API_INTERFACE = "openai.chat.completions.create"

    def __init__(
        self,
        *,
        api_key: str | None,
        default_model: str,
        timeout_seconds: float = 30.0,
        max_output_tokens: int = 1800,
        max_retries: int = 2,
        temperature: float | None = 0.0,
        base_backoff_seconds: float = 0.5,
        sleep_fn: Callable[[float], None] = time.sleep,
        sdk_client: Any = None,
    ) -> None:
        cleaned_key = (api_key or "").strip()
        if not cleaned_key or cleaned_key == "your-openai-api-key-here":
            raise LLMMissingAPIKeyError(
                "OPENAI_API_KEY is missing or set to placeholder.",
                provider=self.provider_name,
            )
        self._default_model = (default_model or "").strip()
        self._timeout_seconds = timeout_seconds
        self._max_output_tokens = max_output_tokens
        self._max_retries = max_retries
        self._temperature = temperature
        self._base_backoff_seconds = base_backoff_seconds
        self._sleep_fn = sleep_fn
        # Disable SDK-level retries (max_retries=0) so this adapter owns bounded retries cleanly.
        self._client = sdk_client or openai.OpenAI(
            api_key=cleaned_key,
            timeout=timeout_seconds,
            max_retries=0,
        )

    @property
    def provider_name(self) -> str:
        return "openai"

    def model_info(self) -> LLMModelInfo:
        return LLMModelInfo(
            provider=self.provider_name,
            model=self._default_model or "<unconfigured>",
            api_interface=self.API_INTERFACE,
        )

    def _build_messages(self, request: LLMRequest) -> list[dict[str, str]]:
        msgs: list[dict[str, str]] = []
        if request.system_instructions and request.system_instructions.strip():
            msgs.append({"role": "system", "content": request.system_instructions.strip()})
        for m in request.messages:
            msgs.append({"role": m.role, "content": m.content})
        if request.user_input and request.user_input.strip():
            msgs.append({"role": "user", "content": request.user_input.strip()})
        return msgs

    def _map_sdk_exception(self, exc: Exception) -> LLMError:
        req_id = _extract_request_id(exc)
        if isinstance(exc, openai.AuthenticationError):
            return LLMAuthenticationError(str(exc), provider=self.provider_name, request_id=req_id)
        if isinstance(exc, openai.PermissionDeniedError):
            return LLMPermissionError(str(exc), provider=self.provider_name, request_id=req_id)
        if isinstance(exc, openai.NotFoundError):
            return LLMInvalidModelError(f"Requested OpenAI model not found: {exc}", provider=self.provider_name)
        if isinstance(exc, openai.BadRequestError):
            msg = str(exc)
            if "model" in msg.lower() and ("does not exist" in msg.lower() or "invalid" in msg.lower()):
                return LLMInvalidModelError(msg, provider=self.provider_name)
            return LLMInvalidRequestError(msg, provider=self.provider_name, status_code=400, request_id=req_id)
        if isinstance(exc, openai.RateLimitError):
            return LLMRateLimitError(
                str(exc),
                provider=self.provider_name,
                retry_after_seconds=_extract_retry_after(exc),
                request_id=req_id,
            )
        if isinstance(exc, openai.APITimeoutError):
            return LLMTimeoutError(str(exc), provider=self.provider_name, request_id=req_id)
        if isinstance(exc, openai.APIConnectionError):
            return LLMConnectionError(str(exc), provider=self.provider_name, request_id=req_id)
        if isinstance(exc, openai.InternalServerError):
            return LLMServerError(
                str(exc),
                provider=self.provider_name,
                status_code=getattr(exc, "status_code", 500),
                request_id=req_id,
            )
        if isinstance(exc, openai.APIStatusError):
            status_code = getattr(exc, "status_code", 500) or 500
            if status_code >= 500:
                return LLMServerError(str(exc), provider=self.provider_name, status_code=status_code, request_id=req_id)
            return LLMInvalidRequestError(str(exc), provider=self.provider_name, status_code=status_code, request_id=req_id)
        return LLMError(f"Unexpected OpenAI provider error: {exc}", provider=self.provider_name, retryable=False)

    def _compute_backoff(self, attempt: int, err: LLMError) -> float:
        if isinstance(err, LLMRateLimitError) and err.retry_after_seconds is not None:
            return min(err.retry_after_seconds, 30.0)
        exp = self._base_backoff_seconds * (2 ** (attempt - 1))
        jitter = random.uniform(0.0, 0.25 * exp)
        return min(exp + jitter, 30.0)

    def generate(self, request: LLMRequest) -> LLMResponse:
        model = (request.model or self._default_model).strip()
        if not model:
            raise LLMInvalidModelError(
                "No OpenAI model configured. Set OPENAI_MODEL or pass request.model.",
                provider=self.provider_name,
            )

        messages = self._build_messages(request)
        max_tokens = request.max_output_tokens or self._max_output_tokens
        temperature = self._temperature if request.temperature is None else request.temperature
        timeout = request.timeout_seconds or self._timeout_seconds

        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "timeout": timeout,
        }
        if temperature is not None:
            kwargs["temperature"] = temperature
        if request.response_format is not None:
            kwargs["response_format"] = request.response_format

        total_attempts = 1 + self._max_retries
        t0 = time.perf_counter()
        raw_resp: Any = None
        used_attempts = 0

        for attempt in range(1, total_attempts + 1):
            used_attempts = attempt
            try:
                raw_resp = self._client.chat.completions.create(**kwargs)
                break
            except Exception as exc:
                mapped = self._map_sdk_exception(exc)
                if not mapped.retryable or attempt >= total_attempts:
                    logger.warning(
                        "llm_request_failed provider=%s model=%s error_type=%s retryable=%s attempts=%d request_id=%s",
                        self.provider_name,
                        model,
                        type(mapped).__name__,
                        mapped.retryable,
                        attempt,
                        mapped.request_id,
                    )
                    raise mapped from exc
                delay = self._compute_backoff(attempt, mapped)
                self._sleep_fn(delay)

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        req_id = getattr(raw_resp, "id", None) or _extract_request_id(raw_resp)
        choices = getattr(raw_resp, "choices", None) or []
        if not choices:
            raise LLMInvalidResponseError("OpenAI response returned no choices.", provider=self.provider_name, request_id=req_id)

        first = choices[0]
        msg_obj = getattr(first, "message", None)
        content = getattr(msg_obj, "content", None)
        finish_reason = getattr(first, "finish_reason", None)
        if not isinstance(content, str) or not content.strip():
            raise LLMInvalidResponseError("OpenAI response contained empty message content.", provider=self.provider_name, request_id=req_id)

        usage_obj = getattr(raw_resp, "usage", None)
        usage = LLMUsage(
            input_tokens=getattr(usage_obj, "prompt_tokens", None) if usage_obj else None,
            output_tokens=getattr(usage_obj, "completion_tokens", None) if usage_obj else None,
            total_tokens=getattr(usage_obj, "total_tokens", None) if usage_obj else None,
        )

        if finish_reason == "length":
            if request.raise_on_truncation:
                raise LLMResponseTruncatedError(
                    "OpenAI response was truncated due to max_output_tokens limit.",
                    provider=self.provider_name,
                    request_id=req_id,
                )
            status = LLMCompletionStatus.INCOMPLETE
        else:
            status = LLMCompletionStatus.COMPLETED

        resp_model = getattr(raw_resp, "model", None) or model
        logger.info(
            "llm_request_completed provider=%s model=%s status=%s attempts=%d input_tokens=%s output_tokens=%s total_tokens=%s latency_ms=%.3f request_id=%s",
            self.provider_name,
            resp_model,
            status.value,
            used_attempts,
            usage.input_tokens,
            usage.output_tokens,
            usage.total_tokens,
            latency_ms,
            req_id,
        )

        return LLMResponse(
            text=content,
            model=resp_model,
            provider=self.provider_name,
            request_id=req_id,
            usage=usage,
            status=status,
            finish_reason=finish_reason,
            latency_ms=latency_ms,
            attempts=used_attempts,
            metadata={"api_interface": self.API_INTERFACE, "request_tag": request.metadata.request_tag},
        )
