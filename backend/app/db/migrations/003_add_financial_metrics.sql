-- FinResearch AI Phase 5 Step 5.6: Structured SQL Financial Metrics Table
-- Preserves exact NUMERIC/DECIMAL financial values, units, scales, periods, bases, and citations.

CREATE TABLE IF NOT EXISTS financial_metrics (
    metric_id BIGSERIAL PRIMARY KEY,
    source_record_hash CHAR(64) NOT NULL UNIQUE,
    document_id TEXT NOT NULL,
    ticker_symbol VARCHAR(20) NOT NULL,
    company_name TEXT NOT NULL,
    metric_code VARCHAR(50) NOT NULL,
    metric_name TEXT NOT NULL,
    source_concept TEXT NOT NULL,
    raw_value TEXT NOT NULL,
    normalized_value NUMERIC(24, 6),
    currency VARCHAR(10) NOT NULL,
    unit VARCHAR(40) NOT NULL,
    scale_multiplier NUMERIC(20, 6) NOT NULL DEFAULT 1,
    fiscal_year VARCHAR(20) NOT NULL,
    period_start DATE,
    period_end DATE,
    period_type VARCHAR(20) NOT NULL CHECK (period_type IN ('duration', 'instant')),
    reporting_basis VARCHAR(30) NOT NULL CHECK (reporting_basis IN ('CONSOLIDATED', 'STANDALONE', 'GENERAL')),
    accounting_standard VARCHAR(50) NOT NULL,
    context_ref TEXT,
    unit_ref TEXT,
    source_format VARCHAR(20) NOT NULL CHECK (source_format IN ('PDF', 'HTML_IXBRL')),
    source_table_id TEXT,
    source_page_number INTEGER CHECK (source_page_number IS NULL OR source_page_number >= 1),
    source_html_anchor TEXT,
    accession_number TEXT,
    source_fact_identifier TEXT,
    extraction_method VARCHAR(40) NOT NULL,
    extraction_status VARCHAR(30) NOT NULL,
    validation_status VARCHAR(30) NOT NULL CHECK (validation_status IN ('VERIFIED', 'REJECTED', 'NEEDS_REVIEW')),
    is_nil BOOLEAN NOT NULL DEFAULT FALSE,
    is_restated BOOLEAN NOT NULL DEFAULT FALSE,
    source_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_fm_pdf_citation CHECK (
        source_format <> 'PDF' OR (
            source_page_number IS NOT NULL
            AND source_html_anchor IS NULL
            AND accession_number IS NULL
        )
    ),
    CONSTRAINT chk_fm_html_citation CHECK (
        source_format <> 'HTML_IXBRL' OR (
            source_page_number IS NULL
            AND source_html_anchor IS NOT NULL
        )
    )
);

CREATE INDEX IF NOT EXISTS idx_financial_metrics_lookup
    ON financial_metrics (ticker_symbol, metric_code, fiscal_year);
CREATE INDEX IF NOT EXISTS idx_financial_metrics_doc_id
    ON financial_metrics (document_id);
CREATE INDEX IF NOT EXISTS idx_financial_metrics_basis
    ON financial_metrics (reporting_basis);
CREATE INDEX IF NOT EXISTS idx_financial_metrics_standard
    ON financial_metrics (accounting_standard);
CREATE INDEX IF NOT EXISTS idx_financial_metrics_period_end
    ON financial_metrics (period_end);
CREATE INDEX IF NOT EXISTS idx_financial_metrics_fact_id
    ON financial_metrics (source_fact_identifier);
