"""Registry-driven HTML/iXBRL ingestion orchestrator with idempotency and atomic persistence."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from backend.app.core.logging import get_logger
from backend.app.ingestion.html_ixbrl_parser import parse_html_ixbrl_document
from backend.app.ingestion.pdf_pipeline import (
    DEFAULT_OUTPUT_DIR,
    DEFAULT_REGISTRY_PATH,
    is_already_processed,
    write_normalized_atomically,
)
from backend.app.schemas.normalized_document import NormalizedDocument

logger = get_logger("finresearch.html_pipeline")


def run_html_pipeline(
    registry_path: Path = DEFAULT_REGISTRY_PATH,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    force: bool = False,
) -> list[dict[str, Any]]:
    """Process all HTML_IXBRL documents registered in financial_document_registry.csv."""
    with registry_path.open(newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("file_format") == "HTML_IXBRL"]

    results: list[dict[str, Any]] = []
    for row in rows:
        doc_id = row["document_id"]
        out_path = output_dir / f"{doc_id}.json"

        if not force and is_already_processed(out_path, row["sha256_checksum"]):
            logger.info(
                "Skipping already-processed HTML/iXBRL filing (matching SHA-256)",
                extra={"document_id": doc_id, "source_format": "HTML_IXBRL", "pipeline": "html_ixbrl_pipeline", "event": "skipped_idempotent"},
            )
            existing = NormalizedDocument.model_validate_json(out_path.read_text(encoding="utf-8"))
            results.append({"document_id": doc_id, "status": "SKIPPED_IDEMPOTENT", "doc": existing, "output_path": str(out_path)})
            continue

        try:
            doc = parse_html_ixbrl_document(row)
            write_normalized_atomically(doc, out_path)
            results.append({"document_id": doc_id, "status": doc.extraction_status.value, "doc": doc, "output_path": str(out_path)})
        except Exception as exc:
            logger.error(
                f"Document-level HTML/iXBRL ingestion failure: {exc}",
                extra={"document_id": doc_id, "source_format": "HTML_IXBRL", "pipeline": "html_ixbrl_pipeline", "event": "ingestion_failed"},
            )
            results.append({"document_id": doc_id, "status": "FAILED", "error": str(exc), "output_path": str(out_path)})

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Pipeline B (HTML/iXBRL) ingestion for FinResearch AI.")
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY_PATH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--force", action="store_true", help="Force reprocessing even if SHA-256 matches.")
    args = parser.parse_args()

    summary = run_html_pipeline(registry_path=args.registry, output_dir=args.output_dir, force=args.force)
    print(json.dumps([{"document_id": s["document_id"], "status": s["status"], "output_path": s["output_path"]} for s in summary], indent=2))


if __name__ == "__main__":
    main()
