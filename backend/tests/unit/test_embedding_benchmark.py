"""Unit and integration tests for Phase 4 Step 4.4 embedding benchmarking (mocked models)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from backend.app.embeddings.benchmark.benchmark_runner import benchmark_single_model, load_benchmark_queries
from backend.app.embeddings.benchmark.embedding_encoder import (
    EmbeddingValidationError,
    audit_sequence_lengths,
    encode_texts,
    prepare_inputs,
    validate_embedding_matrix,
)
from backend.app.embeddings.benchmark.model_config import CANDIDATE_MODELS, CandidateModelSpec
from backend.app.embeddings.benchmark.model_loader import ModelLoadError, load_candidate_model
from backend.app.embeddings.benchmark.performance_benchmark import (
    estimate_raw_float32_storage_bytes,
    measure_query_latency,
)
from backend.app.embeddings.benchmark.retrieval_evaluator import (
    GroundTruthValidationError,
    evaluate_retrieval,
    rank_corpus,
    validate_ground_truth_queries,
)
from backend.app.embeddings.benchmark.retrieval_metrics import (
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)


class _MockTokenizer:
    def encode(self, text: str, add_special_tokens: bool = True, truncation: bool = False) -> list[int]:
        toks = list(range(len(text.split())))
        if add_special_tokens:
            toks = [101] + toks + [102]
        return toks


class _MockSentenceTransformer:
    def __init__(self, dim: int = 384, max_seq_length: int = 512, fail_nan: bool = False, fail_zero: bool = False):
        self._dim = dim
        self.max_seq_length = max_seq_length
        self.tokenizer = _MockTokenizer()
        self.fail_nan = fail_nan
        self.fail_zero = fail_zero
        self.seen_inputs: list[str] = []

    def get_sentence_embedding_dimension(self) -> int:
        return self._dim

    def encode(self, texts, batch_size=32, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False):
        self.seen_inputs.extend(texts)
        out = np.zeros((len(texts), self._dim), dtype=np.float32)
        for i, t in enumerate(texts):
            if self.fail_zero:
                continue
            # Deterministic hash-like vector based on words
            for w in t.lower().split():
                idx = sum(ord(c) for c in w) % self._dim
                out[i, idx] += 1.0
            if np.linalg.norm(out[i]) == 0:
                out[i, 0] = 1.0
            if normalize_embeddings:
                out[i] /= np.linalg.norm(out[i])
        if self.fail_nan:
            out[0, 0] = np.nan
        return out


# 1–3. Candidate config & preprocessing
def test_candidate_model_configs_and_prefixes() -> None:
    assert set(CANDIDATE_MODELS.keys()) == {"bge-base", "bge-small", "e5-base", "minilm"}
    assert CANDIDATE_MODELS["bge-base"].expected_dimension == 768
    assert CANDIDATE_MODELS["bge-small"].expected_dimension == 384
    assert CANDIDATE_MODELS["e5-base"].expected_dimension == 768
    assert CANDIDATE_MODELS["minilm"].expected_dimension == 384

    assert prepare_inputs(["Apple revenue"], CANDIDATE_MODELS["bge-base"], is_query=True)[0].startswith(
        "Represent this sentence for searching relevant passages: "
    )
    assert prepare_inputs(["doc text"], CANDIDATE_MODELS["bge-base"], is_query=False) == ["doc text"]
    assert prepare_inputs(["Apple revenue"], CANDIDATE_MODELS["e5-base"], is_query=True) == ["query: Apple revenue"]
    assert prepare_inputs(["doc text"], CANDIDATE_MODELS["e5-base"], is_query=False) == ["passage: doc text"]
    assert prepare_inputs(["Apple revenue"], CANDIDATE_MODELS["minilm"], is_query=True) == ["Apple revenue"]


# 4–8. Encoding, dimensions, normalization, empty/NaN/Inf/zero-norm handling
def test_encode_and_validation_checks() -> None:
    spec = CANDIDATE_MODELS["bge-small"]
    mock = _MockSentenceTransformer(dim=384)
    vecs = encode_texts(mock, spec, ["Apple net sales", "Microsoft cloud revenue"], is_query=False, batch_size=1)
    assert vecs.shape == (2, 384)
    assert np.allclose(np.linalg.norm(vecs, axis=1), 1.0, atol=1e-5)

    with pytest.raises(EmbeddingValidationError, match="empty"):
        encode_texts(mock, spec, [])
    with pytest.raises(EmbeddingValidationError, match="non-empty"):
        encode_texts(mock, spec, ["   "])

    nan_mock = _MockSentenceTransformer(dim=384, fail_nan=True)
    with pytest.raises(EmbeddingValidationError, match="NaN or Inf"):
        encode_texts(nan_mock, spec, ["valid text"])

    zero_mock = _MockSentenceTransformer(dim=384, fail_zero=True)
    with pytest.raises(EmbeddingValidationError, match="zero-norm"):
        encode_texts(zero_mock, spec, ["valid text"])

    with pytest.raises(EmbeddingValidationError, match="Dimension mismatch"):
        validate_embedding_matrix(np.ones((2, 128), dtype=np.float32), expected_dim=384, expected_count=2)


# 9–11. Similarity, deterministic ranking, tie-breaking
def test_ranking_and_deterministic_tie_breaking() -> None:
    q = np.array([1.0, 0.0], dtype=np.float32)
    docs = np.array([[1.0, 0.0], [1.0, 0.0], [0.5, 0.5]], dtype=np.float32)
    ids = ["chunk-b", "chunk-a", "chunk-c"]
    ranked = rank_corpus(q, docs, ids)
    assert [cid for cid, _ in ranked] == ["chunk-a", "chunk-b", "chunk-c"]


# 12–17. Retrieval metrics & unknown ground-truth chunk IDs
def test_retrieval_metrics_and_ground_truth_validation() -> None:
    ranked = ["c1", "c2", "c3", "c4", "c5"]
    rel_set = {"c2", "c4"}
    assert recall_at_k(ranked, rel_set, 5) == 1.0
    assert recall_at_k(ranked, rel_set, 3) == 0.5
    assert precision_at_k(ranked, rel_set, 5) == 0.4
    assert reciprocal_rank(ranked, rel_set) == 0.5

    grades = {"c2": 2, "c4": 1}
    dcg = (math.pow(2, 2) - 1) / math.log2(3) + (math.pow(2, 1) - 1) / math.log2(5)
    idcg = (math.pow(2, 2) - 1) / math.log2(2) + (math.pow(2, 1) - 1) / math.log2(3)
    assert ndcg_at_k(ranked, grades, 5) == pytest.approx(dcg / idcg, rel=1e-6)

    bad_queries = [{"query_id": "Q1", "relevant_chunks": [{"chunk_id": "missing_id", "relevance_grade": 2}]}]
    with pytest.raises(GroundTruthValidationError, match="unknown chunk_id"):
        validate_ground_truth_queries(bad_queries, {"c1", "c2"})


# 18–20. Sequence-length handling, truncation detection, query/doc dim compatibility
def test_sequence_length_audit_and_compatibility() -> None:
    tok = _MockTokenizer()
    audit = audit_sequence_lengths(["one two three", " ".join(["w"] * 300)], tok, max_seq_length=256)
    assert audit.total_texts == 2
    assert audit.truncated_count == 1
    assert audit.truncated_pct == 50.0

    with pytest.raises(ValueError, match="Vector dimension mismatch"):
        evaluate_retrieval(
            [{"query_id": "Q1", "query_category": "exact_metric", "companies": ["Apple"], "relevant_chunks": [{"chunk_id": "c1", "relevance_grade": 2, "chunk_type": "table"}]}],
            np.ones((1, 768), dtype=np.float32),
            np.ones((1, 384), dtype=np.float32),
            ["c1"],
        )


# 21–23. Failed model loading & isolated reproducible benchmark run
def test_failed_model_loading_and_isolated_benchmark_run(tmp_path: Path) -> None:
    spec = CANDIDATE_MODELS["bge-small"]
    with patch("sentence_transformers.SentenceTransformer", side_effect=RuntimeError("offline")):
        with pytest.raises(ModelLoadError, match="Failed to load model"):
            load_candidate_model(spec, device="cpu")

    mock_model = _MockSentenceTransformer(dim=384)
    from backend.app.embeddings.benchmark.model_loader import LoadedCandidateModel

    loaded = LoadedCandidateModel(
        model_key="bge-small",
        model_id=spec.model_id,
        model=mock_model,
        tokenizer=mock_model.tokenizer,
        revision="mock-rev-123",
        actual_dimension=384,
        max_seq_length=512,
        parameter_count=33360000,
        device="cpu",
        load_time_sec=0.01,
    )
    chunk_ids = ["c1", "c2", "c3"]
    chunk_texts = ["Apple net sales table", "Microsoft cloud revenue", "Reliance Jio 5G"]
    queries = [
        {
            "query_id": "Q-001",
            "query_text": "Apple net sales",
            "query_category": "revenue_profitability",
            "companies": ["Apple Inc."],
            "expected_reporting_basis": "CONSOLIDATED",
            "multi_evidence": False,
            "multi_document": False,
            "relevant_chunks": [{"chunk_id": "c1", "relevance_grade": 2, "chunk_type": "table"}],
        }
    ]
    with patch("backend.app.embeddings.benchmark.benchmark_runner.load_candidate_model", return_value=loaded):
        out = benchmark_single_model(spec, chunk_ids, chunk_texts, queries, output_dir=str(tmp_path), batch_size=2, device="cpu")
    assert out["metadata"]["status"] == "VALID"
    assert (tmp_path / "bge-small" / "embeddings.npy").exists()
    assert (tmp_path / "bge-small" / "metrics.json").exists()
    assert estimate_raw_float32_storage_bytes(15804, 768) == 15804 * 768 * 4
    lat = measure_query_latency(mock_model, spec, ["Apple net sales"], warmup_runs=1, repeats=2)
    assert lat["samples"] == 2


# 24. Real ground-truth dataset integrity check against actual chunks
def test_real_benchmark_queries_file_is_valid() -> None:
    queries = load_benchmark_queries("data/metadata/embedding_benchmark_queries.jsonl")
    assert 80 <= len(queries) <= 100
    assert len({q["query_id"] for q in queries}) == len(queries)
