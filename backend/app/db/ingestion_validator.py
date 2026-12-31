"""Read-only database integrity validation after SQL & vector ingestion (Phase 4, Step 4.8)."""

from __future__ import annotations

from typing import Any

from backend.app.db.session import managed_connection


def validate_database_integrity(
    database_url: str | None = None,
    *,
    expected_count: int | None = None,
) -> dict[str, Any]:
    """Verify counts, uniqueness, FK parity, vector dimensions, citations, and HNSW validity."""
    with managed_connection(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM document_chunks),
                    (SELECT COUNT(DISTINCT chunk_id) FROM document_chunks),
                    (SELECT COUNT(*) FROM chunk_embeddings),
                    (SELECT COUNT(DISTINCT chunk_id) FROM chunk_embeddings),
                    (SELECT COUNT(*) FROM document_chunks dc LEFT JOIN chunk_embeddings ce ON ce.chunk_id = dc.chunk_id WHERE ce.chunk_id IS NULL),
                    (SELECT COUNT(*) FROM chunk_embeddings ce LEFT JOIN document_chunks dc ON dc.chunk_id = ce.chunk_id WHERE dc.chunk_id IS NULL),
                    (SELECT COUNT(*) FROM chunk_embeddings WHERE embedding IS NULL OR vector_dims(embedding) <> 768),
                    (SELECT COUNT(*) FROM document_chunks WHERE
                        (source_format = 'PDF' AND (page_number IS NULL OR html_anchor IS NOT NULL OR sec_accession_number IS NOT NULL))
                        OR (source_format = 'HTML_IXBRL' AND (page_number IS NOT NULL OR html_anchor IS NULL OR sec_accession_number IS NULL))
                    ),
                    (SELECT COUNT(*) FROM document_chunks WHERE
                        company_name = '' OR ticker_symbol = '' OR fiscal_year = ''
                        OR reporting_period = '' OR reporting_currency = ''
                        OR accounting_standard = '' OR reporting_basis = ''
                    );
                """
            )
            row = cur.fetchone()
            cur.execute(
                """
                SELECT COALESCE(BOOL_AND(ix.indisvalid), FALSE)
                FROM pg_class t
                JOIN pg_index ix ON t.oid = ix.indrelid
                JOIN pg_class i ON i.oid = ix.indexrelid
                WHERE t.relname = 'chunk_embeddings' AND i.relname = 'idx_chunk_embeddings_hnsw_cosine';
                """
            )
            hnsw_valid = bool(cur.fetchone()[0])

    chunks = int(row[0])
    distinct_chunks = int(row[1])
    embeddings = int(row[2])
    distinct_emb_chunks = int(row[3])
    missing_embeddings = int(row[4])
    orphan_embeddings = int(row[5])
    invalid_dimensions = int(row[6])
    citation_errors = int(row[7])
    blank_metadata = int(row[8])

    duplicate_ids = (chunks - distinct_chunks) + (embeddings - distinct_emb_chunks)
    passed = (
        duplicate_ids == 0
        and missing_embeddings == 0
        and orphan_embeddings == 0
        and invalid_dimensions == 0
        and citation_errors == 0
        and blank_metadata == 0
        and hnsw_valid
        and (expected_count is None or (chunks == expected_count and embeddings == expected_count))
    )

    return {
        "chunks": chunks,
        "embeddings": embeddings,
        "distinct_chunks": distinct_chunks,
        "distinct_embedding_chunks": distinct_emb_chunks,
        "missing_embeddings": missing_embeddings,
        "orphan_embeddings": orphan_embeddings,
        "invalid_dimensions": invalid_dimensions,
        "duplicate_ids": duplicate_ids,
        "citation_errors": citation_errors,
        "blank_metadata": blank_metadata,
        "hnsw_index_valid": hnsw_valid,
        "status": "SUCCESS" if passed else "FAILED",
    }
