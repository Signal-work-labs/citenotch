from pathlib import Path
import runpy

probe = runpy.run_path(str(Path(__file__).parents[1] / "scripts" /
                           "probe_official_citation_identity.py"))
assess = probe["assess"]


def test_same_day_wrong_serial_conflicts_with_scr():
    assert assess("1953 INSC 16", "[1953] 1 SCR 1144", "1953-02-27")["status"] == "matched"
    wrong = assess("1953 INSC 17", "[1953] 1 SCR 1144", "1953-02-27")
    assert wrong["status"] == "conflicting"
    assert wrong["official_row_numbers"] == [204, 205]
    assert assess("1953 INSC 99", "[1953] 1 SCR 1144", "1953-02-27")["status"] == "conflicting"


def test_date_alone_does_not_prove_identity_and_absence_is_sample_only():
    assert assess("1953 INSC 16", "[1953] 1 SCR 1144", "1953-02-26")["status"] == "conflicting"
    assert assess("1953 INSC 99", "[1953] 1 SCR 9999", "1953-02-27")["status"] == "absent_from_sample"


def test_evidence_identifies_annexure_page_and_snapshot():
    result = assess("1953 INSC 16", "[1953] 1 SCR 1144", "1953-02-27")
    assert result["source"].endswith(".pdf#page=15")
    assert result["official_row_numbers"] == [204]
    assert len(result["reviewed_rows_sha256"]) == 64
