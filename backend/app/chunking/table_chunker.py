"""Strategy B: Financial table-aware chunker with row-group, column-group, and cell fallbacks."""

from __future__ import annotations

from backend.app.chunking.base import (
    HARD_MAX_TOKENS,
    TABLE_MAX_TOKENS,
    ChunkerDraft,
    UnchunkableRecord,
    citation_fields_from_block,
    split_sentences,
)
from backend.app.chunking.narrative_chunker import _split_long_sentence_by_tokens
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


def _emit_table_draft(
    doc: NormalizedDocument,
    block: ContentBlock,
    content: str,
    tok_count: int,
    part_idx: int,
    total_parts: int,
    row_count: int,
    col_count: int,
    p_num: int | None,
    p_nums: list[int],
    anchor: str | None,
    extra_meta: dict | None = None,
) -> ChunkerDraft:
    tbl = block.table_data
    assert tbl is not None
    meta = {
        "table_part": part_idx,
        "table_total_parts": total_parts,
        "row_count": row_count,
        "col_count": col_count,
        "caption": tbl.caption,
    }
    if extra_meta:
        meta.update(extra_meta)
    return ChunkerDraft(
        chunk_type=ChunkType.TABLE,
        content=content,
        token_count=tok_count,
        section_title=block.section_title,
        section_hierarchy=block.section_hierarchy or [block.statement_scope.value, block.section_title],
        reporting_basis=block.statement_scope,
        page_number=p_num,
        page_numbers=p_nums,
        html_anchor=anchor,
        table_id=block.block_id,
        source_block_ids=[block.block_id],
        metadata=meta,
    )


def _split_wide_row_by_columns(
    doc: NormalizedDocument,
    block: ContentBlock,
    row: list[str],
    tokenizer: TokenizerInterface,
    p_num: int | None,
    p_nums: list[int],
    anchor: str | None,
) -> tuple[list[ChunkerDraft], list[UnchunkableRecord]]:
    """Fallback 1: Split a wide multi-column row into column groups repeating col[0] row label + headers."""
    tbl = block.table_data
    assert tbl is not None
    if len(row) <= 1:
        return _split_long_cells_in_row(doc, block, row, [0], tokenizer, p_num, p_nums, anchor)
    base_meta_lines = _build_table_header_prefix(doc, block)[:2]
    if tbl.caption:
        base_meta_lines.append(f"Caption: {tbl.caption}")

    row_label = row[0] if row else ""
    headers_0 = [h[0] if h else "" for h in tbl.headers]
    col_groups: list[list[int]] = []
    cur_cols: list[int] = []

    for c_i in range(1, len(row)):
        cand_cols = cur_cols + [c_i]
        hdr_lines = [" | ".join([headers_0[r_i]] + [tbl.headers[r_i][ci] if ci < len(tbl.headers[r_i]) else "" for ci in cand_cols]) for r_i in range(len(tbl.headers))]
        row_line = " | ".join([row_label] + [row[ci] for ci in cand_cols])
        cand_text = "\n".join([base_meta_lines[0], f"{base_meta_lines[1]} (ColGroup 99/99)"] + base_meta_lines[2:] + hdr_lines + [row_line])
        if cur_cols and tokenizer.count_tokens(cand_text) > TABLE_MAX_TOKENS:
            col_groups.append(cur_cols)
            cur_cols = [c_i]
        else:
            cur_cols.append(c_i)
    if cur_cols:
        col_groups.append(cur_cols)

    drafts: list[ChunkerDraft] = []
    unchunkable: list[UnchunkableRecord] = []
    total_cg = len(col_groups)
    emitted_col0 = False

    for cg_i, cols in enumerate(col_groups, start=1):
        hdr_lines = [" | ".join([headers_0[r_i]] + [tbl.headers[r_i][ci] if ci < len(tbl.headers[r_i]) else "" for ci in cols]) for r_i in range(len(tbl.headers))]
        row_line = " | ".join([row_label] + [row[ci] for ci in cols])
        cg_text = "\n".join([base_meta_lines[0], f"{base_meta_lines[1]} (ColGroup {cg_i}/{total_cg})"] + base_meta_lines[2:] + hdr_lines + [row_line]).strip()
        toks = tokenizer.count_tokens(cg_text)
        if toks <= HARD_MAX_TOKENS:
            emitted_col0 = True
            drafts.append(
                _emit_table_draft(
                    doc, block, cg_text, toks, cg_i, total_cg, 1, len(cols) + 1,
                    p_num, p_nums, anchor, {"split_strategy": "column_group", "col_indices": [0] + cols},
                )
            )
        else:
            # Fallback 2: Long narrative cell inside row — always include col 0 if not yet emitted
            target_cols = ([0] + cols) if not emitted_col0 else cols
            emitted_col0 = True
            c_drafts, c_unc = _split_long_cells_in_row(
                doc, block, row, target_cols, tokenizer, p_num, p_nums, anchor,
            )
            drafts.extend(c_drafts)
            unchunkable.extend(c_unc)
    return drafts, unchunkable


def _split_long_cells_in_row(
    doc: NormalizedDocument,
    block: ContentBlock,
    row: list[str],
    col_indices: list[int],
    tokenizer: TokenizerInterface,
    p_num: int | None,
    p_nums: list[int],
    anchor: str | None,
) -> tuple[list[ChunkerDraft], list[UnchunkableRecord]]:
    """Fallback 2: Serialize long narrative cells with repeated table & column headers."""
    tbl = block.table_data
    assert tbl is not None
    base_lines = _build_table_header_prefix(doc, block)[:2]
    if tbl.caption:
        base_lines.append(f"Caption: {tbl.caption}")
    row_label = row[0] if row else ""
    row_hdr = " / ".join(h[0] for h in tbl.headers if h and h[0]) or "Row"
    if len(row_hdr) > 80:
        row_hdr = row_hdr[:77] + "..."
    drafts: list[ChunkerDraft] = []
    unchunkable: list[UnchunkableRecord] = []

    for ci in col_indices:
        cell_val = row[ci] if ci < len(row) else ""
        if not cell_val.strip():
            continue
        col_hdr = " / ".join(h[ci] for h in tbl.headers if ci < len(h) and h[ci]) or f"Column {ci}"
        if len(col_hdr) > 120:
            col_hdr = col_hdr[:117] + "..."
        if ci == 0:
            cell_prefix = (
                f"{base_lines[0]}\n{base_lines[1]} (Cell Detail)\n"
                f"Column: {col_hdr}"
            )
        else:
            cell_prefix = (
                f"{base_lines[0]}\n{base_lines[1]} (Cell Detail)\n"
                f"{row_hdr}: {row_label[:120]} | Column: {col_hdr}"
            )
        max_body = max(50, TABLE_MAX_TOKENS - tokenizer.count_tokens(cell_prefix + "\n"))
        units: list[str] = []
        for s in split_sentences(cell_val):
            if len(tokenizer.encode(s)) > max_body:
                units.extend(_split_long_sentence_by_tokens(s, max_body, tokenizer, overlap_tokens=0))
            else:
                units.append(s)

        parts: list[str] = []
        cur: list[str] = []
        for u in units:
            cand = " ".join(cur + [u]).strip()
            if cur and tokenizer.count_tokens(f"{cell_prefix}\n{cand}") > TABLE_MAX_TOKENS:
                parts.append(" ".join(cur).strip())
                cur = [u]
            else:
                cur.append(u)
        if cur:
            parts.append(" ".join(cur).strip())

        for p_i, pt in enumerate(parts, start=1):
            full_t = f"{cell_prefix} (Part {p_i}/{len(parts)})\n{pt}"
            toks = tokenizer.count_tokens(full_t)
            if toks <= HARD_MAX_TOKENS:
                drafts.append(
                    _emit_table_draft(
                        doc, block, full_t, toks, p_i, len(parts), 1, 1,
                        p_num, p_nums, anchor, {"split_strategy": "cell_sentence_split", "col_index": ci},
                    )
                )
            else:
                unchunkable.append(
                    UnchunkableRecord(
                        document_id=doc.document_id,
                        record_id=block.block_id,
                        record_type="table_cell",
                        reason="Table cell sub-part exceeds HARD_MAX_TOKENS",
                        token_count=toks,
                    )
                )
    return drafts, unchunkable


def chunk_table_block(
    doc: NormalizedDocument,
    block: ContentBlock,
    tokenizer: TokenizerInterface,
) -> tuple[list[ChunkerDraft], list[UnchunkableRecord]]:
    """Chunk a structured table block with row-group, column-group, and cell fallbacks."""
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

    full_text = "\n".join(prefix_lines + row_lines).strip()
    full_tokens = tokenizer.count_tokens(full_text)

    if full_tokens <= TABLE_MAX_TOKENS:
        drafts.append(
            _emit_table_draft(
                doc, block, full_text, full_tokens, 1, 1, tbl.row_count, tbl.col_count, p_num, p_nums, anchor,
            )
        )
        return drafts, unchunkable

    # Handle header-only oversized narrative boxes (rows == 0, headers > HARD_MAX_TOKENS)
    if not tbl.rows and tbl.headers:
        for h_row in tbl.headers:
            c_drafts, c_unc = _split_long_cells_in_row(
                doc, block, h_row, list(range(len(h_row))), tokenizer, p_num, p_nums, anchor,
            )
            drafts.extend(c_drafts)
            unchunkable.extend(c_unc)
        return drafts, unchunkable

    # Reserve ~15 tokens for " (Part XX/XX)" suffix when grouping rows
    part_budget = TABLE_MAX_TOKENS - 15
    row_groups: list[list[list[str]]] = []
    cur_rows: list[list[str]] = []

    for raw_row in tbl.rows:
        if not any(raw_row):
            continue
        r_line = " | ".join(raw_row)
        cand_text = "\n".join(prefix_lines + [" | ".join(r) for r in cur_rows] + [r_line])
        cand_tokens = tokenizer.count_tokens(cand_text)

        if cur_rows and (cand_tokens > part_budget or len(cur_rows) >= 12):
            row_groups.append(cur_rows)
            cur_rows = []
            cand_tokens = tokenizer.count_tokens("\n".join(prefix_lines + [r_line]))

        if not cur_rows and cand_tokens > part_budget:
            # Flush any prior row_groups? Already flushed. Split this wide/long row via Fallbacks 1 & 2
            w_drafts, w_unc = _split_wide_row_by_columns(doc, block, raw_row, tokenizer, p_num, p_nums, anchor)
            drafts.extend(w_drafts)
            unchunkable.extend(w_unc)
        else:
            cur_rows.append(raw_row)

    if cur_rows:
        row_groups.append(cur_rows)

    total_parts = len(row_groups)
    for part_idx, r_grp in enumerate(row_groups, start=1):
        part_header = f"{prefix_lines[0]}\n{prefix_lines[1]} (Part {part_idx}/{total_parts})"
        part_lines = [part_header] + prefix_lines[2:] + [" | ".join(r) for r in r_grp]
        part_text = "\n".join(part_lines).strip()
        tok_count = tokenizer.count_tokens(part_text)
        if tok_count <= HARD_MAX_TOKENS:
            drafts.append(
                _emit_table_draft(
                    doc, block, part_text, tok_count, part_idx, total_parts, len(r_grp), tbl.col_count, p_num, p_nums, anchor,
                )
            )
        else:
            for raw_row in r_grp:
                w_drafts, w_unc = _split_wide_row_by_columns(doc, block, raw_row, tokenizer, p_num, p_nums, anchor)
                drafts.extend(w_drafts)
                unchunkable.extend(w_unc)

    return drafts, unchunkable
