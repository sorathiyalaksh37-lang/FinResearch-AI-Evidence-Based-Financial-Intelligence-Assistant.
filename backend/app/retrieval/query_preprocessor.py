"""Deterministic query preprocessing, entity/year/metric extraction & validation (Phase 5, Step 5.3)."""

from __future__ import annotations

import re
from enum import Enum

from pydantic import BaseModel, Field

from backend.app.core.config import get_settings
from backend.app.retrieval.metadata_filter import ALLOWED_FISCAL_YEARS, SharedMetadataFilter
from backend.app.retrieval.metric_aliases import extract_financial_metrics

COMPANY_REGISTRY: dict[str, dict[str, object]] = {
    "AAPL": {
        "company_name": "Apple Inc.",
        "aliases": ("apple inc.", "apple inc", "apple", "aapl"),
        "default_currency": "USD",
        "accounting_standard": "U.S. GAAP",
        "fiscal_year_rule": "Ends last Saturday of September",
    },
    "MSFT": {
        "company_name": "Microsoft Corporation",
        "aliases": ("microsoft corporation", "microsoft corp", "microsoft", "msft"),
        "default_currency": "USD",
        "accounting_standard": "U.S. GAAP",
        "fiscal_year_rule": "July 1 to June 30",
    },
    "RELIANCE": {
        "company_name": "Reliance Industries Limited",
        "aliases": ("reliance industries limited", "reliance industries ltd", "reliance industries", "reliance", "ril"),
        "default_currency": "INR",
        "accounting_standard": "Ind AS",
        "fiscal_year_rule": "April 1 to March 31",
    },
    "TCS": {
        "company_name": "Tata Consultancy Services Limited",
        "aliases": ("tata consultancy services limited", "tata consultancy services", "tcs"),
        "default_currency": "INR",
        "accounting_standard": "Ind AS",
        "fiscal_year_rule": "April 1 to March 31",
    },
}

UNSUPPORTED_COMPANY_NAMES = (
    "alphabet", "google", "amazon", "amzn", "meta", "facebook",
    "nvidia", "nvda", "tesla", "tsla", "infosys", "infy", "wipro", "hcl",
)

PRONOUN_AMBIGUITY_RE = re.compile(r"\b(its|their|the company's|this company's)\b", re.IGNORECASE)
COMPARISON_CUE_RE = re.compile(r"\b(compare|comparison|versus|vs\.?|between|across|difference)\b", re.IGNORECASE)
RISK_CUE_RE = re.compile(r"\b(risk|risks|risk factors|uncertainty|uncertainties|threat|supply chain)\b", re.IGNORECASE)
POLICY_CUE_RE = re.compile(r"\b(accounting policy|accounting policies|recognize|recognition|valuation|depreciation|amortization)\b", re.IGNORECASE)
STATEMENT_CUE_RE = re.compile(r"\b(balance sheet|income statement|statement of operations|profit and loss|cash flow statement|cash flows|statement of cash flows)\b", re.IGNORECASE)

FY_RANGE_RE = re.compile(
    r"\b(?:from\s+)?(?:fy|fiscal\s+year|financial\s+year)\s*(20\d{2})\s*(?:to|through|-|–)\s*(?:fy|fiscal\s+year|financial\s+year)?\s*(20\d{2})\b",
    re.IGNORECASE,
)
FY_EXPLICIT_RE = re.compile(
    r"\b(?:fy|fiscal\s+year|financial\s+year)\s*(20\d{2})\b",
    re.IGNORECASE,
)
FY_PLURAL_RE = re.compile(
    r"\b(?:fiscal\s+years|financial\s+years|fys)\s+((?:20\d{2}(?:\s*(?:,|and|&)\s*)?)+)",
    re.IGNORECASE,
)
FY_TWODIGIT_RE = re.compile(r"\bfy\s*['’]?(\d{2})\b(?!\d)", re.IGNORECASE)


class QueryIntent(str, Enum):
    METRIC_LOOKUP = "METRIC_LOOKUP"
    YEAR_COMPARISON = "YEAR_COMPARISON"
    COMPANY_COMPARISON = "COMPANY_COMPARISON"
    MULTI_COMPANY_MULTI_YEAR_COMPARISON = "MULTI_COMPANY_MULTI_YEAR_COMPARISON"
    NARRATIVE_RESEARCH = "NARRATIVE_RESEARCH"
    ACCOUNTING_POLICY = "ACCOUNTING_POLICY"
    FINANCIAL_STATEMENT_LOOKUP = "FINANCIAL_STATEMENT_LOOKUP"
    RISK_DISCLOSURE = "RISK_DISCLOSURE"
    GENERAL_DOCUMENT_SEARCH = "GENERAL_DOCUMENT_SEARCH"
    AMBIGUOUS_QUERY = "AMBIGUOUS_QUERY"


class PreprocessedQuery(BaseModel):
    """Structured output from deterministic query preprocessing."""

    original_query: str
    normalized_query: str
    fts_query: str
    extracted_companies: list[str] = Field(default_factory=list)
    extracted_tickers: list[str] = Field(default_factory=list)
    unresolved_companies: list[str] = Field(default_factory=list)
    fiscal_years: list[str] = Field(default_factory=list)
    unsupported_years: list[str] = Field(default_factory=list)
    financial_metrics: list[str] = Field(default_factory=list)
    metric_aliases: list[str] = Field(default_factory=list)
    reporting_basis: str | None = None
    currency: str | None = None
    accounting_standard: str | None = None
    query_intent: QueryIntent = QueryIntent.GENERAL_DOCUMENT_SEARCH
    comparison_requested: bool = False
    ambiguity_flags: list[str] = Field(default_factory=list)
    validation_errors: list[str] = Field(default_factory=list)
    is_valid: bool = True
    metadata_filters: SharedMetadataFilter = Field(default_factory=SharedMetadataFilter)


def _extract_companies(text: str) -> tuple[list[str], list[str], list[str]]:
    lowered = text.lower()
    tickers: list[str] = []
    names: list[str] = []
    for ticker, info in COMPANY_REGISTRY.items():
        aliases = sorted(info["aliases"], key=len, reverse=True)  # type: ignore[arg-type]
        for alias in aliases:
            pat = re.compile(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])")
            if pat.search(lowered):
                tickers.append(ticker)
                names.append(str(info["company_name"]))
                break

    unresolved: list[str] = []
    for unk in UNSUPPORTED_COMPANY_NAMES:
        pat = re.compile(r"(?<![a-z0-9])" + re.escape(unk) + r"(?![a-z0-9])")
        if pat.search(lowered):
            unresolved.append(unk.title())
    return names, tickers, unresolved


def _extract_fiscal_years(text: str) -> tuple[list[str], list[str], list[str]]:
    raw_years: list[str] = []
    ambiguities: list[str] = []

    for m in FY_RANGE_RE.finditer(text):
        y1, y2 = int(m.group(1)), int(m.group(2))
        if y1 <= y2 and (y2 - y1) <= 10:
            for y in range(y1, y2 + 1):
                raw_years.append(f"FY{y}")
        else:
            ambiguities.append(f"Invalid fiscal-year range FY{y1}-FY{y2}")

    for m in FY_PLURAL_RE.finditer(text):
        for y in re.findall(r"20\d{2}", m.group(1)):
            raw_years.append(f"FY{y}")

    for m in FY_EXPLICIT_RE.finditer(text):
        raw_years.append(f"FY{m.group(1)}")

    for m in FY_TWODIGIT_RE.finditer(text):
        ambiguities.append(f"Ambiguous two-digit fiscal year 'FY{m.group(1)}' (use 4-digit FY20XX)")

    # Detect duplicate explicit years (e.g., "Compare FY2024 and FY2024")
    if len(raw_years) > len(set(raw_years)):
        ambiguities.append("Duplicate fiscal year specified in query; normalized to unique years")

    valid_years: list[str] = []
    unsupported: list[str] = []
    for fy in sorted(set(raw_years)):
        if fy in ALLOWED_FISCAL_YEARS:
            valid_years.append(fy)
        else:
            unsupported.append(fy)

    return valid_years, unsupported, ambiguities


def _extract_reporting_basis(text: str) -> tuple[str | None, list[str]]:
    lowered = text.lower()
    has_cons = bool(re.search(r"\bconsolidated\b", lowered))
    has_stnd = bool(re.search(r"\bstandalone\b", lowered))
    has_gen = bool(re.search(r"\bgeneral\b", lowered))

    if has_cons and has_stnd:
        if re.search(r"\b(one figure|single figure|combined|merge)\b", lowered):
            return None, ["Cannot merge CONSOLIDATED and STANDALONE figures into a single value"]
        return None, ["Both CONSOLIDATED and STANDALONE specified; clarify or query separately"]
    if has_cons:
        return "CONSOLIDATED", []
    if has_stnd:
        return "STANDALONE", []
    if has_gen:
        return "GENERAL", []
    return None, []


def _extract_currency_and_standard(text: str) -> tuple[str | None, str | None, list[str]]:
    lowered = text.lower()
    ambiguities: list[str] = []

    has_usd = bool(re.search(r"\b(usd|us dollars|u\.s\. dollars|american dollars)\b", lowered))
    has_inr = bool(re.search(r"\b(inr|indian rupees|rupees)\b", lowered))
    if not has_usd and re.search(r"\bdollars\b", lowered):
        has_usd = True
    if not has_usd and not has_inr and "$" in text:
        ambiguities.append("Ambiguous '$' symbol; specify USD if currency filtering is required")

    currency: str | None = None
    if has_usd and has_inr:
        ambiguities.append("Conflicting currency constraints (USD and INR) in single filter")
    elif has_usd:
        currency = "USD"
    elif has_inr:
        currency = "INR"

    has_gaap = bool(re.search(r"\b(us gaap|u\.s\. gaap)\b", lowered))
    has_indas = bool(re.search(r"\b(ind as|indian accounting standards?)\b", lowered))
    standard: str | None = None
    if has_gaap and has_indas:
        ambiguities.append("Conflicting accounting standards (U.S. GAAP and Ind AS)")
    elif has_gaap:
        standard = "U.S. GAAP"
    elif has_indas:
        standard = "Ind AS"

    return currency, standard, ambiguities


_FTS_FRAMING_STOPWORDS = {
    "what", "was", "were", "is", "are", "show", "tell", "me", "explain", "describe",
    "compare", "comparison", "versus", "vs", "between", "across", "give", "list",
    "find", "major", "disclosures", "disclosure", "in", "of", "for", "the", "a", "an",
    "and", "or", "to", "from", "about", "how", "does", "do", "did", "with", "its",
}


def _build_fts_query(normalized: str, *, tickers: list[str], fiscal_years: list[str]) -> str:
    """Build a focused FTS keyword query without conversational framing or redundant filter ANDs."""
    text = re.sub(r"'s\b", "", normalized, flags=re.IGNORECASE)
    if tickers:
        for t in tickers:
            for alias in COMPANY_REGISTRY[t]["aliases"]:  # type: ignore[attr-defined]
                text = re.sub(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])", " ", text, flags=re.IGNORECASE)
    if fiscal_years:
        text = FY_EXPLICIT_RE.sub(" ", text)
    tokens = [
        tok for tok in re.findall(r"[A-Za-z0-9_.\-]+", text)
        if tok.lower() not in _FTS_FRAMING_STOPWORDS
    ]
    if tokens:
        return " ".join(tokens)
    return normalized


def preprocess_query(query_text: str) -> PreprocessedQuery:
    """Parse and validate a natural-language financial research query."""
    original = query_text if isinstance(query_text, str) else ""
    max_len = get_settings().fts_max_query_length
    normalized = re.sub(r"\s+", " ", original).strip()

    if not normalized:
        return PreprocessedQuery(
            original_query=original,
            normalized_query="",
            fts_query="",
            query_intent=QueryIntent.AMBIGUOUS_QUERY,
            ambiguity_flags=["Empty query"],
            validation_errors=["Query must not be empty"],
            is_valid=False,
        )
    if len(normalized) > max_len:
        return PreprocessedQuery(
            original_query=original,
            normalized_query=normalized[:max_len],
            fts_query="",
            query_intent=QueryIntent.AMBIGUOUS_QUERY,
            validation_errors=[f"Query exceeds maximum length of {max_len} characters"],
            is_valid=False,
        )

    companies, tickers, unresolved_companies = _extract_companies(normalized)
    fiscal_years, unsupported_years, fy_amb = _extract_fiscal_years(normalized)
    metric_matches = extract_financial_metrics(normalized)
    metrics = [m.canonical_metric for m in metric_matches]
    aliases = [m.matched_alias for m in metric_matches]
    basis, basis_errs = _extract_reporting_basis(normalized)
    currency, standard, cur_amb = _extract_currency_and_standard(normalized)

    ambiguities: list[str] = [*fy_amb, *cur_amb]
    errors: list[str] = [*basis_errs]

    if unresolved_companies:
        errors.append(f"Unsupported company requested: {', '.join(unresolved_companies)}")
    if unsupported_years:
        errors.append(f"Unsupported fiscal year requested: {', '.join(unsupported_years)}")

    # Unresolved pronoun / missing context check
    if not tickers and PRONOUN_AMBIGUITY_RE.search(normalized):
        ambiguities.append("Unresolved company reference (pronoun without antecedent company)")

    # Cross-company currency / accounting-standard conflict check
    if currency and tickers:
        expected_currencies = {str(COMPANY_REGISTRY[t]["default_currency"]) for t in tickers}
        if currency not in expected_currencies:
            errors.append(
                f"Currency '{currency}' is incompatible with extracted companies {tickers} ({sorted(expected_currencies)})"
            )
        elif len(expected_currencies) > 1:
            errors.append(
                f"Currency filter '{currency}' conflicts with multi-currency companies {tickers}"
            )
    if standard and tickers:
        expected_stds = {str(COMPANY_REGISTRY[t]["accounting_standard"]) for t in tickers}
        if standard not in expected_stds or len(expected_stds) > 1:
            errors.append(
                f"Accounting standard '{standard}' conflicts with extracted companies {tickers}"
            )

    comparison_cue = bool(COMPARISON_CUE_RE.search(normalized))
    multi_co = len(tickers) > 1
    multi_yr = len(fiscal_years) > 1
    comparison_requested = comparison_cue or multi_co or multi_yr

    # Intent classification
    if not tickers and PRONOUN_AMBIGUITY_RE.search(normalized):
        intent = QueryIntent.AMBIGUOUS_QUERY
    elif errors:
        intent = QueryIntent.AMBIGUOUS_QUERY
    elif multi_co and multi_yr:
        intent = QueryIntent.MULTI_COMPANY_MULTI_YEAR_COMPARISON
    elif multi_co:
        intent = QueryIntent.COMPANY_COMPARISON
    elif multi_yr or (comparison_cue and len(fiscal_years) == 1 and "Duplicate" in " ".join(ambiguities)):
        intent = QueryIntent.YEAR_COMPARISON
    elif RISK_CUE_RE.search(normalized):
        intent = QueryIntent.RISK_DISCLOSURE
    elif POLICY_CUE_RE.search(normalized):
        intent = QueryIntent.ACCOUNTING_POLICY
    elif STATEMENT_CUE_RE.search(normalized):
        intent = QueryIntent.FINANCIAL_STATEMENT_LOOKUP
    elif metrics:
        intent = QueryIntent.METRIC_LOOKUP
    elif tickers or fiscal_years:
        intent = QueryIntent.NARRATIVE_RESEARCH
    else:
        intent = QueryIntent.GENERAL_DOCUMENT_SEARCH

    is_valid = len(errors) == 0
    shared_filter = SharedMetadataFilter(
        ticker_symbols=tickers if is_valid else [],
        fiscal_years=fiscal_years if is_valid else [],
        reporting_currencies=[currency] if (is_valid and currency) else [],
        accounting_standards=[standard] if (is_valid and standard) else [],
        reporting_bases=[basis] if (is_valid and basis) else [],
    )
    fts_query = _build_fts_query(
        normalized,
        tickers=tickers if is_valid else [],
        fiscal_years=fiscal_years if is_valid else [],
    )

    return PreprocessedQuery(
        original_query=original,
        normalized_query=normalized,
        fts_query=fts_query,
        extracted_companies=companies,
        extracted_tickers=tickers,
        unresolved_companies=unresolved_companies,
        fiscal_years=fiscal_years,
        unsupported_years=unsupported_years,
        financial_metrics=metrics,
        metric_aliases=aliases,
        reporting_basis=basis,
        currency=currency,
        accounting_standard=standard,
        query_intent=intent,
        comparison_requested=comparison_requested,
        ambiguity_flags=ambiguities,
        validation_errors=errors,
        is_valid=is_valid,
        metadata_filters=shared_filter,
    )
