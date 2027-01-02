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
from backend.app.schemas.context import ContextWarningCode, EvidenceItem, FinancialMetricEvidence, NarrativeEvidence

_INLINE_EVID_RE = re.compile(r"\b(EVID-[A-Z0-9][A-Z0-9_-]*)\b")


def verify_citations(request: CitationVerificationRequest) -> CitationVerificationResult:
    """Deterministically verify LLM-returned evidence references against exact request context."""
    answer = request.answer
    context_map: dict[str, EvidenceItem] = {
        item.evidence_id: item for item in request.context_result.evidence_items
    }
    conflicted_ids: set[str] = set()
    for cw in request.context_result.warnings:
        if cw.code == ContextWarningCode.METRIC_VALUE_CONFLICT:
            conflicted_ids.update(cw.affected_evidence_ids)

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

        if eid in conflicted_ids:
            msg = f"Evidence ID '{eid}' belongs to a conflicting SQL metric group."
            unverified_citations.append(
                UnverifiedCitation(
                    evidence_id=eid,
                    claim_summary=ref.claim_summary,
                    status=CitationVerificationStatus.CONFLICT,
                    reason=msg,
                )
            )
            warnings.append(
                CitationVerificationWarning(
                    code="METRIC_CONFLICT",
                    message=msg,
                    evidence_id=eid,
                )
            )
            continue

        scope_warns = check_claim_scope_compatibility(ref.claim_summary, item)
        if isinstance(item, FinancialMetricEvidence):
            num_ok, num_warns = check_numeric_claim_support(ref.claim_summary, [item])
            if num_ok is False:
                scope_warns.extend(num_warns)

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

        if any("MISMATCH" in sw or "UNSUPPORTED_NUMERIC_CLAIM" in sw for sw in scope_warns):
            for sw in scope_warns:
                warnings.append(
                    CitationVerificationWarning(
                        code="NUMERIC_MISMATCH" if "UNSUPPORTED_NUMERIC_CLAIM" in sw else "SCOPE_MISMATCH",
                        message=sw,
                        evidence_id=eid,
                    )
                )
            unverified_citations.append(
                UnverifiedCitation(
                    evidence_id=eid,
                    claim_summary=ref.claim_summary,
                    status=(
                        CitationVerificationStatus.UNVERIFIED
                        if any("UNSUPPORTED_NUMERIC_CLAIM" in sw for sw in scope_warns)
                        else CitationVerificationStatus.SCOPE_MISMATCH
                    ),
                    reason="; ".join(scope_warns),
                )
            )
            continue

        # Narrative claims without deterministic semantic verification are PARTIALLY_VERIFIED (never auto-VERIFIED)
        if isinstance(item, NarrativeEvidence):
            resolved.status = CitationVerificationStatus.PARTIALLY_VERIFIED
            resolved.verification_reason = (
                "Narrative evidence ID resolved and scope-checked; semantic entailment not verified deterministically."
            )
            ref.is_verified = False
            verified_citations.append(resolved)
            continue

        if resolved.status == CitationVerificationStatus.PARTIALLY_VERIFIED:
            resolved.verification_reason = "Source location metadata incomplete."
            ref.is_verified = False
            verified_citations.append(resolved)
            continue

        resolved.verification_reason = "SQL metric ID, scope, and source metadata verified."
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
        elif any(eid in conflicted_ids for eid in unique_ids):
            c_status = CitationVerificationStatus.CONFLICT
        elif scope_issues:
            c_status = CitationVerificationStatus.SCOPE_MISMATCH
        elif num_supported is False:
            c_status = CitationVerificationStatus.PARTIALLY_VERIFIED
        elif any(isinstance(it, NarrativeEvidence) for it in items_for_claim) and num_supported is None:
            c_status = CitationVerificationStatus.PARTIALLY_VERIFIED
            claim_warns.append(
                "SEMANTIC_VERIFICATION_NOT_PERFORMED: Narrative claim support is not verified deterministically."
            )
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
    fully_verified_count = sum(1 for c in verified_citations if c.status == CitationVerificationStatus.VERIFIED)
    resolved_count = len(verified_citations)
    unver_count = len(unverified_citations)

    if total_refs == 0:
        overall = CitationVerificationStatus.UNVERIFIED
    elif any(u.status == CitationVerificationStatus.CONFLICT for u in unverified_citations):
        overall = CitationVerificationStatus.CONFLICT
    elif fully_verified_count == total_refs and not uncited_material_claims and all(
        cm.status == CitationVerificationStatus.VERIFIED for cm in claim_mappings
    ):
        overall = CitationVerificationStatus.VERIFIED
    elif resolved_count > 0:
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
        verified_count=fully_verified_count,
        unverified_count=unver_count + (resolved_count - fully_verified_count),
        verified_citations=verified_citations,
        unverified_citations=unverified_citations,
        claim_mappings=claim_mappings,
        warnings=warnings,
        uncited_material_claims=uncited_material_claims,
    )
