"""Token-length and tokenizer-consistency validation for DocumentChunk outputs."""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field

from backend.app.chunking.base import HARD_MAX_TOKENS, IXBRL_MAX_TOKENS, TABLE_MAX_TOKENS, TARGET_MAX_TOKENS, TARGET_MIN_TOKENS
from backend.app.chunking.tokenizer import TokenizerInterface
from backend.app.schemas.chunk import ChunkType, DocumentChunk


@dataclass
class TokenValidationResult:
    total_chunks: int = 0
    empty_chunks: list[str] = field(default_factory=list)
    oversized_chunks: list[tuple[str, int]] = field(default_factory=list)
    ixbrl_over_350: list[tuple[str, int]] = field(default_factory=list)
    intact_table_over_420: list[tuple[str, int]] = field(default_factory=list)
    split_table_over_420: list[tuple[str, int]] = field(default_factory=list)
    short_narrative_under_40: list[tuple[str, int]] = field(default_factory=list)
    narrative_in_target_300_380: int = 0
    narrative_total: int = 0
    token_count_mismatches: list[tuple[str, int, int]] = field(default_factory=list)
    min_tokens: int = 0
    median_tokens: float = 0.0
    mean_tokens: float = 0.0
    p95_tokens: int = 0
    p99_tokens: int = 0
    max_tokens: int = 0


def validate_chunk_tokens(
    chunks: list[DocumentChunk],
    tokenizer: TokenizerInterface | None = None,
) -> TokenValidationResult:
    """Validate token budgets, empty content, and stored vs recomputed token counts."""
    res = TokenValidationResult(total_chunks=len(chunks))
    if not chunks:
        return res

    counts: list[int] = []
    for c in chunks:
        if not c.content.strip():
            res.empty_chunks.append(c.chunk_id)

        actual_tok = tokenizer.count_tokens(c.content) if tokenizer is not None else c.token_count
        if tokenizer is not None and actual_tok != c.token_count:
            res.token_count_mismatches.append((c.chunk_id, c.token_count, actual_tok))

        counts.append(actual_tok)

        if actual_tok > HARD_MAX_TOKENS:
            res.oversized_chunks.append((c.chunk_id, actual_tok))

        if c.chunk_type == ChunkType.NARRATIVE:
            res.narrative_total += 1
            if TARGET_MIN_TOKENS <= actual_tok <= TARGET_MAX_TOKENS:
                res.narrative_in_target_300_380 += 1
            if actual_tok < 40:
                res.short_narrative_under_40.append((c.chunk_id, actual_tok))
        elif c.chunk_type == ChunkType.IXBRL_FACT_GROUP and actual_tok > IXBRL_MAX_TOKENS:
            res.ixbrl_over_350.append((c.chunk_id, actual_tok))
        elif c.chunk_type == ChunkType.TABLE and actual_tok > TABLE_MAX_TOKENS:
            if c.metadata.get("table_total_parts", 1) == 1:
                res.intact_table_over_420.append((c.chunk_id, actual_tok))
            else:
                res.split_table_over_420.append((c.chunk_id, actual_tok))

    sorted_c = sorted(counts)
    n = len(sorted_c)
    res.min_tokens = sorted_c[0]
    res.median_tokens = float(statistics.median(sorted_c))
    res.mean_tokens = round(float(statistics.mean(sorted_c)), 2)
    res.p95_tokens = sorted_c[min(n - 1, int(0.95 * n))]
    res.p99_tokens = sorted_c[min(n - 1, int(0.99 * n))]
    res.max_tokens = sorted_c[-1]
    return res
