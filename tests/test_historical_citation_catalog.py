from argparse import Namespace
import hashlib
import runpy
import sqlite3
from pathlib import Path

import pytest


@pytest.fixture
def mod():
    return runpy.run_path(str(Path(__file__).parents[1] / "scripts/historical_citation_catalog.py"))


@pytest.fixture
def input_rows():
    reg = [
        dict(neutral="1952 INSC 13", decision_date="1952-03-07", decision_year=1952,
             reporter_year=1952, scr_volume=1, scr_first=513, scr_last=518, pdf_page=10, ordinal=120),
        dict(neutral="1952 INSC 14", decision_date="1952-03-07", decision_year=1952,
             reporter_year=1952, scr_volume=1, scr_first=513, scr_last=518, pdf_page=10, ordinal=121,
             scr_supplement_marker="SUPP."),
    ]
    rows = [dict(status="matched_identity", neutral=r["neutral"], decision_date=r["decision_date"],
                 archive_id=f'1952_1_513_{r["ordinal"]}',
                 scr=[r["reporter_year"],r.get("scr_supplement_marker"),r["scr_volume"],r["scr_first"]],
                 official_rows=[{k:r[k] for k in ("neutral","decision_date","pdf_page","ordinal")}],
                 archive_copies=[dict(partition=1952,member_sha256="a"*64)]) for r in reg]
    rows.append(dict(status="outside_register_years", neutral="2026 INSC 100"))
    return reg,rows


@pytest.fixture
def catalog(tmp_path,mod,input_rows):
    p=tmp_path/"historical.catalog.sqlite3"
    records=list(mod["catalog_entries"](*input_rows,{1952}))
    with sqlite3.connect(p) as d:
        d.execute(f'PRAGMA application_id={mod["APP_ID"]}')
        d.execute(f'PRAGMA user_version={mod["VERSION"]}')
        d.executescript(mod["SCHEMA"])
        d.executemany("INSERT INTO citations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",records)
    return p


def search(mod,catalog,**updates):
    args=dict(action="search",catalog=catalog,neutral=None,scr=None,date=None,year=None,limit=20,offset=0)
    return mod["read_catalog"](Namespace(**(args|updates)))


def test_search_exact_date_year_and_citations(mod,catalog):
    assert search(mod,catalog,neutral="1952 insc 13")["rows"][0]["register_ordinal"] == 120
    assert search(mod,catalog,neutral="1952 INSC 15")["matching"] == 0
    assert search(mod,catalog,scr="[1952] 1 SCR 513")["rows"][0]["neutral"] == "1952 INSC 13"
    assert search(mod,catalog,scr="[1952] SUPP. 1 SCR 513")["rows"][0]["neutral"] == "1952 INSC 14"
    result = search(mod,catalog,date="1952-03-07",limit=1,offset=1)
    assert result["matching"] == 2 and result["rows"][0]["neutral"] == "1952 INSC 14"
    assert not result["eligible_for_quote_or_text_verification"]
    assert search(mod,catalog,year=1952)["matching"] == 2


@pytest.mark.parametrize("change",["neutral","date","scr","official_rows","archive_copies","duplicates"])
def test_conflicting_receipt_not_admitted(mod,input_rows,change):
    official,rows=input_rows
    if change == "neutral":
        rows[0][change]="1952 INSC 99"
    elif change == "date":
        rows[0]["decision_date"]="1952-03-06"
    elif change == "scr":
        rows[0]["scr"][1]="SUPP."
    elif change == "official_rows":
        rows[0][change][0]["ordinal"]=121
    elif change == "archive_copies":
        rows[0][change][0]["partition"]=1960
    else:
        rows.append(rows[0].copy())
    with pytest.raises(ValueError):
        list(mod["catalog_entries"](official,rows,{1952}))


@pytest.mark.parametrize("args",[{"neutral":"1952 INSC 13 OR 1=1"},{"scr":"513"},{"date":"1952-02-31"},
                                 {"year":2026},{"year":1952,"limit":101},{"year":1952,"offset":-1}])
def test_refuses_partial_or_invalid_queries(mod,catalog,args):
    with pytest.raises(ValueError):
        search(mod,catalog,**args)


def test_corpus_impostor_and_bad_input_digest_are_refused(mod,tmp_path):
    p=tmp_path/"impostor.catalog.sqlite3"
    with sqlite3.connect(p) as d:
        d.execute("CREATE TABLE judgments (body TEXT)")
    with pytest.raises(ValueError,match="not a supported"):
        search(mod,p,year=1952)
    j=tmp_path/"receipt.json"
    j.write_bytes(b'{"x":1,"x":2}')
    with pytest.raises(ValueError,match="digest"):
        mod["digest_json"](j,"a"*64,100)
    with pytest.raises(ValueError,match="duplicate"):
        mod["digest_json"](j,hashlib.sha256(j.read_bytes()).hexdigest(),100)
