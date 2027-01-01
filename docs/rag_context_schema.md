# RAG Context Construction Schema (Phase 6 – Step 6.1)

## 1. Proposed Pydantic Models (`backend/app/schemas/context.py`)

All models use Pydantic v2 (`BaseModel`, `Field`) consistent with `backend/app/retrieval/hybrid_rrf.py` and `backend/app/retrieval/financial_metric_retrieval.py`.

### Enums & Supporting Models
- **`EvidenceType(str, Enum)`**: `NARRATIVE_CHUNK`, `SQL_METRIC`
- **`ContextBuildStatus(str, Enum)`**: `READY`, `PARTIAL_EVIDENCE`, `INSUFFICIENT_EVIDENCE`, `NO_EVIDENCE`, `FAILED`
- **`ContextWarningCode(str, Enum)`**: `MISSING_SQL_METRIC`, `METRIC_VALUE_CONFLICT`, `REPORTING_BASIS_MIXED`, `CURRENCY_MISMATCH`, `ACCOUNTING_STANDARD_MISMATCH`, `UNRESOLVED_COMPANY`, `MISSING_FISCAL_YEAR`, `PARTIAL_RETRIEVAL_FAILURE`, `EVIDENCE_TRUNCATED`, `EVIDENCE_DROPPED_BUDGET`, `TOKENIZER_FALLBACK`, `EMPTY_RETRIEVAL`

### Core Models

| Model | Purpose | Key Required Fields | Key Optional / Default Fields |
|---|---|---|---|
| `ContextBuildRequest` | Input contract to context builder | `preprocessed_query: PreprocessedQuery` | `hybrid_response: HybridSearchResponse \| None`, `rerank_response: RerankingResponse \| None`, `metric_response: FinancialMetricRetrievalResponse \| None`, `budget_config: ContextBudgetConfig` |
| `CitationReference` | Immutable source traceability | `document_id`, `citation_reference_type` | `page_number`, `page_numbers`, `html_anchor`, `sec_accession_number`, `table_id`, `source_fact_identifier`, `metric_id` |
| `FinancialScope` | Financial comparability guardrails | `company_name`, `ticker_symbol`, `fiscal_year`, `reporting_basis` | `reporting_period`, `reporting_currency`, `accounting_standard` |
| `ContextEvidence` (base) | Shared envelope for all evidence | `evidence_id`, `evidence_type`, `scope: FinancialScope`, `citation: CitationReference`, `priority_rank`, `token_count`, `was_truncated: bool = False` | `truncation_note: str \| None = None` |
| `NarrativeEvidence(ContextEvidence)` | Chunk-derived evidence | `chunk_id`, `chunk_type`, `section_title`, `content` | `rrf_score`, `reranker_score`, `dense_rank`, `fts_rank` |
| `FinancialMetricEvidence(ContextEvidence)` | SQL-derived metric evidence | `metric_id`, `metric_code`, `metric_name`, `raw_value`, `normalized_value: Decimal`, `scale_multiplier: Decimal`, `currency`, `unit`, `period_type`, `validation_status` | `period_start`, `period_end`, `is_restated: bool = False` |
| `ContextBuildWarning` | Structured non-fatal diagnostic | `code: ContextWarningCode`, `message: str` | `affected_evidence_ids: list[str]`, `details: dict[str, Any]` |
| `ContextExclusionRecord` | Audit log for dropped items | `source_id`, `evidence_type`, `reason` (`BUDGET_EXCEEDED` \| `DUPLICATE` \| `INVALID_METADATA`), `token_count` | `company_name`, `fiscal_year` |
| `ContextMetadata` | Budget & scope summary | `total_evidence_tokens`, `evidence_budget_limit`, `included_count`, `excluded_count`, `companies_represented`, `fiscal_years_represented`, `currencies_represented`, `reporting_bases_represented`, `tokenizer_name` | `accounting_standards_represented`, `intent: QueryIntent` |
| `ContextBuildResult` | Final output to LLM layer | `status: ContextBuildStatus`, `original_query`, `formatted_context: str`, `metadata: ContextMetadata`, `evidence_items: list[NarrativeEvidence \| FinancialMetricEvidence]` | `exclusions: list[ContextExclusionRecord]`, `warnings: list[ContextBuildWarning]`, `build_latency_ms: float` |

---

## 2. Illustrative Serialized JSON Examples

> **Note:** All values below are clearly labelled illustrative placeholders (`EXAMPLE_*`) demonstrating schema structure only — no real financial figures are asserted.

### Example 1: Single-Company Revenue Question
```json
{
  "status": "READY",
  "original_query": "What was Company A consolidated revenue in FY2025?",
  "formatted_context": "<evidence id=\"EVID-M001\" type=\"SQL_METRIC\" ticker=\"EXA\" fy=\"FY2025\" basis=\"CONSOLIDATED\" currency=\"USD\">...</evidence>",
  "metadata": {
    "total_evidence_tokens": 184,
    "evidence_budget_limit": 4500,
    "included_count": 2,
    "excluded_count": 0,
    "companies_represented": ["EXA"],
    "fiscal_years_represented": ["FY2025"],
    "currencies_represented": ["USD"],
    "reporting_bases_represented": ["CONSOLIDATED"],
    "tokenizer_name": "cl100k_base"
  },
  "evidence_items": [
    {
      "evidence_id": "EVID-M001",
      "evidence_type": "SQL_METRIC",
      "scope": {
        "company_name": "Example Corp A",
        "ticker_symbol": "EXA",
        "fiscal_year": "FY2025",
        "reporting_basis": "CONSOLIDATED",
        "reporting_currency": "USD",
        "accounting_standard": "U.S. GAAP"
      },
      "citation": {
        "document_id": "exa-10k-fy2025",
        "citation_reference_type": "SECTION_AND_HTML_ANCHOR",
        "html_anchor": "example-income-statement",
        "sec_accession_number": "0000000000-25-000001",
        "source_fact_identifier": "ixbrl-example-rev-2025",
        "metric_id": 1001
      },
      "priority_rank": 1,
      "token_count": 62,
      "was_truncated": false,
      "metric_id": 1001,
      "metric_code": "revenue",
      "metric_name": "Total Revenue",
      "raw_value": "EXAMPLE_100,000",
      "normalized_value": "100000000000.000000",
      "scale_multiplier": "1000000.000000",
      "currency": "USD",
      "unit": "USD",
      "period_type": "DURATION",
      "validation_status": "VERIFIED"
    }
  ],
  "exclusions": [],
  "warnings": []
}
```

### Example 2: Two-Company Comparison
```json
{
  "status": "READY",
  "original_query": "Compare FY2025 revenue between Example Corp A and Example Corp B.",
  "metadata": {
    "total_evidence_tokens": 310,
    "evidence_budget_limit": 4500,
    "included_count": 2,
    "excluded_count": 0,
    "companies_represented": ["EXA", "EXB"],
    "fiscal_years_represented": ["FY2025"],
    "currencies_represented": ["USD", "INR"],
    "reporting_bases_represented": ["CONSOLIDATED"],
    "tokenizer_name": "cl100k_base"
  },
  "evidence_items": [
    {
      "evidence_id": "EVID-M001",
      "evidence_type": "SQL_METRIC",
      "scope": { "company_name": "Example Corp A", "ticker_symbol": "EXA", "fiscal_year": "FY2025", "reporting_basis": "CONSOLIDATED", "reporting_currency": "USD", "accounting_standard": "U.S. GAAP" },
      "citation": { "document_id": "exa-10k-fy2025", "citation_reference_type": "SECTION_AND_HTML_ANCHOR", "html_anchor": "example-rev", "metric_id": 1001 },
      "priority_rank": 1, "token_count": 62, "metric_id": 1001, "metric_code": "revenue", "metric_name": "Total Revenue", "raw_value": "EXAMPLE_USD_REV", "normalized_value": "100000.000000", "scale_multiplier": "1.000000", "currency": "USD", "unit": "USD", "period_type": "DURATION", "validation_status": "VERIFIED"
    },
    {
      "evidence_id": "EVID-M002",
      "evidence_type": "SQL_METRIC",
      "scope": { "company_name": "Example Corp B", "ticker_symbol": "EXB", "fiscal_year": "FY2025", "reporting_basis": "CONSOLIDATED", "reporting_currency": "INR", "accounting_standard": "Ind AS" },
      "citation": { "document_id": "exb-ar-fy2025", "citation_reference_type": "PAGE_NUMBER", "page_number": 120, "source_table_id": "exb-ar-fy2025_p0120_t000", "metric_id": 2001 },
      "priority_rank": 2, "token_count": 64, "metric_id": 2001, "metric_code": "revenue", "metric_name": "Revenue from Operations", "raw_value": "EXAMPLE_INR_REV", "normalized_value": "200000.000000", "scale_multiplier": "1.000000", "currency": "INR", "unit": "INR", "period_type": "DURATION", "validation_status": "VERIFIED"
    }
  ],
  "warnings": [
    { "code": "CURRENCY_MISMATCH", "message": "Evidence spans multiple currencies (USD, INR); do not sum or compare without conversion.", "affected_evidence_ids": ["EVID-M001", "EVID-M002"] },
    { "code": "ACCOUNTING_STANDARD_MISMATCH", "message": "Evidence spans U.S. GAAP and Ind AS.", "affected_evidence_ids": ["EVID-M001", "EVID-M002"] }
  ]
}
```

### Example 3: Multi-Year Financial Trend
```json
{
  "status": "READY",
  "original_query": "Show Example Corp A net income from FY2024 to FY2026.",
  "metadata": {
    "total_evidence_tokens": 195,
    "evidence_budget_limit": 4500,
    "included_count": 3,
    "excluded_count": 0,
    "companies_represented": ["EXA"],
    "fiscal_years_represented": ["FY2024", "FY2025", "FY2026"],
    "currencies_represented": ["USD"],
    "reporting_bases_represented": ["CONSOLIDATED"],
    "tokenizer_name": "cl100k_base"
  },
  "evidence_items": [
    { "evidence_id": "EVID-M001", "evidence_type": "SQL_METRIC", "scope": { "company_name": "Example Corp A", "ticker_symbol": "EXA", "fiscal_year": "FY2024", "reporting_basis": "CONSOLIDATED", "reporting_currency": "USD" }, "citation": { "document_id": "exa-10k-fy2024", "citation_reference_type": "SECTION_AND_HTML_ANCHOR", "metric_id": 1010 }, "priority_rank": 1, "token_count": 65, "metric_id": 1010, "metric_code": "net_income", "metric_name": "Net Income", "raw_value": "EXAMPLE_2024", "normalized_value": "100.000000", "scale_multiplier": "1.000000", "currency": "USD", "unit": "USD", "period_type": "DURATION", "validation_status": "VERIFIED" },
    { "evidence_id": "EVID-M002", "evidence_type": "SQL_METRIC", "scope": { "company_name": "Example Corp A", "ticker_symbol": "EXA", "fiscal_year": "FY2025", "reporting_basis": "CONSOLIDATED", "reporting_currency": "USD" }, "citation": { "document_id": "exa-10k-fy2025", "citation_reference_type": "SECTION_AND_HTML_ANCHOR", "metric_id": 1011 }, "priority_rank": 2, "token_count": 65, "metric_id": 1011, "metric_code": "net_income", "metric_name": "Net Income", "raw_value": "EXAMPLE_2025", "normalized_value": "110.000000", "scale_multiplier": "1.000000", "currency": "USD", "unit": "USD", "period_type": "DURATION", "validation_status": "VERIFIED" },
    { "evidence_id": "EVID-M003", "evidence_type": "SQL_METRIC", "scope": { "company_name": "Example Corp A", "ticker_symbol": "EXA", "fiscal_year": "FY2026", "reporting_basis": "CONSOLIDATED", "reporting_currency": "USD" }, "citation": { "document_id": "exa-10k-fy2026", "citation_reference_type": "SECTION_AND_HTML_ANCHOR", "metric_id": 1012 }, "priority_rank": 3, "token_count": 65, "metric_id": 1012, "metric_code": "net_income", "metric_name": "Net Income", "raw_value": "EXAMPLE_2026", "normalized_value": "120.000000", "scale_multiplier": "1.000000", "currency": "USD", "unit": "USD", "period_type": "DURATION", "validation_status": "VERIFIED" }
  ],
  "warnings": []
}
```

### Example 4: Narrative Accounting-Policy Question
```json
{
  "status": "READY",
  "original_query": "How does Example Corp A recognize revenue?",
  "metadata": {
    "total_evidence_tokens": 340,
    "evidence_budget_limit": 4500,
    "included_count": 1,
    "excluded_count": 0,
    "companies_represented": ["EXA"],
    "fiscal_years_represented": ["FY2025"],
    "currencies_represented": ["USD"],
    "reporting_bases_represented": ["CONSOLIDATED"],
    "tokenizer_name": "cl100k_base"
  },
  "evidence_items": [
    {
      "evidence_id": "EVID-C001",
      "evidence_type": "NARRATIVE_CHUNK",
      "scope": { "company_name": "Example Corp A", "ticker_symbol": "EXA", "fiscal_year": "FY2025", "reporting_basis": "CONSOLIDATED", "reporting_currency": "USD" },
      "citation": { "document_id": "exa-10k-fy2025", "citation_reference_type": "SECTION_AND_HTML_ANCHOR", "html_anchor": "note-2-revenue-policy", "sec_accession_number": "0000000000-25-000001" },
      "priority_rank": 1,
      "token_count": 340,
      "was_truncated": false,
      "chunk_id": "exa-10k-fy2025_note_0001",
      "chunk_type": "accounting_note",
      "section_title": "Note 2 – Revenue Recognition",
      "content": "EXAMPLE_TEXT: Revenue is recognized when control of promised goods or services transfers to customers.",
      "rrf_score": 0.0812
    }
  ],
  "warnings": []
}
```
