"""Unit and regression tests for Pipeline B (HTML/iXBRL) ingestion."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from backend.app.ingestion.html_ixbrl_parser import parse_html_ixbrl_document
from backend.app.ingestion.html_pipeline import run_html_pipeline
from backend.app.ingestion.html_validator import HTMLValidationError, validate_html_file
from backend.app.ingestion.pdf_validator import compute_sha256
from backend.app.schemas.normalized_document import (
    CitationReferenceType,
    ContentType,
    ExtractionStatus,
    NormalizedDocument,
    SourceFormat,
)

SAMPLE_IXBRL_HTML = """<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml"
      xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"
      xmlns:xbrli="http://www.xbrl.org/2003/instance"
      xmlns:xbrldi="http://xbrl.org/2006/xbrldi"
      xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<head>
  <title>Test Corp Form 10-K</title>
  <style>.hidden { display: none; }</style>
  <script>console.log("ignore me");</script>
</head>
<body>
  <ix:header>
    <ix:hidden>
      <ix:nonNumeric name="dei:DocumentType" contextRef="ctx_dur">10-K</ix:nonNumeric>
    </ix:hidden>
    <ix:resources>
      <xbrli:context id="ctx_dur">
        <xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">0000320193</xbrli:identifier></xbrli:entity>
        <xbrli:period><xbrli:startDate>2024-09-29</xbrli:startDate><xbrli:endDate>2025-09-27</xbrli:endDate></xbrli:period>
      </xbrli:context>
      <xbrli:context id="ctx_inst_seg">
        <xbrli:entity>
          <xbrli:identifier scheme="http://www.sec.gov/CIK">0000320193</xbrli:identifier>
          <xbrli:segment>
            <xbrldi:explicitMember dimension="srt:ProductOrServiceAxis">aapl:IPhoneMember</xbrldi:explicitMember>
          </xbrli:segment>
        </xbrli:entity>
        <xbrli:period><xbrli:instant>2025-09-27</xbrli:instant></xbrli:period>
      </xbrli:context>
      <xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>
    </ix:resources>
  </ix:header>

  <nav id="top_nav"><a href="#item7">Skip to MD&amp;A</a></nav>

  <div id="sec_part2">
    <h1 id="part2_hdr">Part II</h1>
    <h2 id="item7_mda">Item 7. Management's Discussion and Analysis</h2>
    <p id="p_intro">Test Corp generated strong revenue in fiscal 2025.</p>
    <p>
      <ix:nonNumeric id="f_note" name="us-gaap:PolicyTextBlock" contextRef="ctx_dur" continuedAt="cont_1">Revenue is recognized</ix:nonNumeric>
    </p>
    <ix:continuation id="cont_1">when control transfers to customers.</ix:continuation>

    <table id="tbl_rev">
      <caption>Consolidated Revenue Summary</caption>
      <tr>
        <th rowspan="2">Metric</th>
        <th colspan="2">Fiscal Year</th>
      </tr>
      <tr>
        <th>2025</th>
        <th>2024</th>
      </tr>
      <tr>
        <td>Total Net Sales</td>
        <td><ix:nonFraction id="f_rev_25" name="us-gaap:Revenues" contextRef="ctx_dur" unitRef="usd" scale="6" decimals="-6">391,035</ix:nonFraction></td>
        <td><ix:nonFraction id="f_rev_24" name="us-gaap:Revenues" contextRef="ctx_bad_ctx" unitRef="usd" scale="6" sign="-">500</ix:nonFraction></td>
      </tr>
      <tr>
        <td>Nil Metric</td>
        <td><ix:nonFraction id="f_nil" name="us-gaap:OtherAssets" contextRef="ctx_inst_seg" unitRef="usd" xsi:nil="true">-</ix:nonFraction></td>
        <td><ix:fraction id="f_frac" name="us-gaap:ShareRatio" contextRef="ctx_dur" unitRef="usd"><ix:numerator>3</ix:numerator><ix:denominator>4</ix:denominator></ix:fraction></td>
      </tr>
    </table>
  </div>
</body>
</html>
"""


def _make_html_registry_row(html_path: Path, accession: str = "0000320193-25-000079") -> dict[str, str]:
    return {
        "document_id": "test-aapl-10k-fy2025",
        "company_name": "Test Corp",
        "ticker_symbol": "AAPL",
        "country": "United States",
        "industry": "Technology",
        "document_type": "10-K",
        "fiscal_year": "FY2025",
        "reporting_period_start": "2024-09-29",
        "reporting_period_end": "2025-09-27",
        "publication_date": "2025-10-31",
        "reporting_currency": "USD",
        "accounting_standard": "U.S. GAAP",
        "reporting_basis": "CONSOLIDATED",
        "file_name": html_path.name,
        "local_file_path": str(html_path),
        "file_format": "HTML_IXBRL",
        "source_name": "SEC EDGAR",
        "source_url": "https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/test.htm",
        "SEC_accession_number": accession,
        "page_count": "",
        "file_size_bytes": str(html_path.stat().st_size),
        "sha256_checksum": compute_sha256(html_path),
        "document_status": "VALIDATED",
        "citation_reference_type": "SECTION_AND_HTML_ANCHOR",
        "source_document_language": "en",
        "extraction_status": "NOT_STARTED",
        "validation_status": "valid_html_ixbrl",
        "notes": "",
    }


def test_html_ixbrl_parsing_facts_contexts_tables_and_citations(tmp_path: Path) -> None:
    html_path = tmp_path / "test_10k.htm"
    html_path.write_text(SAMPLE_IXBRL_HTML, encoding="utf-8")
    row = _make_html_registry_row(html_path)

    doc = parse_html_ixbrl_document(row)

    assert doc.source_format == SourceFormat.HTML_IXBRL
    assert doc.metadata.page_count is None
    assert doc.extraction_status == ExtractionStatus.COMPLETED_WITH_WARNINGS
    assert any("undefined contextRef" in w for w in doc.extraction_warnings)

    # Non-content tags removed
    all_text = " ".join(b.text for b in doc.content_blocks)
    assert "console.log" not in all_text
    assert "Skip to MD&A" not in all_text

    # Headings, paragraphs, and anchors preserved
    p_intro = next(b for b in doc.content_blocks if "strong revenue" in b.text)
    assert p_intro.section_title == "Item 7. Management's Discussion and Analysis"
    assert p_intro.source_reference.html_anchor == "#p_intro"
    assert p_intro.source_reference.page_number is None
    assert p_intro.source_reference.citation_reference_type == CitationReferenceType.SECTION_AND_HTML_ANCHOR
    assert p_intro.source_reference.sec_accession_number == "0000320193-25-000079"

    # Table extraction with rowspan, colspan, and caption
    tbl_blocks = [b for b in doc.content_blocks if b.content_type == ContentType.TABLE]
    assert len(tbl_blocks) == 1
    tbl = tbl_blocks[0].table_data
    assert tbl is not None
    assert tbl.caption == "Consolidated Revenue Summary"
    assert tbl.col_count == 3
    assert len(tbl.headers) == 2
    assert tbl_blocks[0].source_reference.html_anchor == "#tbl_rev"

    # iXBRL facts: duration, instant+dimension, scale, sign, nil, continuation, fraction
    facts_by_id = {f.fact_id: f for f in doc.ixbrl_facts}  # type: ignore[union-attr]
    f25 = facts_by_id["f_rev_25"]
    assert f25.numeric_value == 391_035_000_000.0
    assert f25.unit_measure == "iso4217:USD"
    assert f25.period_type == "duration"
    assert f25.period_start == "2024-09-29"
    assert f25.period_end == "2025-09-27"

    f24 = facts_by_id["f_rev_24"]
    assert f24.numeric_value == -500_000_000.0
    assert f24.period_type is None  # ctx_bad_ctx is undefined

    fnil = facts_by_id["f_nil"]
    assert fnil.is_nil is True
    assert fnil.numeric_value is None
    assert fnil.period_type == "instant"
    assert fnil.instant_date == "2025-09-27"
    assert fnil.dimensions == {"srt:ProductOrServiceAxis": "aapl:IPhoneMember"}

    fnote = facts_by_id["f_note"]
    assert "Revenue is recognized when control transfers to customers." in fnote.raw_value

    ffrac = facts_by_id["f_frac"]
    assert ffrac.numeric_value == pytest.approx(0.75)


def test_invalid_and_malformed_html_handling(tmp_path: Path) -> None:
    with pytest.raises(HTMLValidationError):
        validate_html_file(tmp_path / "missing.htm")

    empty_f = tmp_path / "empty.htm"
    empty_f.write_text("", encoding="utf-8")
    with pytest.raises(HTMLValidationError, match="empty"):
        validate_html_file(empty_f)

    bad_f = tmp_path / "not_html.htm"
    bad_f.write_text("plain text without html tags", encoding="utf-8")
    with pytest.raises(HTMLValidationError, match="Invalid HTML"):
        validate_html_file(bad_f)

    # Malformed HTML missing </html> parses gracefully with warning
    malformed = tmp_path / "malformed.htm"
    malformed.write_text("<html><body><p>Test Corp revenue was 100.</p>", encoding="utf-8")
    row = _make_html_registry_row(malformed)
    doc = parse_html_ixbrl_document(row)
    assert doc.extraction_status == ExtractionStatus.COMPLETED_WITH_WARNINGS
    assert any("missing closing </html>" in w for w in doc.extraction_warnings)
    assert any("Test Corp revenue was 100." in b.text for b in doc.content_blocks)


def test_html_pipeline_idempotency_and_atomic_write(tmp_path: Path) -> None:
    html_path = tmp_path / "test_10k.htm"
    html_path.write_text(SAMPLE_IXBRL_HTML, encoding="utf-8")
    row = _make_html_registry_row(html_path)

    reg_path = tmp_path / "registry.csv"
    with reg_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(row.keys()))
        writer.writeheader()
        writer.writerow(row)

    out_dir = tmp_path / "normalized"
    res1 = run_html_pipeline(registry_path=reg_path, output_dir=out_dir, force=False)
    assert res1[0]["status"] == ExtractionStatus.COMPLETED_WITH_WARNINGS.value
    out_file = out_dir / "test-aapl-10k-fy2025.json"
    assert out_file.exists()
    assert not out_file.with_suffix(".json.tmp").exists()

    res2 = run_html_pipeline(registry_path=reg_path, output_dir=out_dir, force=False)
    assert res2[0]["status"] == "SKIPPED_IDEMPOTENT"

    res3 = run_html_pipeline(registry_path=reg_path, output_dir=out_dir, force=True)
    assert res3[0]["status"] == ExtractionStatus.COMPLETED_WITH_WARNINGS.value


def test_existing_pdf_normalized_outputs_still_validate() -> None:
    """Backward-compatibility regression check for all 6 existing Step 3.2 PDF JSONs."""
    pdf_jsons = sorted(Path("data/processed/normalized").glob("*-ar-fy*.json"))
    assert len(pdf_jsons) == 6
    for p in pdf_jsons:
        doc = NormalizedDocument.model_validate_json(p.read_text(encoding="utf-8"))
        assert doc.source_format == SourceFormat.PDF


@pytest.mark.parametrize(
    "raw_text,scale,sign,is_nil,fmt,expected",
    [
        ("391,035", 6, None, False, "ixt:num-dot-decimal", 391_035_000_000.0),
        ("500", 6, "-", False, "ixt:num-dot-decimal", -500_000_000.0),
        ("(125.50)", 3, None, False, "ixt:num-dot-decimal", -125_500.0),
        ("—", 6, None, False, "ixt:fixed-zero", 0.0),
        ("—", 6, None, True, "ixt:fixed-zero", None),
        ("two", None, None, False, "ixt-sec:numwordsen", None),
    ],
)
def test_ixbrl_numeric_transformations(
    raw_text: str,
    scale: int | None,
    sign: str | None,
    is_nil: bool,
    fmt: str | None,
    expected: float | None,
) -> None:
    from backend.app.ingestion.ixbrl_extractor import _parse_numeric_value

    assert _parse_numeric_value(raw_text, scale=scale, sign=sign, is_nil=is_nil, fmt=fmt) == expected


def test_typed_dimension_compound_unit_and_missing_continuation(tmp_path: Path) -> None:
    html = """<!DOCTYPE html>
    <html xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"
          xmlns:xbrli="http://www.xbrl.org/2003/instance"
          xmlns:xbrldi="http://xbrl.org/2006/xbrldi">
    <body>
      <ix:header><ix:resources>
        <xbrli:context id="c_typed">
          <xbrli:entity>
            <xbrli:identifier scheme="http://www.sec.gov/CIK">0000789019</xbrli:identifier>
            <xbrli:segment>
              <xbrldi:typedMember dimension="msft:AwardAxis"><msft:AwardDomain>2025Award</msft:AwardDomain></xbrldi:typedMember>
            </xbrli:segment>
          </xbrli:entity>
          <xbrli:period><xbrli:startDate>2024-07-01</xbrli:startDate><xbrli:endDate>2025-06-30</xbrli:endDate></xbrli:period>
        </xbrli:context>
        <xbrli:unit id="usd_per_share">
          <xbrli:divide>
            <xbrli:unitNumerator><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unitNumerator>
            <xbrli:unitDenominator><xbrli:measure>xbrli:shares</xbrli:measure></xbrli:unitDenominator>
          </xbrli:divide>
        </xbrli:unit>
      </ix:resources></ix:header>
      <p>Test Corp</p>
      <p><ix:nonFraction id="f_eps" name="us-gaap:EarningsPerShareBasic" contextRef="c_typed" unitRef="usd_per_share">12.34</ix:nonFraction></p>
      <p><ix:nonNumeric id="f_chain" name="us-gaap:TextBlock" contextRef="c_typed" continuedAt="c_missing">Part A</ix:nonNumeric></p>
    </body></html>"""
    p = tmp_path / "typed.htm"
    p.write_text(html, encoding="utf-8")
    row = _make_html_registry_row(p, accession="0000789019-25-100235")
    doc = parse_html_ixbrl_document(row)

    assert doc.extraction_status == ExtractionStatus.COMPLETED_WITH_WARNINGS
    assert any("missing continuedAt target" in w for w in doc.extraction_warnings)

    facts = {f.fact_id: f for f in doc.ixbrl_facts}  # type: ignore[union-attr]
    eps = facts["f_eps"]
    assert eps.numeric_value == 12.34
    assert eps.unit_measure == "iso4217:USD / xbrli:shares"
    assert eps.dimensions == {"msft:AwardAxis": "2025Award"}
