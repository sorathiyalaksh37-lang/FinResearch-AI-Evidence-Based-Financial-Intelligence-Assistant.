"""Exact and explainable near-duplicate chunk detection (without embeddings or deletion)."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass, field

from backend.app.schemas.chunk import ChunkType, DocumentChunk


@dataclass
class DuplicateValidationResult:
    total_chunks: int = 0
    exact_duplicate_groups: list[list[str]] = field(default_factory=list)
    near_duplicate_pairs: list[tuple[str, str, float, str]] = field(default_factory=list)


def _strip_context_header(content: str) -> str:
    """Strip the prepended `[Company | FY | Scope | ...]` header before similarity comparison."""
    lines = content.splitlines()
    if lines and lines[0].startswith("[") and lines[0].endswith("]"):
        lines = lines[1:]
    return re.sub(r"\s+", " ", " ".join(lines)).strip().lower()


def _word_shingles(text: str, k: int = 4) -> set[str]:
    words = text.split()
    if len(words) < k:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def _classify_near_dup(c1: DocumentChunk, c2: DocumentChunk) -> str:
    if c1.chunk_type == ChunkType.NARRATIVE and c2.chunk_type == ChunkType.NARRATIVE:
        if abs(c1.chunk_index - c2.chunk_index) == 1 and c1.section_title == c2.section_title:
            return "intentional_narrative_overlap"
    if c1.table_id and c1.table_id == c2.table_id:
        return "repeated_table_headers_same_table"
    if c1.reporting_basis != c2.reporting_basis:
        return "cross_scope_disclosure_repetition"
    return "legitimate_or_candidate_repetition"


def detect_duplicates(
    chunks: list[DocumentChunk],
    near_dup_threshold: float = 0.85,
) -> DuplicateValidationResult:
    """Detect exact body duplicates and explainable Jaccard shingle near-duplicates."""
    res = DuplicateValidationResult(total_chunks=len(chunks))

    by_body_hash: dict[str, list[str]] = defaultdict(list)
    shingles_by_idx: list[tuple[DocumentChunk, set[str]]] = []

    for c in chunks:
        body = _strip_context_header(c.content)
        h = hashlib.sha256(body.encode("utf-8")).hexdigest()
        by_body_hash[h].append(c.chunk_id)
        shingles_by_idx.append((c, _word_shingles(body, k=4)))

    res.exact_duplicate_groups = [ids for ids in by_body_hash.values() if len(ids) > 1]

    # Compare within same (document_id, chunk_type) for tractable explainable similarity
    by_bucket: dict[tuple[str, str], list[tuple[DocumentChunk, set[str]]]] = defaultdict(list)
    for c, sh in shingles_by_idx:
        if len(sh) >= 8:  # skip tiny headers/lines
            by_bucket[(c.document_id, c.chunk_type.value)].append((c, sh))

    for bucket in by_bucket.values():
        n = len(bucket)
        for i in range(n):
            c1, s1 = bucket[i]
            # Compare against nearby chunks (window of 15) + same-section chunks
            for j in range(i + 1, min(n, i + 16)):
                c2, s2 = bucket[j]
                if c1.chunk_id == c2.chunk_id:
                    continue
                inter = len(s1 & s2)
                if inter == 0:
                    continue
                union = len(s1 | s2)
                sim = inter / union if union else 0.0
                if sim >= near_dup_threshold:
                    reason = _classify_near_dup(c1, c2)
                    res.near_duplicate_pairs.append((c1.chunk_id, c2.chunk_id, round(sim, 3), reason))

    return res
