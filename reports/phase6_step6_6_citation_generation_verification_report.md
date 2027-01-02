# Phase 6 – Step 6.6: Citation Generation & Verification Report

## 1. Architecture Audit & Files Created / Modified

- **Schemas:** `backend/app/schemas/citation.py` (`CitationVerificationStatus` including `VERIFIED`, `PARTIALLY_VERIFIED`, `UNVERIFIED`, `CONFLICT`, `INVALID_REFERENCE`, `SCOPE_MISMATCH`; `CitationVerificationRequest`, `CitationVerificationResult`, `VerifiedCitation`, `UnverifiedCitation`, `ClaimCitationMapping`, `CitationVerificationWarning`).
- **Package (`backend/app/citations/`):**
  - `resolver.py` (`resolve_evidence_item()` — preserves PDF page/table and SEC accession/anchor/fact metadata without fabrication; flags `MISSING_SOURCE_LOCATION`).
  - `scope_checker.py` (`check_claim_scope_compatibility()` — checks company, fiscal year, currency, reporting basis, accounting standard, and `METRIC_IDENTITY_MISMATCH`).
  - `numeric_checker.py` (`check_numeric_claim_support()` — `Decimal`-based numeric verification for SQL metrics and numeric claims; returns `None` for purely qualitative claims).
  - `verifier.py` (`verify_citations()` — resolves strictly against the per-request `ContextBuildResult`, surfaces `CONFLICT`, keeps narrative claims as `PARTIALLY_VERIFIED` unless deterministically supported).
- **Integration:** Integrated into `backend/app/answer_generation/service.py` (`FinancialAnswerResponse.citation_verification`).
- **Tests:** `backend/tests/unit/test_citation_verification.py`.

## 2. Real-Database 5-Query Evaluation Summary (with Controlled 3B Mimic LLM; Live Ollama Offline)

| Query | Claim / Grounding | Evidence IDs | Provenance | Scope & Numeric | Final Citation Status |
|---|---|---|---|---|---|
| 1. Apple FY2025 revenue | `416161000000.000000 USD` | `EVID-M001` | `aapl-10k-fy2025`, SEC anchor | Scope + `Decimal` match | `VERIFIED` (`1`) |
| 2. Microsoft FY2025 revenue | `281724000000.000000 USD` | `EVID-M001` | `msft-10k-fy2025`, SEC anchor | Scope + `Decimal` match | `VERIFIED` (`1`) |
| 3. TCS FY2025 consolidated revenue | `255324.000000 INR` (`INR crores`) | `EVID-M001` | `tcs-ar-fy2025`, PDF table/page | Scope + `Decimal` match; extra narrative ref | `PARTIALLY_VERIFIED` (`1`) |
| 4. Apple revenue recognition policy | Narrative accounting policy | `EVID-C001` | `aapl-10k-fy2025`, Note 2 | Scope match; no semantic NLI | `VERIFIED` on SQL ref / `PARTIALLY_VERIFIED` on narrative |
| 5. Apple FY2025 EBITDA | Insufficient evidence (no SQL metric) | `[]` | `—` | No fabricated values | `UNVERIFIED` (`0`) |

## 3. Verification & Reproduction Commands

- `PYTHONPATH=. pytest -v backend/tests/unit/test_citation_verification.py` -> `9 passed`
- `PYTHONPATH=. pytest -q backend/tests/` -> `197 passed, 5 warnings`
- `PYTHONPATH=. python3 -m backend.app.db.ingest_all --verify-only` -> `15,804` chunks, `15,804` embeddings, `0` errors (`FINAL STATUS: SUCCESS`)

## 4. Remaining Limitations

1. Semantic entailment for qualitative narrative claims is not implemented; narrative-only claims are marked `PARTIALLY_VERIFIED` rather than `VERIFIED`.
2. `scope_checker.py` relies on deterministic text cues (aliases, currency symbols, `FY20XX`, `CONSOLIDATED`/`STANDALONE`, `U.S. GAAP`/`Ind AS`, metric names).
