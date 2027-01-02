from dataclasses import replace

import pytest

from claimcheck.corpus import ARCHIVE, Case, Corpus
from claimcheck.historical_coverage import official_pdf, text_coverage


@pytest.fixture
def row():
    return dict(neutral="1952 INSC 13", scr="[1952] 1 SCR 513", decision_date="1952-03-07",
                decision_year=1952, reporter_year=1952, supplement="", volume=1, first_page=513,
                archive_id="1952_1_513_518", archive_copies=[{"partition":1952}])


@pytest.fixture
def case():
    return Case("1952_1_513_518", "Synthetic test fixture identity",
                ["1952 insc 13", "1952 1 scr 513"], "SC", 1952, "Sample text.")


def test_unique_primary_crosscheck_without_dated_legacy_row(row,case,tmp_path):
    p=tmp_path/"case.db"
    Corpus([case]).write_db(p)
    corpus=Corpus.open(p)
    assert text_coverage(corpus,row)=="indexed"
    assert corpus.cases[0]._text is None  # SQL checked availability but never loaded body.


@pytest.mark.parametrize("changes",[
    {"decision_date":"1952-03-08"},
    {"year":1953},
    {"citations":["1952 insc 13","1952 1 scr 512"]},
    {"citations":["1952 insc 14","1952 1 scr 513"]},
    {"source":ARCHIVE,"archive_partition":1951},
    {"source":ARCHIVE,"id":"1952_1_514_518"},
])
def test_contradictions_are_held(row,case,changes):
    assert text_coverage(Corpus([replace(case,**changes)]),row)=="conflict"


def test_only_unique_primary_neutral_and_dated_archive_match_is_allowed(row,case):
    rows = [replace(case, citations=["1952 insc 13"]),
            replace(case, citations=["1952 insc 13"], decision_date="1952-03-07")]
    assert all(text_coverage(Corpus([c]),row)=="unknown" for c in rows)
    direct = replace(rows[-1], source=ARCHIVE, archive_partition=1952)
    assert text_coverage(Corpus([direct]),row)=="indexed"
    assert text_coverage(Corpus([replace(direct,decision_date="")]),row)=="unknown"


def test_alias_only_competing_synthetic_and_empty_cases(row,case):
    only_alias=replace(case,citations=[],aliases=case.citations)
    assert text_coverage(Corpus([only_alias]),row)=="unknown"
    assert text_coverage(Corpus([case,only_alias]),row)=="conflict"
    assert text_coverage(Corpus([replace(case,synthetic=True)]),row)=="catalog_only"
    assert text_coverage(Corpus([replace(case,text=" \n\t")]),row)=="unknown"
    assert text_coverage(Corpus([]),row)=="catalog_only"


def test_no_supplement_flattening_or_unverified_pdf(row,case):
    supp={**row,"supplement":"SUPP.","scr":"[1952] SUPP. 1 SCR 513"}
    assert text_coverage(Corpus([case]),supp)=="conflict"
    assert official_pdf(row)=="https://api.sci.gov.in/jonew/judis/1144.pdf"
    for changed in (supp,{**row,"neutral":"1952 INSC 14"},{**row,"decision_date":"1952-03-08"}):
        assert not official_pdf(changed)


def test_supplement_primary_key_uses_parser_normalization(row, case):
    supp = {**row, "supplement": "SUPP.", "scr": "[1952] SUPP. 1 SCR 513"}
    assert text_coverage(Corpus([replace(case, citations=["1952 insc 13", "1952 1 supp scr 513"])]), supp) == "indexed"

def test_legacy_supplement_competitor_is_held(row, case):
    supp = {**row, "supplement": "SUPP.", "scr": "[1952] SUPP. 1 SCR 513"}
    canonical = replace(case, citations=["1952 insc 13", "1952 1 supp scr 513"])
    legacy = replace(case, id="legacy", citations=["1952 supp. 1 scr 513"])
    assert text_coverage(Corpus([canonical, legacy]), supp) == "conflict"
    assert text_coverage(Corpus([replace(canonical, citations=canonical.citations + ["1952 supp. 1 scr 514"])]), supp) == "conflict"
