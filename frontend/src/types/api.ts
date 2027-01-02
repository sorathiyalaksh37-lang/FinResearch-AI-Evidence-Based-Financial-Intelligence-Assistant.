export interface APIErrorResponse {
  error_code: string;
  message: string;
  details: Record<string, unknown> | null;
}

export interface NormalizedAPIError {
  status: number | null;
  code: string;
  message: string;
  isNetworkError: boolean;
}

export interface HealthDependencyStatus {
  status: string;
  details: Record<string, unknown>;
}

export interface HealthResponse {
  status: string;
  application: string;
  version: string;
  environment: string;
  database: HealthDependencyStatus;
  ollama: HealthDependencyStatus;
}

export interface CompanySummary {
  ticker: string;
  company_name: string;
  default_currency: string;
  accounting_standard: string;
  fiscal_year_rule: string;
  aliases: string[];
}

export interface CompanyListResponse {
  count: number;
  companies: CompanySummary[];
}

export interface FinancialMetricRecord {
  metric_id: number;
  document_id: string;
  ticker_symbol: string;
  company_name: string;
  metric_code: string;
  metric_name: string;
  source_concept: string;
  raw_value: string;
  normalized_value: string | number;
  currency: string;
  unit: string;
  scale_multiplier: string | number;
  fiscal_year: string;
  period_start: string | null;
  period_end: string | null;
  period_type: string;
  reporting_basis: string;
  accounting_standard: string;
  source_format: string;
  source_table_id: string | null;
  source_page_number: number | null;
  source_html_anchor: string | null;
  accession_number: string | null;
  source_fact_identifier: string | null;
  validation_status: string;
  is_restated: boolean;
}

export interface FinancialMetricRetrievalResponse {
  status: string;
  original_query: string | null;
  applied_reporting_basis_policy: string;
  warnings: string[];
  conflicts: string[];
  record_count: number;
  query_latency_ms: number;
  records: FinancialMetricRecord[];
}

export type AnswerGenerationStatus = "SUCCESS" | "INSUFFICIENT_EVIDENCE" | "FAILED";
export type ResearchOutcomeCategory =
  | "GROUNDED_ANSWER"
  | "PARTIALLY_VERIFIED_ANSWER"
  | "INSUFFICIENT_EVIDENCE"
  | "SAFETY_REJECTED";

export type AnswerConfidence = "high" | "medium" | "low" | "insufficient_evidence";
export type CitationVerificationStatus =
  | "VERIFIED"
  | "PARTIALLY_VERIFIED"
  | "UNVERIFIED"
  | "CONFLICT"
  | "INVALID_REFERENCE"
  | "SCOPE_MISMATCH";

export interface EvidenceReferenceItem {
  evidence_id: string;
  claim_summary: string;
  is_verified: boolean;
}

export interface CalculationStep {
  label: string;
  formula: string;
  result_value: string;
  unit: string;
  input_evidence_ids: string[];
}

export interface StructuredFinancialAnswer {
  answer_text: string;
  key_findings: string[];
  evidence_references: EvidenceReferenceItem[];
  calculations: CalculationStep[];
  limitations: string[];
  warnings: string[];
  confidence: AnswerConfidence;
}

export interface VerifiedCitation {
  evidence_id: string;
  evidence_type: "NARRATIVE_CHUNK" | "SQL_METRIC";
  document_id: string;
  citation_reference_type: string;
  ticker_symbol: string;
  company_name: string;
  fiscal_year: string;
  reporting_period: string | null;
  currency: string | null;
  accounting_standard: string | null;
  reporting_basis: string;
  page_number: number | null;
  page_numbers: number[];
  table_id: string | null;
  sec_accession_number: string | null;
  html_anchor: string | null;
  source_fact_identifier: string | null;
  metric_id: number | null;
  metric_name: string | null;
  chunk_id: string | null;
  status: CitationVerificationStatus;
  verification_reason: string | null;
  scope_warnings: string[];
}

export interface UnverifiedCitation {
  evidence_id: string;
  claim_summary: string | null;
  status: CitationVerificationStatus;
  reason: string;
}

export interface CitationVerificationResult {
  overall_status: CitationVerificationStatus;
  total_references: number;
  verified_count: number;
  unverified_count: number;
  verified_citations: VerifiedCitation[];
  unverified_citations: UnverifiedCitation[];
  uncited_material_claims: string[];
}

export interface EvidenceSufficiencyResult {
  is_sufficient: boolean;
  decision: string;
  confidence: AnswerConfidence;
  evidence_ids_considered: string[];
  missing_requirements: string[];
  scope_mismatches: string[];
  conflicts: string[];
  warnings: string[];
  explanation: string;
}

export interface LLMUsage {
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
}

export interface ContextMetadata {
  total_evidence_tokens: number;
  evidence_budget_limit: number;
  included_count: number;
  excluded_count: number;
  sql_metric_count: number;
  narrative_chunk_count: number;
  companies_represented: string[];
  fiscal_years_represented: string[];
  currencies_represented: string[];
  reporting_bases_represented: string[];
  accounting_standards_represented: string[];
  tokenizer_name: string;
}

export interface ResearchQueryAPIRequest {
  question: string;
  company_tickers?: string[];
  fiscal_years?: string[];
  reporting_basis?: "CONSOLIDATED" | "STANDALONE" | null;
  include_calculations?: boolean;
  enable_rerank?: boolean;
  trace_id?: string | null;
}

export interface ResearchQueryAPIResponse {
  original_question: string;
  status: AnswerGenerationStatus;
  outcome_category: ResearchOutcomeCategory;
  prompt_name: string | null;
  prompt_version: string | null;
  provider: string | null;
  model: string | null;
  answer: StructuredFinancialAnswer | null;
  citation_verification: CitationVerificationResult | null;
  sufficiency: EvidenceSufficiencyResult | null;
  context_metadata: ContextMetadata | null;
  llm_usage: LLMUsage | null;
  total_latency_ms: number;
  llm_latency_ms: number | null;
  warnings: string[];
  insufficient_evidence_reason: string | null;
}
