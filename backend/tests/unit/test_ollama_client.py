"""Unit tests for OllamaClient and provider factory (A. 1-12 & B. 13-16)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from backend.app.core.config import Settings
from backend.app.llm import (
    LLMCompletionStatus,
    LLMConfigurationError,
    LLMConnectionError,
    LLMInvalidModelError,
    LLMInvalidResponseError,
    LLMRequest,
    LLMServerError,
    LLMTimeoutError,
    OllamaClient,
    OpenAIClient,
    create_llm_client,
)
from backend.app.prompts import StructuredFinancialAnswer


def _make_mock_transport(handler: Any) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_01_02_03_10_12_ollama_success_endpoint_model_usage_structured() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "model": "qwen3.5:4b",
                "message": {"role": "assistant", "content": '{"answer_text": "ok"}'},
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 210,
                "eval_count": 45,
            },
        )

    http = _make_mock_transport(handler)
    client = OllamaClient(
        base_url="http://localhost:11434",
        default_model="qwen3.5:4b",
        http_client=http,
    )
    schema = StructuredFinancialAnswer.model_json_schema()
    resp = client.generate(
        LLMRequest(
            system_instructions="Sys",
            user_input="What was revenue?",
            response_format=schema,
        )
    )
    assert captured["url"] == "http://localhost:11434/api/chat"
    assert captured["body"]["model"] == "qwen3.5:4b"
    assert captured["body"]["format"] == schema
    assert captured["body"]["stream"] is False
    assert resp.provider == "ollama"
    assert resp.model == "qwen3.5:4b"
    assert resp.status == LLMCompletionStatus.COMPLETED
    assert resp.usage.input_tokens == 210
    assert resp.usage.output_tokens == 45
    assert resp.usage.total_tokens == 255


def test_04_missing_model_configuration() -> None:
    client = OllamaClient(default_model="")
    with pytest.raises(LLMInvalidModelError):
        client.generate(LLMRequest(user_input="hello"))


def test_05_connection_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    client = OllamaClient(default_model="qwen3.5:4b", max_retries=0, http_client=_make_mock_transport(handler))
    with pytest.raises(LLMConnectionError) as exc_info:
        client.generate(LLMRequest(user_input="hello"))
    assert exc_info.value.retryable is True


def test_06_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out", request=request)

    client = OllamaClient(default_model="qwen3.5:4b", max_retries=0, http_client=_make_mock_transport(handler))
    with pytest.raises(LLMTimeoutError) as exc_info:
        client.generate(LLMRequest(user_input="hello"))
    assert exc_info.value.retryable is True


def test_07_model_not_found_404() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "model 'qwen3.5:9b' not found"})

    client = OllamaClient(default_model="qwen3.5:9b", max_retries=2, sleep_fn=lambda _: None, http_client=_make_mock_transport(handler))
    with pytest.raises(LLMInvalidModelError) as exc_info:
        client.generate(LLMRequest(user_input="hello"))
    assert exc_info.value.retryable is False


def test_08_server_error_retries_and_raises() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(500, text="Internal error")

    client = OllamaClient(default_model="qwen3.5:4b", max_retries=1, sleep_fn=lambda _: None, http_client=_make_mock_transport(handler))
    with pytest.raises(LLMServerError):
        client.generate(LLMRequest(user_input="hello"))
    assert attempts == 2


def test_09_malformed_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not-json")

    client = OllamaClient(default_model="qwen3.5:4b", http_client=_make_mock_transport(handler))
    with pytest.raises(LLMInvalidResponseError):
        client.generate(LLMRequest(user_input="hello"))


def test_11_secret_safe_logging(monkeypatch: pytest.MonkeyPatch) -> None:
    import backend.app.llm.ollama_client as mod

    logged: list[str] = []
    monkeypatch.setattr(mod.logger, "info", lambda msg, *args: logged.append(msg % args if args else msg))

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"model": "qwen3.5:4b", "message": {"content": "ok"}, "done_reason": "stop"})

    secret_text = "SECRET_FINANCIAL_EVIDENCE_123"
    client = OllamaClient(default_model="qwen3.5:4b", http_client=_make_mock_transport(handler))
    client.generate(LLMRequest(system_instructions=secret_text, user_input=secret_text))
    joined = "\n".join(logged)
    assert secret_text not in joined
    assert "llm_request_completed" in joined


def test_13_14_15_16_provider_factory() -> None:
    cfg_ollama = Settings(LLM_PROVIDER="ollama", OLLAMA_MODEL="qwen3.5:4b", OLLAMA_BASE_URL="http://localhost:11434")
    c_ollama = create_llm_client(cfg_ollama)
    assert isinstance(c_ollama, OllamaClient)
    assert c_ollama.model_info().model == "qwen3.5:4b"

    cfg_openai = Settings(LLM_PROVIDER="openai", OPENAI_API_KEY="sk-test-fake-key-1234", OPENAI_MODEL="test-model")
    c_openai = create_llm_client(cfg_openai)
    assert isinstance(c_openai, OpenAIClient)

    cfg_bad = Settings(LLM_PROVIDER="bad_provider")
    with pytest.raises(LLMConfigurationError):
        create_llm_client(cfg_bad)

    cfg_bad_url = Settings(LLM_PROVIDER="ollama", OLLAMA_BASE_URL="ftp://invalid")
    with pytest.raises(LLMConfigurationError):
        create_llm_client(cfg_bad_url)
