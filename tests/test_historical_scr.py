from datetime import date
import hashlib
import json
from pathlib import Path
import sys

import pytest

from claimcheck import Corpus, Verifier
from claimcheck.corpus import ARCHIVE, Case

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import ingest_historical_scr as historical
finally:
    sys.path.pop(0)


DECISION = date(1953, 2, 26)
REASONING = "That suit raised a question about the published notice and the resulting order. " * 12
BYLINE = "DAS\nappeal arises from the earlier judgment. " + REASONING + "\nApplication dismissed."
HEADING = "1953. February 26. The J udgmcnt of the Court\nwas delivered by"
EDITORIAL = "Headnotes\nHeld: wording from the editor only."
METADATA = (
    "<strong>Example Party versus Example State</strong> - "
    "<span class='escrText'>[1954] 1 S.C.R. 117</span>"
    "<span class='ncDisplay'>1953 INSC 15</span>"
    "<span> Decision Date :</span><font color='green'> 26-02-1953</font>"
)


def test_historical_ocr_boundary_requires_date_byline_and_a_unique_marker():
    pages = [EDITORIAL + "\fsmall editorial words", HEADING + "\n" + BYLINE]
    body, reason = historical.historical_body(pages, DECISION)
    assert body.startswith("That suit")
    assert "editor" not in body and "appeal arises" not in body
    assert "clipped opening" in reason
    assert historical.historical_body(pages, date(1953, 2, 27))[0] is None
    assert historical.historical_body([EDITORIAL, pages[1], pages[1]], DECISION)[0] is None
    assert historical.historical_body([HEADING + "\n" + REASONING], DECISION)[0] is None
    assert historical.historical_body([EDITORIAL, BYLINE], DECISION)[0] is None


def test_conventional_historical_heading_is_preferred_but_requires_metadata_date():
    conventional = "1953. Februarv 26. The Judgment of the Court\nwas delivered by\nDAS J. " + REASONING + "\nApplication dismissed."
    text, kind = historical.historical_body([EDITORIAL, conventional], DECISION)
    assert kind == "existing judgment heading"
    assert "DAS J." in text and "editor" not in text
    assert historical.historical_body([EDITORIAL, conventional], date(1953, 2, 25))[0] is None
    assert historical.historical_body([EDITORIAL, conventional, conventional], DECISION)[0] is None


def test_historical_import_preserves_independent_years_and_does_not_guess_aliases(monkeypatch, tmp_path):
    monkeypatch.setattr(historical, "pdf_pages", lambda _: [EDITORIAL, HEADING + "\n" + BYLINE])
    case_id = "1954_1_117_144"
    record, _ = historical.build_historical(case_id, 1953, b"%PDF-1.4", METADATA)
    assert record["archive_partition"] == 1953 and record["year"] == 1953
    assert "aliases" not in record and "editor" not in record["text"]
    with pytest.raises(ValueError):
        historical.build_historical(case_id, 1952, b"%PDF-1.4", METADATA)
    bad_metadata = METADATA.replace("1953 INSC 15", "1954 INSC 15")
    assert historical.build_historical(case_id, 1953, b"%PDF-1.4", bad_metadata)[0] is None

    corpus_json = tmp_path / "case"
    corpus_json.mkdir()
    (corpus_json / (case_id + ".json")).write_text(json.dumps(record))
    memory = Corpus.from_dir(corpus_json)
    index = tmp_path / "index.db"
    memory.write_db(index)
    corpus = Corpus.open(index)
    assert corpus.snapshot_sha256 == memory.snapshot_sha256
    assert corpus.cases[0].archive_partition == 1953
    finding = Verifier(corpus).check_text("1953 INSC 15").to_dict()["findings"][0]
    source = finding["source"]
    assert source["archive_partition"] == 1953 and source["reporter_year"] == 1954 and source["year"] == 1953
    assert source["pdf_url"] == f"{ARCHIVE}/data/pdf/year=1953/english/{case_id}_EN.pdf"
    assert not Case(id=case_id, name="Test", citations=[], court="Supreme Court of India", year=1953,
                    text="Text", source=ARCHIVE, archive_partition=1950).judgment_source([]).pdf_url


def test_cross_partition_duplicate_is_not_guessed_when_editions_differ(tmp_path, monkeypatch):
    def fake(_ident, partition, _pdf, _meta):
        return {"archive_partition": partition, "decision_date": "1953-02-26", "citations": ["1953 INSC 15"]}, "test"
    monkeypatch.setattr(historical, "build_historical", fake)
    ident = "1953_1_117_144"
    asset_root = tmp_path / "assets"
    manifest = tmp_path / "manifest.json"
    same_pdf = b"%PDF-1.4"
    md = b'{"raw_html":"metadata"}'
    for differing in (False, True):
        rows = []
        for partition in (1952, 1953):
            path = asset_root / str(partition)
            path.mkdir(parents=True, exist_ok=True)
            pdf = same_pdf + (b"different edition" if partition == 1952 and differing else b"")
            (path / (ident + ".pdf")).write_bytes(pdf)
            (path / (ident + ".json")).write_bytes(md)
            rows.append({"id": ident, "archive_partition": partition, "pdf_sha256": hashlib.sha256(pdf).hexdigest(),
                         "metadata_sha256": hashlib.sha256(md).hexdigest()})
        manifest.write_text(json.dumps(rows))
        audit = historical.stage(manifest, asset_root, tmp_path / str(differing))
        assert audit["unique_ids"] == 1 and audit["manifest_rows"] == 2
        if differing:
            assert not audit["accepted"] and "copies differ" in audit["withheld"][ident]
        else:
            assert not audit["withheld"] and audit["accepted"][ident]["archive_partition"] == 1953


def test_scan_only_is_withheld(monkeypatch):
    monkeypatch.setattr(historical, "pdf_pages", lambda _: [""])
    assert historical.build_historical("1954_1_117_144", 1953, b"%PDF-1.4", METADATA) == (
        None, "insufficient extractable text; scan/OCR needs separate review")

def test_reordered_ocr_and_next_case_same_page():
    day = date(1952, 12, 5)
    opening = "1952. December 5.\nwas delivered by\nThe Judgment of the Court\nBOSE J.-" + REASONING
    close = "Application dismissed."
    next_case = "Agent for the respondents: A. Person.\nIn re ANOTHER CASE\nHeld: editorial only."
    pages = [EDITORIAL, opening, "Actual final reasoning.\n" + close + "\n" + next_case + "\fother footnote"]
    text, _ = historical.historical_body(pages, day)
    assert text.endswith(close) and "Actual final reasoning" in text
    assert not any(x in text for x in ("another case", "ANOTHER CASE", "editorial", "footnote", "Agent for"))
    assert historical.historical_body([EDITORIAL, opening, next_case], day)[0] is None
    assert historical.historical_body([opening, close + "\n" + next_case, "later page"], day)[0] is None
    assert historical.historical_body([opening, close + "\n" + next_case + "\n" + close], day)[0] is None


def test_historical_build_withholds_running_folio_after_body_pass(monkeypatch):
    monkeypatch.setattr(historical, "pdf_pages", lambda _: [REASONING])
    marked = REASONING + "The clause 768 SUPREME COURT REPORTS [1952) applies."
    monkeypatch.setattr(historical, "historical_body", lambda *_: (marked, "bounded"))
    record, reason = historical.build_historical("1954_1_117_120", 1953, b"%PDF-", METADATA)
    assert record is None and "running folio" in reason


def test_duplicate_wrapper_differences_require_exact_valid_parsed_facts():
    def raw(html, **extra):
        return json.dumps({"raw_html": html, **extra}).encode()
    original = raw(METADATA)
    assert historical.identical_parsed_metadata([original, raw("<div>" + METADATA + "</div>", wrapper="extra")])
    for replacement in (
        METADATA.replace("26-02-1953", "27-02-1953"),
        METADATA.replace("26-02-1953", "31-02-1953"),
        METADATA.replace("Example Party", "Different Party"),
        METADATA.replace("1953 INSC 15", "1953 INSC 16"),
    ):
        assert not historical.identical_parsed_metadata([original, raw(replacement)])
    assert not historical.identical_parsed_metadata([original, b'{"raw_html": []}'])
