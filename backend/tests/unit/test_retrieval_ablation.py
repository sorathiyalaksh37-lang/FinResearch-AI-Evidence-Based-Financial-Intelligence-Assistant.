"""Unit tests for the controlled retrieval ablation runner."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np

from backend.app.retrieval import evaluation as ev
from backend.app.retrieval.fts_search import FTSSearchResult


def test_run_ablation_benchmark_with_mocked_retrievers(tmp_path: Path, monkeypatch: Any) -> None:
    queries_file = tmp_path / "queries.jsonl"
    queries = [
        {
            "query_id": "Q-001",
            "query_text": "What was Apple total net sales in FY2025?",
            "query_category": "financial_metric",
            "companies": ["Apple Inc."],
            "relevant_chunks": [{"chunk_id": "chunk_a", "relevance_grade": 2, "chunk_type": "ixbrl_fact_group"}],
        },
        {
            "query_id": "Q-002",
            "query_text": "Summarize Microsoft cloud risk factors in FY2025.",
            "query_category": "risk_disclosure",
            "companies": ["Microsoft Corporation"],
            "relevant_chunks": [{"chunk_id": "chunk_b", "relevance_grade": 1, "chunk_type": "narrative"}],
        },
    ]
    queries_file.write_text("\n".join(json.dumps(q) for q in queries) + "\n", encoding="utf-8")

    fake_emb = SimpleNamespace(model=object(), model_id="BAAI/bge-base-en-v1.5", load_time_sec=0.1, revision="emb-test-rev")
    fake_rerank = SimpleNamespace(
        model=object(),
        tokenizer=None,
        model_name="BAAI/bge-reranker-base",
        revision="test-rev",
        device="cpu",
        max_length=512,
        load_time_ms=50.0,
    )

    monkeypatch.setattr(
        ev,
        "encode_texts",
        lambda model, spec, texts, is_query=True, batch_size=1: np.zeros((len(texts), 768), dtype=np.float32),
    )

    def fake_vector(vec: Any, top_k: int = 40, filters: Any = None, database_url: Any = None) -> list[dict[str, Any]]:
        return [
            {
                "chunk_id": "chunk_a",
                "document_id": "aapl-10k-fy2025",
                "content": "Apple net sales $416 billion",
                "section_title": "Consolidated Statements",
                "ticker_symbol": "AAPL",
                "fiscal_year": "FY2025",
                "reporting_currency": "USD",
                "accounting_standard": "US_GAAP",
                "reporting_basis": "CONSOLIDATED",
                "chunk_type": "ixbrl_fact_group",
                "reporting_period": "2025",
                "company_name": "Apple Inc.",
                "citation_reference_type": "SEC_FILING_ANCHOR",
                "similarity_score": 0.91,
            }
        ]

    def fake_fts(q: str, filters: Any = None, top_k: int = 40, database_url: Any = None) -> list[Any]:
        return [
            FTSSearchResult(
                chunk_id="chunk_b",
                document_id="msft-10k-fy2025",
                fts_rank=0.85,
                content="Microsoft cloud risk factors",
                section_title="Risk Factors",
                ticker_symbol="MSFT",
                fiscal_year="FY2025",
                reporting_currency="USD",
                accounting_standard="US_GAAP",
                reporting_basis="CONSOLIDATED",
                chunk_type="narrative",
                reporting_period="2025",
                company_name="Microsoft Corporation",
                citation_reference_type="SEC_FILING_ANCHOR",
                page_number=None,
                page_numbers=[],
                html_anchor="risk",
                sec_accession_number="0000950170-25-000001",
                table_id=None,
            )
        ]

    def fake_rerank_fn(
        rrf_response: Any,
        *,
        final_top_k: int = 8,
        batch_size: int = 16,
        loaded_reranker: Any = None,
    ) -> Any:
        ranked = [
            SimpleNamespace(
                chunk_id=c.chunk_id,
                rerank_score=0.9 - idx * 0.1,
                final_rank=idx + 1,
            )
            for idx, c in enumerate(rrf_response.candidates[:final_top_k])
        ]
        return SimpleNamespace(
            candidates=ranked,
            fallback_used=False,
            fallback_reason=None,
            reranker_model="BAAI/bge-reranker-base",
            reranker_revision="test-rev",
            device="cpu",
            input_prep_time_ms=2.5,
            inference_time_ms=10.0,
            total_reranking_time_ms=12.5,
            truncated_candidate_count=0,
        )

    monkeypatch.setattr(ev, "search_by_vector", fake_vector)
    monkeypatch.setattr(ev, "search_fts", fake_fts)
    monkeypatch.setattr(ev, "rerank_rrf_candidates", fake_rerank_fn)
    monkeypatch.setattr(
        ev,
        "evaluate_sql_metric_suite",
        lambda database_url=None: {"total_cases": 1, "passed_cases": 1, "accuracy": 1.0, "cases": []},
    )

    out_dir = tmp_path / "eval_out"
    summary = ev.run_ablation_benchmark(
        queries_path=str(queries_file),
        output_dir=str(out_dir),
        device="cpu",
        loaded_emb=fake_emb,
        loaded_rerank=fake_rerank,
    )

    assert summary["query_count"] == 2
    assert set(summary["aggregate_metrics"].keys()) == {
        "DENSE_ONLY",
        "FTS_ONLY",
        "DENSE_FTS_NO_RRF",
        "DENSE_FTS_RRF",
        "DENSE_FTS_RRF_RERANK",
    }
    assert (out_dir / "benchmark_summary.json").exists()
    assert (out_dir / "query_level_results.jsonl").exists()
    assert (out_dir / "aggregate_metrics.json").exists()
    assert (out_dir / "category_metrics.json").exists()
    assert (out_dir / "latency_metrics.json").exists()
    assert (out_dir / "sql_metric_evaluation.json").exists()
    assert (out_dir / "ablation_comparison.csv").exists()
