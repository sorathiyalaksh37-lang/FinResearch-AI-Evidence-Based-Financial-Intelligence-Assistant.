"""Citation verification orchestrator (Phase 6, Step 6.6)."""

from __future__ import annotations

import re

from backend.app.citations.numeric_checker import check_numeric_claim_support
from backend.app.citations.resolver import resolve_evidence_item
from backend.app.citations.scope_checker import check_claim_scope_compatibility
from backend.app.schemas.citation import (
    CitationVerificationRequest,
    CitationVerificationResult,
    CitationVerificationStatus,
    CitationVerificationWarning,
    ClaimCitationMapping,
    UnverifiedCitation,
    VerifiedCitation,
)
from backend.app.schemas.context import EvidenceItem

_INLINE_EVID_RE = re.compile(r"\b(EVID-[A-Z0-9][A-Z0-9_-]*)\b")


def verify_citations(request: CitationVerificationRequest) -> CitationVerificationResult:
    """Deterministically verify LLM-returned evidence references against exact request context."""
    answer = request.answer
    context_map: dict[str, EvidenceItem] = {
        item.evidence_id: item for item in request.context_result.evidence_items
    }

    verified_citations: list[VerifiedCitation] = []
    unverified_citations: list[UnverifiedCitation] = []
    warnings: list[CitationVerificationWarning] = []
    seen_ref_ids: set[str] = set()

    for ref in answer.evidence_references:
        ref.is_verified = False
        eid = ref.evidence_id

        if eid in seen_ref_ids:
            warnings.append(
                CitationVerificationWarning(
                    code="DUPLICATE_EVIDENCE_REFERENCE",
                    message=f"Duplicate evidence reference '{eid}' in structured answer.",
                    evidence_id=eid,
                )
            )
            continue
        seen_ref_ids.add(eid)

        item = context_map.get(eid)
        if item is None:
            msg = f"Evidence ID '{eid}' does not exist in this request's context."
            unverified_citations.append(
                UnverifiedCitation(
                    evidence_id=eid,
                    claim_summary=ref.claim_summary,
                    status=CitationVerificationStatus.INVALID_REFERENCE,
                    reason=msg,
                )
            )
            warnings.append(
                CitationVerificationWarning(
                    code="UNKNOWN_EVIDENCE_ID",
                    message=msg,
                    evidence_id=eid,
                )
            )
            continue

        scope_warns = check_claim_scope_compatibility(ref.claim_summary, item)
        resolved, res_err = resolve_evidence_item(item, scope_warnings=scope_warns)
        if res_err is not None or resolved is None:
            unverified_citations.append(
                UnverifiedCitation(
                    evidence_id=eid,
                    claim_summary=ref.claim_summary,
                    status=CitationVerificationStatus.UNVERIFIED,
                    reason=res_err or "Source metadata could not be resolved.",
                )
            )
            warnings.append(
                CitationVerificationWarning(
                    code="SOURCE_RESOLUTION_FAILED",
                    message=res_err or f"Failed to resolve {eid}.",
                    evidence_id=eid,
                )
            )
            continue

        if scope_warns:
            for sw in scope_warns:
                warnings.append(
                    CitationVerificationWarning(
                        code="SCOPE_MISMATCH",
                        message=sw,
                        evidence_id=eid,
                    )
                )
            unverified_citations.append(
                UnverifiedCitation(
                    evidence_id=eid,
                    claim_summary=ref.claim_summary,
                    status=CitationVerificationStatus.SCOPE_MISMATCH,
                    reason="; ".join(scope_warns),
                )
            )
            continue

        ref.is_verified = True
        verified_citations.append(resolved)

    # Claim-to-citation mapping over key_findings (fallback to answer_text if empty)
    claims = list(answer.key_findings) if answer.key_findings else (
        [answer.answer_text] if answer.answer_text.strip() else []
    )
    claim_mappings: list[ClaimCitationMapping] = []
    uncited_material_claims: list[str] = []

    ref_by_id = {r.evidence_id: r for r in answer.evidence_references}
    for claim in claims:
        inline_ids = _INLINE_EVID_RE.findall(claim)
        if not inline_ids and len(answer.evidence_references) == 1 and claim == answer.answer_text:
            inline_ids = [answer.evidence_references[0].evidence_id]
        unique_ids = list(dict.fromkeys(inline_ids))

        if not unique_ids:
            uncited_material_claims.append(claim)
            claim_mappings.append(
                ClaimCitationMapping(
                    claim_text=claim,
                    referenced_evidence_ids=[],
                    id_exists=False,
                    source_resolved=False,
                    scope_compatible=False,
                    numeric_supported=None,
                    status=CitationVerificationStatus.UNVERIFIED,
                    warnings=["MISSING_CITATION: Claim does not reference any evidence ID."],
                )
            )
            continue

        items_for_claim = [context_map[eid] for eid in unique_ids if eid in context_map]
        all_exist = len(items_for_claim) == len(unique_ids)
        scope_issues: list[str] = []
        for it in items_for_claim:
            scope_issues.extend(check_claim_scope_compatibility(claim, it))
        num_supported, num_warns = check_numeric_claim_support(claim, items_for_claim)

        claim_warns = [*scope_issues, *num_warns]
        if not all_exist:
            missing = [eid for eid in unique_ids if eid not in context_map]
            claim_warns.append(f"INVALID_REFERENCE: Unknown evidence ID(s) {missing}.")

        if not all_exist:
            c_status = CitationVerificationStatus.INVALID_REFERENCE
        elif scope_issues:
            c_status = CitationVerificationStatus.SCOPE_MISMATCH
        elif num_supported is False:
            c_status = CitationVerificationStatus.PARTIALLY_VERIFIED
        else:
            c_status = CitationVerificationStatus.VERIFIED

        claim_mappings.append(
            ClaimCitationMapping(
                claim_text=claim,
                referenced_evidence_ids=unique_ids,
                id_exists=all_exist,
                source_resolved=all_exist,
                scope_compatible=not scope_issues,
                numeric_supported=num_supported,
                status=c_status,
                warnings=claim_warns,
            )
        )

    total_refs = len(seen_ref_ids)
    ver_count = len(verified_citations)
    unver_count = len(unverified_citations)

    if total_refs == 0:
        overall = CitationVerificationStatus.UNVERIFIED
    elif ver_count == total_refs and not uncited_material_claims and all(
        cm.status == CitationVerificationStatus.VERIFIED for cm in claim_mappings
    ):
        overall = CitationVerificationStatus.VERIFIED
    elif ver_count > 0:
        overall = CitationVerificationStatus.PARTIALLY_VERIFIED
    elif any(u.status == CitationVerificationStatus.SCOPE_MISMATCH for u in unverified_citations):
        overall = CitationVerificationStatus.SCOPE_MISMATCH
    elif any(u.status == CitationVerificationStatus.INVALID_REFERENCE for u in unverified_citations):
        overall = CitationVerificationStatus.INVALID_REFERENCE
    else:
        overall = CitationVerificationStatus.UNVERIFIED

    return CitationVerificationResult(
        overall_status=overall,
        total_references=total_refs,
        verified_count=ver_count,
        unverified_count=unver_count,
        verified_citations=verified_citations,
        unverified_citations=unverified_citations,
        claim_mappings=claim_mappings,
        warnings=warnings,
        uncited_material_claims=uncited_material_claims,
    )
