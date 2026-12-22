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
