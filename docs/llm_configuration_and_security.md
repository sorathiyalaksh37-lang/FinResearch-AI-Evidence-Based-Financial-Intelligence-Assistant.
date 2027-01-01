# LLM Configuration & Security Guide (Phase 6 – Step 6.3)

## 1. Environment Variables (`Settings` & `.env.example`)

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `openai` | Active LLM provider (`openai` supported; unknown values raise `LLMConfigurationError`) |
| `OPENAI_API_KEY` | `None` (`SecretStr`) | OpenAI API key; placeholder or missing value raises `LLMMissingAPIKeyError` |
| `OPENAI_MODEL` | `""` (unconfirmed) | Target OpenAI model ID; must be configured before `generate()` |
| `LLM_TIMEOUT_SECONDS` | `30.0` | Per-request HTTP timeout (`1.0`–`300.0` seconds) |
| `LLM_MAX_OUTPUT_TOKENS` | `1800` | Default `max_tokens` ceiling (`1`–`32768`) |
| `LLM_MAX_RETRIES` | `2` | Bounded retry attempts on transient errors (`0`–`5`) |
| `LLM_TEMPERATURE` | `0.0` | Sampling temperature (`0.0`–`2.0`) |

## 2. Security Controls

1. **`SecretStr` & Placeholder Guard:** `Settings.openai_api_key` uses Pydantic `SecretStr`, preventing accidental printing in `repr()` or tracebacks. `.env` remains in `.gitignore`.
2. **Error Message Redaction:** `redact_secrets()` strips `sk-...` and `Bearer ...` tokens from all `LLMError` messages before propagation.
3. **Zero Prompt/Evidence Logging:** `OpenAIClient` logs only non-sensitive metadata (`provider`, `model`, `status`, `attempts`, token counts, `latency_ms`, `request_id`) — never `system_instructions`, `user_input`, or financial evidence.
4. **No Real API Calls in Tests:** All unit tests use mocked SDK handlers and fake keys (`sk-test-fake-key-1234`).
