"""Pre-flight PDF validation and metadata inspection using PyMuPDF."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pymupdf


class PDFValidationError(Exception):
    """Raised when a PDF fails integrity, checksum, or readability checks."""


@dataclass(frozen=True)
class ValidatedPDFInfo:
    file_path: Path
    file_size_bytes: int
    sha256_checksum: str
    page_count: int
    pdf_metadata: dict[str, Any]


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file without modifying it."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def validate_pdf_file(
    file_path: Path,
    expected_sha256: str | None = None,
    expected_page_count: int | None = None,
) -> ValidatedPDFInfo:
    """Validate existence, checksum, signature, encryption, and readability of a PDF."""
    if not file_path.exists() or not file_path.is_file():
        raise PDFValidationError(f"PDF file not found: {file_path}")

    file_size = file_path.stat().st_size
    if file_size == 0:
        raise PDFValidationError(f"PDF file is empty (0 bytes): {file_path}")

    with file_path.open("rb") as f:
        header = f.read(5)
    if header != b"%PDF-":
        raise PDFValidationError(f"Invalid PDF signature in {file_path}")

    actual_sha256 = compute_sha256(file_path)
    if expected_sha256 and actual_sha256.lower() != expected_sha256.lower():
        raise PDFValidationError(
            f"SHA-256 mismatch for {file_path}: expected {expected_sha256}, got {actual_sha256}"
        )

    try:
        doc = pymupdf.open(str(file_path))
    except Exception as exc:
        raise PDFValidationError(f"Failed to open PDF with PyMuPDF ({file_path}): {exc}") from exc

    try:
        if doc.is_encrypted:
            raise PDFValidationError(f"PDF is encrypted/password-protected: {file_path}")

        page_count = doc.page_count
        if page_count <= 0:
            raise PDFValidationError(f"PDF has no pages: {file_path}")

        if expected_page_count is not None and page_count != expected_page_count:
            raise PDFValidationError(
                f"Page count mismatch for {file_path}: expected {expected_page_count}, got {page_count}"
            )

        raw_meta = doc.metadata or {}
        cleaned_meta = {k: str(v) for k, v in raw_meta.items() if v is not None and str(v).strip()}
    finally:
        doc.close()

    return ValidatedPDFInfo(
        file_path=file_path,
        file_size_bytes=file_size,
        sha256_checksum=actual_sha256,
        page_count=page_count,
        pdf_metadata=cleaned_meta,
    )
