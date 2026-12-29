"""Pre-flight HTML/iXBRL validation for SEC Form 10-K filings."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from backend.app.ingestion.pdf_validator import compute_sha256


class HTMLValidationError(Exception):
    """Raised when an HTML/iXBRL filing fails integrity or structure checks."""


@dataclass(frozen=True)
class ValidatedHTMLInfo:
    file_path: Path
    file_size_bytes: int
    sha256_checksum: str
    is_ixbrl: bool
    has_closing_html: bool
    company_verified: bool
    accession_verified: bool


def validate_html_file(
    file_path: Path,
    expected_sha256: str | None = None,
    expected_company: str | None = None,
    expected_accession: str | None = None,
) -> ValidatedHTMLInfo:
    """Validate file existence, checksum, HTML structure, company, and accession."""
    if not file_path.exists() or not file_path.is_file():
        raise HTMLValidationError(f"HTML file not found: {file_path}")

    file_size = file_path.stat().st_size
    if file_size == 0:
        raise HTMLValidationError(f"HTML file is empty (0 bytes): {file_path}")

    actual_sha256 = compute_sha256(file_path)
    if expected_sha256 and actual_sha256.lower() != expected_sha256.lower():
        raise HTMLValidationError(
            f"SHA-256 mismatch for {file_path}: expected {expected_sha256}, got {actual_sha256}"
        )

    raw_text = file_path.read_text(encoding="utf-8", errors="replace")
    lower_text = raw_text.lower()

    if "<html" not in lower_text and "<body" not in lower_text:
        raise HTMLValidationError(f"Invalid HTML structure (missing <html>/<body>): {file_path}")

    has_closing_html = "</html>" in lower_text
    is_ixbrl = "ix:" in lower_text or "http://www.xbrl.org/2013/inlineXBRL".lower() in lower_text

    company_verified = True
    if expected_company:
        key_token = expected_company.split()[0].lower().rstrip(",.")
        company_verified = key_token in lower_text

    accession_verified = True
    if expected_accession:
        # SEC accession numbers appear either in filenames/headers or CIK+year contexts
        cik_part = expected_accession.split("-")[0].lstrip("0")
        accession_verified = (expected_accession in raw_text) or (cik_part in raw_text)

    return ValidatedHTMLInfo(
        file_path=file_path,
        file_size_bytes=file_size,
        sha256_checksum=actual_sha256,
        is_ixbrl=is_ixbrl,
        has_closing_html=has_closing_html,
        company_verified=company_verified,
        accession_verified=accession_verified,
    )
