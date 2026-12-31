"""Unit tests for Phase 5 Step 5.4 Reciprocal Rank Fusion (RRF)."""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings
from backend.app.retrieval.hybrid_rrf import RRFError, compute_rrf_fusion


def _cand(
    cid: str,
    *,
    doc_id: str = "aapl-10k-fy2024",
    ticker: str = "AAPL",
    fy: str = "FY2024",
    basis: str = "CONSOLIDATED",
    fmt: str = "HTML_IXBRL",
    page_num: int | None = None,
    anchor: str | None = "#a1",
    acc: str | None = "0000320193-24-000123",
    sim: float | None = None,
    fts_rank: float | None = None,
) -> dict:
    return {
        "chunk_id": cid,
        "document_id": doc_id,
        "content": f"Content for {cid}",
        "section_title": "Item 7",
        "ticker_symbol": ticker,
        "fiscal_year": fy,
        "reporting_currency": "USD",
        "accounting_standard": "U.S. GAAP",
        "reporting_basis": basis,
        "chunk_type": "narrative",
        "reporting_period": "2023-10-01 to 2024-09-28",
        "company_name": "Apple Inc.",
        "citation_reference_type": "PAGE_NUMBER" if fmt == "PDF" else "SECTION_AND_HTML_ANCHOR",
        "page_number": page_num,
        "page_numbers": [page_num] if page_num else [],
        "html_anchor": anchor,
        "sec_accession_number": acc,
        "table_id": None,
        "similarity_score": sim,
        "fts_rank": fts_rank,
    }


def test_rrf_worked_numerical_example_and_overlap() -> None:
    # Chunk A: dense 1, FTS 2 -> 1/61 + 1/62 = 0.03252247
    # Chunk C: dense 3, FTS 1 -> 1/63 + 1/61 = 0.03226646
    # Chunk B: dense 2, no FTS -> 1/62 = 0.01612903
    # Chunk E: no dense, FTS 3 -> 1/63 = 0.01587302
    dense = [_cand("A", sim=0.9), _cand("B", sim=0.8), _cand("C", sim=0.7)]
    fts = [_cand("C", fts_rank=0.5), _cand("A", fts_rank=0.4), _cand("E", fts_rank=0.3)]

    fused, uniq = compute_rrf_fusion(dense, fts, k=60, dense_weight=1.0, fts_weight=1.0, final_top_k=10)
    assert uniq == 4
    assert [c.chunk_id for c in fused] == ["A", "C", "B", "E"]
    assert fused[0].rrf_score == pytest.approx(1 / 61 + 1 / 62, abs=1e-6)
    assert fused[1].rrf_score == pytest.approx(1 / 63 + 1 / 61, abs=1e-6)
    assert fused[2].rrf_score == pytest.approx(1 / 62, abs=1e-6)
    assert fused[3].rrf_score == pytest.approx(1 / 63, abs=1e-6)
    assert fused[0].dense_rank == 1 and fused[0].fts_rank == 2 and fused[0].best_rank == 1
    assert fused[2].dense_rank == 2 and fused[2].fts_rank is None
    assert fused[3].dense_rank is None and fused[3].fts_rank == 3


def test_rrf_empty_single_source_and_dedup_within_list() -> None:
    empty, u0 = compute_rrf_fusion([], [])
    assert empty == [] and u0 == 0

    d_only, u1 = compute_rrf_fusion([_cand("D1"), _cand("D1"), _cand("D2")], [])
    assert u1 == 2
    assert [c.chunk_id for c in d_only] == ["D1", "D2"]
    assert d_only[0].dense_rank == 1 and d_only[1].dense_rank == 2

    f_only, u2 = compute_rrf_fusion([], [_cand("F1")])
    assert u2 == 1 and f_only[0].fts_rank == 1


def test_rrf_weights_tie_breaking_and_truncation() -> None:
    # Equal RRF scores -> best_rank asc -> chunk_id asc
    dense = [_cand("c-z"), _cand("c-b")]
    fts = [_cand("c-a"), _cand("c-y")]
    fused, _ = compute_rrf_fusion(dense, fts, k=60, final_top_k=2)
    # c-z (dense 1) and c-a (fts 1) both have 1/61 and best_rank=1 -> sorted by chunk_id asc: c-a, c-z
    assert [c.chunk_id for c in fused] == ["c-a", "c-z"]

    # Zero weight on FTS isolates dense ranking
    fused_d, _ = compute_rrf_fusion([_cand("A"), _cand("B")], [_cand("B"), _cand("A")], dense_weight=2.0, fts_weight=0.0)
    assert [c.chunk_id for c in fused_d] == ["A", "B"]
    assert fused_d[0].fts_contribution == 0.0


def test_rrf_invalid_inputs_and_metadata_conflict() -> None:
    with pytest.raises(RRFError, match="k must be > 0"):
        compute_rrf_fusion([], [], k=0)
    with pytest.raises(RRFError, match="non-negative"):
        compute_rrf_fusion([], [], dense_weight=-1.0)
    with pytest.raises(RRFError, match="finite"):
        compute_rrf_fusion([], [], dense_weight=math.nan)
    with pytest.raises(RRFError, match="At least one"):
        compute_rrf_fusion([], [], dense_weight=0.0, fts_weight=0.0)
    with pytest.raises(RRFError, match="chunk_id"):
        compute_rrf_fusion([_cand("")], [])
    with pytest.raises(RRFError, match="Metadata conflict"):
        compute_rrf_fusion([_cand("X", ticker="AAPL")], [_cand("X", ticker="MSFT")])

    # Config validation
    with pytest.raises(ValidationError):
        Settings(RRF_FINAL_TOP_K=150, RRF_MAX_FINAL_TOP_K=100)
    with pytest.raises(ValidationError):
        Settings(RRF_DENSE_WEIGHT=0.0, RRF_FTS_WEIGHT=0.0)
