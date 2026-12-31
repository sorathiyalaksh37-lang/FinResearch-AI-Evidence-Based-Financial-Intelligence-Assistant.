"""Unit tests for Phase 5 Step 5.5 Cross-Encoder Reranking (mocked scorer, offline)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings
from backend.app.retrieval.cross_encoder_reranker import (
    LoadedReranker,
    RerankerError,
    RerankingStatus,
    clear_reranker_cache,
    get_reranker,
    rerank_rrf_candidates,
)
from backend.app.retrieval.hybrid_rrf import FusedCandidate, HybridSearchResponse, RRFConfigSummary
from backend.app.retrieval.metadata_filter import SharedMetadataFilter
from backend.app.retrieval.query_preprocessor import preprocess_query


class _FakeTokenizer:
    def encode(self, text: str, add_special_tokens: bool = False, truncation: bool = False) -> list[int]:
        return list(range(len(text.split())))

    def decode(self, ids: list[int], skip_special_tokens: bool = True) -> str:
        return " ".join(f"w{i}" for i in ids)


class _FakeCrossEncoder:
    def __init__(self, scores_by_prefix: dict[str, float] | None = None, fail_nan: bool = False):
        self.scores_by_prefix = scores_by_prefix or {}
        self.fail_nan = fail_nan
        self.calls: list[int] = []
        self.tokenizer = _FakeTokenizer()

    def predict(self, pairs, batch_size=16, show_progress_bar=False, convert_to_numpy=True):
        self.calls.append(len(pairs))
        out = []
        for idx, (_, doc) in enumerate(pairs):
            if self.fail_nan:
                out.append(np.nan)
                continue
            val = float(idx)
            for k, v in self.scores_by_prefix.items():
                if k in doc:
                    val = v
                    break
            out.append(val)
        return np.array(out, dtype=np.float32)


def _fused_cand(
    cid: str,
    *,
    content: str = "Apple revenue was $391B",
    rrf_score: float = 0.03,
    fmt: str = "HTML_IXBRL",
    page: int | None = None,
    anchor: str | None = "#a1",
    acc: str | None = "0000320193-24-000123",
) -> FusedCandidate:
    return FusedCandidate(
        chunk_id=cid,
        document_id="aapl-10k-fy2024",
        content=content,
        section_title="Item 7",
        ticker_symbol="AAPL",
        fiscal_year="FY2024",
        reporting_currency="USD",
        accounting_standard="U.S. GAAP",
        reporting_basis="CONSOLIDATED",
        chunk_type="narrative",
        reporting_period="2023-10-01 to 2024-09-28",
        company_name="Apple Inc.",
        citation_reference_type="PAGE_NUMBER" if fmt == "PDF" else "SECTION_AND_HTML_ANCHOR",
        page_number=page,
        page_numbers=[page] if page else [],
        html_anchor=anchor,
        sec_accession_number=acc,
        table_id=None,
        dense_rank=1,
        fts_rank=1,
        best_rank=1,
        dense_score=0.8,
        fts_score=0.5,
        dense_contribution=0.016,
        fts_contribution=0.016,
        rrf_score=rrf_score,
    )


def _rrf_response(cands: list[FusedCandidate], query: str = "What was Apple revenue?") -> HybridSearchResponse:
    pq = preprocess_query(query)
    return HybridSearchResponse(
        original_query=query,
        preprocessed_query=pq,
        metadata_filters=SharedMetadataFilter(),
        dense_status="OK",
        fts_status="OK",
        retrieval_warnings=[],
        dense_candidate_count=len(cands),
        fts_candidate_count=len(cands),
        unique_candidate_count=len(cands),
        final_candidate_count=len(cands),
        rrf_config=RRFConfigSummary(k=60, dense_weight=1.0, fts_weight=1.0, dense_top_k=40, fts_top_k=40, final_top_k=25),
        dense_latency_ms=1.0,
        fts_latency_ms=1.0,
        fusion_latency_ms=0.1,
        total_latency_ms=2.1,
        candidates=cands,
    )


def test_lazy_loading_and_singleton_cache() -> None:
    clear_reranker_cache()
    fake_ce = _FakeCrossEncoder()
    with patch("sentence_transformers.CrossEncoder", return_value=fake_ce) as ctor:
        r1 = get_reranker(model_name="BAAI/bge-reranker-base", device="cpu", max_length=512)
        r2 = get_reranker(model_name="BAAI/bge-reranker-base", device="cpu", max_length=512)
        assert r1 is r2
        ctor.assert_called_once()
    clear_reranker_cache()


def test_reranking_alignment_truncation_sorting_and_immutability() -> None:
    long_doc = " ".join(["tok"] * 600)
    c1 = _fused_cand("c1", content="low match", rrf_score=0.032)
    c2 = _fused_cand("c2", content="high match exact", rrf_score=0.016, fmt="PDF", page=42, anchor=None, acc=None)
    c3 = _fused_cand("c3", content=long_doc, rrf_score=0.020)
    resp = _rrf_response([c1, c2, c3])
    orig_order = [c.chunk_id for c in resp.candidates]

    fake_ce = _FakeCrossEncoder(scores_by_prefix={"high match": 4.2, "low match": -1.5, "tok": 0.5})
    loaded = LoadedReranker("BAAI/bge-reranker-base", "rev-1", "cpu", 512, fake_ce, fake_ce.tokenizer, 1.0)

    out = rerank_rrf_candidates(resp, final_top_k=2, batch_size=2, loaded_reranker=loaded)
    assert out.status == RerankingStatus.RERANKED
    assert out.returned_count == 2
    assert out.batch_count == 2  # 3 items / batch_size=2 -> 2 batches (partial final batch)
    assert out.truncated_count == 1
    assert [c.chunk_id for c in out.candidates] == ["c2", "c3"]
    assert out.candidates[0].reranker_score == pytest.approx(4.2)
    assert out.candidates[0].original_rrf_score == pytest.approx(0.016)
    assert out.candidates[0].page_number == 42 and out.candidates[0].html_anchor is None
    assert out.candidates[1].was_truncated is True
    # Original RRF list was not mutated
    assert [c.chunk_id for c in resp.candidates] == orig_order


def test_tie_breaking_empty_and_fewer_than_top_k() -> None:
    # Empty candidates
    empty_out = rerank_rrf_candidates(_rrf_response([]), final_top_k=8)
    assert empty_out.status == RerankingStatus.EMPTY_CANDIDATES
    assert empty_out.candidates == []

    # Tie breaking: equal reranker score -> higher RRF score wins -> smaller chunk_id
    c_a = _fused_cand("b", content="same", rrf_score=0.020)
    c_b = _fused_cand("a", content="same", rrf_score=0.030)
    fake_ce = _FakeCrossEncoder(scores_by_prefix={"same": 1.0})
    loaded = LoadedReranker("BAAI/bge-reranker-base", "rev-1", "cpu", 512, fake_ce, fake_ce.tokenizer, 1.0)
    out = rerank_rrf_candidates(_rrf_response([c_a, c_b]), final_top_k=8, loaded_reranker=loaded)
    assert out.returned_count == 2
    assert [c.chunk_id for c in out.candidates] == ["a", "b"]


def test_failure_fallback_and_strict_mode_and_config_validation() -> None:
    resp = _rrf_response([_fused_cand("c1", rrf_score=0.03), _fused_cand("c2", rrf_score=0.02)])

    # Fallback on model load failure
    clear_reranker_cache()
    with patch("sentence_transformers.CrossEncoder", side_effect=RuntimeError("offline")):
        fb = rerank_rrf_candidates(resp, final_top_k=2, device="cpu", fallback_on_error=True)
        assert fb.status == RerankingStatus.FALLBACK_RRF_ORDER
        assert all(c.reranker_score is None for c in fb.candidates)
        assert any("RRF order" in w for w in fb.warnings)

        with pytest.raises(RerankerError, match="Failed to load reranker"):
            rerank_rrf_candidates(resp, final_top_k=2, device="cpu", fallback_on_error=False)

    # Inference failure (NaN output)
    bad_ce = _FakeCrossEncoder(fail_nan=True)
    loaded_bad = LoadedReranker("BAAI/bge-reranker-base", "rev-1", "cpu", 512, bad_ce, bad_ce.tokenizer, 1.0)
    fb_inf = rerank_rrf_candidates(resp, fallback_on_error=True, loaded_reranker=loaded_bad)
    assert fb_inf.status == RerankingStatus.FALLBACK_RRF_ORDER
    assert fb_inf.candidates[0].reranker_score is None

    with pytest.raises(RerankerError, match="inference failed"):
        rerank_rrf_candidates(resp, fallback_on_error=False, loaded_reranker=loaded_bad)

    with pytest.raises(ValidationError):
        Settings(RERANKER_BATCH_SIZE=0)
    with pytest.raises(ValidationError):
        Settings(RERANKER_FINAL_TOP_K=0)
