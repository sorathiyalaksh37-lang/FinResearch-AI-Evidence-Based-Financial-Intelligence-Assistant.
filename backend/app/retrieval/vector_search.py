"""Minimal dense pgvector similarity search using BAAI/bge-base-en-v1.5."""

from __future__ import annotations

import argparse
import json
from typing import Any

import numpy as np

from backend.app.db.ingest_embeddings import EXPECTED_DIMENSION, format_pgvector, validate_vector
from backend.app.db.session import get_connection
from backend.app.embeddings.benchmark.embedding_encoder import encode_texts
from backend.app.embeddings.benchmark.model_config import CANDIDATE_MODELS
from backend.app.embeddings.benchmark.model_loader import load_candidate_model
from backend.app.retrieval.metadata_filter import SharedMetadataFilter, build_metadata_filter_sql


class VectorSearchError(ValueError):
    """Raised when vector search input is invalid."""


def search_by_vector(
    query_vector: np.ndarray,
    *,
    top_k: int = 5,
    filters: SharedMetadataFilter | None = None,
    database_url: str | None = None,
) -> list[dict[str, Any]]:
    """Query pgvector using cosine distance (<=>) and return top-k chunks with citations."""
    if top_k <= 0:
        raise VectorSearchError("top_k must be >= 1")
    vec = np.asarray(query_vector, dtype=np.float32)
    try:
        validate_vector(vec, EXPECTED_DIMENSION)
    except Exception as exc:
        raise VectorSearchError(f"Invalid query vector: {exc}") from exc

    vec_literal = format_pgvector(vec)
    filter_sql, filter_params = build_metadata_filter_sql(filters, table_alias="dc")
    where_clause = f"WHERE 1=1 {filter_sql}" if filter_sql else ""

    conn = get_connection(database_url)
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT
                    dc.chunk_id,
                    dc.document_id,
                    1.0 - (ce.embedding <=> %s::vector) AS similarity_score,
                    dc.content,
                    dc.company_name,
                    dc.ticker_symbol,
                    dc.fiscal_year,
                    dc.chunk_type,
                    dc.reporting_basis,
                    dc.reporting_currency,
                    dc.reporting_period,
                    dc.section_title,
                    dc.citation_reference_type,
                    dc.page_number,
                    dc.page_numbers,
                    dc.html_anchor,
                    dc.sec_accession_number,
                    dc.table_id,
                    dc.accounting_standard
                FROM chunk_embeddings ce
                JOIN document_chunks dc ON dc.chunk_id = ce.chunk_id
                {where_clause}
                ORDER BY ce.embedding <=> %s::vector ASC, dc.chunk_id ASC
                LIMIT %s
                """,
                (vec_literal, *filter_params, vec_literal, top_k),
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    results: list[dict[str, Any]] = []
    for r in rows:
        results.append({
            "chunk_id": r[0],
            "document_id": r[1],
            "similarity_score": round(float(r[2]), 6),
            "content": r[3],
            "company_name": r[4],
            "ticker_symbol": r[5],
            "fiscal_year": r[6],
            "chunk_type": r[7],
            "reporting_basis": r[8],
            "reporting_currency": r[9],
            "reporting_period": r[10],
            "section_title": r[11],
            "citation_reference_type": r[12],
            "page_number": r[13],
            "page_numbers": r[14],
            "html_anchor": r[15],
            "sec_accession_number": r[16],
            "table_id": r[17],
            "accounting_standard": r[18],
        })
    return results


def search_by_text(
    query_text: str,
    *,
    top_k: int = 5,
    filters: SharedMetadataFilter | None = None,
    database_url: str | None = None,
    device: str = "auto",
) -> list[dict[str, Any]]:
    """Encode query text with BAAI/bge-base-en-v1.5 query instruction and search pgvector."""
    if not isinstance(query_text, str) or not query_text.strip():
        raise VectorSearchError("query_text must be a non-empty string")
    spec = CANDIDATE_MODELS["bge-base"]
    loaded = load_candidate_model(spec, device=device)
    q_vecs = encode_texts(loaded.model, spec, [query_text], is_query=True, batch_size=1)
    return search_by_vector(q_vecs[0], top_k=top_k, filters=filters, database_url=database_url)


def main() -> None:
    parser = argparse.ArgumentParser(description="Basic pgvector dense search verification.")
    parser.add_argument("query", help="Natural-language financial research query")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--device", default="auto")
    args = parser.parse_args()

    hits = search_by_text(
        args.query,
        top_k=args.top_k,
        database_url=args.database_url,
        device=args.device,
    )
    print(json.dumps(hits, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
