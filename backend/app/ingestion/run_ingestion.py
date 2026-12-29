"""Unified registry-driven ingestion orchestrator for PDF and HTML/iXBRL filings."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from backend.app.core.logging import get_logger
from backend.app.ingestion.html_ixbrl_parser import parse_html_ixbrl_document
from backend.app.ingestion.pdf_parser import parse_pdf_document
from backend.app.ingestion.pdf_pipeline import (
    DEFAULT_OUTPUT_DIR,
    DEFAULT_REGISTRY_PATH,
    is_already_processed,
    write_normalized_atomically,
)
from backend.app.schemas.normalized_document import ExtractionStatus, NormalizedDocument

logger = get_logger("finresearch.unified_ingestion")

REQUIRED_REGISTRY_FIELDS = (
    "document_id",
    "company_name",
    "ticker_symbol",
    "fiscal_year",
    "file_format",
    "local_file_path",
    "sha256_checksum",
)


def _validate_registry_row(row: dict[str, str]) -> str | None:
    """Return an error string if a registry row is missing required fields."""
    missing = [k for k in REQUIRED_REGISTRY_FIELDS if not (row.get(k) or "").strip()]
    if missing:
        return f"Invalid registry entry (missing fields: {', '.join(missing)})"
    return None


def run_unified_ingestion(
    registry_path: Path = DEFAULT_REGISTRY_PATH,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    document_ids: list[str] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Run unified ingestion across all (or selected) documents in the registry."""
    with registry_path.open(newline="", encoding="utf-8") as f:
        all_rows = list(csv.DictReader(f))

    if document_ids:
        target_set = set(document_ids)
        rows = [r for r in all_rows if r.get("document_id") in target_set]
        found_ids = {r.get("document_id") for r in rows}
        missing_ids = sorted(target_set - found_ids)
    else:
        rows = all_rows
        missing_ids = []

    counts = {
        "total_discovered": len(rows),
        "completed": 0,
        "completed_with_warnings": 0,
        "skipped": 0,
        "failed": 0,
        "total_warnings": 0,
    }
    results: list[dict[str, Any]] = []
    seen_doc_ids: set[str] = set()

    for mid in missing_ids:
        counts["failed"] += 1
        results.append(
            {
                "document_id": mid,
                "file_format": None,
                "status": "FAILED",
                "warnings_count": 0,
                "error": f"Document ID '{mid}' not found in registry",
                "output_path": None,
            }
        )

    for row in rows:
        doc_id = (row.get("document_id") or "").strip() or "<unknown>"
        fmt = (row.get("file_format") or "").strip()
        out_path = output_dir / f"{doc_id}.json"

        if doc_id != "<unknown>" and doc_id in seen_doc_ids:
            dup_err = f"Duplicate document_id '{doc_id}' in registry"
            counts["failed"] += 1
            logger.error(dup_err, extra={"document_id": doc_id, "event": "duplicate_document_id"})
            results.append(
                {
                    "document_id": doc_id,
                    "file_format": fmt or None,
                    "status": "FAILED",
                    "warnings_count": 0,
                    "error": dup_err,
                    "output_path": str(out_path),
                }
            )
            continue
        if doc_id != "<unknown>":
            seen_doc_ids.add(doc_id)

        row_err = _validate_registry_row(row)
        if row_err:
            counts["failed"] += 1
            logger.error(row_err, extra={"document_id": doc_id, "event": "invalid_registry_entry"})
            results.append(
                {
                    "document_id": doc_id,
                    "file_format": fmt or None,
                    "status": "FAILED",
                    "warnings_count": 0,
                    "error": row_err,
                    "output_path": str(out_path),
                }
            )
            continue

        if not force and is_already_processed(out_path, row["sha256_checksum"]):
            counts["skipped"] += 1
            existing = NormalizedDocument.model_validate_json(out_path.read_text(encoding="utf-8"))
            w_count = len(existing.extraction_warnings)
            counts["total_warnings"] += w_count
            logger.info(
                "Skipping already-processed document (matching SHA-256)",
                extra={"document_id": doc_id, "source_format": fmt, "pipeline": "unified", "event": "skipped_idempotent"},
            )
            results.append(
                {
                    "document_id": doc_id,
                    "file_format": fmt,
                    "status": "SKIPPED_IDEMPOTENT",
                    "warnings_count": w_count,
                    "output_path": str(out_path),
                }
            )
            continue

        try:
            if fmt == "PDF":
                doc = parse_pdf_document(row)
            elif fmt == "HTML_IXBRL":
                doc = parse_html_ixbrl_document(row)
            else:
                raise ValueError(f"Unsupported file_format '{fmt}' for document '{doc_id}'")

            write_normalized_atomically(doc, out_path)
            w_count = len(doc.extraction_warnings)
            counts["total_warnings"] += w_count
            if doc.extraction_status == ExtractionStatus.COMPLETED_WITH_WARNINGS:
                counts["completed_with_warnings"] += 1
            else:
                counts["completed"] += 1

            results.append(
                {
                    "document_id": doc_id,
                    "file_format": fmt,
                    "status": doc.extraction_status.value,
                    "warnings_count": w_count,
                    "blocks_count": len(doc.content_blocks),
                    "ixbrl_facts_count": len(doc.ixbrl_facts),
                    "output_path": str(out_path),
                }
            )
        except Exception as exc:
            counts["failed"] += 1
            logger.error(
                f"Unified ingestion failed for {doc_id}: {exc}",
                extra={"document_id": doc_id, "source_format": fmt, "pipeline": "unified", "event": "ingestion_failed"},
            )
            results.append(
                {
                    "document_id": doc_id,
                    "file_format": fmt,
                    "status": "FAILED",
                    "warnings_count": 0,
                    "error": str(exc),
                    "output_path": str(out_path),
                }
            )

    return {"summary": counts, "results": results}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run unified PDF & HTML/iXBRL ingestion for FinResearch AI.")
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY_PATH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--document-id", action="append", dest="document_ids", help="Optional specific document_id(s) to process.")
    parser.add_argument("--force", action="store_true", help="Force reprocessing even if SHA-256 matches.")
    args = parser.parse_args()

    report = run_unified_ingestion(
        registry_path=args.registry,
        output_dir=args.output_dir,
        document_ids=args.document_ids,
        force=args.force,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
