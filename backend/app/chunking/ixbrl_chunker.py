"""Strategy C: Context-grouped iXBRL fact chunker for SEC Form 10-K filings."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from backend.app.chunking.base import (
    HARD_MAX_TOKENS,
    IXBRL_MAX_FACTS,
    IXBRL_MAX_TOKENS,
    ChunkerDraft,
    UnchunkableRecord,
)
from backend.app.chunking.tokenizer import TokenizerInterface
from backend.app.schemas.chunk import ChunkType
from backend.app.schemas.normalized_document import NormalizedDocument, StatementScope


def derive_ixbrl_statement_scope(doc: NormalizedDocument, fact: dict[str, Any]) -> StatementScope:
    """Explicitly derive reporting scope for an IXBRLFact.

    Rule:
    1. If the document's registry ``reporting_basis`` is ``CONSOLIDATED`` (true for
       SEC Form 10-Ks) and the fact has no segment/axis dimensions, assign ``CONSOLIDATED``.
    2. If the fact carries segment/axis dimensions, assign ``CONSOLIDATED`` (as a
       dimensional breakdown of the consolidated filing) while preserving ``dimensions``
       in the chunk content and metadata so segment facts are never grouped with
       undimensioned consolidated totals (grouping key includes ``context_ref``).
    3. Otherwise fall back to ``GENERAL``.
    """
    basis = (doc.metadata.reporting_basis or "").upper()
    if basis == "CONSOLIDATED":
        return StatementScope.CONSOLIDATED
    if basis == "STANDALONE":
        return StatementScope.STANDALONE
    return StatementScope.GENERAL


def _format_fact_line(f: dict[str, Any]) -> str:
    num_str = "NIL" if f.get("is_nil") else (
        str(f["numeric_value"]) if f.get("numeric_value") is not None else "N/A"
    )
    unit = f.get("unit_measure") or f.get("unit_ref") or "unweighted"
    scale = f" scale={f['scale']}" if f.get("scale") is not None else ""
    sign = f" sign={f['sign']}" if f.get("sign") else ""
    anchor = (f.get("source_reference") or {}).get("html_anchor") or ""
    return (
        f"- {f['concept_name']}: raw='{f['raw_value']}' | normalized={num_str} | "
        f"unit={unit}{scale}{sign} | id={f['fact_id']} | anchor={anchor}"
    )


def chunk_ixbrl_facts(
    doc: NormalizedDocument,
    tokenizer: TokenizerInterface,
) -> tuple[list[ChunkerDraft], list[UnchunkableRecord]]:
    """Group iXBRL facts strictly by (context_ref, scope) respecting 12-fact & 350-token caps."""
    drafts: list[ChunkerDraft] = []
    unchunkable: list[UnchunkableRecord] = []

    if not doc.ixbrl_facts:
        return drafts, unchunkable

    # Deduplicate by fact_id while preserving order
    seen_fact_ids: set[str] = set()
    grouped: dict[tuple[str, StatementScope], list[dict[str, Any]]] = defaultdict(list)

    for raw_f in doc.ixbrl_facts:
        f = raw_f if isinstance(raw_f, dict) else raw_f.model_dump()
        fid = f.get("fact_id") or ""
        if not fid or fid in seen_fact_ids:
            continue
        seen_fact_ids.add(fid)

        ctx_ref = f.get("context_ref") or "__unresolved_context__"
        scope = derive_ixbrl_statement_scope(doc, f)
        grouped[(ctx_ref, scope)].append(f)

    for (ctx_ref, scope), facts in grouped.items():
        sample = facts[0]
        p_type = sample.get("period_type") or "unknown"
        if p_type == "duration":
            p_str = f"{sample.get('period_start')} to {sample.get('period_end')}"
        elif p_type == "instant":
            p_str = f"instant {sample.get('instant_date')}"
        else:
            p_str = "unresolved_period"

        dims = sample.get("dimensions") or {}
        dim_str = ", ".join(f"{k}={v}" for k, v in sorted(dims.items())) if dims else "none (consolidated total)"
        entity = sample.get("entity_identifier") or "unknown_entity"

        ctx_header = (
            f"[{doc.company_name} | {doc.fiscal_year} | {scope.value} | iXBRL Facts | "
            f"Context: {ctx_ref} | Entity: {entity} | Period ({p_type}): {p_str} | Dimensions: {dim_str}]"
        )

        if tokenizer.count_tokens(ctx_header) >= IXBRL_MAX_TOKENS:
            # Keep header concise if dimensions string is very long
            ctx_header = f"[{doc.company_name} | {doc.fiscal_year} | {scope.value} | Context: {ctx_ref} | {p_type}: {p_str}]"

        cur_facts: list[dict[str, Any]] = []
        cur_lines: list[str] = []

        for f in facts:
            f_line = _format_fact_line(f)
            cand_text = "\n".join([ctx_header] + cur_lines + [f_line])
            cand_tokens = tokenizer.count_tokens(cand_text)

            if cur_facts and (cand_tokens > IXBRL_MAX_TOKENS or len(cur_facts) >= IXBRL_MAX_FACTS):
                full_text = "\n".join([ctx_header] + cur_lines)
                anchor = (cur_facts[0].get("source_reference") or {}).get("html_anchor") or "#ixbrl"
                drafts.append(
                    ChunkerDraft(
                        chunk_type=ChunkType.IXBRL_FACT_GROUP,
                        content=full_text,
                        token_count=tokenizer.count_tokens(full_text),
                        section_title=f"iXBRL Facts ({ctx_ref})",
                        section_hierarchy=[scope.value, "iXBRL Facts", ctx_ref],
                        reporting_basis=scope,
                        html_anchor=anchor,
                        ixbrl_fact_ids=[x["fact_id"] for x in cur_facts],
                        metadata={
                            "context_ref": ctx_ref,
                            "period_type": p_type,
                            "period_start": sample.get("period_start"),
                            "period_end": sample.get("period_end"),
                            "instant_date": sample.get("instant_date"),
                            "dimensions": dims,
                            "entity_identifier": entity,
                        },
                    )
                )
                cur_facts = []
                cur_lines = []

            single_tokens = tokenizer.count_tokens(f"{ctx_header}\n{f_line}")
            if not cur_facts and single_tokens > HARD_MAX_TOKENS:
                unchunkable.append(
                    UnchunkableRecord(
                        document_id=doc.document_id,
                        record_id=f["fact_id"],
                        record_type="ixbrl_fact",
                        reason="Single iXBRL fact exceeds HARD_MAX_TOKENS",
                        token_count=single_tokens,
                    )
                )
                continue

            cur_facts.append(f)
            cur_lines.append(f_line)

        if cur_facts:
            full_text = "\n".join([ctx_header] + cur_lines)
            tok_count = tokenizer.count_tokens(full_text)
            anchor = (cur_facts[0].get("source_reference") or {}).get("html_anchor") or "#ixbrl"
            drafts.append(
                ChunkerDraft(
                    chunk_type=ChunkType.IXBRL_FACT_GROUP,
                    content=full_text,
                    token_count=tok_count,
                    section_title=f"iXBRL Facts ({ctx_ref})",
                    section_hierarchy=[scope.value, "iXBRL Facts", ctx_ref],
                    reporting_basis=scope,
                    html_anchor=anchor,
                    ixbrl_fact_ids=[x["fact_id"] for x in cur_facts],
                    metadata={
                        "context_ref": ctx_ref,
                        "period_type": p_type,
                        "period_start": sample.get("period_start"),
                        "period_end": sample.get("period_end"),
                        "instant_date": sample.get("instant_date"),
                        "dimensions": dims,
                        "entity_identifier": entity,
                    },
                )
            )

    return drafts, unchunkable
