"""Cross-Encoder reranking module using BAAI/bge-reranker-base (Phase 5, Step 5.5)."""

from __future__ import annotations

import argparse
import json
import math
import time
from dataclasses import dataclass
from enum import Enum
from typing import Any, Sequence

import numpy as np
import torch
from pydantic import BaseModel, Field

from backend.app.core.config import get_settings
from backend.app.core.logging import get_logger
from backend.app.embeddings.benchmark.model_loader import resolve_device
from backend.app.retrieval.hybrid_rrf import (
    FusedCandidate,
    HybridSearchResponse,
    hybrid_search,
)
from backend.app.retrieval.metadata_filter import SharedMetadataFilter
from backend.app.retrieval.query_preprocessor import PreprocessedQuery

logger = get_logger(__name__)


class RerankerError(RuntimeError):
    """Raised when Cross-Encoder loading or inference fails in strict mode."""


class RerankingStatus(str, Enum):
    RERANKED = "RERANKED"
    EMPTY_CANDIDATES = "EMPTY_CANDIDATES"
    FALLBACK_RRF_ORDER = "FALLBACK_RRF_ORDER"
    FAILED = "FAILED"


class RerankedCandidate(BaseModel):
    """Candidate returned after Cross-Encoder reranking (or explicit RRF fallback)."""

    chunk_id: str
    document_id: str
    ticker_symbol: str
    company_name: str
    fiscal_year: str
    reporting_period: str
    reporting_currency: str
    accounting_standard: str | None = None
    reporting_basis: str
    chunk_type: str
    section_title: str
    content: str
    citation_reference_type: str
    page_number: int | None = None
    page_numbers: list[int] = Field(default_factory=list)
    html_anchor: str | None = None
    sec_accession_number: str | None = None
    table_id: str | None = None

    original_rrf_score: float
    original_rrf_rank: int
    dense_rank: int | None = None
    fts_rank: int | None = None
    dense_score: float | None = None
    fts_score: float | None = None

    reranker_score: float | None = None
    reranker_rank: int
    was_truncated: bool = False


class RerankingResponse(BaseModel):
    """Structured response from the Cross-Encoder reranking stage."""

    original_query: str
    preprocessed_query: PreprocessedQuery
    metadata_filters: SharedMetadataFilter
    status: RerankingStatus
    model_name: str
    model_revision: str
    device: str
    batch_size: int
    max_length: int
    rrf_candidate_count: int
    returned_count: int
    batch_count: int
    truncated_count: int
    model_load_time_ms: float
    input_prep_time_ms: float
    inference_time_ms: float
    total_reranking_time_ms: float
    warnings: list[str] = Field(default_factory=list)
    candidates: list[RerankedCandidate] = Field(default_factory=list)


@dataclass
class LoadedReranker:
    model_name: str
    revision: str
    device: str
    max_length: int
    model: Any
    tokenizer: Any
    load_time_ms: float


_RERANKER_CACHE: dict[tuple[str, str | None, str, int, str | None], LoadedReranker] = {}


def clear_reranker_cache() -> None:
    """Clear cached Cross-Encoder instances (useful for testing)."""
    _RERANKER_CACHE.clear()


def _extract_reranker_revision(ce_model: Any) -> str:
    try:
        cfg = getattr(getattr(ce_model, "model", None), "config", None)
        rev = getattr(cfg, "_commit_hash", None)
        if rev:
            return str(rev)
    except Exception:
        pass
    return "unknown"


def get_reranker(
    *,
    model_name: str | None = None,
    revision: str | None = None,
    device: str | None = None,
    max_length: int | None = None,
    cache_dir: str | None = None,
) -> LoadedReranker:
    """Lazily load and cache the Cross-Encoder once per process."""
    settings = get_settings()
    name = model_name or settings.reranker_model_name
    rev = revision if revision is not None else settings.reranker_revision
    resolved_dev = resolve_device(device or settings.reranker_device)
    max_len = max_length or settings.reranker_max_length
    c_dir = cache_dir if cache_dir is not None else settings.reranker_cache_dir

    key = (name, rev, resolved_dev, max_len, c_dir)
    if key in _RERANKER_CACHE:
        return _RERANKER_CACHE[key]

    t0 = time.perf_counter()
    try:
        from sentence_transformers import CrossEncoder

        ce = CrossEncoder(
            name,
            revision=rev,
            device=resolved_dev,
            cache_folder=c_dir,
            max_length=max_len,
            activation_fn=torch.nn.Identity(),
        )
    except Exception as exc:
        if resolved_dev != "cpu":
            try:
                from sentence_transformers import CrossEncoder

                resolved_dev = "cpu"
                ce = CrossEncoder(
                    name,
                    revision=rev,
                    device="cpu",
                    cache_folder=c_dir,
                    max_length=max_len,
                    activation_fn=torch.nn.Identity(),
                )
                key = (name, rev, "cpu", max_len, c_dir)
            except Exception as cpu_exc:
                raise RerankerError(
                    f"Failed to load reranker '{name}' on accelerator and CPU fallback: {cpu_exc}"
                ) from cpu_exc
        else:
            raise RerankerError(f"Failed to load reranker '{name}' on '{resolved_dev}': {exc}") from exc

    load_ms = (time.perf_counter() - t0) * 1000.0
    loaded = LoadedReranker(
        model_name=name,
        revision=rev or _extract_reranker_revision(ce),
        device=resolved_dev,
        max_length=max_len,
        model=ce,
        tokenizer=getattr(ce, "tokenizer", None),
        load_time_ms=round(load_ms, 3),
    )
    _RERANKER_CACHE[key] = loaded
    return loaded


def prepare_reranker_pairs(
    query_text: str,
    candidates: Sequence[FusedCandidate],
    tokenizer: Any,
    max_length: int,
) -> tuple[list[tuple[str, str]], list[bool]]:
    """Construct (query, content) pairs respecting max_length with query preservation."""
    pairs: list[tuple[str, str]] = []
    truncated_flags: list[bool] = []

    if tokenizer is None:
        for cand in candidates:
            pairs.append((query_text, cand.content))
            truncated_flags.append(False)
        return pairs, truncated_flags

    q_ids = tokenizer.encode(query_text, add_special_tokens=False, truncation=False)
    # Reserve 4 special tokens ([CLS], [SEP], [SEP], safety) for XLM-R/BERT pair encoding
    doc_budget = max(16, max_length - len(q_ids) - 4)

    for cand in candidates:
        text = cand.content if cand.content and cand.content.strip() else " "
        doc_ids = tokenizer.encode(text, add_special_tokens=False, truncation=False)
        if len(doc_ids) > doc_budget:
            trimmed = tokenizer.decode(doc_ids[:doc_budget], skip_special_tokens=True).strip()
            pairs.append((query_text, trimmed or text[:200]))
            truncated_flags.append(True)
        else:
            pairs.append((query_text, text))
            truncated_flags.append(False)

    return pairs, truncated_flags


def _fallback_response(
    rrf_response: HybridSearchResponse,
    *,
    final_top_k: int,
    model_name: str,
    model_revision: str,
    device: str,
    batch_size: int,
    max_length: int,
    load_ms: float,
    prep_ms: float,
    total_ms: float,
    warnings: list[str],
) -> RerankingResponse:
    sliced = rrf_response.candidates[:final_top_k]
    out_cands = [
        RerankedCandidate(
            chunk_id=c.chunk_id,
            document_id=c.document_id,
            ticker_symbol=c.ticker_symbol,
            company_name=c.company_name,
            fiscal_year=c.fiscal_year,
            reporting_period=c.reporting_period,
            reporting_currency=c.reporting_currency,
            accounting_standard=c.accounting_standard,
            reporting_basis=c.reporting_basis,
            chunk_type=c.chunk_type,
            section_title=c.section_title,
            content=c.content,
            citation_reference_type=c.citation_reference_type,
            page_number=c.page_number,
            page_numbers=list(c.page_numbers),
            html_anchor=c.html_anchor,
            sec_accession_number=c.sec_accession_number,
            table_id=c.table_id,
            original_rrf_score=c.rrf_score,
            original_rrf_rank=idx,
            dense_rank=c.dense_rank,
            fts_rank=c.fts_rank,
            dense_score=c.dense_score,
            fts_score=c.fts_score,
            reranker_score=None,
            reranker_rank=idx,
            was_truncated=False,
        )
        for idx, c in enumerate(sliced, start=1)
    ]
    return RerankingResponse(
        original_query=rrf_response.original_query,
        preprocessed_query=rrf_response.preprocessed_query,
        metadata_filters=rrf_response.metadata_filters,
        status=RerankingStatus.FALLBACK_RRF_ORDER,
        model_name=model_name,
        model_revision=model_revision,
        device=device,
        batch_size=batch_size,
        max_length=max_length,
        rrf_candidate_count=len(rrf_response.candidates),
        returned_count=len(out_cands),
        batch_count=0,
        truncated_count=0,
        model_load_time_ms=round(load_ms, 3),
        input_prep_time_ms=round(prep_ms, 3),
        inference_time_ms=0.0,
        total_reranking_time_ms=round(total_ms, 3),
        warnings=warnings,
        candidates=out_cands,
    )


def rerank_rrf_candidates(
    rrf_response: HybridSearchResponse,
    *,
    final_top_k: int | None = None,
    batch_size: int | None = None,
    max_length: int | None = None,
    device: str | None = None,
    fallback_on_error: bool | None = None,
    loaded_reranker: LoadedReranker | None = None,
) -> RerankingResponse:
    """Rerank RRF candidates using BAAI/bge-reranker-base without mutating input."""
    t_total0 = time.perf_counter()
    settings = get_settings()

    k_out = settings.reranker_final_top_k if final_top_k is None else final_top_k
    b_size = settings.reranker_batch_size if batch_size is None else batch_size
    m_len = settings.reranker_max_length if max_length is None else max_length
    allow_fallback = settings.reranker_fallback_on_error if fallback_on_error is None else fallback_on_error

    if k_out < 1:
        raise ValueError("final_top_k must be >= 1")
    if b_size < 1 or b_size > 64:
        raise ValueError("batch_size must be between 1 and 64")
    if m_len < 64:
        raise ValueError("max_length must be >= 64")

    warnings = list(rrf_response.retrieval_warnings)
    if not rrf_response.candidates:
        return RerankingResponse(
            original_query=rrf_response.original_query,
            preprocessed_query=rrf_response.preprocessed_query,
            metadata_filters=rrf_response.metadata_filters,
            status=RerankingStatus.EMPTY_CANDIDATES,
            model_name=settings.reranker_model_name,
            model_revision=settings.reranker_revision or "not_loaded",
            device=device or settings.reranker_device,
            batch_size=b_size,
            max_length=m_len,
            rrf_candidate_count=0,
            returned_count=0,
            batch_count=0,
            truncated_count=0,
            model_load_time_ms=0.0,
            input_prep_time_ms=0.0,
            inference_time_ms=0.0,
            total_reranking_time_ms=round((time.perf_counter() - t_total0) * 1000.0, 3),
            warnings=warnings,
            candidates=[],
        )

    effective_k = min(k_out, len(rrf_response.candidates))

    try:
        reranker = loaded_reranker or get_reranker(
            model_name=settings.reranker_model_name,
            revision=settings.reranker_revision,
            device=device or settings.reranker_device,
            max_length=m_len,
            cache_dir=settings.reranker_cache_dir,
        )
    except Exception as exc:
        if not allow_fallback:
            raise RerankerError(str(exc)) from exc
        warnings.append(f"Reranker load failed, preserving RRF order: {exc}")
        return _fallback_response(
            rrf_response,
            final_top_k=effective_k,
            model_name=settings.reranker_model_name,
            model_revision="unavailable",
            device=device or settings.reranker_device,
            batch_size=b_size,
            max_length=m_len,
            load_ms=0.0,
            prep_ms=0.0,
            total_ms=(time.perf_counter() - t_total0) * 1000.0,
            warnings=warnings,
        )

    t_prep0 = time.perf_counter()
    try:
        pairs, truncated_flags = prepare_reranker_pairs(
            rrf_response.original_query,
            rrf_response.candidates,
            reranker.tokenizer,
            reranker.max_length,
        )
    except Exception as exc:
        if not allow_fallback:
            raise RerankerError(f"Reranker tokenization failed: {exc}") from exc
        warnings.append(f"Reranker tokenization failed, preserving RRF order: {exc}")
        return _fallback_response(
            rrf_response,
            final_top_k=effective_k,
            model_name=reranker.model_name,
            model_revision=reranker.revision,
            device=reranker.device,
            batch_size=b_size,
            max_length=reranker.max_length,
            load_ms=reranker.load_time_ms,
            prep_ms=(time.perf_counter() - t_prep0) * 1000.0,
            total_ms=(time.perf_counter() - t_total0) * 1000.0,
            warnings=warnings,
        )
    prep_ms = (time.perf_counter() - t_prep0) * 1000.0

    t_inf0 = time.perf_counter()
    batch_count = math.ceil(len(pairs) / b_size)
    try:
        with torch.no_grad():
            raw_scores = reranker.model.predict(
                pairs,
                batch_size=b_size,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
        scores_arr = np.asarray(raw_scores, dtype=np.float64).reshape(-1)
        if scores_arr.shape[0] != len(pairs) or not np.all(np.isfinite(scores_arr)):
            raise RerankerError("Reranker returned invalid or non-finite score array")
    except Exception as exc:
        if not allow_fallback:
            raise RerankerError(f"Reranker inference failed: {exc}") from exc
        warnings.append(f"Reranker inference failed, preserving RRF order: {exc}")
        return _fallback_response(
            rrf_response,
            final_top_k=effective_k,
            model_name=reranker.model_name,
            model_revision=reranker.revision,
            device=reranker.device,
            batch_size=b_size,
            max_length=reranker.max_length,
            load_ms=reranker.load_time_ms,
            prep_ms=prep_ms,
            total_ms=(time.perf_counter() - t_total0) * 1000.0,
            warnings=warnings,
        )
    inf_ms = (time.perf_counter() - t_inf0) * 1000.0

    scored_rows: list[tuple[int, FusedCandidate, float, bool]] = []
    for rrf_rank, (cand, sc, trunc) in enumerate(
        zip(rrf_response.candidates, scores_arr.tolist(), truncated_flags),
        start=1,
    ):
        scored_rows.append((rrf_rank, cand, float(sc), trunc))

    # Deterministic sorting: reranker_score desc, rrf_score desc, rrf_rank asc, chunk_id asc
    scored_rows.sort(key=lambda row: (-row[2], -row[1].rrf_score, row[0], row[1].chunk_id))
    selected = scored_rows[:effective_k]

    reranked_cands = [
        RerankedCandidate(
            chunk_id=c.chunk_id,
            document_id=c.document_id,
            ticker_symbol=c.ticker_symbol,
            company_name=c.company_name,
            fiscal_year=c.fiscal_year,
            reporting_period=c.reporting_period,
            reporting_currency=c.reporting_currency,
            accounting_standard=c.accounting_standard,
            reporting_basis=c.reporting_basis,
            chunk_type=c.chunk_type,
            section_title=c.section_title,
            content=c.content,
            citation_reference_type=c.citation_reference_type,
            page_number=c.page_number,
            page_numbers=list(c.page_numbers),
            html_anchor=c.html_anchor,
            sec_accession_number=c.sec_accession_number,
            table_id=c.table_id,
            original_rrf_score=c.rrf_score,
            original_rrf_rank=rrf_rank,
            dense_rank=c.dense_rank,
            fts_rank=c.fts_rank,
            dense_score=c.dense_score,
            fts_score=c.fts_score,
            reranker_score=round(sc, 6),
            reranker_rank=new_rank,
            was_truncated=trunc,
        )
        for new_rank, (rrf_rank, c, sc, trunc) in enumerate(selected, start=1)
    ]

    total_ms = (time.perf_counter() - t_total0) * 1000.0
    trunc_count = sum(1 for t in truncated_flags if t)
    logger.info(
        "rerank status=%s in=%d out=%d batches=%d truncated=%d inf_ms=%.2f device=%s",
        RerankingStatus.RERANKED.value,
        len(rrf_response.candidates),
        len(reranked_cands),
        batch_count,
        trunc_count,
        inf_ms,
        reranker.device,
    )

    return RerankingResponse(
        original_query=rrf_response.original_query,
        preprocessed_query=rrf_response.preprocessed_query,
        metadata_filters=rrf_response.metadata_filters,
        status=RerankingStatus.RERANKED,
        model_name=reranker.model_name,
        model_revision=reranker.revision,
        device=reranker.device,
        batch_size=b_size,
        max_length=reranker.max_length,
        rrf_candidate_count=len(rrf_response.candidates),
        returned_count=len(reranked_cands),
        batch_count=batch_count,
        truncated_count=trunc_count,
        model_load_time_ms=reranker.load_time_ms,
        input_prep_time_ms=round(prep_ms, 3),
        inference_time_ms=round(inf_ms, 3),
        total_reranking_time_ms=round(total_ms, 3),
        warnings=warnings,
        candidates=reranked_cands,
    )


def hybrid_search_and_rerank(
    query_text: str,
    *,
    filters: SharedMetadataFilter | None = None,
    final_top_k: int | None = None,
    rrf_top_k: int | None = None,
    batch_size: int | None = None,
    device: str = "auto",
    database_url: str | None = None,
    fallback_on_error: bool | None = None,
    loaded_embedding_model: Any = None,
    loaded_reranker: LoadedReranker | None = None,
) -> RerankingResponse:
    """Execute full hybrid_search() -> Cross-Encoder reranking pipeline."""
    rrf_resp = hybrid_search(
        query_text,
        filters=filters,
        final_top_k=rrf_top_k,
        database_url=database_url,
        device=device,
        loaded_model=loaded_embedding_model,
    )
    return rerank_rrf_candidates(
        rrf_resp,
        final_top_k=final_top_k,
        batch_size=batch_size,
        device=device,
        fallback_on_error=fallback_on_error,
        loaded_reranker=loaded_reranker,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="FinResearch AI Hybrid Search + Cross-Encoder Rerank.")
    parser.add_argument("query", help="Natural-language financial query")
    parser.add_argument("--top-k", type=int, default=None)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--database-url", default=None)
    args = parser.parse_args()

    res = hybrid_search_and_rerank(
        args.query,
        final_top_k=args.top_k,
        device=args.device,
        database_url=args.database_url,
    )
    print(json.dumps(res.model_dump(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
