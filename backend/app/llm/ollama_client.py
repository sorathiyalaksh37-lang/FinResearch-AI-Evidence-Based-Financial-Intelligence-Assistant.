"""Local Ollama LLM provider adapter using POST /api/chat."""

from __future__ import annotations

import random
import time
from typing import Any, Callable

import httpx

from backend.app.core.logging import get_logger
from backend.app.llm.base import LLMClient
from backend.app.llm.exceptions import (
    LLMConfigurationError,
    LLMConnectionError,
    LLMError,
    LLMInvalidModelError,
    LLMInvalidRequestError,
    LLMInvalidResponseError,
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


class OllamaClient(LLMClient):
    """Ollama adapter owning bounded retries, timeout enforcement, and structured format support."""

    API_INTERFACE = "ollama.POST /api/chat"

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:11434",
        default_model: str = "",
        timeout_seconds: float = 30.0,
        max_output_tokens: int = 1800,
        max_retries: int = 2,
        temperature: float | None = 0.0,
        base_backoff_seconds: float = 0.5,
        sleep_fn: Callable[[float], None] = time.sleep,
        http_client: httpx.Client | None = None,
    ) -> None:
        cleaned_url = (base_url or "").strip().rstrip("/")
        if not cleaned_url or not (cleaned_url.startswith("http://") or cleaned_url.startswith("https://")):
            raise LLMConfigurationError(
                f"Invalid OLLAMA_BASE_URL '{base_url}'. Must start with http:// or https://.",
                provider=self.provider_name,
            )
        self._base_url = cleaned_url
        self._default_model = (default_model or "").strip()
        self._timeout_seconds = timeout_seconds
        self._max_output_tokens = max_output_tokens
        self._max_retries = max_retries
        self._temperature = temperature
        self._base_backoff_seconds = base_backoff_seconds
        self._sleep_fn = sleep_fn
        self._http_client = http_client

    @property
    def provider_name(self) -> str:
        return "ollama"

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

    def _map_http_status(self, response: httpx.Response, model: str) -> LLMError:
        code = response.status_code
        body_preview = response.text[:300] if response.text else ""
        if code == 404:
            return LLMInvalidModelError(
                f"Ollama model '{model}' not found (HTTP 404): {body_preview}",
                provider=self.provider_name,
            )
        if code in {400, 422}:
            return LLMInvalidRequestError(
                f"Ollama rejected request (HTTP {code}): {body_preview}",
                provider=self.provider_name,
                status_code=code,
            )
        if code == 429:
            return LLMRateLimitError(
                f"Ollama rate limit (HTTP 429): {body_preview}",
                provider=self.provider_name,
            )
        if code >= 500:
            return LLMServerError(
                f"Ollama server error (HTTP {code}): {body_preview}",
                provider=self.provider_name,
                status_code=code,
            )
        return LLMError(
            f"Unexpected Ollama HTTP {code}: {body_preview}",
            provider=self.provider_name,
            retryable=False,
            status_code=code,
        )

    def _compute_backoff(self, attempt: int) -> float:
        exp = self._base_backoff_seconds * (2 ** (attempt - 1))
        jitter = random.uniform(0.0, 0.25 * exp)
        return min(exp + jitter, 30.0)

    def _post_chat(self, payload: dict[str, Any], timeout: float) -> httpx.Response:
        url = f"{self._base_url}/api/chat"
        if self._http_client is not None:
            return self._http_client.post(url, json=payload, timeout=timeout)
        with httpx.Client(timeout=timeout) as client:
            return client.post(url, json=payload)

    def generate(self, request: LLMRequest) -> LLMResponse:
        model = (request.model or self._default_model).strip()
        if not model:
            raise LLMInvalidModelError(
                "No Ollama model configured. Set OLLAMA_MODEL or pass request.model.",
                provider=self.provider_name,
            )

        timeout = request.timeout_seconds or self._timeout_seconds
        max_tokens = request.max_output_tokens or self._max_output_tokens
        temperature = self._temperature if request.temperature is None else request.temperature

        options: dict[str, Any] = {"num_predict": max_tokens}
        if temperature is not None:
            options["temperature"] = temperature

        payload: dict[str, Any] = {
            "model": model,
            "messages": self._build_messages(request),
            "stream": False,
            "options": options,
        }
        if request.response_format is not None:
            payload["format"] = request.response_format

        total_attempts = 1 + self._max_retries
        t0 = time.perf_counter()
        resp: httpx.Response | None = None
        used_attempts = 0

        for attempt in range(1, total_attempts + 1):
            used_attempts = attempt
            try:
                resp = self._post_chat(payload, timeout)
                if resp.status_code >= 400:
                    mapped = self._map_http_status(resp, model)
                    if not mapped.retryable or attempt >= total_attempts:
                        raise mapped
                    self._sleep_fn(self._compute_backoff(attempt))
                    continue
                break
            except LLMError:
                raise
            except httpx.TimeoutException as exc:
                mapped = LLMTimeoutError(f"Ollama request timed out after {timeout}s: {exc}", provider=self.provider_name)
                if attempt >= total_attempts:
                    raise mapped from exc
                self._sleep_fn(self._compute_backoff(attempt))
            except httpx.RequestError as exc:
                mapped = LLMConnectionError(f"Ollama connection failure: {exc}", provider=self.provider_name)
                if attempt >= total_attempts:
                    raise mapped from exc
                self._sleep_fn(self._compute_backoff(attempt))

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        assert resp is not None
        try:
            data = resp.json()
        except Exception as exc:
            raise LLMInvalidResponseError("Ollama returned invalid JSON response.", provider=self.provider_name) from exc

        if not isinstance(data, dict):
            raise LLMInvalidResponseError("Ollama response JSON must be an object.", provider=self.provider_name)

        msg = data.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise LLMInvalidResponseError("Ollama response contained empty message content.", provider=self.provider_name)

        done_reason = data.get("done_reason")
        if done_reason == "length":
            if request.raise_on_truncation:
                raise LLMResponseTruncatedError(
                    "Ollama response was truncated due to num_predict limit.",
                    provider=self.provider_name,
                )
            status = LLMCompletionStatus.INCOMPLETE
        else:
            status = LLMCompletionStatus.COMPLETED

        in_tok = data.get("prompt_eval_count")
        out_tok = data.get("eval_count")
        in_val = int(in_tok) if isinstance(in_tok, int) and not isinstance(in_tok, bool) and in_tok >= 0 else None
        out_val = int(out_tok) if isinstance(out_tok, int) and not isinstance(out_tok, bool) and out_tok >= 0 else None
        tot_val = (in_val + out_val) if (in_val is not None and out_val is not None) else None
        usage = LLMUsage(input_tokens=in_val, output_tokens=out_val, total_tokens=tot_val)

        resp_model = str(data.get("model") or model)
        logger.info(
            "llm_request_completed provider=%s model=%s status=%s attempts=%d input_tokens=%s output_tokens=%s total_tokens=%s latency_ms=%.3f",
            self.provider_name,
            resp_model,
            status.value,
            used_attempts,
            usage.input_tokens,
            usage.output_tokens,
            usage.total_tokens,
            latency_ms,
        )

        return LLMResponse(
            text=content,
            model=resp_model,
            provider=self.provider_name,
            request_id=None,
            usage=usage,
            status=status,
            finish_reason=str(done_reason) if done_reason is not None else None,
            latency_ms=latency_ms,
            attempts=used_attempts,
            metadata={"api_interface": self.API_INTERFACE, "request_tag": request.metadata.request_tag},
        )
