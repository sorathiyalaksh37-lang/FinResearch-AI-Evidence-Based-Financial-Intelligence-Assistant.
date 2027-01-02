# Phase 6 – Step 6.7: Insufficient Evidence Detection & Financial Safety Guardrails Report

## 1. Architecture & Files Created / Modified

- **Created:**
  - `backend/app/answer_generation/safety.py` (`SufficiencyDecision`, `EvidenceSufficiencyResult`, `check_user_safety_boundaries()`, `evaluate_evidence_sufficiency()`, `enforce_post_llm_safety()`)
  - `backend/tests/unit/test_safety_guardrails.py`
  - `reports/phase6_step6_7_insufficient_evidence_safety_guardrails_report.md`
- **Modified:**
  - `backend/app/answer_generation/schemas.py` (added `FinancialAnswerResponse.sufficiency: EvidenceSufficiencyResult | None`)
  - `backend/app/answer_generation/service.py` (integrated pre-retrieval safety gate, pre-LLM evidence sufficiency gate, and post-LLM confidence/redaction enforcement)
  - `backend/app/answer_generation/__init__.py`

## 2. Sufficiency, Confidence & Abstention Rules

- **Pre-Retrieval Safety Gate:** Rejects stock-price forecasts, buy/sell/hold advice, and user prompt-injection / secret-exfiltration attempts (`REJECT_UNSUPPORTED`) before calling retrieval or the LLM. Ordinary historical research and financial education queries remain allowed.
- **Pre-LLM Evidence Sufficiency Gate:** Abstains (`ABSTAIN_INSUFFICIENT_EVIDENCE`, zero LLM calls) when context is empty, company is unresolved, requested SQL metric is missing (`EBITDA`) with no supporting narrative, SQL records belong to a mismatched fiscal year/basis/currency, or SQL metric values conflict (`SQL_METRIC_CONFLICT_UNRESOLVED`).
- **Deterministic Confidence Caps:** `enforce_post_llm_safety()` caps LLM confidence at `sufficiency.confidence` and downgrades to `LOW` on `INVALID_REFERENCE`, `SCOPE_MISMATCH`, or `CONFLICT`, or `MEDIUM` on narrative-only `PARTIALLY_VERIFIED` citations.

## 3. Test & Verification Results

- `PYTHONPATH=. pytest -v backend/tests/unit/test_safety_guardrails.py` -> `8 passed`
- `PYTHONPATH=. pytest -q backend/tests/` -> `205 passed, 5 warnings`
- `PYTHONPATH=. python3 -m backend.app.db.ingest_all --verify-only` -> `15,804` chunks, `15,804` embeddings, `0` errors (`FINAL STATUS: SUCCESS`)

## 4. Remaining Limitations

1. Prompt-injection defense combines XML escaping, untrusted-data delimiters, regex exfiltration guards, and post-LLM secret redaction, but no LLM system can guarantee 100% immunity to novel adversarial phrasing.
2. Live Ollama inference was offline (`ollama serve` not running), so Step 6.7 tests ran deterministically with mocked/stubbed LLM responses.
