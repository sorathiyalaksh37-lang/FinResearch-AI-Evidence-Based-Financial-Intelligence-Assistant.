"""Strategy A: Heading-aware and statement-scope-aware narrative text chunker."""

from __future__ import annotations

from backend.app.chunking.base import (
    HARD_MAX_TOKENS,
    NARRATIVE_OVERLAP_TOKENS,
    TARGET_MAX_TOKENS,
    ChunkerDraft,
    UnchunkableRecord,
    citation_fields_from_block,
    make_context_header,
    split_sentences,
)
from backend.app.chunking.tokenizer import TokenizerInterface
from backend.app.schemas.chunk import ChunkType
from backend.app.schemas.normalized_document import ContentBlock, NormalizedDocument


def _split_long_sentence_by_tokens(
    sentence: str,
    max_body_tokens: int,
    tokenizer: TokenizerInterface,
    overlap_tokens: int = 10,
) -> list[str]:
    """Fallback splitter used ONLY when a single sentence exceeds max_body_tokens."""
    if overlap_tokens == 0:
        words = sentence.split()
        if not words:
            return []
        parts: list[str] = []
        cur: list[str] = []
        for w in words:
            cand = " ".join(cur + [w])
            if cur and tokenizer.count_tokens(cand) > max_body_tokens:
                parts.append(" ".join(cur))
                cur = [w]
            elif not cur and tokenizer.count_tokens(w) > max_body_tokens:
                ids = tokenizer.encode(w)
                for start in range(0, len(ids), max(1, max_body_tokens)):
                    piece = tokenizer.decode(ids[start : start + max_body_tokens])
                    if piece:
                        parts.append(piece)
                cur = []
            else:
                cur.append(w)
        if cur:
            parts.append(" ".join(cur))
        return parts

    ids = tokenizer.encode(sentence)
    if len(ids) <= max_body_tokens:
        return [sentence]
    parts = []
    step = max(1, max_body_tokens - max(0, overlap_tokens))
    for start in range(0, len(ids), step):
        piece = tokenizer.decode(ids[start : start + max_body_tokens])
        if piece:
            parts.append(piece)
    return parts


def chunk_narrative_blocks(
    doc: NormalizedDocument,
    blocks: list[ContentBlock],
    tokenizer: TokenizerInterface,
    chunk_type: ChunkType = ChunkType.NARRATIVE,
    extra_metadata: dict | None = None,
) -> tuple[list[ChunkerDraft], list[UnchunkableRecord]]:
    """Merge compatible narrative blocks and split oversized blocks with sentence-aligned overlap."""
    drafts: list[ChunkerDraft] = []
    unchunkable: list[UnchunkableRecord] = []

    if not blocks:
        return drafts, unchunkable

    # Group consecutive blocks sharing (section_title, statement_scope)
    groups: list[list[ContentBlock]] = []
    for blk in blocks:
        if not blk.text.strip():
            continue
        if (
            groups
            and groups[-1][0].section_title == blk.section_title
            and groups[-1][0].statement_scope == blk.statement_scope
        ):
            groups[-1].append(blk)
        else:
            groups.append([blk])

    for grp in groups:
        section_title = grp[0].section_title or "Document Body"
        scope = grp[0].statement_scope
        hierarchy = grp[0].section_hierarchy or [scope.value, section_title]
        header = make_context_header(doc, scope, section_title)
        header_tokens = tokenizer.count_tokens(header + "\n")
        max_body_tokens = max(50, HARD_MAX_TOKENS - header_tokens)
        target_body_tokens = max(50, min(TARGET_MAX_TOKENS - header_tokens, max_body_tokens))

        # Build sentence units paired with their originating block
        units: list[tuple[str, ContentBlock]] = []
        for blk in grp:
            for sent in split_sentences(blk.text):
                if tokenizer.count_tokens(header + "\n" + sent) > HARD_MAX_TOKENS:
                    for sub in _split_long_sentence_by_tokens(sent, max_body_tokens, tokenizer):
                        units.append((sub, blk))
                else:
                    units.append((sent, blk))

        if not units:
            continue

        cur_units: list[tuple[str, ContentBlock]] = []
        for sent, blk in units:
            candidate_body = " ".join([u[0] for u in cur_units] + [sent]).strip()
            candidate_full = f"{header}\n{candidate_body}"
            cand_tokens = tokenizer.count_tokens(candidate_full)

            if cur_units and cand_tokens > target_body_tokens:
                # Flush current chunk
                body_text = " ".join(u[0] for u in cur_units).strip()
                full_text = f"{header}\n{body_text}"
                tok_count = tokenizer.count_tokens(full_text)
                src_blocks = list({u[1].block_id: u[1] for u in cur_units}.values())
                p_num, p_nums, anchor = citation_fields_from_block(doc, src_blocks)
                drafts.append(
                    ChunkerDraft(
                        chunk_type=chunk_type,
                        content=full_text,
                        token_count=tok_count,
                        section_title=section_title,
                        section_hierarchy=hierarchy,
                        reporting_basis=scope,
                        page_number=p_num,
                        page_numbers=p_nums,
                        html_anchor=anchor,
                        source_block_ids=[b.block_id for b in src_blocks],
                        metadata=dict(extra_metadata or {}),
                    )
                )

                # Sentence-aligned overlap (~NARRATIVE_OVERLAP_TOKENS)
                overlap_units: list[tuple[str, ContentBlock]] = []
                overlap_toks = 0
                for u_sent, u_blk in reversed(cur_units):
                    u_len = len(tokenizer.encode(u_sent))
                    if overlap_units and overlap_toks + u_len > NARRATIVE_OVERLAP_TOKENS:
                        break
                    overlap_units.insert(0, (u_sent, u_blk))
                    overlap_toks += u_len
                    if overlap_toks >= NARRATIVE_OVERLAP_TOKENS:
                        break

                # Ensure adding new sentence with overlap still fits HARD_MAX_TOKENS
                while overlap_units and tokenizer.count_tokens(
                    f"{header}\n" + " ".join([u[0] for u in overlap_units] + [sent])
                ) > HARD_MAX_TOKENS:
                    overlap_units.pop(0)

                cur_units = overlap_units + [(sent, blk)]
            else:
                cur_units.append((sent, blk))

        if cur_units:
            body_text = " ".join(u[0] for u in cur_units).strip()
            full_text = f"{header}\n{body_text}"
            tok_count = tokenizer.count_tokens(full_text)
            if tok_count <= HARD_MAX_TOKENS:
                src_blocks = list({u[1].block_id: u[1] for u in cur_units}.values())
                p_num, p_nums, anchor = citation_fields_from_block(doc, src_blocks)
                drafts.append(
                    ChunkerDraft(
                        chunk_type=chunk_type,
                        content=full_text,
                        token_count=tok_count,
                        section_title=section_title,
                        section_hierarchy=hierarchy,
                        reporting_basis=scope,
                        page_number=p_num,
                        page_numbers=p_nums,
                        html_anchor=anchor,
                        source_block_ids=[b.block_id for b in src_blocks],
                        metadata=dict(extra_metadata or {}),
                    )
                )
            else:
                unchunkable.append(
                    UnchunkableRecord(
                        document_id=doc.document_id,
                        record_id=cur_units[0][1].block_id,
                        record_type="narrative_block",
                        reason="Exceeded HARD_MAX_TOKENS after sentence splitting",
                        token_count=tok_count,
                    )
                )

    return drafts, unchunkable
