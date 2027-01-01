# LLM Client Architecture (Phase 6 – Step 6.3)

## 1. Selected API Interface & Model Status

- **Installed SDK:** `openai==1.54.0` (verified in Python environment).
- **Selected API Interface:** `client.chat.completions.create(...)` (`POST /v1/chat/completions`), which is the supported interface in `openai==1.54.0` (the newer `responses.create()` interface requires `openai>=1.66.0`).
- **Model Configuration:** `OPENAI_MODEL` is **intentionally unconfirmed/blank by default** in `Settings` and `.env.example`. No model identifier is hardcoded; callers or environment configuration must supply `OPENAI_MODEL` (or `LLMRequest.model`), otherwise `OpenAIClient` raises `LLMInvalidModelError`.
- **Provider Abstraction:** Application code depends solely on `LLMClient.generate(request: LLMRequest) -> LLMResponse` (`backend/app/llm/base.py`), isolating OpenAI SDK types inside `OpenAIClient` (`backend/app/llm/openai_client.py`).

## 2. Package Structure (`backend/app/llm/`)

| Module | Responsibility |
|---|---|
| `base.py` | Abstract `LLMClient` interface (`provider_name`, `model_info()`, `generate()`) |
| `schemas.py` | `LLMRequest`, `LLMMessage`, `LLMRequestMetadata`, `LLMResponse`, `LLMUsage`, `LLMModelInfo`, `LLMCompletionStatus` |
| `exceptions.py` | Normalized `LLMError` hierarchy with `retryable` flags and `redact_secrets()` |
| `openai_client.py` | `OpenAIClient` adapter (`max_retries=0` on SDK, adapter-owned bounded retries, timeout, usage normalization) |
| `factory.py` | `create_llm_client(settings)` provider factory |

## 3. Retry & Timeout Ownership

- **Single Retry Owner:** `OpenAIClient` initializes `openai.OpenAI(..., max_retries=0)` so there are **no conflicting retry layers**.
- **Bounded Retries:** Retries only `retryable=True` transient failures (`LLMRateLimitError`, `LLMTimeoutError`, `LLMConnectionError`, `LLMServerError`) up to `LLM_MAX_RETRIES` (default `2`, max `5`) using exponential backoff with jitter (`0.5s * 2^(attempt-1) + jitter`, capped at `30s`) or honoring `Retry-After` headers.
- **Non-Retryable Errors:** `LLMAuthenticationError`, `LLMPermissionError`, `LLMInvalidModelError`, `LLMInvalidRequestError`, `LLMInvalidResponseError`, and `LLMResponseTruncatedError` fail immediately.

## 4. Usage Tracking

`LLMUsage` extracts `prompt_tokens`, `completion_tokens`, and `total_tokens` when returned by the provider, leaving fields as `None` if omitted. No hardcoded pricing tables or estimated monetary costs are fabricated.
