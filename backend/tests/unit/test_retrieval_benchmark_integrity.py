"""Integrity tests for the 48-query benchmark dataset and evaluation artifacts."""

from __future__ import annotations

import json
from pathlib import Path

from backend.app.retrieval.evaluation import sha256_file

EXPECTED_QUERY_SHA256 = "da50c81813637f233762b38d19fc425251c0ce6d963c4dd184114ad3e3a239fb"
QUERIES_PATH = Path("data/metadata/embedding_benchmark_queries.jsonl")


def test_ground_truth_query_dataset_unmodified() -> None:
    assert QUERIES_PATH.exists()
    assert sha256_file(QUERIES_PATH) == EXPECTED_QUERY_SHA256

    rows = [json.loads(line) for line in QUERIES_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 48
    ids = [r["query_id"] for r in rows]
    assert len(set(ids)) == 48
    for row in rows:
        assert row["query_text"].strip()
        assert len(row["relevant_chunks"]) >= 1
        for rel in row["relevant_chunks"]:
            assert rel["chunk_id"]
            assert rel["relevance_grade"] in {1, 2}
