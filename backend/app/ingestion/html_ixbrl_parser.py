"""Pipeline B: HTML/iXBRL parser for SEC Form 10-K filings using lxml + BeautifulSoup."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup, Tag
from lxml import etree

from backend.app.core.logging import get_logger
from backend.app.ingestion.html_validator import ValidatedHTMLInfo, validate_html_file
from backend.app.ingestion.ixbrl_extractor import extract_ixbrl_facts
from backend.app.schemas.normalized_document import (
    CitationReferenceType,
    ContentBlock,
    ContentType,
    DocumentMetadata,
    ExtractionStatus,
    NormalizedDocument,
    SourceFormat,
    SourceReference,
    StatementScope,
    TableData,
)

logger = get_logger("finresearch.html_parser")

ITEM_HEADING_RE = re.compile(r"^\s*(part\s+[ivx]+|item\s+\d+[a-z]?\.?)\b", re.IGNORECASE)
NON_CONTENT_TAGS = ("script", "style", "noscript", "meta", "link", "nav")


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _extract_html_table(table_tag: Tag, table_index: int) -> TableData | None:
    """Extract an HTML <table> resolving rowspan and colspan into uniform 2D grid."""
    caption_tag = table_tag.find("caption")
    caption = _clean_text(caption_tag.get_text(" ")) if caption_tag else None

    tr_tags = table_tag.find_all("tr")
    if not tr_tags:
        return None

    grid: list[list[str]] = []
    occupied: dict[tuple[int, int], str] = {}
    header_row_indices: set[int] = set()
    max_cols = 0

    for r_idx, tr in enumerate(tr_tags):
        cells = tr.find_all(["th", "td"], recursive=False)
        if not cells:
            # Handle tables with tbody/thead wrapping
            cells = tr.find_all(["th", "td"])
        if not cells and not any(r == r_idx for r, _ in occupied):
            continue

        if cells and all(c.name == "th" for c in cells):
            header_row_indices.add(r_idx)

        row_vals: list[str] = []
        c_idx = 0

        for cell in cells:
            while (r_idx, c_idx) in occupied:
                row_vals.append(occupied.pop((r_idx, c_idx)))
                c_idx += 1

            cell_text = _clean_text(cell.get_text(" "))
            try:
                colspan = max(1, int(cell.get("colspan", 1)))
            except (ValueError, TypeError):
                colspan = 1
            try:
                rowspan = max(1, int(cell.get("rowspan", 1)))
            except (ValueError, TypeError):
                rowspan = 1

            for dc in range(colspan):
                row_vals.append(cell_text if dc == 0 else "")
                for dr in range(1, rowspan):
                    occupied[(r_idx + dr, c_idx + dc)] = cell_text if dc == 0 else ""
            c_idx += colspan

        while (r_idx, c_idx) in occupied:
            row_vals.append(occupied.pop((r_idx, c_idx)))
            c_idx += 1

        if any(row_vals):
            grid.append(row_vals)
            max_cols = max(max_cols, len(row_vals))

    if not grid or max_cols == 0:
        return None

    padded = [r + [""] * (max_cols - len(r)) for r in grid]
    if header_row_indices:
        headers = [padded[i] for i in range(len(padded)) if i in header_row_indices]
        body = [padded[i] for i in range(len(padded)) if i not in header_row_indices]
    else:
        headers = [padded[0]]
        body = padded[1:] if len(padded) > 1 else []

    return TableData(
        headers=headers,
        rows=body,
        row_count=len(body),
        col_count=max_cols,
        table_index_on_page=table_index,
        bbox=None,
        caption=caption,
    )


def _linearize_table(tbl: TableData) -> str:
    lines: list[str] = []
    if tbl.caption:
        lines.append(f"Caption: {tbl.caption}")
    lines.extend(" | ".join(h) for h in tbl.headers if any(h))
    lines.extend(" | ".join(r) for r in tbl.rows)
    return "\n".join(lines).strip()


def _resolve_html_anchor(tag: Tag, fallback_idx: int) -> str:
    """Return nearest explicit HTML id/name anchor, or deterministic DOM fallback."""
    if tag.get("id"):
        return f"#{str(tag['id']).strip()}"
    if tag.get("name"):
        return f"#{str(tag['name']).strip()}"
    for parent in tag.parents:
        if isinstance(parent, Tag):
            if parent.get("id"):
                return f"#{str(parent['id']).strip()}"
            if parent.get("name"):
                return f"#{str(parent['name']).strip()}"
    return f"#dom_block_{fallback_idx}"


def parse_html_ixbrl_document(registry_row: dict[str, str]) -> NormalizedDocument:
    """Execute Pipeline B on a single SEC HTML/iXBRL Form 10-K filing."""
    start_time = time.perf_counter()
    document_id = registry_row["document_id"]
    file_path = Path(registry_row["local_file_path"])
    expected_sha = registry_row["sha256_checksum"]
    sec_accession = registry_row.get("SEC_accession_number") or None

    logger.info(
        "Starting HTML/iXBRL ingestion",
        extra={"document_id": document_id, "source_format": "HTML_IXBRL", "pipeline": "html_ixbrl_pipeline", "event": "ingestion_started"},
    )

    validated: ValidatedHTMLInfo = validate_html_file(
        file_path=file_path,
        expected_sha256=expected_sha,
        expected_company=registry_row["company_name"],
        expected_accession=sec_accession,
    )

    warnings: list[str] = []
    if not validated.has_closing_html:
        warnings.append("HTML document is missing closing </html> tag; parsed with lxml recovery mode")
    if not validated.company_verified:
        warnings.append(f"Expected company name '{registry_row['company_name']}' not detected in HTML")

    raw_bytes = file_path.read_bytes()
    parser = etree.HTMLParser(recover=True, huge_tree=True)
    lxml_root = etree.fromstring(raw_bytes, parser=parser)

    # 1. Extract iXBRL facts BEFORE stripping <ix:header>
    ixbrl_facts, ixbrl_warnings = extract_ixbrl_facts(
        root=lxml_root,
        document_id=document_id,
        sec_accession_number=sec_accession,
    )
    warnings.extend(ixbrl_warnings)

    # 2. Parse with BeautifulSoup (lxml backend) and strip non-content tags
    soup = BeautifulSoup(raw_bytes, "lxml")
    for tag_name in NON_CONTENT_TAGS:
        for el in soup.find_all(tag_name):
            el.decompose()
    for hidden_ix in soup.find_all(lambda t: isinstance(t, Tag) and t.name and t.name.lower() in ("ix:header", "ix:hidden")):
        if hidden_ix.name is not None:
            hidden_ix.decompose()

    # 3. Traverse document in order: headings, tables, paragraphs/narrative blocks
    content_blocks: list[ContentBlock] = []
    current_part = "Form 10-K"
    current_section = "Cover & Table of Contents"
    block_idx = 0
    table_idx = 0

    body = soup.body if soup.body else soup
    seen_elements: set[int] = set()

    for elem in body.find_all(["h1", "h2", "h3", "h4", "table", "p", "div"]):
        if id(elem) in seen_elements:
            continue

        # Skip elements nested inside an already-processed table
        if elem.find_parent("table") is not None:
            continue

        if elem.name == "table":
            # Mark descendant elements as seen so we don't duplicate table cells as narrative
            for desc in elem.find_all(["p", "div", "h1", "h2", "h3", "h4"]):
                seen_elements.add(id(desc))

            tbl_data = _extract_html_table(elem, table_index=table_idx)
            if tbl_data is None:
                continue
            table_idx += 1
            block_idx += 1
            anchor = _resolve_html_anchor(elem, block_idx)
            content_blocks.append(
                ContentBlock(
                    block_id=f"{document_id}_t{table_idx:04d}",
                    content_type=ContentType.TABLE,
                    section_title=current_section,
                    section_hierarchy=[current_part, current_section],
                    statement_scope=StatementScope.CONSOLIDATED,
                    text=_linearize_table(tbl_data),
                    table_data=tbl_data,
                    source_reference=SourceReference(
                        document_id=document_id,
                        citation_reference_type=CitationReferenceType.SECTION_AND_HTML_ANCHOR,
                        page_number=None,
                        html_anchor=anchor,
                        sec_accession_number=sec_accession,
                    ),
                )
            )
            continue

        # For <div>, only emit leaf-like divs that don't wrap child <p>/<table>/<div> blocks
        if elem.name == "div" and elem.find(["p", "table", "div", "h1", "h2", "h3", "h4"]) is not None:
            continue

        text = _clean_text(elem.get_text(" "))
        if not text:
            continue

        # Detect heading / 10-K Part or Item section transitions
        is_heading = elem.name in ("h1", "h2", "h3", "h4") or (
            len(text) <= 140 and bool(ITEM_HEADING_RE.match(text))
        )
        if is_heading:
            if text.lower().startswith("part "):
                current_part = text[:120]
            else:
                current_section = text[:160]

        block_idx += 1
        anchor = _resolve_html_anchor(elem, block_idx)
        content_blocks.append(
            ContentBlock(
                block_id=f"{document_id}_b{block_idx:05d}",
                content_type=ContentType.TEXT_BLOCK,
                section_title=current_section,
                section_hierarchy=[current_part, current_section],
                statement_scope=StatementScope.CONSOLIDATED,
                text=text,
                table_data=None,
                source_reference=SourceReference(
                    document_id=document_id,
                    citation_reference_type=CitationReferenceType.SECTION_AND_HTML_ANCHOR,
                    page_number=None,
                    html_anchor=anchor,
                    sec_accession_number=sec_accession,
                ),
            )
        )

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
        sec_accession_number=sec_accession,
        page_count=None,
        file_size_bytes=validated.file_size_bytes,
        pdf_metadata={},
    )

    normalized = NormalizedDocument(
        document_id=document_id,
        company_name=registry_row["company_name"],
        ticker_symbol=registry_row["ticker_symbol"],
        fiscal_year=registry_row["fiscal_year"],
        source_format=SourceFormat.HTML_IXBRL,
        extraction_status=status,
        metadata=doc_metadata,
        content_blocks=content_blocks,
        page_summaries=[],
        ixbrl_facts=ixbrl_facts,
        extraction_warnings=warnings,
    )

    logger.info(
        "Completed HTML/iXBRL ingestion",
        extra={
            "document_id": document_id,
            "source_format": "HTML_IXBRL",
            "pipeline": "html_ixbrl_pipeline",
            "event": "ingestion_completed",
            "duration_ms": duration_ms,
            "blocks_extracted": len(content_blocks),
            "tables_extracted": table_idx,
            "warnings_count": len(warnings),
        },
    )
    return normalized
