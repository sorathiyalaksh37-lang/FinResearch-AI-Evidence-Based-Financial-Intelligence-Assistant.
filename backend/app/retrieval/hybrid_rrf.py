"""Reciprocal Rank Fusion (RRF) hybrid retrieval (Phase 5, Step 5.4)."""

from __future__ import annotations

import argparse
import json
import math
import time
from typing import Any, Mapping, Sequence

from pydantic import BaseModel, Field

from backend.app.core.config import get_settings
from backend.app.core.logging import get_logger
from backend.app.embeddings.benchmark.embedding_encoder import encode_texts
from backend.app.embeddings.benchmark.model_config import CANDIDATE_MODELS
from backend.app.embeddings.benchmark.model_loader import LoadedCandidateModel, load_candidate_model
from backend.app.retrieval.fts_search import FTSSearchResult, search_fts
from backend.app.retrieval.metadata_filter import SharedMetadataFilter
from backend.app.retrieval.query_preprocessor import PreprocessedQuery, preprocess_query
from backend.app.retrieval.vector_search import search_by_vector

logger = get_logger(__name__)


class RRFError(ValueError):
    """Raised when RRF configuration, candidate metadata, or both retrieval paths fail."""


class FusedCandidate(BaseModel):
    """Merged candidate preserving chunk metadata, citations, and RRF rank breakdown."""

    chunk_id: str
    document_id: str
    content: str
    section_title: str
    ticker_symbol: str
    fiscal_year: str
    reporting_currency: str
    accounting_standard: str | None = None
    reporting_basis: str
    chunk_type: str
    reporting_period: str
    company_name: str
    citation_reference_type: str
    page_number: int | None = None
    page_numbers: list[int] = Field(default_factory=list)
    html_anchor: str | None = None
    sec_accession_number: str | None = None
    table_id: str | None = None

    dense_rank: int | None = None
    fts_rank: int | None = None
    best_rank: int
    dense_score: float | None = None
    fts_score: float | None = None
    dense_contribution: float = 0.0
    fts_contribution: float = 0.0
    rrf_score: float


class RRFConfigSummary(BaseModel):
    k: int
    dense_weight: float
    fts_weight: float
    dense_top_k: int
    fts_top_k: int
    final_top_k: int


class HybridSearchResponse(BaseModel):
    """Structured output from hybrid RRF retrieval."""

    original_query: str
    preprocessed_query: PreprocessedQuery
    metadata_filters: SharedMetadataFilter
    dense_status: str
    fts_status: str
    retrieval_warnings: list[str] = Field(default_factory=list)
    dense_candidate_count: int
    fts_candidate_count: int
    unique_candidate_count: int
    final_candidate_count: int
    rrf_config: RRFConfigSummary
    dense_latency_ms: float
    fts_latency_ms: float
    fusion_latency_ms: float
    total_latency_ms: float
    candidates: list[FusedCandidate] = Field(default_factory=list)


def _as_dict(item: Mapping[str, Any] | FTSSearchResult) -> dict[str, Any]:
    if isinstance(item, FTSSearchResult):
        return item.model_dump()
    if isinstance(item, Mapping):
        return dict(item)
    raise RRFError(f"Unsupported candidate type: {type(item)}")


def _dedup_and_rank(
    items: Sequence[Mapping[str, Any] | FTSSearchResult],
    source_name: str,
) -> list[tuple[int, dict[str, Any]]]:
    """Deduplicate a single retrieval list deterministically and assign 1-based ranks."""
    seen: set[str] = set()
    ranked: list[tuple[int, dict[str, Any]]] = []
    for raw in items:
        d = _as_dict(raw)
        cid = d.get("chunk_id")
        if not isinstance(cid, str) or not cid.strip():
            raise RRFError(f"{source_name} candidate missing valid chunk_id")
        if cid in seen:
            continue
        seen.add(cid)
        ranked.append((len(ranked) + 1, d))
    return ranked


def _check_metadata_consistency(dense_d: dict[str, Any], fts_d: dict[str, Any], cid: str) -> None:
    for field in ("document_id", "ticker_symbol", "fiscal_year", "reporting_basis"):
        v_d = dense_d.get(field)
        v_f = fts_d.get(field)
        if v_d is not None and v_f is not None and v_d != v_f:
            raise RRFError(
                f"Metadata conflict for chunk_id '{cid}' on '{field}': dense='{v_d}' vs fts='{v_f}'"
            )


def compute_rrf_fusion(
    dense_results: Sequence[Mapping[str, Any] | FTSSearchResult],
    fts_results: Sequence[Mapping[str, Any] | FTSSearchResult],
    *,
    k: int = 60,
    dense_weight: float = 1.0,
    fts_weight: float = 1.0,
    final_top_k: int = 25,
) -> tuple[list[FusedCandidate], int]:
    """Fuse dense and FTS ranked lists using RRF(d) = sum(w_r / (k + rank_r(d))).

    Returns (top_candidates, total_unique_count).
    """
    if k <= 0:
        raise RRFError("RRF smoothing constant k must be > 0")
    if final_top_k <= 0:
        raise RRFError("final_top_k must be >= 1")
    if not (math.isfinite(dense_weight) and math.isfinite(fts_weight)):
        raise RRFError("RRF weights must be finite numbers")
    if dense_weight < 0.0 or fts_weight < 0.0:
        raise RRFError("RRF weights must be non-negative")
    if dense_weight + fts_weight <= 0.0:
        raise RRFError("At least one RRF weight must be positive")

    dense_ranked = _dedup_and_rank(dense_results, "dense")
    fts_ranked = _dedup_and_rank(fts_results, "fts")

    dense_map = {d["chunk_id"]: (rank, d) for rank, d in dense_ranked}
    fts_map = {d["chunk_id"]: (rank, d) for rank, d in fts_ranked}
    all_ids = sorted(set(dense_map.keys()) | set(fts_map.keys()))

    fused: list[FusedCandidate] = []
    for cid in all_ids:
        d_entry = dense_map.get(cid)
        f_entry = fts_map.get(cid)
        if d_entry and f_entry:
            _check_metadata_consistency(d_entry[1], f_entry[1], cid)

        base = d_entry[1] if d_entry else f_entry[1]  # type: ignore[index]
        d_rank = d_entry[0] if d_entry else None
        f_rank = f_entry[0] if f_entry else None

        d_contrib = (dense_weight / (k + d_rank)) if d_rank is not None else 0.0
        f_contrib = (fts_weight / (k + f_rank)) if f_rank is not None else 0.0
        rrf_score = d_contrib + f_contrib
        if not math.isfinite(rrf_score):
            raise RRFError(f"Non-finite RRF score computed for '{cid}'")

        present_ranks = [r for r in (d_rank, f_rank) if r is not None]
        best_rank = min(present_ranks)

        d_score_raw = d_entry[1].get("similarity_score") if d_entry else None
        f_score_raw = f_entry[1].get("fts_rank") if f_entry else None

        fused.append(
            FusedCandidate(
                chunk_id=cid,
                document_id=base["document_id"],
                content=base["content"],
                section_title=base["section_title"],
                ticker_symbol=base["ticker_symbol"],
                fiscal_year=base["fiscal_year"],
                reporting_currency=base["reporting_currency"],
                accounting_standard=base.get("accounting_standard"),
                reporting_basis=base["reporting_basis"],
                chunk_type=base["chunk_type"],
                reporting_period=base["reporting_period"],
                company_name=base["company_name"],
                citation_reference_type=base["citation_reference_type"],
                page_number=base.get("page_number"),
                page_numbers=list(base.get("page_numbers") or []),
                html_anchor=base.get("html_anchor"),
                sec_accession_number=base.get("sec_accession_number"),
                table_id=base.get("table_id"),
                dense_rank=d_rank,
                fts_rank=f_rank,
                best_rank=best_rank,
                dense_score=float(d_score_raw) if d_score_raw is not None else None,
                fts_score=float(f_score_raw) if f_score_raw is not None else None,
                dense_contribution=round(d_contrib, 8),
                fts_contribution=round(f_contrib, 8),
                rrf_score=round(rrf_score, 8),
            )
        )

    fused.sort(key=lambda c: (-c.rrf_score, c.best_rank, c.chunk_id))
    return fused[:final_top_k], len(all_ids)


def hybrid_search(
    query_text: str,
    *,
    filters: SharedMetadataFilter | None = None,
    dense_top_k: int | None = None,
    fts_top_k: int | None = None,
    final_top_k: int | None = None,
    k: int | None = None,
    dense_weight: float | None = None,
    fts_weight: float | None = None,
    database_url: str | None = None,
    device: str = "auto",
    loaded_model: LoadedCandidateModel | None = None,
) -> HybridSearchResponse:
    """Run Query Preprocessing -> Dense + FTS retrieval -> RRF Fusion."""
    t_total0 = time.perf_counter()
    settings = get_settings()

    d_top_k = settings.dense_top_k if dense_top_k is None else dense_top_k
    f_top_k = settings.fts_top_k if fts_top_k is None else fts_top_k
    fin_top_k = settings.rrf_final_top_k if final_top_k is None else final_top_k
    rrf_k = settings.rrf_k if k is None else k
    d_w = settings.rrf_dense_weight if dense_weight is None else dense_weight
    f_w = settings.rrf_fts_weight if fts_weight is None else fts_weight

    if fin_top_k < 1 or fin_top_k > settings.rrf_max_final_top_k:
        raise RRFError(f"final_top_k must be between 1 and {settings.rrf_max_final_top_k}")

    preprocessed = preprocess_query(query_text)
    active_filters = filters if filters is not None else preprocessed.metadata_filters
    warnings: list[str] = []

    if not preprocessed.is_valid and filters is None:
        warnings.extend(preprocessed.validation_errors)
        return HybridSearchResponse(
            original_query=preprocessed.original_query,
            preprocessed_query=preprocessed,
            metadata_filters=active_filters,
            dense_status="SKIPPED_INVALID_QUERY",
            fts_status="SKIPPED_INVALID_QUERY",
            retrieval_warnings=warnings,
            dense_candidate_count=0,
            fts_candidate_count=0,
            unique_candidate_count=0,
            final_candidate_count=0,
            rrf_config=RRFConfigSummary(
                k=rrf_k, dense_weight=d_w, fts_weight=f_w,
                dense_top_k=d_top_k, fts_top_k=f_top_k, final_top_k=fin_top_k,
            ),
            dense_latency_ms=0.0,
            fts_latency_ms=0.0,
            fusion_latency_ms=0.0,
            total_latency_ms=round((time.perf_counter() - t_total0) * 1000.0, 3),
            candidates=[],
        )

    dense_results: list[dict[str, Any]] = []
    dense_status = "OK"
    t_d0 = time.perf_counter()
    try:
        spec = CANDIDATE_MODELS["bge-base"]
        lm = loaded_model or load_candidate_model(spec, device=device)
        q_vecs = encode_texts(lm.model, spec, [preprocessed.original_query], is_query=True, batch_size=1)
        dense_results = search_by_vector(
            q_vecs[0], top_k=d_top_k, filters=active_filters, database_url=database_url
        )
    except Exception as exc:
        dense_status = "FAILED"
        warnings.append(f"Dense retrieval failed: {exc}")
    dense_ms = (time.perf_counter() - t_d0) * 1000.0

    fts_results: list[FTSSearchResult] = []
    fts_status = "OK"
    t_f0 = time.perf_counter()
    try:
        fts_results = search_fts(
            preprocessed.fts_query, filters=active_filters, top_k=f_top_k, database_url=database_url
        )
    except Exception as exc:
        fts_status = "FAILED"
        warnings.append(f"FTS retrieval failed: {exc}")
    fts_ms = (time.perf_counter() - t_f0) * 1000.0

    if dense_status == "FAILED" and fts_status == "FAILED":
        raise RRFError(f"Both dense and FTS retrieval failed: {warnings}")

    t_rrf0 = time.perf_counter()
    candidates, unique_count = compute_rrf_fusion(
        dense_results,
        fts_results,
        k=rrf_k,
        dense_weight=d_w,
        fts_weight=f_w,
        final_top_k=fin_top_k,
    )
    fusion_ms = (time.perf_counter() - t_rrf0) * 1000.0
    total_ms = (time.perf_counter() - t_total0) * 1000.0

    logger.info(
        "hybrid_rrf dense=%d(%s) fts=%d(%s) unique=%d final=%d k=%d total_ms=%.2f",
        len(dense_results),
        dense_status,
        len(fts_results),
        fts_status,
        unique_count,
        len(candidates),
        rrf_k,
        total_ms,
    )

    return HybridSearchResponse(
        original_query=preprocessed.original_query,
        preprocessed_query=preprocessed,
        metadata_filters=active_filters,
        dense_status=dense_status,
        fts_status=fts_status,
        retrieval_warnings=warnings,
        dense_candidate_count=len(dense_results),
        fts_candidate_count=len(fts_results),
        unique_candidate_count=unique_count,
        final_candidate_count=len(candidates),
        rrf_config=RRFConfigSummary(
            k=rrf_k,
            dense_weight=d_w,
            fts_weight=f_w,
            dense_top_k=d_top_k,
            fts_top_k=f_top_k,
            final_top_k=fin_top_k,
        ),
        dense_latency_ms=round(dense_ms, 3),
        fts_latency_ms=round(fts_ms, 3),
        fusion_latency_ms=round(fusion_ms, 3),
        total_latency_ms=round(total_ms, 3),
        candidates=candidates,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="FinResearch AI Hybrid RRF Search.")
    parser.add_argument("query", help="Natural-language financial research query")
    parser.add_argument("--top-k", type=int, default=None)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--database-url", default=None)
    args = parser.parse_args()

    resp = hybrid_search(
        args.query,
        final_top_k=args.top_k,
        device=args.device,
        database_url=args.database_url,
    )
    print(json.dumps(resp.model_dump(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
