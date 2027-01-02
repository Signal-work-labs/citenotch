import json
from dataclasses import asdict, replace
from pathlib import Path
import runpy
import sys

import pytest

from claimcheck.historical_coverage import official_pdf
from claimcheck.historical_source_links import REVIEWED
from claimcheck.source_followup import _locator

SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    MODULE = runpy.run_path(str(SCRIPTS / "prepare_judis_source_review.py"))
finally:
    sys.path.pop(0)
compare_pages = MODULE["compare_pages"]
register_row = MODULE["verify_register_page"]
expected_register_row = MODULE["expected_register_row"]
sha = MODULE["sha"]


@pytest.mark.parametrize("record", REVIEWED)
def test_exact_reviewed_source_identity_is_not_quote_verification(record):
    row = asdict(record)
    expected = f"https://api.sci.gov.in/jonew/judis/{record.jid}.pdf"
    assert official_pdf(row) == expected
    result = _locator(row)
    assert result["official_pdf_url"] == expected
    assert "text" not in result
    for field in ("neutral", "scr", "decision_date", "archive_id", "register_page", "register_ordinal", "last_page"):
        changed = {**row, field: str(row[field]) + "x"}
        assert not official_pdf(changed)
    # A same-date/same-court row missing original register/folio provenance
    # cannot link to these additional reviewed PDFs.
    assert not official_pdf({k: row[k] for k in ("neutral", "scr", "decision_date")})


def test_register_row_exact_multiline_and_duplicate_hold():
    record = REVIEWED[1]
    row = expected_register_row(record)
    split = row.replace(record.register_title, "\n" + record.register_title.replace(" Vs ", " Vs\n"))
    page = "21671 another row\n" + split + "\n21673 next row"
    assert register_row(record, page) == sha(row.encode())
    for bad in (row.replace(record.docket, "CRIMINAL APPEAL/1/2005"),
                row.replace(record.decision_date, "2007-04-28"),
                row.replace(str(record.last_page), "848"),
                row.replace("HALAPA", "HALAPPA"),
                row + "\n" + row):
        with pytest.raises(ValueError):
            register_row(record, bad + "\n21673 next row")


def test_cross_extractor_compares_exactly_except_whitespace_without_reproducing_text():
    body = ["Fictional statement with 1 2.", "Fictional changed order: 3 4."]
    pages = ["Header\n" + item for item in body]
    spans = [dict(pdf_page=i, first_line=2, last_line=2, text_sha256=sha(t.encode()), text=t)
             for i, t in enumerate(body, 1)]
    source = "a" * 64
    independent = {"payload_sha256":source, "pages":[pages[0].replace(" ", "  "), pages[1].replace("3 4", "4 3")]}
    result = compare_pages(pages, independent, source, spans)
    assert [row["cross_extractor_exact"] for row in result] == [True, False]
    assert result[0]["pypdf_whitespace_normalized_page_sha256"] == result[0]["pdfkit_whitespace_normalized_page_sha256"]
    assert result[1]["pypdf_whitespace_normalized_page_sha256"] != result[1]["pdfkit_whitespace_normalized_page_sha256"]
    assert "Fictional" not in json.dumps(result)
    for wrong in ({**independent, "payload_sha256":"b"*64},
                  {**independent, "pages":independent["pages"][:1]}):
        with pytest.raises(ValueError):
            compare_pages(pages, wrong, source, spans)
    with pytest.raises(ValueError):
        compare_pages(pages, independent, source, [{**spans[0], "text":"replacement"}, spans[1]])
