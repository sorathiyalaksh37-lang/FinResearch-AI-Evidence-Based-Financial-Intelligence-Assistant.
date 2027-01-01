"""Unit tests for provider-independent LLMClient & OpenAIClient (no real API calls)."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any

import httpx
import openai
import pytest

from backend.app.core.config import Settings
from backend.app.llm import (
    LLMAuthenticationError,
    LLMCompletionStatus,
    LLMConfigurationError,
    LLMConnectionError,
    LLMInvalidModelError,
    LLMInvalidResponseError,
    LLMMissingAPIKeyError,
    LLMRateLimitError,
    LLMRequest,
    LLMRequestMetadata,
    LLMResponse,
    LLMResponseTruncatedError,
    LLMServerError,
    LLMTimeoutError,
    LLMUsage,
    OpenAIClient,
    create_llm_client,
)
from backend.app.llm.exceptions import redact_secrets


def _mock_httpx_response(status_code: int = 400, headers: dict[str, str] | None = None) -> httpx.Response:
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    return httpx.Response(status_code=status_code, headers=headers or {}, request=req)


def _mock_completion(
    content: str | None = "Normalized response text.",
    *,
    model: str = "configured-test-model",
    resp_id: str = "chatcmpl-test-123",
    finish_reason: str = "stop",
    prompt_tokens: int | None = 120,
    completion_tokens: int | None = 35,
    total_tokens: int | None = 155,
    include_usage: bool = True,
    choices_empty: bool = False,
) -> Any:
    usage = (
        SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens, total_tokens=total_tokens)
        if include_usage
        else None
    )
    choices = [] if choices_empty else [SimpleNamespace(message=SimpleNamespace(content=content), finish_reason=finish_reason)]
    return SimpleNamespace(id=resp_id, model=model, choices=choices, usage=usage)


class _MockCompletions:
    def __init__(self, handler: Any) -> None:
        self._handler = handler
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self._handler(len(self.calls), kwargs)


def _make_sdk(handler: Any) -> Any:
    completions = _MockCompletions(handler)
    return SimpleNamespace(chat=SimpleNamespace(completions=completions), _completions=completions)


def test_01_llm_request_validation() -> None:
    with pytest.raises(ValueError):
        LLMRequest(model="m")
    with pytest.raises(ValueError):
        LLMRequest(user_input="hi", max_output_tokens=0)
    with pytest.raises(ValueError):
        LLMRequest(user_input="hi", temperature=3.0)
    req = LLMRequest(
        model="m",
        system_instructions="Be concise.",
        user_input="Summarize.",
        metadata=LLMRequestMetadata(request_tag="unit"),
    )
    assert req.user_input == "Summarize."


def test_02_llm_response_validation() -> None:
    resp = LLMResponse(
        text="ok",
        model="m",
        provider="openai",
        request_id="req-1",
        usage=LLMUsage(input_tokens=10, output_tokens=5, total_tokens=15),
        status=LLMCompletionStatus.COMPLETED,
        finish_reason="stop",
        latency_ms=12.5,
        attempts=1,
    )
    assert resp.status == LLMCompletionStatus.COMPLETED


def test_03_usage_normalization_omitted_fields() -> None:
    sdk = _make_sdk(lambda n, kw: _mock_completion(include_usage=False))
    client = OpenAIClient(api_key="sk-test-fake-key-1234", default_model="test-model", sdk_client=sdk)
    resp = client.generate(LLMRequest(user_input="hello"))
    assert resp.usage.input_tokens is None
    assert resp.usage.output_tokens is None
    assert resp.usage.total_tokens is None


def test_04_successful_openai_response_mapping_and_request_id() -> None:
    sdk = _make_sdk(lambda n, kw: _mock_completion("Answer text.", resp_id="chatcmpl-999"))
    client = OpenAIClient(api_key="sk-test-fake-key-1234", default_model="test-model", sdk_client=sdk)
    resp = client.generate(LLMRequest(system_instructions="Sys", user_input="Question"))
    assert resp.text == "Answer text."
    assert resp.request_id == "chatcmpl-999"
    assert resp.usage.total_tokens == 155
    assert resp.attempts == 1
    assert sdk._completions.calls[0]["messages"] == [
        {"role": "system", "content": "Sys"},
        {"role": "user", "content": "Question"},
    ]


def test_05_missing_api_key_raises() -> None:
    with pytest.raises(LLMMissingAPIKeyError):
        OpenAIClient(api_key=None, default_model="test-model")
    with pytest.raises(LLMMissingAPIKeyError):
        OpenAIClient(api_key="your-openai-api-key-here", default_model="test-model")


def test_06_invalid_or_unconfigured_model_raises() -> None:
    sdk = _make_sdk(lambda n, kw: _mock_completion())
    client = OpenAIClient(api_key="sk-test-fake-key-1234", default_model="", sdk_client=sdk)
    with pytest.raises(LLMInvalidModelError):
        client.generate(LLMRequest(user_input="hello"))


def test_07_authentication_error_mapping_non_retryable() -> None:
    def handler(n: int, kw: dict[str, Any]) -> Any:
        raise openai.AuthenticationError(
            "Invalid API key sk-secretkey1234567890",
            response=_mock_httpx_response(401, {"x-request-id": "req-auth-1"}),
            body=None,
        )

    sdk = _make_sdk(handler)
    client = OpenAIClient(api_key="sk-test-fake-key-1234", default_model="test-model", max_retries=2, sleep_fn=lambda _: None, sdk_client=sdk)
    with pytest.raises(LLMAuthenticationError) as exc_info:
        client.generate(LLMRequest(user_input="hello"))
    assert exc_info.value.retryable is False
    assert exc_info.value.request_id == "req-auth-1"
    assert "sk-secretkey" not in str(exc_info.value)
    assert len(sdk._completions.calls) == 1  # Not retried


def test_08_rate_limit_error_mapping() -> None:
    def handler(n: int, kw: dict[str, Any]) -> Any:
        raise openai.RateLimitError(
            "Rate limit exceeded",
            response=_mock_httpx_response(429, {"retry-after": "1.5"}),
            body=None,
        )

    sleeps: list[float] = []
    sdk = _make_sdk(handler)
    client = OpenAIClient(api_key="sk-test-fake-key-1234", default_model="test-model", max_retries=1, sleep_fn=sleeps.append, sdk_client=sdk)
    with pytest.raises(LLMRateLimitError) as exc_info:
        client.generate(LLMRequest(user_input="hello"))
    assert exc_info.value.retryable is True
    assert sleeps == [1.5]
    assert len(sdk._completions.calls) == 2


def test_09_timeout_error_mapping() -> None:
    def handler(n: int, kw: dict[str, Any]) -> Any:
        raise openai.APITimeoutError(request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"))

    sdk = _make_sdk(handler)
    client = OpenAIClient(api_key="sk-test-fake-key-1234", default_model="test-model", max_retries=0, sdk_client=sdk)
    with pytest.raises(LLMTimeoutError) as exc_info:
        client.generate(LLMRequest(user_input="hello"))
    assert exc_info.value.retryable is True


def test_10_connection_error_mapping() -> None:
    def handler(n: int, kw: dict[str, Any]) -> Any:
        raise openai.APIConnectionError(request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"))

    sdk = _make_sdk(handler)
    client = OpenAIClient(api_key="sk-test-fake-key-1234", default_model="test-model", max_retries=0, sdk_client=sdk)
    with pytest.raises(LLMConnectionError) as exc_info:
        client.generate(LLMRequest(user_input="hello"))
    assert exc_info.value.retryable is True


def test_11_12_invalid_and_empty_response_handling() -> None:
    sdk_empty_choices = _make_sdk(lambda n, kw: _mock_completion(choices_empty=True))
    c1 = OpenAIClient(api_key="sk-test-fake-key-1234", default_model="test-model", sdk_client=sdk_empty_choices)
    with pytest.raises(LLMInvalidResponseError):
        c1.generate(LLMRequest(user_input="hello"))

    sdk_blank = _make_sdk(lambda n, kw: _mock_completion("   "))
    c2 = OpenAIClient(api_key="sk-test-fake-key-1234", default_model="test-model", sdk_client=sdk_blank)
    with pytest.raises(LLMInvalidResponseError):
        c2.generate(LLMRequest(user_input="hello"))


def test_13_14_15_retry_and_max_retries_enforcement() -> None:
    def handler(n: int, kw: dict[str, Any]) -> Any:
        if n < 3:
            raise openai.InternalServerError("Server busy", response=_mock_httpx_response(503), body=None)
        return _mock_completion("Recovered on 3rd attempt.")

    sleeps: list[float] = []
    sdk = _make_sdk(handler)
    client = OpenAIClient(api_key="sk-test-fake-key-1234", default_model="test-model", max_retries=2, sleep_fn=sleeps.append, sdk_client=sdk)
    resp = client.generate(LLMRequest(user_input="hello"))
    assert resp.text == "Recovered on 3rd attempt."
    assert resp.attempts == 3
    assert len(sleeps) == 2

    # Exhaust max_retries=1
    sdk_fail = _make_sdk(lambda n, kw: (_ for _ in ()).throw(openai.InternalServerError("down", response=_mock_httpx_response(500), body=None)))
    client_fail = OpenAIClient(api_key="sk-test-fake-key-1234", default_model="test-model", max_retries=1, sleep_fn=lambda _: None, sdk_client=sdk_fail)
    with pytest.raises(LLMServerError):
        client_fail.generate(LLMRequest(user_input="hello"))
    assert len(sdk_fail._completions.calls) == 2


def test_16_truncation_status_and_strict_exception() -> None:
    sdk = _make_sdk(lambda n, kw: _mock_completion("Partial...", finish_reason="length"))
    client = OpenAIClient(api_key="sk-test-fake-key-1234", default_model="test-model", sdk_client=sdk)
    resp = client.generate(LLMRequest(user_input="hello"))
    assert resp.status == LLMCompletionStatus.INCOMPLETE
    assert resp.finish_reason == "length"
    with pytest.raises(LLMResponseTruncatedError):
        client.generate(LLMRequest(user_input="hello", raise_on_truncation=True))


def test_17_18_client_factory_behavior() -> None:
    cfg_ok = Settings(LLM_PROVIDER="openai", OPENAI_API_KEY="sk-test-fake-key-1234", OPENAI_MODEL="test-model")
    sdk = _make_sdk(lambda n, kw: _mock_completion())
    client = create_llm_client(cfg_ok, sdk_client=sdk)
    assert isinstance(client, OpenAIClient)
    assert client.model_info().model == "test-model"

    cfg_bad = Settings(LLM_PROVIDER="unsupported_vendor", OPENAI_API_KEY="sk-test-fake-key-1234")
    with pytest.raises(LLMConfigurationError, match="Unsupported LLM_PROVIDER"):
        create_llm_client(cfg_bad)


def test_19_20_secret_redaction_and_logging_safety(monkeypatch: pytest.MonkeyPatch) -> None:
    import backend.app.llm.openai_client as openai_client_mod

    assert redact_secrets("Authorization: Bearer abcdefghijklmnop") == "Authorization: ***REDACTED***"
    assert redact_secrets("key sk-proj-1234567890abcdef failed") == "key ***REDACTED*** failed"

    logged_messages: list[str] = []

    def capture_info(msg: str, *args: Any) -> None:
        logged_messages.append(msg % args if args else msg)

    monkeypatch.setattr(openai_client_mod.logger, "info", capture_info)

    secret_prompt = "CONFIDENTIAL_FINANCIAL_PROMPT_XYZ"
    sdk = _make_sdk(lambda n, kw: _mock_completion("Safe answer."))
    client = OpenAIClient(api_key="sk-test-fake-key-1234", default_model="test-model", sdk_client=sdk)
    client.generate(LLMRequest(system_instructions=secret_prompt, user_input=secret_prompt))

    combined = "\n".join(logged_messages)
    assert secret_prompt not in combined
    assert "sk-test-fake-key" not in combined
    assert "llm_request_completed" in combined
