"""iXBRL context, unit, continuation, and inline fact extraction."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from lxml import etree

from backend.app.schemas.normalized_document import (
    CitationReferenceType,
    IXBRLFact,
    SourceReference,
)


@dataclass
class ResolvedContext:
    context_id: str
    entity_identifier: str | None = None
    period_type: str | None = None  # "instant" | "duration"
    period_start: str | None = None
    period_end: str | None = None
    instant_date: str | None = None
    dimensions: dict[str, str] = field(default_factory=dict)


def _localname(tag: Any) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.split("}", 1)[-1].split(":", 1)[-1].lower()


def _text_of(elem: etree._Element) -> str:
    return re.sub(r"\s+", " ", "".join(elem.itertext())).strip()


def _attr(elem: etree._Element, name: str) -> str | None:
    """Case-insensitive attribute lookup (needed for lxml HTMLParser lowercasing)."""
    val = elem.get(name)
    if val is not None:
        return val
    return elem.get(name.lower())


def _parse_numeric_value(
    raw_text: str,
    scale: int | None,
    sign: str | None,
    is_nil: bool,
    fmt: str | None = None,
) -> float | None:
    """Parse iXBRL numeric text carefully without silently guessing."""
    if is_nil:
        return None
    if fmt and fmt.lower().endswith("fixed-zero"):
        return 0.0
    cleaned = raw_text.strip()
    if not cleaned or cleaned in {"-", "—", "–", "N/A"}:
        return None
    # Strip currency symbols, commas, spaces
    neg_paren = cleaned.startswith("(") and cleaned.endswith(")")
    num_str = re.sub(r"[,$\s€£¥₹()]", "", cleaned)
    if not re.fullmatch(r"[-+]?\d+(?:\.\d+)?", num_str):
        return None
    try:
        val = float(num_str)
    except ValueError:
        return None
    if sign == "-" or neg_paren:
        val = -abs(val)
    if scale is not None:
        val = val * (10 ** scale)
    return val


def extract_contexts_and_units(root: etree._Element) -> tuple[dict[str, ResolvedContext], dict[str, str]]:
    """Extract xbrli:context and xbrli:unit definitions from the iXBRL DOM."""
    contexts: dict[str, ResolvedContext] = {}
    units: dict[str, str] = {}

    for elem in root.iter():
        lname = _localname(elem.tag)
        if lname == "context":
            cid = elem.get("id")
            if not cid:
                continue
            entity_id = None
            period_type = None
            p_start = None
            p_end = None
            p_instant = None
            dims: dict[str, str] = {}

            for child in elem.iter():
                clname = _localname(child.tag)
                if clname == "identifier" and entity_id is None:
                    entity_id = _text_of(child) or None
                elif clname == "instant":
                    period_type = "instant"
                    p_instant = _text_of(child) or None
                elif clname == "startdate":
                    period_type = "duration"
                    p_start = _text_of(child) or None
                elif clname == "enddate":
                    period_type = "duration"
                    p_end = _text_of(child) or None
                elif clname in ("explicitmember", "typedmember"):
                    dim_name = child.get("dimension") or clname
                    dim_val = _text_of(child)
                    if dim_name:
                        dims[dim_name] = dim_val

            contexts[cid] = ResolvedContext(
                context_id=cid,
                entity_identifier=entity_id,
                period_type=period_type,
                period_start=p_start,
                period_end=p_end,
                instant_date=p_instant,
                dimensions=dims,
            )
        elif lname == "unit":
            uid = elem.get("id")
            if not uid:
                continue
            measures = [_text_of(m) for m in elem.iter() if _localname(m.tag) == "measure" and _text_of(m)]
            if measures:
                units[uid] = " / ".join(measures)

    return contexts, units


def extract_continuations(root: etree._Element) -> dict[str, tuple[str, str | None]]:
    """Map ix:continuation id -> (text, next_continuedAt_id)."""
    cont_map: dict[str, tuple[str, str | None]] = {}
    for elem in root.iter():
        if _localname(elem.tag) == "continuation":
            cid = elem.get("id")
            if cid:
                cont_map[cid] = (_text_of(elem), _attr(elem, "continuedAt"))
    return cont_map


def _resolve_continuation_text(
    base_text: str,
    next_id: str | None,
    cont_map: dict[str, tuple[str, str | None]],
) -> tuple[str, bool]:
    parts = [base_text] if base_text else []
    visited: set[str] = set()
    curr = next_id
    missing = False
    while curr and curr not in visited:
        if curr not in cont_map:
            missing = True
            break
        visited.add(curr)
        c_text, nxt = cont_map[curr]
        if c_text:
            parts.append(c_text)
        curr = nxt
    return " ".join(parts).strip(), missing


def _nearest_anchor(elem: etree._Element, fallback_idx: int) -> str:
    curr: etree._Element | None = elem
    while curr is not None:
        eid = curr.get("id") or curr.get("name")
        if eid and eid.strip():
            return f"#{eid.strip()}"
        curr = curr.getparent()
    return f"#dom_fact_{fallback_idx}"


def extract_ixbrl_facts(
    root: etree._Element,
    document_id: str,
    sec_accession_number: str | None,
) -> tuple[list[IXBRLFact], list[str]]:
    """Extract all ix:nonFraction, ix:nonNumeric, and ix:fraction facts with resolved context/units."""
    contexts, units = extract_contexts_and_units(root)
    cont_map = extract_continuations(root)

    facts: list[IXBRLFact] = []
    warnings: list[str] = []
    missing_ctx_count = 0
    missing_cont_count = 0

    fact_idx = 0
    for elem in root.iter():
        lname = _localname(elem.tag)
        if lname not in ("nonfraction", "nonnumeric", "fraction"):
            continue

        fact_idx += 1
        concept_name = elem.get("name") or ""
        if not concept_name:
            continue

        ctx_ref = _attr(elem, "contextRef")
        unit_ref = _attr(elem, "unitRef")
        scale_raw = _attr(elem, "scale")
        scale = int(scale_raw) if scale_raw and re.fullmatch(r"-?\d+", scale_raw) else None
        sign = _attr(elem, "sign")
        decimals = _attr(elem, "decimals")
        fmt = _attr(elem, "format")
        is_nil = any(
            k.lower().endswith("nil") and str(v).lower() == "true"
            for k, v in elem.attrib.items()
        )

        raw_val = _text_of(elem)
        cont_ref = _attr(elem, "continuedAt")
        if cont_ref:
            raw_val, cont_missing = _resolve_continuation_text(raw_val, cont_ref, cont_map)
            if cont_missing:
                missing_cont_count += 1

        numeric_val = None
        if lname == "nonfraction":
            numeric_val = _parse_numeric_value(raw_val, scale=scale, sign=sign, is_nil=is_nil, fmt=fmt)
            ix_type = "ix:nonFraction"
        elif lname == "nonnumeric":
            ix_type = "ix:nonNumeric"
        elif lname == "fraction":
            ix_type = "ix:fraction"
            num_el = next((c for c in elem.iter() if _localname(c.tag) == "numerator"), None)
            den_el = next((c for c in elem.iter() if _localname(c.tag) == "denominator"), None)
            if num_el is not None and den_el is not None:
                raw_val = f"{_text_of(num_el)} / {_text_of(den_el)}"
                try:
                    n_v = float(_text_of(num_el))
                    d_v = float(_text_of(den_el))
                    if d_v != 0:
                        numeric_val = n_v / d_v
                except ValueError:
                    pass

        ctx = contexts.get(ctx_ref) if ctx_ref else None
        if ctx_ref and ctx is None:
            missing_ctx_count += 1

        unit_measure = units.get(unit_ref) if unit_ref else None
        anchor = _nearest_anchor(elem, fact_idx)
        fact_id = elem.get("id") or f"{document_id}_fact_{fact_idx:05d}"

        facts.append(
            IXBRLFact(
                fact_id=fact_id,
                ixbrl_type=ix_type,
                concept_name=concept_name,
                raw_value=raw_val,
                numeric_value=numeric_val,
                is_nil=is_nil,
                unit_ref=unit_ref,
                unit_measure=unit_measure,
                scale=scale,
                sign=sign,
                decimals=decimals,
                format=fmt,
                context_ref=ctx_ref,
                entity_identifier=ctx.entity_identifier if ctx else None,
                period_type=ctx.period_type if ctx else None,
                period_start=ctx.period_start if ctx else None,
                period_end=ctx.period_end if ctx else None,
                instant_date=ctx.instant_date if ctx else None,
                dimensions=ctx.dimensions if ctx else {},
                section_title="iXBRL Inline Fact",
                source_reference=SourceReference(
                    document_id=document_id,
                    citation_reference_type=CitationReferenceType.SECTION_AND_HTML_ANCHOR,
                    page_number=None,
                    html_anchor=anchor,
                    sec_accession_number=sec_accession_number,
                ),
            )
        )

    if missing_ctx_count > 0:
        warnings.append(f"{missing_ctx_count} iXBRL fact(s) referenced an undefined contextRef")
    if missing_cont_count > 0:
        warnings.append(f"{missing_cont_count} iXBRL fact(s) referenced a missing continuedAt target")

    return facts, warnings
