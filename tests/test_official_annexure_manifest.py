import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    pilot = importlib.import_module("build_official_annexure_manifest")
finally:
    sys.path.pop(0)


def test_exact_reporter_page_and_source_ordinal():
    raw = ("204 CIVIL APPEAL/205/1952  VENKATA SUBBA RAO   "
           "1953-02-27 [1953] 1 1144 1159 1953 INSC 16")
    pairs = list(pilot.parse_page(raw, 15))
    rows, held = pilot.summarize(pairs)
    assert not held
    assert rows == [{"pdf_page": 15, "ordinal": 204, "neutral": "1953 INSC 16",
                     "decision_year": 1953, "decision_date": "1953-02-27",
                     "reporter_year": 1953, "scr_volume": 1, "scr_first": 1144, "scr_last": 1159}]


def test_wrapped_conflicting_and_bad_date_rows_stay_withheld():
    wrapped = "205  CASE 1953-02-27                 1169 1953 INSC 17"
    complete = "205 CASE 1953-02-27 [1953] 1 1159 1169 1953 INSC 17"
    wrong_year = "206 CASE 1952-02-27 [1953] 1 1009 1028 1953 INSC 18"
    for raw, expected_reason in (
        (wrapped, "incomplete or wrapped row"),
        (wrapped + "\n" + complete, "duplicate neutral citation or row ordinal"),
        (wrong_year, "invalid date, year, or SCR page range"),
    ):
        rows, held = pilot.summarize(list(pilot.parse_page(raw, 15)))
        assert not rows
        assert all(row["reason"] == expected_reason for row in held)


def test_aligned_same_page_wrapped_and_adversarial_variants():
    def align(left, date, scr, neutral):
        return f"{left:<92}{date:<22}{scr:<19}{neutral}"

    header = align("S.No. Case Number Cause Title", "Date of Disposal", "SCR Citation", "Neutral Citation")
    preceding = align(" " * 45 + "Fictional Party", "", "[2013] 16 1181", "")
    dated = align("28544 CIVIL APPEAL/2113/2013  Counterparty", "2013-12-17", "1204", "2013 INSC 842")
    candidates, held = pilot.summarize(list(pilot.parse_page("\n".join([header, preceding, dated]), 1738)))
    assert not held
    assert candidates[0]["scr_first"] == 1181
    assert candidates[0]["scr_last"] == 1204
    assert candidates[0]["layout_provenance"]["lines_1_based"] == [2, 3]
    for bad in (
        [header, dated, preceding],  # never read into the following row
        [header, preceding, "", dated],  # do not reach past a non-adjacent line
        [header, "28543 " + preceding, dated],  # preceding line starts another row
        [header, preceding.replace("[2013] 16", "[2013] SUPP. 16"), dated],
        [header, preceding.lstrip(), dated],  # leading shift removes SCR column alignment
        [preceding, dated],  # no on-page column anchors
    ):
        candidates, held = pilot.summarize(list(pilot.parse_page("\n".join(bad), 1738)))
        assert not candidates and held
