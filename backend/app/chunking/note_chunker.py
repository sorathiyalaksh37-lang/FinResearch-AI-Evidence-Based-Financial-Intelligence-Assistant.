"""Strategy D: Accounting-note chunker preserving note numbers, hierarchy, and table links."""

from __future__ import annotations

import re

from backend.app.chunking.base import (
    TABLE_MAX_TOKENS,
    ChunkerDraft,
    UnchunkableRecord,
    citation_fields_from_block,
    make_context_header,
)
from backend.app.chunking.narrative_chunker import chunk_narrative_blocks
from backend.app.chunking.table_chunker import chunk_table_block
from backend.app.chunking.tokenizer import TokenizerInterface
from backend.app.schemas.chunk import ChunkType
from backend.app.schemas.normalized_document import ContentBlock, ContentType, NormalizedDocument

NOTE_HEADING_RE = re.compile(r"^\s*(?:note\s+(\d+[a-z]?)|(\d+)\.\s+[A-Z])", re.IGNORECASE)


def extract_note_identifier(text: str) -> tuple[str | None, str]:
    """Return (note_number, note_heading) when a block starts an explicit accounting note."""
    first_line = text.strip().splitlines()[0].strip() if text.strip() else ""
    m = NOTE_HEADING_RE.match(first_line)
    if not m:
        return None, ""
    note_num = m.group(1) or m.group(2)
    return note_num, first_line[:140]


def is_note_section(block: ContentBlock) -> bool:
    """Return True if a ContentBlock belongs to Notes to Financial Statements or an explicit Note."""
    sec = (block.section_title or "").lower()
    if "notes to" in sec or "accounting policies" in sec:
        return True
    note_num, _ = extract_note_identifier(block.text)
    return note_num is not None


def chunk_accounting_notes(
    doc: NormalizedDocument,
    note_blocks: list[ContentBlock],
    tokenizer: TokenizerInterface,
) -> tuple[list[ChunkerDraft], list[UnchunkableRecord]]:
    """Chunk accounting note blocks without merging across distinct notes."""
    drafts: list[ChunkerDraft] = []
    unchunkable: list[UnchunkableRecord] = []

    if not note_blocks:
        return drafts, unchunkable

    # Partition blocks into individual note groups keyed by explicit note boundary + scope
    note_groups: list[tuple[str | None, str, list[ContentBlock]]] = []
    cur_num: str | None = None
    cur_heading = note_blocks[0].section_title
    cur_list: list[ContentBlock] = []

    for blk in note_blocks:
        n_num, n_head = extract_note_identifier(blk.text)
        scope_changed = cur_list and cur_list[0].statement_scope != blk.statement_scope
        new_note_started = n_num is not None and (n_num != cur_num or scope_changed)

        if cur_list and (new_note_started or scope_changed):
            note_groups.append((cur_num, cur_heading, cur_list))
            cur_list = []

        if n_num is not None:
            cur_num = n_num
            cur_heading = n_head
        elif not cur_list:
            cur_heading = blk.section_title

        cur_list.append(blk)

    if cur_list:
        note_groups.append((cur_num, cur_heading, cur_list))

    for n_num, n_head, grp_blocks in note_groups:
        scope = grp_blocks[0].statement_scope
        hierarchy = [scope.value, n_head]
        linked_table_ids = [b.block_id for b in grp_blocks if b.content_type == ContentType.TABLE]
        extra_meta = {
            "note_number": n_num,
            "note_heading": n_head,
            "linked_table_ids": linked_table_ids,
        }

        # Check if a short note + small inline table fits in one combined accounting_note chunk
        if len(grp_blocks) <= 6 and linked_table_ids:
            header = make_context_header(doc, scope, n_head)
            combined_body = "\n".join(b.text for b in grp_blocks if b.text.strip())
            combined_text = f"{header}\n{combined_body}"
            toks = tokenizer.count_tokens(combined_text)
            if toks <= TABLE_MAX_TOKENS:
                p_num, p_nums, anchor = citation_fields_from_block(doc, grp_blocks)
                drafts.append(
                    ChunkerDraft(
                        chunk_type=ChunkType.ACCOUNTING_NOTE,
                        content=combined_text,
                        token_count=toks,
                        section_title=n_head,
                        section_hierarchy=hierarchy,
                        reporting_basis=scope,
                        page_number=p_num,
                        page_numbers=p_nums,
                        html_anchor=anchor,
                        table_id=linked_table_ids[0] if len(linked_table_ids) == 1 else None,
                        source_block_ids=[b.block_id for b in grp_blocks],
                        metadata=extra_meta,
                    )
                )
                continue

        # Otherwise chunk narrative blocks as ACCOUNTING_NOTE and tables via TABLE chunker with note metadata
        narr_blocks = [b for b in grp_blocks if b.content_type == ContentType.TEXT_BLOCK]
        # Ensure narrative blocks inherit note heading for context
        normalized_narr = [
            b.model_copy(update={"section_title": n_head, "section_hierarchy": hierarchy})
            for b in narr_blocks
        ]
        n_drafts, n_unc = chunk_narrative_blocks(
            doc,
            normalized_narr,
            tokenizer,
            chunk_type=ChunkType.ACCOUNTING_NOTE,
            extra_metadata=extra_meta,
        )
        drafts.extend(n_drafts)
        unchunkable.extend(n_unc)

        for tbl_blk in (b for b in grp_blocks if b.content_type == ContentType.TABLE):
            t_drafts, t_unc = chunk_table_block(doc, tbl_blk, tokenizer)
            for td in t_drafts:
                td.metadata["note_number"] = n_num
                td.metadata["note_heading"] = n_head
            drafts.extend(t_drafts)
            unchunkable.extend(t_unc)

    return drafts, unchunkable
