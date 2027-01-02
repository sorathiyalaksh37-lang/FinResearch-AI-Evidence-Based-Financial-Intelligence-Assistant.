"""End-to-end Phase 6 RAG evaluation runner (Step 6.8)."""

from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from backend.app.answer_generation import (
    AnswerGenerationStatus,
    FinancialAnswerRequest,
    generate_financial_answer,
)
from backend.app.core.config import Settings
from backend.app.llm import (
    LLMClient,
    LLMCompletionStatus,
    LLMModelInfo,
    LLMRequest,
    LLMResponse,
    LLMUsage,
    create_llm_client,
)
from backend.app.retrieval.evaluation import summarize_latencies

DEFAULT_E2E_QUERIES_PATH = "data/metadata/rag_e2e_evaluation_queries.jsonl"
DEFAULT_E2E_OUTPUT_PATH = "reports/rag_evaluation/phase6_e2e_evaluation.json"


class _DeterministicEvalStubLLM(LLMClient):
    """Deterministic stub LLM used only when live Ollama is offline."""

    @property
    def provider_name(self) -> str:
        return "ollama-mock"

    def model_info(self) -> LLMModelInfo:
        return LLMModelInfo(provider="ollama-mock", model="qwen2.5:3b-instruct-mock", api_interface="mock")

    def generate(self, request: LLMRequest) -> LLMResponse:
        payload = json.dumps(
            {
                "answer_text": "Grounded narrative summary from supplied context [EVID-C001].",
                "key_findings": ["Supported narrative disclosure [EVID-C001]."],
                "evidence_references": [
                    {"evidence_id": "EVID-C001", "claim_summary": "Narrative disclosure", "is_verified": False}
                ],
                "calculations": [],
                "limitations": [],
                "warnings": [],
                "confidence": "medium",
            }
        )
        return LLMResponse(
            text=payload,
            model="qwen2.5:3b-instruct-mock",
            provider="ollama-mock",
            usage=LLMUsage(input_tokens=120, output_tokens=30, total_tokens=150),
            status=LLMCompletionStatus.COMPLETED,
            finish_reason="stop",
            latency_ms=5.0,
            attempts=1,
        )


def run_phase6_e2e_evaluation(
    *,
    queries_path: str = DEFAULT_E2E_QUERIES_PATH,
    output_path: str = DEFAULT_E2E_OUTPUT_PATH,
    live_ollama: bool = False,
    database_url: str | None = None,
) -> dict[str, Any]:
    """Run Phase 6 end-to-end evaluation against real PostgreSQL and local/mocked LLM."""
    with open(queries_path, encoding="utf-8") as f:
        queries = [json.loads(line) for line in f if line.strip()]

    if live_ollama:
        cfg = Settings(
            LLM_PROVIDER="ollama",
            OLLAMA_BASE_URL="http://localhost:11434",
            OLLAMA_MODEL="qwen2.5:3b-instruct",
            OPENAI_API_KEY=None,
            LLM_TIMEOUT_SECONDS=60.0,
        )
        client: LLMClient = create_llm_client(cfg)
    else:
        client = _DeterministicEvalStubLLM()

    results: list[dict[str, Any]] = []
    latencies: list[float] = []
    by_category: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for q in queries:
        t0 = time.perf_counter()
        resp = generate_financial_answer(
            FinancialAnswerRequest(question=q["question"]),
            llm_client=client,
            database_url=database_url,
        )
        wall_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        latencies.append(wall_ms)

        status_match = resp.status.value == q["expected_status"]
        sql_match: bool | None = None
        if "expected_sql_value" in q and resp.answer is not None:
            sql_match = any(q["expected_sql_value"] in kf for kf in resp.answer.key_findings)

        row = {
            "query_id": q["query_id"],
            "category": q["category"],
            "question": q["question"],
            "expected_status": q["expected_status"],
            "actual_status": resp.status.value,
            "status_match": status_match,
            "confidence": resp.answer.confidence.value if resp.answer else None,
            "citation_status": resp.citation_verification.overall_status.value if resp.citation_verification else None,
            "verified_citations": resp.citation_verification.verified_count if resp.citation_verification else 0,
            "sql_value_preserved": sql_match,
            "sufficiency_decision": resp.sufficiency.decision.value if resp.sufficiency else None,
            "wall_ms": wall_ms,
            "llm_ms": resp.llm_latency_ms,
        }
        results.append(row)
        by_category[q["category"]].append(row)

    total = len(results)
    status_acc = round(sum(1 for r in results if r["status_match"]) / total, 4) if total else 0.0
    sql_rows = [r for r in results if r["sql_value_preserved"] is not None]
    sql_acc = round(sum(1 for r in sql_rows if r["sql_value_preserved"]) / len(sql_rows), 4) if sql_rows else 1.0

    cat_summary = {
        cat: {
            "count": len(items),
            "status_accuracy": round(sum(1 for x in items if x["status_match"]) / len(items), 4),
            "mean_ms": round(statistics.mean(x["wall_ms"] for x in items), 3),
        }
        for cat, items in sorted(by_category.items())
    }

    report = {
        "mode": "live_ollama" if live_ollama else "real_postgres_with_mocked_llm",
        "model": client.model_info().model,
        "total_queries": total,
        "status_accuracy": status_acc,
        "sql_grounding_accuracy": sql_acc,
        "latency_summary": summarize_latencies(latencies),
        "category_summary": cat_summary,
        "results": results,
    }
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    Path(output_path).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Phase 6 E2E RAG evaluation.")
    parser.add_argument("--live-ollama", action="store_true")
    args = parser.parse_args()
    summary = run_phase6_e2e_evaluation(live_ollama=args.live_ollama)
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))


if __name__ == "__main__":
    main()
