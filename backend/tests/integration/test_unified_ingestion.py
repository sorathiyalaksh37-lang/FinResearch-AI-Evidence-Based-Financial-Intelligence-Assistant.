"""Integration tests for the unified PDF + HTML/iXBRL ingestion orchestrator."""

from __future__ import annotations

import csv
from pathlib import Path

from backend.app.ingestion.run_ingestion import run_unified_ingestion
from backend.app.schemas.normalized_document import (
    CitationReferenceType,
    NormalizedDocument,
    SourceFormat,
)
from backend.tests.unit.test_html_ixbrl_parser import SAMPLE_IXBRL_HTML, _make_html_registry_row
from backend.tests.unit.test_pdf_parser import _create_sample_pdf, _make_registry_row


def _write_registry(path: Path, rows: list[dict[str, str]]) -> None:
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_unified_routing_idempotency_force_and_citations(tmp_path: Path) -> None:
    pdf_path = tmp_path / "sample.pdf"
    _create_sample_pdf(pdf_path)
    pdf_row = _make_registry_row(pdf_path)

    html_path = tmp_path / "sample.htm"
    html_path.write_text(SAMPLE_IXBRL_HTML, encoding="utf-8")
    html_row = _make_html_registry_row(html_path)

    reg_path = tmp_path / "registry.csv"
    _write_registry(reg_path, [pdf_row, html_row])
    out_dir = tmp_path / "normalized"

    # 1. Initial run processes both PDF and HTML/iXBRL
    res1 = run_unified_ingestion(registry_path=reg_path, output_dir=out_dir, force=False)
    assert res1["summary"]["total_discovered"] == 2
    assert res1["summary"]["failed"] == 0
    assert (out_dir / f"{pdf_row['document_id']}.json").exists()
    assert (out_dir / f"{html_row['document_id']}.json").exists()

    pdf_doc = NormalizedDocument.model_validate_json((out_dir / f"{pdf_row['document_id']}.json").read_text(encoding="utf-8"))
    assert pdf_doc.source_format == SourceFormat.PDF
    assert all(b.source_reference.citation_reference_type == CitationReferenceType.PAGE_NUMBER for b in pdf_doc.content_blocks)

    html_doc = NormalizedDocument.model_validate_json((out_dir / f"{html_row['document_id']}.json").read_text(encoding="utf-8"))
    assert html_doc.source_format == SourceFormat.HTML_IXBRL
    assert len(html_doc.ixbrl_facts) > 0
    assert all(b.source_reference.citation_reference_type == CitationReferenceType.SECTION_AND_HTML_ANCHOR for b in html_doc.content_blocks)
    assert all(b.source_reference.page_number is None for b in html_doc.content_blocks)

    # 2. Second run skips both idempotently
    res2 = run_unified_ingestion(registry_path=reg_path, output_dir=out_dir, force=False)
    assert res2["summary"]["skipped"] == 2

    # 3. Force run on single selected document reprocesses only that document
    res3 = run_unified_ingestion(
        registry_path=reg_path,
        output_dir=out_dir,
        document_ids=[html_row["document_id"]],
        force=True,
    )
    assert res3["summary"]["total_discovered"] == 1
    assert res3["results"][0]["document_id"] == html_row["document_id"]
    assert res3["results"][0]["status"] == "COMPLETED_WITH_WARNINGS"


def test_unified_error_handling_unsupported_missing_and_invalid_registry(tmp_path: Path) -> None:
    pdf_path = tmp_path / "sample.pdf"
    _create_sample_pdf(pdf_path)

    unsupported_row = _make_registry_row(pdf_path)
    unsupported_row["document_id"] = "bad-format-doc"
    unsupported_row["file_format"] = "DOCX"

    missing_file_row = _make_registry_row(pdf_path)
    missing_file_row["document_id"] = "missing-file-doc"
    missing_file_row["local_file_path"] = str(tmp_path / "does_not_exist.pdf")

    invalid_reg_row = _make_registry_row(pdf_path)
    invalid_reg_row["document_id"] = "invalid-reg-doc"
    invalid_reg_row["sha256_checksum"] = ""

    reg_path = tmp_path / "bad_registry.csv"
    _write_registry(reg_path, [unsupported_row, missing_file_row, invalid_reg_row])
    out_dir = tmp_path / "normalized"

    res = run_unified_ingestion(registry_path=reg_path, output_dir=out_dir, force=False)
    assert res["summary"]["total_discovered"] == 3
    assert res["summary"]["failed"] == 3
    errors = {r["document_id"]: r["error"] for r in res["results"]}
    assert "Unsupported file_format" in errors["bad-format-doc"]
    assert "not found" in errors["missing-file-doc"]
    assert "Invalid registry entry" in errors["invalid-reg-doc"]


def test_complete_canonical_registry_idempotent_and_validated() -> None:
    """Verify all 12 canonical documents are discovered, validated, and skipped idempotently."""
    res = run_unified_ingestion(force=False)
    assert res["summary"]["total_discovered"] == 12
    assert res["summary"]["skipped"] == 12
    assert res["summary"]["failed"] == 0


def test_fresh_pdf_processing_via_unified_orchestrator(tmp_path: Path, monkeypatch) -> None:
    """Task 1: Fresh PDF processing recognizes format, invokes PDF parser, and preserves page citations."""
    import backend.app.ingestion.run_ingestion as ri

    called = {"pdf": 0}
    orig_parse = ri.parse_pdf_document

    def spy_pdf(row):
        called["pdf"] += 1
        return orig_parse(row)

    monkeypatch.setattr(ri, "parse_pdf_document", spy_pdf)

    pdf_path = tmp_path / "fresh.pdf"
    _create_sample_pdf(pdf_path)
    pdf_row = _make_registry_row(pdf_path)
    reg_path = tmp_path / "reg.csv"
    _write_registry(reg_path, [pdf_row])
    out_dir = tmp_path / "normalized"

    res = run_unified_ingestion(registry_path=reg_path, output_dir=out_dir, force=False)
    assert called["pdf"] == 1
    assert res["summary"]["completed_with_warnings"] == 1
    assert res["summary"]["failed"] == 0

    out_file = out_dir / f"{pdf_row['document_id']}.json"
    doc = NormalizedDocument.model_validate_json(out_file.read_text(encoding="utf-8"))
    assert doc.document_id == pdf_row["document_id"]
    assert doc.metadata.source_sha256 == pdf_row["sha256_checksum"]
    assert doc.source_format == SourceFormat.PDF
    assert all(b.source_reference.citation_reference_type == CitationReferenceType.PAGE_NUMBER for b in doc.content_blocks)


def test_fresh_html_ixbrl_processing_via_unified_orchestrator(tmp_path: Path, monkeypatch) -> None:
    """Task 2: Fresh HTML/iXBRL processing invokes HTML parser and preserves fact, context, unit, anchor, null page."""
    import backend.app.ingestion.run_ingestion as ri

    called = {"html": 0}
    orig_parse = ri.parse_html_ixbrl_document

    def spy_html(row):
        called["html"] += 1
        return orig_parse(row)

    monkeypatch.setattr(ri, "parse_html_ixbrl_document", spy_html)

    html_path = tmp_path / "fresh.htm"
    html_path.write_text(SAMPLE_IXBRL_HTML, encoding="utf-8")
    html_row = _make_html_registry_row(html_path)
    reg_path = tmp_path / "reg.csv"
    _write_registry(reg_path, [html_row])
    out_dir = tmp_path / "normalized"

    res = run_unified_ingestion(registry_path=reg_path, output_dir=out_dir, force=False)
    assert called["html"] == 1
    assert res["summary"]["failed"] == 0

    out_file = out_dir / f"{html_row['document_id']}.json"
    doc = NormalizedDocument.model_validate_json(out_file.read_text(encoding="utf-8"))
    assert doc.source_format == SourceFormat.HTML_IXBRL
    assert doc.metadata.page_count is None
    assert all(b.source_reference.page_number is None for b in doc.content_blocks)

    facts_by_id = {
        (f["fact_id"] if isinstance(f, dict) else f.fact_id): (f if isinstance(f, dict) else f.model_dump())
        for f in doc.ixbrl_facts
    }
    f25 = facts_by_id["f_rev_25"]
    assert f25["numeric_value"] == 391_035_000_000.0
    assert f25["unit_measure"] == "iso4217:USD"
    assert f25["period_start"] == "2024-09-29" and f25["period_end"] == "2025-09-27"
    assert f25["source_reference"]["html_anchor"] is not None
    assert f25["source_reference"]["page_number"] is None


def test_registry_validation_and_duplicate_id_isolation(tmp_path: Path) -> None:
    """Task 3: Missing document_id, file_format, local_file_path, and duplicate document_id fail safely without breaking valid rows."""
    pdf_path = tmp_path / "valid.pdf"
    _create_sample_pdf(pdf_path)

    valid_row = _make_registry_row(pdf_path)
    missing_id = dict(valid_row, document_id="")
    missing_fmt = dict(valid_row, document_id="no-fmt", file_format="")
    missing_path = dict(valid_row, document_id="no-path", local_file_path="")
    dup_row = dict(valid_row)  # duplicate of valid_row's document_id

    reg_path = tmp_path / "reg.csv"
    _write_registry(reg_path, [missing_id, missing_fmt, missing_path, valid_row, dup_row])
    out_dir = tmp_path / "normalized"

    res = run_unified_ingestion(registry_path=reg_path, output_dir=out_dir, force=False)
    assert res["summary"]["total_discovered"] == 5
    assert res["summary"]["failed"] == 4
    assert res["summary"]["completed_with_warnings"] == 1
    assert (out_dir / f"{valid_row['document_id']}.json").exists()

    errors = [r.get("error", "") for r in res["results"] if r["status"] == "FAILED"]
    assert any("document_id" in e for e in errors)
    assert any("file_format" in e for e in errors)
    assert any("local_file_path" in e for e in errors)
    assert any("Duplicate document_id" in e for e in errors)


def test_unsupported_format_and_missing_file_isolate_valid_docs(tmp_path: Path) -> None:
    """Tasks 4 & 5: Unsupported format and missing source file fail safely while valid doc still succeeds."""
    pdf_path = tmp_path / "valid.pdf"
    _create_sample_pdf(pdf_path)
    valid_row = _make_registry_row(pdf_path)

    bad_fmt = dict(valid_row, document_id="docx-doc", file_format="DOCX")
    missing_file = dict(valid_row, document_id="missing-doc", local_file_path=str(tmp_path / "ghost.pdf"))

    reg_path = tmp_path / "reg.csv"
    _write_registry(reg_path, [bad_fmt, missing_file, valid_row])
    out_dir = tmp_path / "normalized"

    res = run_unified_ingestion(registry_path=reg_path, output_dir=out_dir, force=False)
    assert res["summary"]["failed"] == 2
    assert res["summary"]["completed_with_warnings"] == 1
    assert not (out_dir / "docx-doc.json").exists()
    assert not (out_dir / "missing-doc.json").exists()
    assert (out_dir / f"{valid_row['document_id']}.json").exists()


def test_parser_failure_preserves_existing_output_and_cleans_tmp(tmp_path: Path, monkeypatch) -> None:
    """Task 6: Mocked parser exception leaves existing valid JSON intact and leaves no .tmp files."""
    import backend.app.ingestion.run_ingestion as ri

    pdf_path = tmp_path / "sample.pdf"
    _create_sample_pdf(pdf_path)
    row = _make_registry_row(pdf_path)
    reg_path = tmp_path / "reg.csv"
    _write_registry(reg_path, [row])
    out_dir = tmp_path / "normalized"

    # First run succeeds
    res1 = run_unified_ingestion(registry_path=reg_path, output_dir=out_dir, force=False)
    assert res1["summary"]["failed"] == 0
    out_file = out_dir / f"{row['document_id']}.json"
    original_bytes = out_file.read_bytes()

    # Force run with failing parser must preserve original_bytes and clean .tmp
    def boom(_row):
        raise RuntimeError("Simulated parser crash")

    monkeypatch.setattr(ri, "parse_pdf_document", boom)
    res2 = run_unified_ingestion(registry_path=reg_path, output_dir=out_dir, force=True)
    assert res2["summary"]["failed"] == 1
    assert "Simulated parser crash" in res2["results"][0]["error"]
    assert out_file.read_bytes() == original_bytes
    assert list(out_dir.glob("*.tmp")) == []


def test_targeted_reprocessing_preserves_other_doc_byte_for_byte(tmp_path: Path) -> None:
    """Task 7: Targeted --force reprocesses only selected doc; other doc remains byte-for-byte identical."""
    pdf_path = tmp_path / "sample.pdf"
    _create_sample_pdf(pdf_path)
    pdf_row = _make_registry_row(pdf_path)

    html_path = tmp_path / "sample.htm"
    html_path.write_text(SAMPLE_IXBRL_HTML, encoding="utf-8")
    html_row = _make_html_registry_row(html_path)

    reg_path = tmp_path / "reg.csv"
    _write_registry(reg_path, [pdf_row, html_row])
    out_dir = tmp_path / "normalized"

    run_unified_ingestion(registry_path=reg_path, output_dir=out_dir, force=False)
    pdf_out = out_dir / f"{pdf_row['document_id']}.json"
    html_out = out_dir / f"{html_row['document_id']}.json"
    pdf_bytes_before = pdf_out.read_bytes()

    # Force reprocess ONLY html_row
    res_force = run_unified_ingestion(
        registry_path=reg_path,
        output_dir=out_dir,
        document_ids=[html_row["document_id"]],
        force=True,
    )
    assert res_force["summary"]["total_discovered"] == 1
    assert pdf_out.read_bytes() == pdf_bytes_before
    assert html_out.exists()

    # Subsequent run without force skips both
    res_skip = run_unified_ingestion(registry_path=reg_path, output_dir=out_dir, force=False)
    assert res_skip["summary"]["skipped"] == 2
