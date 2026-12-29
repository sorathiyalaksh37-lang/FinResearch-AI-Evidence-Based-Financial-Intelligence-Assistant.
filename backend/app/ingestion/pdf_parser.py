"""Pipeline A: PDF text and table extraction with bounding-box deduplication."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

import pdfplumber
import pymupdf

from backend.app.core.logging import get_logger
from backend.app.ingestion.pdf_validator import ValidatedPDFInfo, validate_pdf_file
from backend.app.schemas.normalized_document import (
    CitationReferenceType,
    ContentBlock,
    ContentType,
    DocumentMetadata,
    ExtractionStatus,
    NormalizedDocument,
    PageSummary,
    SourceFormat,
    SourceReference,
    StatementScope,
    TableData,
)

logger = get_logger("finresearch.pdf_parser")

NEARLY_EMPTY_CHAR_THRESHOLD = 20
BBOX_OVERLAP_THRESHOLD = 0.50

CONSOLIDATED_PATTERNS = (
    r"\bconsolidated\s+balance\s+sheet\b",
    r"\bconsolidated\s+statement\s+of\s+profit\s+and\s+loss\b",
    r"\bconsolidated\s+statement\s+of\s+cash\s+flows\b",
    r"\bconsolidated\s+statement\s+of\s+changes\s+in\s+equity\b",
    r"\bconsolidated\s+financial\s+statements\b",
    r"\bindependent\s+auditor['’]?s\s+report\s+on\s+the\s+consolidated\b",
    r"\bnotes\s+to\s+the\s+consolidated\s+financial\s+statements\b",
)

STANDALONE_PATTERNS = (
    r"\bstandalone\s+balance\s+sheet\b",
    r"\bstandalone\s+statement\s+of\s+profit\s+and\s+loss\b",
    r"\bstandalone\s+statement\s+of\s+cash\s+flows\b",
    r"\bstandalone\s+statement\s+of\s+changes\s+in\s+equity\b",
    r"\bstandalone\s+financial\s+statements\b",
    r"\bindependent\s+auditor['’]?s\s+report\s+on\s+the\s+standalone\b",
    r"\bnotes\s+to\s+the\s+standalone\s+financial\s+statements\b",
)

GENERAL_SECTION_PATTERNS = (
    r"\btable\s+of\s+contents\b",
    r"\bmanagement\s+discussion\s+and\s+analysis\b",
    r"\bboard['’]?s\s+report\b",
    r"\bcorporate\s+governance\s+report\b",
    r"\bbusiness\s+responsibility\s+and\s+sustainability\b",
)


def _normalize_whitespace(text: str) -> str:
    """Collapse excessive internal blank lines while preserving readable lines."""
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if ln).strip()


def _bbox_overlap_ratio(
    block_bbox: tuple[float, float, float, float],
    table_bbox: tuple[float, float, float, float],
) -> float:
    """Compute fraction of block_bbox area that intersects table_bbox."""
    bx0, by0, bx1, by1 = block_bbox
    tx0, ty0, tx1, ty1 = table_bbox
    block_area = max(0.0, bx1 - bx0) * max(0.0, by1 - by0)
    if block_area <= 0.0:
        return 0.0
    ix0 = max(bx0, tx0)
    iy0 = max(by0, ty0)
    ix1 = min(bx1, tx1)
    iy1 = min(by1, ty1)
    inter_area = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
    return inter_area / block_area


def _clean_table_rows(raw_rows: list[list[Any]]) -> tuple[list[list[str]], list[list[str]], int]:
    """Normalize raw pdfplumber table rows into headers, data rows, and max column count."""
    cleaned: list[list[str]] = []
    max_cols = 0
    for row in raw_rows:
        if not row:
            continue
        cells = [re.sub(r"\s+", " ", str(c)).strip() if c is not None else "" for c in row]
        if any(cells):
            cleaned.append(cells)
            max_cols = max(max_cols, len(cells))

    if not cleaned:
        return [], [], 0

    # Pad irregular rows to uniform column count
    padded = [r + [""] * (max_cols - len(r)) for r in cleaned]
    headers = [padded[0]]
    body = padded[1:] if len(padded) > 1 else []
    return headers, body, max_cols


def _linearize_table(headers: list[list[str]], rows: list[list[str]]) -> str:
    """Create a readable plain-text representation of a structured table."""
    lines = [" | ".join(h) for h in headers if any(h)]
    for row in rows:
        lines.append(" | ".join(row))
    return "\n".join(lines).strip()


def detect_statement_scope(
    page_text: str,
    previous_scope: StatementScope,
) -> tuple[StatementScope, str]:
    """Detect whether the current page belongs to CONSOLIDATED, STANDALONE, or GENERAL scope."""
    header_sample = page_text[:600].lower()
    body_sample = page_text[:1500].lower()

    for pat in GENERAL_SECTION_PATTERNS:
        m = re.search(pat, header_sample)
        if m:
            return StatementScope.GENERAL, m.group(0).title()

    consol_match = next((m for pat in CONSOLIDATED_PATTERNS if (m := re.search(pat, body_sample))), None)
    stand_match = next((m for pat in STANDALONE_PATTERNS if (m := re.search(pat, body_sample))), None)

    if consol_match and stand_match:
        return StatementScope.GENERAL, ""
    if consol_match:
        return StatementScope.CONSOLIDATED, consol_match.group(0).title()
    if stand_match:
        return StatementScope.STANDALONE, stand_match.group(0).title()
    return previous_scope, ""


def parse_pdf_document(registry_row: dict[str, str]) -> NormalizedDocument:
    """Execute Pipeline A on a single validated PDF document from the registry."""
    start_time = time.perf_counter()
    document_id = registry_row["document_id"]
    file_path = Path(registry_row["local_file_path"])
    expected_sha = registry_row["sha256_checksum"]
    expected_pages = int(registry_row["page_count"]) if registry_row.get("page_count") else None

    logger.info(
        "Starting PDF ingestion",
        extra={"document_id": document_id, "source_format": "PDF", "pipeline": "pdf_pipeline", "event": "ingestion_started"},
    )

    validated: ValidatedPDFInfo = validate_pdf_file(
        file_path=file_path,
        expected_sha256=expected_sha,
        expected_page_count=expected_pages,
    )

    content_blocks: list[ContentBlock] = []
    page_summaries: list[PageSummary] = []
    warnings: list[str] = []
    total_tables = 0

    current_scope = StatementScope.GENERAL
    current_section = "Document Body"

    fitz_doc = pymupdf.open(str(file_path))
    plumber_doc = pdfplumber.open(str(file_path))

    try:
        for page_idx in range(validated.page_count):
            page_num = page_idx + 1
            page_tables: list[TableData] = []
            table_bboxes: list[tuple[float, float, float, float]] = []

            # 1. Extract structured tables via pdfplumber
            try:
                p_page = plumber_doc.pages[page_idx]
                found_tables = p_page.find_tables()
                for t_idx, tbl in enumerate(found_tables):
                    raw_rows = tbl.extract() or []
                    headers, body_rows, col_count = _clean_table_rows(raw_rows)
                    if col_count == 0 or (not headers and not body_rows):
                        continue
                    bbox = tuple(float(v) for v in tbl.bbox)
                    table_bboxes.append(bbox)  # type: ignore[arg-type]
                    page_tables.append(
                        TableData(
                            headers=headers,
                            rows=body_rows,
                            row_count=len(body_rows),
                            col_count=col_count,
                            table_index_on_page=t_idx,
                            bbox=bbox,  # type: ignore[arg-type]
                        )
                    )
            except Exception as exc:
                msg = f"Page {page_num}: table extraction warning ({exc})"
                warnings.append(msg)
                logger.warning(
                    msg,
                    extra={"document_id": document_id, "page_number": page_num, "event": "table_warning"},
                )

            # 2. Extract page text blocks via PyMuPDF in reading order
            raw_page_text = ""
            kept_text_blocks: list[str] = []
            dedup_count = 0
            try:
                f_page = fitz_doc.load_page(page_idx)
                raw_page_text = f_page.get_text("text") or ""
                blocks = f_page.get_text("blocks") or []
                # Sort top-to-bottom, left-to-right for reading order
                text_blocks = [b for b in blocks if len(b) >= 7 and b[6] == 0 and str(b[4]).strip()]
                text_blocks.sort(key=lambda b: (round(float(b[1]), 1), round(float(b[0]), 1)))

                for b in text_blocks:
                    b_bbox = (float(b[0]), float(b[1]), float(b[2]), float(b[3]))
                    b_text = _normalize_whitespace(str(b[4]))
                    if not b_text:
                        continue
                    # Bounding-box deduplication against extracted pdfplumber tables
                    if any(_bbox_overlap_ratio(b_bbox, tb) >= BBOX_OVERLAP_THRESHOLD for tb in table_bboxes):
                        dedup_count += 1
                        continue
                    kept_text_blocks.append(b_text)
            except Exception as exc:
                msg = f"Page {page_num}: text extraction warning ({exc})"
                warnings.append(msg)
                logger.warning(
                    msg,
                    extra={"document_id": document_id, "page_number": page_num, "event": "page_warning"},
                )

            # 3. Detect empty / nearly empty pages
            stripped_len = len(raw_page_text.strip())
            is_empty = stripped_len == 0
            is_nearly_empty = 0 < stripped_len < NEARLY_EMPTY_CHAR_THRESHOLD
            if is_empty:
                msg = f"Page {page_num}: empty or image-only page (0 extracted characters)"
                warnings.append(msg)
                logger.warning(msg, extra={"document_id": document_id, "page_number": page_num, "event": "empty_page"})

            # 4. Detect statement scope (CONSOLIDATED / STANDALONE / GENERAL)
            detected_scope, detected_section = detect_statement_scope(raw_page_text, current_scope)
            current_scope = detected_scope
            if detected_section:
                current_section = detected_section

            src_ref = SourceReference(
                document_id=document_id,
                citation_reference_type=CitationReferenceType.PAGE_NUMBER,
                page_number=page_num,
            )

            # 5. Emit ContentBlocks for narrative text
            for b_idx, t_text in enumerate(kept_text_blocks):
                content_blocks.append(
                    ContentBlock(
                        block_id=f"{document_id}_p{page_num:04d}_b{b_idx:03d}",
                        content_type=ContentType.TEXT_BLOCK,
                        section_title=current_section,
                        section_hierarchy=[current_scope.value, current_section],
                        statement_scope=current_scope,
                        text=t_text,
                        table_data=None,
                        source_reference=src_ref,
                    )
                )

            # 6. Emit ContentBlocks for structured tables
            for tbl_data in page_tables:
                total_tables += 1
                content_blocks.append(
                    ContentBlock(
                        block_id=f"{document_id}_p{page_num:04d}_t{tbl_data.table_index_on_page:03d}",
                        content_type=ContentType.TABLE,
                        section_title=current_section,
                        section_hierarchy=[current_scope.value, current_section],
                        statement_scope=current_scope,
                        text=_linearize_table(tbl_data.headers, tbl_data.rows),
                        table_data=tbl_data,
                        source_reference=src_ref,
                    )
                )

            page_summaries.append(
                PageSummary(
                    page_number=page_num,
                    char_count=stripped_len,
                    is_empty_page=is_empty,
                    is_nearly_empty_page=is_nearly_empty,
                    text_block_count=len(kept_text_blocks),
                    table_count=len(page_tables),
                    deduplicated_block_count=dedup_count,
                    statement_scope=current_scope,
                )
            )
    finally:
        fitz_doc.close()
        plumber_doc.close()

    status = ExtractionStatus.COMPLETED_WITH_WARNINGS if warnings else ExtractionStatus.COMPLETED
    duration_ms = int((time.perf_counter() - start_time) * 1000)

    doc_metadata = DocumentMetadata(
        country=registry_row["country"],
        industry=registry_row["industry"],
        document_type=registry_row["document_type"],
        accounting_standard=registry_row["accounting_standard"],
        reporting_currency=registry_row["reporting_currency"],
        reporting_basis=registry_row["reporting_basis"],
        reporting_period_start=registry_row["reporting_period_start"],
        reporting_period_end=registry_row["reporting_period_end"],
        publication_date=registry_row.get("publication_date") or None,
        source_name=registry_row["source_name"],
        source_url=registry_row["source_url"],
        source_sha256=validated.sha256_checksum,
        sec_accession_number=registry_row.get("SEC_accession_number") or None,
        page_count=validated.page_count,
        file_size_bytes=validated.file_size_bytes,
        pdf_metadata=validated.pdf_metadata,
    )

    normalized = NormalizedDocument(
        document_id=document_id,
        company_name=registry_row["company_name"],
        ticker_symbol=registry_row["ticker_symbol"],
        fiscal_year=registry_row["fiscal_year"],
        source_format=SourceFormat.PDF,
        extraction_status=status,
        metadata=doc_metadata,
        content_blocks=content_blocks,
        page_summaries=page_summaries,
        ixbrl_facts=[],
        extraction_warnings=warnings,
    )

    logger.info(
        "Completed PDF ingestion",
        extra={
            "document_id": document_id,
            "source_format": "PDF",
            "pipeline": "pdf_pipeline",
            "event": "ingestion_completed",
            "duration_ms": duration_ms,
            "blocks_extracted": len(content_blocks),
            "tables_extracted": total_tables,
            "warnings_count": len(warnings),
        },
    )
    return normalized
