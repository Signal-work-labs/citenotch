import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    join = importlib.import_module("reconcile_official_archive")
finally:
    sys.path.pop(0)


def test_same_date_wrong_serial_and_duplicate_partitions():
    ref = [{"neutral": "1953 INSC 16", "pdf_page": 15, "ordinal": 204,
            "decision_date": "1953-02-27", "reporter_year": 1953, "scr_volume": 1, "scr_first": 1144},
           {"neutral": "1953 INSC 17", "pdf_page": 15, "ordinal": 205,
            "decision_date": "1953-02-27", "reporter_year": 1953, "scr_volume": 1, "scr_first": 1159}]
    correct = ("1953 INSC 16", "1953-02-27", (1953, None, 1, 1144), "Fictional party")
    wrong = ("1953 INSC 17", *correct[1:])
    groups = {"a": [(1952, "one", correct), (1953, "two", correct)],
              "b": [(1953, "three", wrong)]}
    rows = join.reconcile(groups, ref, {})
    assert [r["status"] for r in rows] == ["matched_identity", "conflicting_identity"]
    assert [r["ordinal"] for r in rows[1]["official_rows"]] == [204, 205]
    groups["a"].append((1954, "four", wrong))
    assert join.reconcile(groups, ref, {})[0]["status"] == "ambiguous_archive_copies"


def test_supplement_is_not_regular_and_held_is_unknown():
    value = ("1962 INSC 1", "1962-01-09", (1962, "SUPP.", 2, 496), "Fictional party")
    ref = {"neutral": value[0], "pdf_page": 105, "ordinal": 1623, "decision_date": value[1],
           "reporter_year": 1962, "scr_volume": 2, "scr_first": 496}
    groups = {"one": [(1962, "abc", value)]}
    assert join.reconcile(groups, [ref], {})[0]["status"] == "conflicting_identity"
    assert join.reconcile(groups, [], {value[0]: [{"neutral": value[0], "pdf_page": 105,
                                                   "ordinal": 1623}]})[0]["status"] == "unknown_official_fields"
