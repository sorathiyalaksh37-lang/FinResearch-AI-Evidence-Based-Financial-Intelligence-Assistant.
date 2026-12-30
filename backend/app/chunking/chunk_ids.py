"""Deterministic, highly collision-resistant chunk ID and content hash utilities."""

from __future__ import annotations

import hashlib


def compute_content_hash(content: str) -> str:
    """Return full SHA-256 hex digest of normalized chunk content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def build_chunk_id(
    document_id: str,
    chunk_type: str,
    chunk_index: int,
    source_sha256: str,
    page_or_anchor: str,
    content: str,
) -> str:
    """Build deterministic ID: ``{document_id}:{chunk_type}:{chunk_index:05d}:{short_sha12}``."""
    raw_key = f"{source_sha256}|{chunk_type}|{page_or_anchor}|{content}"
    short_sha12 = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:12]
    return f"{document_id}:{chunk_type}:{chunk_index:05d}:{short_sha12}"
