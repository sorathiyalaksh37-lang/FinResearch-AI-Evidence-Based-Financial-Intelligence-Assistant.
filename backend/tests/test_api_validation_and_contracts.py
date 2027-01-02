"""Comprehensive API contract, validation, OpenAPI, error & security tests (Step 7.4)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.app.api.routers.research as research_mod
from backend.app.answer_generation import AnswerGenerationStatus, FinancialAnswerResponse
from backend.app.core.config import Settings
from backend.app.llm import LLMClient, LLMModelInfo, LLMRequest, LLMResponse, LLMUsage
from backend.app.llm.schemas import LLMCompletionStatus
from backend.app.main import create_app


class _StubLLM(LLMClient):
    @property
    def provider_name(self) -> str:
        return "ollama"

    def model_info(self) -> LLMModelInfo:
        return LLMModelInfo(provider="ollama", model="qwen2.5:3b-instruct", api_interface="ollama.POST /api/chat")

    def generate(self, request: LLMRequest) -> LLMResponse:
        return LLMResponse(
            text="{}", model="qwen2.5:3b-instruct", provider="ollama",
            usage=LLMUsage(), status=LLMCompletionStatus.COMPLETED, latency_ms=1.0, attempts=1,
        )


def _mocked_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(research_mod, "get_llm_client_dependency", lambda settings=None: _StubLLM())
    return TestClient(create_app(Settings(LLM_PROVIDER="ollama", OLLAMA_MODEL="qwen2.5:3b-instruct")))


def test_openapi_and_docs_endpoints_registered() -> None:
    client = TestClient(create_app())
    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200
    assert "SwaggerUIBundle" in docs_resp.text

    spec = client.get("/openapi.json").json()
    paths = spec["paths"]
    assert set(paths.keys()) == {
        "/health",
        "/api/v1/companies",
        "/api/v1/companies/{ticker}",
        "/api/v1/metrics/{ticker}",
        "/api/v1/research/query",
    }
    assert "get" in paths["/health"]
    assert "get" in paths["/api/v1/companies"]
    assert "get" in paths["/api/v1/companies/{ticker}"]
    assert "get" in paths["/api/v1/metrics/{ticker}"]
    assert "post" in paths["/api/v1/research/query"]


def test_request_validation_12_cases(monkeypatch: pytest.MonkeyPatch) -> None:
    captured_questions: list[str] = []

    def fake_gen(req: Any, **kw: Any) -> FinancialAnswerResponse:
        captured_questions.append(req.question)
        return FinancialAnswerResponse(
            original_question=req.question,
            status=AnswerGenerationStatus.INSUFFICIENT_EVIDENCE,
            total_latency_ms=1.0,
        )

    monkeypatch.setattr(research_mod, "generate_financial_answer", fake_gen)
    client = _mocked_client(monkeypatch)

    # 1. Empty question
    assert client.post("/api/v1/research/query", json={"question": ""}).status_code == 422
    # 2. Whitespace-only question
    assert client.post("/api/v1/research/query", json={"question": "   \t\n "}).status_code == 422
    # 3. Excessively long question
    assert client.post("/api/v1/research/query", json={"question": "a" * 1001}).status_code == 422
    # 4. Invalid JSON
    r_bad_json = client.post("/api/v1/research/query", content="{not-json", headers={"Content-Type": "application/json"})
    assert r_bad_json.status_code == 422
    # 5. Missing required question
    assert client.post("/api/v1/research/query", json={"company_tickers": ["AAPL"]}).status_code == 422
    # 6. Invalid company ticker
    assert client.post("/api/v1/research/query", json={"question": "Revenue?", "company_tickers": ["GOOGL"]}).status_code == 422
    # 7. Lowercase ticker normalization + 8. Valid FY filter + 12. Multiple valid tickers
    r_ok = client.post(
        "/api/v1/research/query",
        json={"question": "Compare revenue", "company_tickers": ["aapl", "msft"], "fiscal_years": ["fy2025"]},
    )
    assert r_ok.status_code == 200
    assert "AAPL" in captured_questions[-1] and "MSFT" in captured_questions[-1] and "FY2025" in captured_questions[-1]
    # 9. Invalid fiscal-year format
    assert client.post("/api/v1/research/query", json={"question": "Revenue?", "fiscal_years": ["2025"]}).status_code == 422
    # 10. Invalid reporting basis
    assert client.post("/api/v1/research/query", json={"question": "Revenue?", "reporting_basis": "COMBINED"}).status_code == 422
    # 11. Unsupported request fields / internal config override blocked
    assert client.post(
        "/api/v1/research/query",
        json={"question": "Revenue?", "model": "gpt-4o", "openai_api_key": "sk-1234"},
    ).status_code == 422


def test_timeout_returns_504_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _mocked_client(monkeypatch)
    monkeypatch.setattr(
        research_mod,
        "generate_financial_answer",
        lambda req, **kw: FinancialAnswerResponse(
            original_question=req.question,
            status=AnswerGenerationStatus.FAILED,
            error_message="Ollama request timed out after 30.0s",
            total_latency_ms=30000.0,
        ),
    )
    resp = client.post("/api/v1/research/query", json={"question": "What was Apple's revenue?"})
    assert resp.status_code == 504
    assert resp.json()["detail"] == "LLM generation timed out."
