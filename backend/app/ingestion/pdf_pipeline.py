"""Registry-driven PDF ingestion orchestrator with idempotency and atomic persistence."""

from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
from typing import Any

from backend.app.core.logging import get_logger
from backend.app.ingestion.pdf_parser import parse_pdf_document
from backend.app.schemas.normalized_document import ExtractionStatus, NormalizedDocument

logger = get_logger("finresearch.pdf_pipeline")

DEFAULT_REGISTRY_PATH = Path("data/metadata/financial_document_registry.csv")
DEFAULT_OUTPUT_DIR = Path("data/processed/normalized")


def is_already_processed(output_path: Path, expected_sha256: str) -> bool:
    """Return True if output_path exists, is valid, and matches expected_sha256."""
    if not output_path.exists():
        return False
    try:
        existing = NormalizedDocument.model_validate_json(output_path.read_text(encoding="utf-8"))
        return (
            existing.metadata.source_sha256.lower() == expected_sha256.lower()
            and existing.extraction_status in (ExtractionStatus.COMPLETED, ExtractionStatus.COMPLETED_WITH_WARNINGS)
        )
    except Exception:
        return False


def write_normalized_atomically(doc: NormalizedDocument, output_path: Path) -> None:
    """Write validated NormalizedDocument to .tmp, validate, and atomically rename."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".json.tmp")
    try:
        payload = doc.model_dump_json(indent=2)
        NormalizedDocument.model_validate_json(payload)
        tmp_path.write_text(payload, encoding="utf-8")
        os.replace(tmp_path, output_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def run_pdf_pipeline(
    registry_path: Path = DEFAULT_REGISTRY_PATH,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    force: bool = False,
) -> list[dict[str, Any]]:
    """Process all PDF documents registered in financial_document_registry.csv."""
    with registry_path.open(newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("file_format") == "PDF"]

    results: list[dict[str, Any]] = []
    for row in rows:
        doc_id = row["document_id"]
        out_path = output_dir / f"{doc_id}.json"

        if not force and is_already_processed(out_path, row["sha256_checksum"]):
            logger.info(
                "Skipping already-processed PDF (matching SHA-256)",
                extra={"document_id": doc_id, "source_format": "PDF", "pipeline": "pdf_pipeline", "event": "skipped_idempotent"},
            )
            existing = NormalizedDocument.model_validate_json(out_path.read_text(encoding="utf-8"))
            results.append({"document_id": doc_id, "status": "SKIPPED_IDEMPOTENT", "doc": existing, "output_path": str(out_path)})
            continue

        try:
            doc = parse_pdf_document(row)
            write_normalized_atomically(doc, out_path)
            results.append({"document_id": doc_id, "status": doc.extraction_status.value, "doc": doc, "output_path": str(out_path)})
        except Exception as exc:
            logger.error(
                f"Document-level PDF ingestion failure: {exc}",
                extra={"document_id": doc_id, "source_format": "PDF", "pipeline": "pdf_pipeline", "event": "ingestion_failed"},
            )
            results.append({"document_id": doc_id, "status": "FAILED", "error": str(exc), "output_path": str(out_path)})

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Pipeline A (PDF) ingestion for FinResearch AI.")
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY_PATH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--force", action="store_true", help="Force reprocessing even if SHA-256 matches.")
    args = parser.parse_args()

    summary = run_pdf_pipeline(registry_path=args.registry, output_dir=args.output_dir, force=args.force)
    print(json.dumps([{"document_id": s["document_id"], "status": s["status"], "output_path": s["output_path"]} for s in summary], indent=2))


if __name__ == "__main__":
    main()
