-- FinResearch AI Phase 4 Step 4.5: PostgreSQL + pgvector schema initialization
-- Stores validated DocumentChunk metadata/citations and 768-dim BGE Base embeddings.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS document_chunks (
    chunk_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL,
    source_sha256 CHAR(64) NOT NULL,
    content_hash CHAR(64) NOT NULL,
    company_name TEXT NOT NULL,
    ticker_symbol VARCHAR(20) NOT NULL,
    fiscal_year VARCHAR(20) NOT NULL,
    chunk_type VARCHAR(30) NOT NULL,
    chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0),
    content TEXT NOT NULL,
    token_count INTEGER NOT NULL CHECK (token_count >= 1 AND token_count <= 450),
    section_title TEXT NOT NULL,
    section_hierarchy JSONB NOT NULL DEFAULT '[]'::jsonb,
    reporting_period TEXT NOT NULL,
    reporting_currency VARCHAR(10) NOT NULL,
    accounting_standard VARCHAR(50) NOT NULL,
    reporting_basis VARCHAR(30) NOT NULL,
    source_format VARCHAR(20) NOT NULL,
    citation_reference_type VARCHAR(40) NOT NULL,
    page_number INTEGER CHECK (page_number IS NULL OR page_number >= 1),
    page_numbers JSONB NOT NULL DEFAULT '[]'::jsonb,
    html_anchor TEXT,
    sec_accession_number TEXT,
    table_id TEXT,
    ixbrl_fact_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    source_block_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_pdf_citation_integrity CHECK (
        source_format <> 'PDF' OR (
            citation_reference_type = 'PAGE_NUMBER'
            AND page_number IS NOT NULL
            AND html_anchor IS NULL
            AND sec_accession_number IS NULL
        )
    ),
    CONSTRAINT chk_html_citation_integrity CHECK (
        source_format <> 'HTML_IXBRL' OR (
            citation_reference_type = 'SECTION_AND_HTML_ANCHOR'
            AND page_number IS NULL
            AND html_anchor IS NOT NULL
            AND sec_accession_number IS NOT NULL
        )
    )
);

CREATE INDEX IF NOT EXISTS idx_document_chunks_doc_id ON document_chunks (document_id);
CREATE INDEX IF NOT EXISTS idx_document_chunks_company_fy ON document_chunks (ticker_symbol, fiscal_year);
CREATE INDEX IF NOT EXISTS idx_document_chunks_basis ON document_chunks (reporting_basis);
CREATE INDEX IF NOT EXISTS idx_document_chunks_type ON document_chunks (chunk_type);

CREATE TABLE IF NOT EXISTS chunk_embeddings (
    embedding_id BIGSERIAL PRIMARY KEY,
    chunk_id TEXT NOT NULL UNIQUE REFERENCES document_chunks(chunk_id) ON DELETE CASCADE,
    document_id TEXT NOT NULL,
    model_name VARCHAR(120) NOT NULL,
    model_revision VARCHAR(100) NOT NULL,
    embedding_dimension INTEGER NOT NULL CHECK (embedding_dimension = 768),
    embedding vector(768) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_chunk_embeddings_doc_id ON chunk_embeddings (document_id);
CREATE INDEX IF NOT EXISTS idx_chunk_embeddings_hnsw_cosine
    ON chunk_embeddings USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);
