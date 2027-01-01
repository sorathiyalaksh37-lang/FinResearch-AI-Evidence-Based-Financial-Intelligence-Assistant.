"""Citation generation, resolution & verification package (Phase 6, Step 6.6)."""

from backend.app.citations.numeric_checker import check_numeric_claim_support
from backend.app.citations.resolver import resolve_evidence_item
from backend.app.citations.scope_checker import check_claim_scope_compatibility
from backend.app.citations.verifier import verify_citations

__all__ = [
    "check_claim_scope_compatibility",
    "check_numeric_claim_support",
    "resolve_evidence_item",
    "verify_citations",
]
