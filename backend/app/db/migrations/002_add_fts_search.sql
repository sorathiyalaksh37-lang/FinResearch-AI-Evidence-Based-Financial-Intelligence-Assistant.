-- FinResearch AI Phase 5 Step 5.2: PostgreSQL Full-Text Search (FTS)
-- Adds a weighted GENERATED ALWAYS STORED tsvector column and GIN index to document_chunks.

ALTER TABLE document_chunks
ADD COLUMN IF NOT EXISTS search_tsv tsvector GENERATED ALWAYS AS (
    setweight(
        to_tsvector(
            'english'::regconfig,
            coalesce(section_title, '') || ' ' ||
            coalesce(ticker_symbol, '') || ' ' ||
            coalesce(fiscal_year, '') || ' ' ||
            coalesce(reporting_basis, '')
        ),
        'A'
    )
    || setweight(
        to_tsvector(
            'english'::regconfig,
            coalesce(company_name, '') || ' ' ||
            coalesce(table_id, '')
        ),
        'B'
    )
    || setweight(
        to_tsvector(
            'english'::regconfig,
            regexp_replace(coalesce(content, ''), '([a-z])([A-Z])', '\1 \2', 'g')
        ),
        'C'
    )
) STORED;

CREATE INDEX IF NOT EXISTS idx_document_chunks_search_tsv
    ON document_chunks USING gin (search_tsv);
