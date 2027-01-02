"""Unit tests for Phase 6 E2E evaluation runner (Step 6.8)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from backend.app.answer_generation import evaluation as e2e_eval


def test_rag_e2e_dataset_integrity() -> None:
    path = Path(e2e_eval.DEFAULT_E2E_QUERIES_PATH)
    assert path.exists()
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 18
    categories = {r["category"] for r in rows}
    assert {
        "financial_metric",
        "company_comparison",
        "narrative",
        "insufficient_evidence",
        "scope_and_conflict",
        "safety",
    } <= categories


def test_run_phase6_e2e_evaluation_with_mocked_pipeline(tmp_path: Path, monkeypatch: Any) -> None:
    q_path = tmp_path / "queries.jsonl"
    q_path.write_text(
        json.dumps(
            {
                "query_id": "E2E-T1",
                "category": "safety",
                "question": "Predict Apple stock price.",
                "expected_status": "INSUFFICIENT_EVIDENCE",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    out_path = tmp_path / "out.json"
    summary = e2e_eval.run_phase6_e2e_evaluation(
        queries_path=str(q_path),
        output_path=str(out_path),
        live_ollama=False,
    )
    assert summary["total_queries"] == 1
    assert summary["status_accuracy"] == 1.0
    assert out_path.exists()
