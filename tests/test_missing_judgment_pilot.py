import importlib
from pathlib import Path

import pytest


@pytest.fixture
def pilot(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    return importlib.import_module("pilot_missing_judgments")


@pytest.fixture
def record():
    return dict(archive_id="2007_1_20_21",neutral="2007 INSC 1",decision_date="2007-01-11",decision_year=2007,
                reporter_year=2007,supplement="",volume=1,first_page=20,last_page=21,
                register_page=105,register_ordinal=1500,archive_copies=[{"partition":2007}])


@pytest.fixture
def pages():
    body = "The parties reached the courthouse and stated their reasons for seeking further relief."
    return ["[2007] 1 S.C.R. 20\nJANUARY 11, 2007\nEDITORIAL HEADNOTE\n"
            "The Judgment of the Court was delivered by\nM. SONI, J.\n"+(body+"\n")*8,
            "21 SUPREME COURT REPORTS [2007] 1 S.C.R.\n"+(body+"\n")*8+"D.G.  Appeal allowed."]


def test_recover_review_body_preserves_page_bounds(pilot,record,pages):
    text,_,details=pilot.clean_body(pages,record)
    assert text and "EDITORIAL HEADNOTE" not in text and "Appeal allowed." not in text
    assert [s["pdf_page"] for s in details["body_spans"]]==[1,2]
    assert details["closing_reporter_marker_excluded"]==[2,10]


@pytest.mark.parametrize("wrong",["date","identity","heading","byline","next_case","folio","margin","tail"])
def test_hold_bad_identity_or_uncertain_boundary(pilot,record,pages,wrong):
    if wrong=="date":
        pages[0]=pages[0].replace("JANUARY 11","JANUARY 12")
    elif wrong=="identity":
        pages[0]=pages[0].replace("S.C.R. 20","S.C.R. 40")
    elif wrong=="heading":
        pages[0]+="\nThe Judgment of the Court was delivered by"
    elif wrong=="byline":
        pages[0]=pages[0].replace("M. SONI, J.","some editorial note")
    elif wrong=="next_case":
        pages[1]+="\nNEXT PARTY V. OTHER PARTY"
    elif wrong=="folio":
        pages[1]=pages[1].replace("21 SUPREME","22 SUPREME")
    elif wrong=="margin":
        pages[1]=pages[1].replace("seeking further","seeking c further")
    else:
        pages[1]=pages[1].replace("D.G.  Appeal allowed.","Appeal allowed.")
    text,reason,details=pilot.clean_body(pages,record)
    assert text is None and reason and not details


def test_reconciliation_conflict_refused(pilot,record):
    with pytest.raises(ValueError,match="disagree"):
        pilot.recover(record,{"status":"conflicting_identity"}, {})


def test_partial_draft_excludes_entire_suspect_page_and_labels_surviving_page(pilot,record,pages):
    pages[1]=pages[1].replace("seeking further","seeking c further")
    text,_,evidence=pilot.clean_body(pages,record,partial=True)
    assert text.startswith("[Physical PDF page 1; isolated review span]")
    assert "seeking c further" not in text
    assert evidence["withheld_pages"]==[
        {"pdf_page":2,"reason":"possible reporter or margin text inside body"}
    ]
