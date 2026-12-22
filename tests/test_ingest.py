import importlib.util
from pathlib import Path

from claimcheck import Corpus, Status, Verifier
from claimcheck.corpus import Case

_spec = importlib.util.spec_from_file_location("ingest", Path(__file__).resolve().parent.parent / "scripts" / "ingest_insc.py")
ingest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ingest)


def test_metadata():
    raw = (
        "<font size='4'> <strong>A &amp; ORS.<span class='fst-italic'> versus </span>STATE OF B </strong>- "
        "<span class='escrText'>[2025] 10 S.C.R. 131</span><span class='ncDisplay'>2025 INSC 1113</span>"
        "<span > Decision Date :</span><font color='green'> 12-09-2025</font>"
    )
    assert ingest.parse_metadata(raw) == {
        "name": "A & ORS. versus STATE OF B", "citations": ["[2025] 10 S.C.R. 131", "2025 INSC 1113"], "year": 2025,
        "decision_date": "2025-09-12",
    }
    assert "decision_date" not in ingest.parse_metadata(raw.replace("12-09-2025", "31-02-2025"))
    assert ingest.parse_metadata("") is None


def test_headnotes_headers_and_trailer_are_dropped():
    pages = [
        "Headnotes\nHeld: editorial words.\nJudgment / Order of the Supreme Court\nJudgment\nRao, J.\n1. Leave granted.",
        "134 [2025] 10 S.C.R.\nSupreme Court Reports\nit continues\nacross pages.\n2. Appeal allowed.\n5. Not the next number.",
        "Result of the case: Appeal allowed.\nHeadnotes prepared by: X",
    ]
    text = ingest.clean_judgment(pages)
    assert "editorial" not in text and "Reports" not in text and "Result of" not in text
    assert text.split("\n\n")[1:] == ["1. Leave granted. it continues across pages.", "2. Appeal allowed. 5. Not the next number."]


def test_older_marker_and_missing_marker():
    assert ingest.clean_judgment(["Held: x\nThe Judgment of the Court was delivered by\nRAO, J.\n1. Text."]).endswith("1. Text.")
    assert ingest.clean_judgment(["Held: x\nno marker here"]) is None


def test_small_text_is_kept_after_the_judgment_but_not_from_headnote_pages():
    text = ingest.clean_judgment(
        ["Held: x\fsmall headnote", "Judgment / Order of the Supreme Court\n1. The rule\f", "holds firm.\f1 AIR 1978 SC 597"]
    )
    assert "headnote" not in text
    assert text.endswith("1. The rule holds firm.\n\n1 AIR 1978 SC 597")


def _corpus():
    return Corpus([
        Case("a", "Asha Rao versus Bharat Mills", ["2024 insc 5", "2024 3 scr 10"], "SC", 2024, "Notice must be served before eviction of any tenant."),
        Case("b", "Chand Lal versus Deepa Steel", ["2024 insc 6"], "SC", 2024, "x"),
    ])


def resolve(**docs):
    return ingest.resolve_aliases(_corpus(), {k: ingest.mine(v) for k, v in docs.items()})


def test_parallel_citation_gives_an_alias():
    text = "Asha Rao v. Bharat Mills [2024] 3 SCR 10 : (2024) 4 SCC 99"
    assert resolve(j1=text) == {"a": {"2024 4 scc 99": ["j1"]}}


def test_name_alone_needs_two_judgments():
    text = "Asha Rao v. Bharat Mills, (2025) 1 SCC 7"
    assert resolve(j1=text) == {}
    assert resolve(j1=text, j2=text) == {"a": {"2025 1 scc 7": ["j1", "j2"]}}


def test_conflicting_or_misnamed_evidence_is_dropped():
    a = "Asha Rao v. Bharat Mills [2024] 3 SCR 10 : (2024) 4 SCC 99"
    assert resolve(j1=a, j2="Chand Lal v. Deepa Steel, 2024 INSC 6 : (2024) 4 SCC 99") == {}
    assert resolve(j1=a, j2="Other Person v. Someone Else [2024] 3 SCR 10 : (2024) 4 SCC 99") == {}


def test_aliases_confirm_but_never_accuse():
    c = _corpus().cases[0]
    c.aliases = ["2024 4 scc 99"]
    v = Verifier(Corpus([c]))
    claim = "Notice must be served before eviction of any tenant. "
    assert v.check_text(claim + "Asha Rao v. Bharat Mills, (2024) 4 SCC 99.").worst is Status.VERIFIED
    assert v.check_text(claim + "Asha Rao v. Bharat Mills, (2024) 4 SCC 98.").worst is Status.NEEDS_REVIEW
    assert v.check_text(claim + "Fake Name v. Nobody, (2024) 4 SCC 99.").worst is Status.CITATION_MISMATCH


def test_scr_recovery_requires_named_opening_and_concordant_final_outcome():
    opening = "Headnote must not be quoted.\nThe Judgement of the Court was delivered by \nA. K. PATNAIK, J. 1. This is an appeal."
    ending = "9. We, therefore, set aside the order and allow the appeal with no order as to costs.\nN.J. Appeal allowed."
    recovered = ingest.recover_scr_judgement([opening, ending + "\fUnpositioned footnote"])
    assert recovered and "This is an appeal" in recovered and recovered.endswith("allow the appeal with no order as to costs.")
    assert "Headnote" not in recovered and "footnote" not in recovered
    assert ingest.recover_scr_judgement([opening, opening, ending]) is None
    assert ingest.recover_scr_judgement([opening, ending + "\nANOTHER CASE"]) is None
    assert ingest.recover_scr_judgement([opening, ending.replace("Appeal allowed", "Appeal dismissed")]) is None
    assert ingest.recover_scr_judgement([opening.replace("PATNAIK, J. 1.", "not a byline"), ending]) is None
    assert ingest.recover_scr_judgement([opening, "Other incomplete text.\nN.J. Appeal allowed."]) is None


def test_scr_recovery_withholds_scan_when_margin_labels_can_contaminate_quotes(monkeypatch, tmp_path):
    import json
    import re

    from claimcheck import Corpus, Verifier

    pages = [
        "The Judgement of the Court was delivered by\nA. K. PATNAIK, J. 1. This is an appeal.\nD",
        "The enquiry officer findings are not substantiated by any c material on record. "
        + "The judge considered the written reasons carefully before ruling on this appeal. " * 12
        + "\n9. We, therefore, allow the appeal with no order as to costs.\nN.J. Appeal allowed.",
    ]
    monkeypatch.setattr(ingest, "pdf_pages", lambda _: pages)
    meta = (
        "<strong>A versus B</strong> - <span class='escrText'>[2011] 12 S.C.R. 1036</span>"
        "<span class='ncDisplay'>2011 INSC 758</span>"
        "<span> Decision Date :</span><font color='green'> 10-11-2011</font>"
    )
    _, record, _, _ = ingest.build(("2011_12_1036_1044", b"%PDF-1.4", meta))
    assert record is None
    quote = '2011 INSC 758 “findings are not substantiated by any c material on record”'
    report = Verifier(Corpus.from_dir(tmp_path)).check_text(quote).to_dict()
    assert report["findings"][0]["status"] == "not_found"

    # Negative control: defeating only the margin guard reproduces the false match.
    monkeypatch.setattr(ingest, "_SCR_MARGIN_LINE", re.compile(r"(?!)"))
    _, unsafe, _, _ = ingest.build(("2011_12_1036_1044", b"%PDF-1.4", meta))
    assert unsafe is not None
    (tmp_path / "case.json").write_text(json.dumps(unsafe))
    report = Verifier(Corpus.from_dir(tmp_path)).check_text(quote).to_dict()
    assert report["findings"][0]["status"] == "verified"


def test_scanned_scr_running_folio_detects_observed_shapes():
    for fragment in (
        "said this S.C.R. SUPREME COURT REPORTS 767 before continuing",
        "earlier 768 SUPREME COURT REPORTS [1952) the Court",
        "concerns the 850 SUPREME COURT REPORTS ll975l 3 s.c.R. Tribunal",
        "means an SUPREME COURT REPORTS [l9G3J electric device",
        "to the post H SUPREME COURT REPORTS [20061 I S.C.R. Inspector",
    ):
        assert ingest.has_scr_running_folio(fragment)
    assert not ingest.has_scr_running_folio("The Supreme Court Reports are cited by counsel.")
    assert not ingest.has_scr_running_folio("We refer to [1994] 2 S.C.R. 328.")


def test_archive_build_withholds_old_folio_without_rewriting(monkeypatch):
    reasoning = ("The parties raised a genuine objection before the hearing. " * 60).strip()
    marked = reasoning + " The order H SUPREME COURT REPORTS [1994) applies."
    monkeypatch.setattr(ingest, "pdf_pages", lambda _: ["source page"])
    monkeypatch.setattr(ingest, "clean_judgment", lambda _: marked)
    monkeypatch.setattr(ingest, "parse_metadata", lambda _: {"year": 1994})
    _, record, why, _ = ingest.build(("fake", b"", ""))
    assert record is None and "running folio" in why
    monkeypatch.setattr(ingest, "clean_judgment", lambda _: reasoning)
    _, record, _, _ = ingest.build(("fake", b"", ""))
    assert record["text"] == reasoning
    monkeypatch.setattr(ingest, "clean_judgment", lambda _: marked)
    monkeypatch.setattr(ingest, "parse_metadata", lambda _: {"year": 2025})
    _, record, _, _ = ingest.build(("fake", b"", ""))
    assert record["text"] == marked
