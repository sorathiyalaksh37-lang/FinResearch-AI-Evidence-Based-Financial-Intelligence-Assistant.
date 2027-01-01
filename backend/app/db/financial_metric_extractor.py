"""Deterministic iXBRL & PDF structured financial metric extractor (Phase 5, Step 5.6)."""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from psycopg2.extras import Json, execute_values

from backend.app.db.session import managed_connection, transaction
from backend.app.retrieval.financial_metric_registry import (
    CanonicalMetricSpec,
    map_ixbrl_concept,
    map_pdf_row_label,
)

DEFAULT_NORMALIZED_DIR = "data/processed/normalized"
SUPPORTED_FISCAL_YEARS = {"FY2024", "FY2025", "FY2026"}


def _record_hash(parts: tuple[Any, ...]) -> str:
    payload = "|".join(str(p or "") for p in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _infer_fiscal_year_from_end(ticker: str, period_end_str: str | None) -> str | None:
    """Map an actual period_end/instant_date to company fiscal year (e.g. FY2024..FY2026)."""
    if not period_end_str:
        return None
    try:
        d = date.fromisoformat(period_end_str)
    except ValueError:
        return None

    if ticker == "AAPL":
        # Apple FY ends last Saturday of September (Sept 2024 -> FY2024)
        fy_year = d.year if d.month <= 10 else d.year + 1
        fy = f"FY{fy_year}"
        return fy if fy in SUPPORTED_FISCAL_YEARS else None
    if ticker == "MSFT":
        # Microsoft FY runs July 1 - June 30 (June 30, 2025 -> FY2025)
        fy_year = d.year if d.month <= 6 else d.year + 1
        fy = f"FY{fy_year}"
        return fy if fy in SUPPORTED_FISCAL_YEARS else None
    if ticker in ("RELIANCE", "TCS"):
        # India FY runs April 1 - March 31 (March 31, 2025 -> FY2025)
        fy_year = d.year if d.month <= 3 else d.year + 1
        fy = f"FY{fy_year}"
        return fy if fy in SUPPORTED_FISCAL_YEARS else None
    return None


def _is_full_fiscal_duration(start_str: str | None, end_str: str | None) -> bool:
    if not start_str or not end_str:
        return False
    try:
        d1 = date.fromisoformat(start_str)
        d2 = date.fromisoformat(end_str)
    except ValueError:
        return False
    days = (d2 - d1).days
    return 350 <= days <= 380


def _parse_decimal(val: Any) -> Decimal | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        s = str(val).strip().replace(",", "")
        if not s or s in ("-", "—", "NA", "N/A"):
            return None
        d = Decimal(s)
        if not d.is_finite():
            return None
        return d
    except (InvalidOperation, ValueError):
        return None


def _resolve_ixbrl_unit(unit_measure: str | None, expected_unit_type: str) -> tuple[str, str, Decimal] | None:
    if not unit_measure:
        return None
    u = unit_measure.strip()
    if expected_unit_type == "per_share":
        if "USD" in u and "shares" in u:
            return ("USD", "USD per share", Decimal("1"))
        return None
    if expected_unit_type == "monetary":
        if u == "iso4217:USD":
            return ("USD", "USD", Decimal("1"))
        if u == "iso4217:INR":
            return ("INR", "INR", Decimal("1"))
    return None


def extract_ixbrl_metrics(doc: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """Extract verified non-dimensional iXBRL metrics from a normalized SEC 10-K JSON."""
    meta = doc["metadata"]
    doc_id = doc["document_id"]
    ticker = doc["ticker_symbol"]
    company = doc["company_name"]
    filing_fy = doc["fiscal_year"]
    std = meta["accounting_standard"]
    accession = meta.get("sec_accession_number")

    extracted: list[dict[str, Any]] = []
    rejected = 0
    dedup_keys: set[tuple[Any, ...]] = set()

    for fact in doc.get("ixbrl_facts", []):
        spec = map_ixbrl_concept(fact.get("concept_name", ""))
        if spec is None:
            continue
        # Reject dimensional/segment facts from headline consolidated totals
        if fact.get("dimensions"):
            rejected += 1
            continue
        if fact.get("is_nil"):
            rejected += 1
            continue
        if fact.get("period_type") != spec.required_period_type:
            rejected += 1
            continue

        p_start = fact.get("period_start")
        p_end = fact.get("period_end")
        inst = fact.get("instant_date")
        eff_end = inst if spec.required_period_type == "instant" else p_end

        if spec.required_period_type == "duration" and not _is_full_fiscal_duration(p_start, p_end):
            rejected += 1
            continue

        fy = _infer_fiscal_year_from_end(ticker, eff_end)
        if fy is None:
            rejected += 1
            continue

        unit_info = _resolve_ixbrl_unit(fact.get("unit_measure"), spec.expected_unit_type)
        if unit_info is None:
            rejected += 1
            continue
        currency, unit_label, _ = unit_info

        num_val = _parse_decimal(fact.get("numeric_value"))
        if num_val is None:
            rejected += 1
            continue

        scale_exp = fact.get("scale")
        scale_mult = Decimal(10) ** int(scale_exp) if scale_exp is not None else Decimal("1")

        dedup_key = (doc_id, spec.metric_code, fy, p_start, eff_end, num_val)
        if dedup_key in dedup_keys:
            continue
        dedup_keys.add(dedup_key)

        src_ref = fact.get("source_reference") or {}
        anchor = src_ref.get("html_anchor") or f"#{fact['fact_id']}"
        rec_hash = _record_hash((
            doc_id, spec.metric_code, fact["concept_name"], fy, p_start, eff_end, "CONSOLIDATED", fact["fact_id"]
        ))

        extracted.append({
            "source_record_hash": rec_hash,
            "document_id": doc_id,
            "ticker_symbol": ticker,
            "company_name": company,
            "metric_code": spec.metric_code,
            "metric_name": spec.display_name,
            "source_concept": fact["concept_name"],
            "raw_value": str(fact.get("raw_value", "")),
            "normalized_value": num_val,
            "currency": currency,
            "unit": unit_label,
            "scale_multiplier": scale_mult,
            "fiscal_year": fy,
            "period_start": p_start,
            "period_end": eff_end,
            "period_type": spec.required_period_type,
            "reporting_basis": "CONSOLIDATED",
            "accounting_standard": std,
            "context_ref": fact.get("context_ref"),
            "unit_ref": fact.get("unit_ref"),
            "source_format": "HTML_IXBRL",
            "source_table_id": None,
            "source_page_number": None,
            "source_html_anchor": anchor,
            "accession_number": accession,
            "source_fact_identifier": fact["fact_id"],
            "extraction_method": "ixbrl_structured_fact",
            "extraction_status": "EXTRACTED",
            "validation_status": "VERIFIED",
            "is_nil": False,
            "is_restated": fy != filing_fy,
            "source_metadata": {
                "filing_fiscal_year": filing_fy,
                "scale_exponent": scale_exp,
                "unit_measure": fact.get("unit_measure"),
                "section_title": fact.get("section_title"),
            },
        })

    return extracted, rejected


def _parse_indian_fy_header(cell: str) -> str | None:
    m = re.search(r"\bFY\s*(20\d{2})\b", cell, re.IGNORECASE)
    if not m:
        return None
    fy = f"FY{m.group(1)}"
    return fy if fy in SUPPORTED_FISCAL_YEARS else None


def extract_pdf_summary_metrics(doc: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """Extract verified metrics from PDF tables with explicit basis, FY headers, and unit evidence."""
    meta = doc["metadata"]
    doc_id = doc["document_id"]
    ticker = doc["ticker_symbol"]
    company = doc["company_name"]
    filing_fy = doc["fiscal_year"]
    std = meta["accounting_standard"]
    currency = meta["reporting_currency"]

    extracted: list[dict[str, Any]] = []
    rejected = 0

    blocks = doc.get("content_blocks", [])
    page_texts: dict[int, str] = {}
    for b in blocks:
        if b.get("content_type") == "text_block":
            pg = (b.get("source_reference") or {}).get("page_number")
            if pg:
                page_texts[pg] = page_texts.get(pg, "") + " " + (b.get("text") or "")

    for b in blocks:
        if b.get("content_type") != "table":
            continue
        td = b.get("table_data") or {}
        headers = td.get("headers") or []
        rows = td.get("rows") or []
        pg = (b.get("source_reference") or {}).get("page_number")
        if not headers or len(rows) < 2 or not pg:
            continue

        # Detect dual Standalone / Consolidated summary table (e.g., TCS Board's Report Financial Results)
        hdr_flat = [h.strip().lower() for h in headers[0]]
        if "standalone" not in hdr_flat or "consolidated" not in hdr_flat:
            continue

        # Require explicit crore unit evidence on the same page
        if "crore" not in page_texts.get(pg, "").lower():
            rejected += 1
            continue

        sub_hdr = rows[0]
        if len(sub_hdr) != len(headers[0]):
            continue

        # Map each column index to (basis, fy)
        col_map: dict[int, tuple[str, str]] = {}
        current_basis: str | None = None
        for idx, top_cell in enumerate(headers[0]):
            tl = top_cell.strip().lower()
            if tl == "standalone":
                current_basis = "STANDALONE"
            elif tl == "consolidated":
                current_basis = "CONSOLIDATED"
            fy = _parse_indian_fy_header(sub_hdr[idx])
            if current_basis and fy:
                col_map[idx] = (current_basis, fy)

        if not col_map:
            continue

        for row in rows[1:]:
            if not row:
                continue
            spec = map_pdf_row_label(row[0])
            if spec is None:
                continue
            for col_idx, (basis, fy) in col_map.items():
                if col_idx >= len(row):
                    continue
                raw_cell = row[col_idx].strip()
                num_val = _parse_decimal(raw_cell)
                if num_val is None:
                    rejected += 1
                    continue
                fy_num = int(fy[2:])
                p_start = f"{fy_num - 1}-04-01"
                p_end = f"{fy_num}-03-31"
                rec_hash = _record_hash((
                    doc_id, spec.metric_code, row[0].strip(), fy, p_start, p_end, basis, b["block_id"]
                ))
                extracted.append({
                    "source_record_hash": rec_hash,
                    "document_id": doc_id,
                    "ticker_symbol": ticker,
                    "company_name": company,
                    "metric_code": spec.metric_code,
                    "metric_name": spec.display_name,
                    "source_concept": row[0].strip(),
                    "raw_value": raw_cell,
                    "normalized_value": num_val,
                    "currency": currency,
                    "unit": "INR crores",
                    "scale_multiplier": Decimal("10000000"),
                    "fiscal_year": fy,
                    "period_start": p_start,
                    "period_end": p_end,
                    "period_type": "duration",
                    "reporting_basis": basis,
                    "accounting_standard": std,
                    "context_ref": None,
                    "unit_ref": "INR_CRORE",
                    "source_format": "PDF",
                    "source_table_id": b["block_id"],
                    "source_page_number": pg,
                    "source_html_anchor": None,
                    "accession_number": None,
                    "source_fact_identifier": None,
                    "extraction_method": "pdf_summary_table",
                    "extraction_status": "EXTRACTED",
                    "validation_status": "VERIFIED",
                    "is_nil": False,
                    "is_restated": fy != filing_fy,
                    "source_metadata": {
                        "filing_fiscal_year": filing_fy,
                        "section_title": b.get("section_title"),
                        "column_header": sub_hdr[col_idx],
                    },
                })

    return extracted, rejected


def ingest_financial_metrics(
    *,
    normalized_dir: str = DEFAULT_NORMALIZED_DIR,
    database_url: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Extract structured metrics from normalized JSONs and upsert idempotently into PostgreSQL."""
    paths = sorted(glob.glob(os.path.join(normalized_dir, "*.json")))
    if not paths:
        raise FileNotFoundError(f"No normalized JSONs found in '{normalized_dir}'")

    all_records: list[dict[str, Any]] = []
    rejected_total = 0
    for p in paths:
        with open(p, encoding="utf-8") as f:
            doc = json.load(f)
        fmt = doc["source_format"]
        if fmt == "HTML_IXBRL":
            recs, rej = extract_ixbrl_metrics(doc)
        elif fmt == "PDF":
            recs, rej = extract_pdf_summary_metrics(doc)
        else:
            continue
        all_records.extend(recs)
        rejected_total += rej

    inserted = 0
    updated = 0
    skipped = 0

    with managed_connection(database_url) as conn:
        hashes = [r["source_record_hash"] for r in all_records]
        with conn.cursor() as cur:
            cur.execute(
                "SELECT source_record_hash, normalized_value, validation_status FROM financial_metrics WHERE source_record_hash = ANY(%s);",
                (hashes,),
            )
            existing = {row[0]: (row[1], row[2]) for row in cur.fetchall()}

        to_upsert = []
        for r in all_records:
            prev = existing.get(r["source_record_hash"])
            if prev is not None and prev[0] == r["normalized_value"] and prev[1] == r["validation_status"]:
                skipped += 1
                continue
            if prev is None:
                inserted += 1
            else:
                updated += 1
            to_upsert.append((
                r["source_record_hash"], r["document_id"], r["ticker_symbol"], r["company_name"],
                r["metric_code"], r["metric_name"], r["source_concept"], r["raw_value"], r["normalized_value"],
                r["currency"], r["unit"], r["scale_multiplier"], r["fiscal_year"],
                r["period_start"], r["period_end"], r["period_type"], r["reporting_basis"],
                r["accounting_standard"], r["context_ref"], r["unit_ref"], r["source_format"],
                r["source_table_id"], r["source_page_number"], r["source_html_anchor"],
                r["accession_number"], r["source_fact_identifier"], r["extraction_method"],
                r["extraction_status"], r["validation_status"], r["is_nil"], r["is_restated"],
                Json(r["source_metadata"]),
            ))

        if not dry_run and to_upsert:
            with transaction(conn):
                with conn.cursor() as cur:
                    execute_values(
                        cur,
                        """
                        INSERT INTO financial_metrics (
                            source_record_hash, document_id, ticker_symbol, company_name,
                            metric_code, metric_name, source_concept, raw_value, normalized_value,
                            currency, unit, scale_multiplier, fiscal_year,
                            period_start, period_end, period_type, reporting_basis,
                            accounting_standard, context_ref, unit_ref, source_format,
                            source_table_id, source_page_number, source_html_anchor,
                            accession_number, source_fact_identifier, extraction_method,
                            extraction_status, validation_status, is_nil, is_restated,
                            source_metadata
                        ) VALUES %s
                        ON CONFLICT (source_record_hash) DO UPDATE SET
                            normalized_value = EXCLUDED.normalized_value,
                            validation_status = EXCLUDED.validation_status,
                            updated_at = now()
                        """,
                        to_upsert,
                        page_size=len(to_upsert),
                    )

    return {
        "extracted": len(all_records),
        "rejected": rejected_total,
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "dry_run": dry_run,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract and ingest structured financial metrics.")
    parser.add_argument("--normalized-dir", default=DEFAULT_NORMALIZED_DIR)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    out = ingest_financial_metrics(
        normalized_dir=args.normalized_dir,
        database_url=args.database_url,
        dry_run=args.dry_run,
    )
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
