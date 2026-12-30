"""Strategy B: Financial table-aware chunker with header-preserving row-group splits."""

from __future__ import annotations

from backend.app.chunking.base import (
    HARD_MAX_TOKENS,
    TABLE_MAX_TOKENS,
    ChunkerDraft,
    UnchunkableRecord,
    citation_fields_from_block,
)
from backend.app.chunking.tokenizer import TokenizerInterface
from backend.app.schemas.chunk import ChunkType
from backend.app.schemas.normalized_document import ContentBlock, NormalizedDocument


def _build_table_header_prefix(doc: NormalizedDocument, block: ContentBlock) -> list[str]:
    tbl = block.table_data
    assert tbl is not None
    lines = [
        f"[{doc.company_name} | {doc.fiscal_year} | {block.statement_scope.value} | "
        f"{doc.metadata.reporting_currency} | {doc.metadata.reporting_period_start} to {doc.metadata.reporting_period_end}]",
        f"Table ID: {block.block_id} | Section: {block.section_title}",
    ]
    if tbl.caption:
        lines.append(f"Caption: {tbl.caption}")
    for h_row in tbl.headers:
        if any(h_row):
            lines.append(" | ".join(h_row))
    return lines


def chunk_table_block(
    doc: NormalizedDocument,
    block: ContentBlock,
    tokenizer: TokenizerInterface,
) -> tuple[list[ChunkerDraft], list[UnchunkableRecord]]:
    """Chunk a single structured table block, preserving headers and never splitting a row."""
    drafts: list[ChunkerDraft] = []
    unchunkable: list[UnchunkableRecord] = []

    tbl = block.table_data
    if tbl is None:
        unchunkable.append(
            UnchunkableRecord(
                document_id=doc.document_id,
                record_id=block.block_id,
                record_type="table",
                reason="Missing table_data payload",
            )
        )
        return drafts, unchunkable

    prefix_lines = _build_table_header_prefix(doc, block)
    row_lines = [" | ".join(r) for r in tbl.rows if any(r)]
    p_num, p_nums, anchor = citation_fields_from_block(doc, [block])

    # If no body rows (header-only table), emit single chunk if valid
    full_lines = prefix_lines + row_lines
    full_text = "\n".join(full_lines).strip()
    full_tokens = tokenizer.count_tokens(full_text)

    if full_tokens <= TABLE_MAX_TOKENS:
        drafts.append(
            ChunkerDraft(
                chunk_type=ChunkType.TABLE,
                content=full_text,
                token_count=full_tokens,
                section_title=block.section_title,
                section_hierarchy=block.section_hierarchy or [block.statement_scope.value, block.section_title],
                reporting_basis=block.statement_scope,
                page_number=p_num,
                page_numbers=p_nums,
                html_anchor=anchor,
                table_id=block.block_id,
                source_block_ids=[block.block_id],
                metadata={
                    "table_part": 1,
                    "table_total_parts": 1,
                    "row_count": tbl.row_count,
                    "col_count": tbl.col_count,
                    "caption": tbl.caption,
                },
            )
        )
        return drafts, unchunkable

    # Split oversized table by row groups without ever splitting a single row
    prefix_text = "\n".join(prefix_lines)
    if tokenizer.count_tokens(prefix_text) >= HARD_MAX_TOKENS:
        unchunkable.append(
            UnchunkableRecord(
                document_id=doc.document_id,
                record_id=block.block_id,
                record_type="table",
                reason="Table header/caption alone exceeds HARD_MAX_TOKENS",
                token_count=tokenizer.count_tokens(prefix_text),
            )
        )
        return drafts, unchunkable

    row_groups: list[list[str]] = []
    cur_rows: list[str] = []
    for r_line in row_lines:
        cand_text = "\n".join(prefix_lines + cur_rows + [r_line])
        cand_tokens = tokenizer.count_tokens(cand_text)
        if cur_rows and (cand_tokens > TABLE_MAX_TOKENS or len(cur_rows) >= 12):
            row_groups.append(cur_rows)
            cur_rows = [r_line]
        elif not cur_rows and cand_tokens > HARD_MAX_TOKENS:
            # Single row exceeds HARD_MAX_TOKENS — report rather than silently truncating
            unchunkable.append(
                UnchunkableRecord(
                    document_id=doc.document_id,
                    record_id=block.block_id,
                    record_type="table_row",
                    reason="Single table row + repeated headers exceeds HARD_MAX_TOKENS",
                    token_count=cand_tokens,
                )
            )
        else:
            cur_rows.append(r_line)

    if cur_rows:
        row_groups.append(cur_rows)

    total_parts = len(row_groups)
    for part_idx, r_grp in enumerate(row_groups, start=1):
        part_header = f"{prefix_lines[0]}\n{prefix_lines[1]} (Part {part_idx}/{total_parts})"
        part_lines = [part_header] + prefix_lines[2:] + r_grp
        part_text = "\n".join(part_lines).strip()
        tok_count = tokenizer.count_tokens(part_text)
        if tok_count > HARD_MAX_TOKENS:
            unchunkable.append(
                UnchunkableRecord(
                    document_id=doc.document_id,
                    record_id=block.block_id,
                    record_type="table_part",
                    reason=f"Table part {part_idx} exceeds HARD_MAX_TOKENS",
                    token_count=tok_count,
                )
            )
            continue
        drafts.append(
            ChunkerDraft(
                chunk_type=ChunkType.TABLE,
                content=part_text,
                token_count=tok_count,
                section_title=block.section_title,
                section_hierarchy=block.section_hierarchy or [block.statement_scope.value, block.section_title],
                reporting_basis=block.statement_scope,
                page_number=p_num,
                page_numbers=p_nums,
                html_anchor=anchor,
                table_id=block.block_id,
                source_block_ids=[block.block_id],
                metadata={
                    "table_part": part_idx,
                    "table_total_parts": total_parts,
                    "row_count": len(r_grp),
                    "col_count": tbl.col_count,
                    "caption": tbl.caption,
                },
            )
        )

    return drafts, unchunkable
