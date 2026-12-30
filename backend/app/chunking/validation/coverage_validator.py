"""Source-to-chunk provenance and content coverage validator."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from backend.app.chunking.note_chunker import is_note_section
from backend.app.schemas.chunk import ChunkType, DocumentChunk
from backend.app.schemas.normalized_document import ContentType, NormalizedDocument


@dataclass
class CoverageValidationResult:
    source_text_blocks: int = 0
    covered_text_blocks: int = 0
    missing_text_blocks: list[str] = field(default_factory=list)
    source_tables: int = 0
    covered_tables: int = 0
    missing_tables: list[str] = field(default_factory=list)
    tables_with_missing_cells: list[tuple[str, list[str]]] = field(default_factory=list)
    tables_with_missing_headers: list[str] = field(default_factory=list)
    source_ixbrl_facts: int = 0
    covered_ixbrl_facts: int = 0
    missing_ixbrl_facts: list[str] = field(default_factory=list)
    ixbrl_missing_context_chunks: list[str] = field(default_factory=list)
    note_chunks_total: int = 0
    note_chunks_missing_hierarchy: list[str] = field(default_factory=list)


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def validate_document_coverage(
    doc: NormalizedDocument,
    chunks: list[DocumentChunk],
) -> CoverageValidationResult:
    """Audit narrative, table, iXBRL fact, and accounting-note coverage against source NormalizedDocument."""
    res = CoverageValidationResult()

    # 1. Text block coverage via source_block_ids
    src_text_ids = [
        b.block_id
        for b in doc.content_blocks
        if b.content_type == ContentType.TEXT_BLOCK and b.text.strip()
    ]
    covered_block_ids: set[str] = set()
    for c in chunks:
        covered_block_ids.update(c.source_block_ids)

    res.source_text_blocks = len(src_text_ids)
    res.missing_text_blocks = [bid for bid in src_text_ids if bid not in covered_block_ids]
    res.covered_text_blocks = res.source_text_blocks - len(res.missing_text_blocks)

    # 2. Table ID, header, and cell coverage
    src_tables = [b for b in doc.content_blocks if b.content_type == ContentType.TABLE]
    res.source_tables = len(src_tables)

    chunks_by_table: dict[str, list[DocumentChunk]] = {}
    for c in chunks:
        if c.table_id:
            chunks_by_table.setdefault(c.table_id, []).append(c)

    for tb in src_tables:
        t_chunks = chunks_by_table.get(tb.block_id, [])
        # Also allow note_chunker combined chunks where table_id is in linked_table_ids or source_block_ids
        if not t_chunks:
            t_chunks = [c for c in chunks if tb.block_id in c.source_block_ids]
        if not t_chunks:
            res.missing_tables.append(tb.block_id)
            continue

        res.covered_tables += 1
        non_cell_text = _norm_ws(" ".join(c.content for c in t_chunks if c.metadata.get("split_strategy") != "cell_sentence_split"))
        cell_chunks_by_col: dict[int, list[DocumentChunk]] = {}
        for c in t_chunks:
            if c.metadata.get("split_strategy") == "cell_sentence_split" and "col_index" in c.metadata:
                cell_chunks_by_col.setdefault(int(c.metadata["col_index"]), []).append(c)

        reconstructed_cols: dict[int, str] = {}
        for ci, chs in cell_chunks_by_col.items():
            chs_sorted = sorted(chs, key=lambda x: x.metadata.get("table_part", 0))
            reconstructed_cols[ci] = _norm_ws(
                " ".join(" ".join(ch.content.splitlines()[3:]).strip() for ch in chs_sorted)
            )

        combined = _norm_ws(" ".join([non_cell_text] + list(reconstructed_cols.values())))

        if tb.table_data:
            # Check headers (if non-empty)
            for h_row in tb.table_data.headers:
                for h_cell in h_row:
                    hc = _norm_ws(h_cell)
                    if hc and len(hc) <= 80 and hc not in _norm_ws(" ".join(c.content for c in t_chunks)):
                        if tb.block_id not in res.tables_with_missing_headers:
                            res.tables_with_missing_headers.append(tb.block_id)
                        break

            # Check all non-empty data cells
            missing_cells: list[str] = []
            for r in tb.table_data.rows:
                for c_i, cell in enumerate(r):
                    cv = _norm_ws(cell)
                    if not cv:
                        continue
                    col_recon = reconstructed_cols.get(c_i, "")
                    if cv not in combined and cv.lower() not in col_recon.lower():
                        missing_cells.append(cv[:60])
            if missing_cells:
                res.tables_with_missing_cells.append((tb.block_id, missing_cells[:5]))

    # 3. iXBRL fact coverage & context traceability
    src_fact_ids = list(
        dict.fromkeys(
            (f["fact_id"] if isinstance(f, dict) else f.fact_id)
            for f in doc.ixbrl_facts
            if (f.get("fact_id") if isinstance(f, dict) else f.fact_id)
        )
    )
    res.source_ixbrl_facts = len(src_fact_ids)

    covered_fact_ids: set[str] = set()
    for c in chunks:
        if c.chunk_type == ChunkType.IXBRL_FACT_GROUP:
            covered_fact_ids.update(c.ixbrl_fact_ids)
            if not c.metadata.get("context_ref") or not c.metadata.get("period_type"):
                res.ixbrl_missing_context_chunks.append(c.chunk_id)

    res.missing_ixbrl_facts = [fid for fid in src_fact_ids if fid not in covered_fact_ids]
    res.covered_ixbrl_facts = res.source_ixbrl_facts - len(res.missing_ixbrl_facts)

    # 4. Accounting-note hierarchy check
    for c in chunks:
        if c.chunk_type == ChunkType.ACCOUNTING_NOTE:
            res.note_chunks_total += 1
            if not c.section_title.strip() or not c.section_hierarchy:
                res.note_chunks_missing_hierarchy.append(c.chunk_id)

    return res
