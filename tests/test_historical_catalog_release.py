import hashlib
import json
import runpy
import sqlite3
from pathlib import Path

import pytest

from claimcheck.historical_catalog import APP_ID, VERSION
from claimcheck.historical_web import SCI_REGISTER

SCRIPTS = Path(__file__).parents[1] / "scripts"
probe = runpy.run_path(str(SCRIPTS / "preflight_historical_catalog_release.py"))
builder = runpy.run_path(str(SCRIPTS / "historical_citation_catalog.py"))


@pytest.fixture
def release(tmp_path):
    catalog = tmp_path/"sample.catalog.sqlite3"
    summary = tmp_path/"summary.json"
    m,j="d"*64,"c"*64
    info=dict(catalog_entries=2,official_matched=2,first_decision_date="1952-03-07",
              last_decision_date="2013-01-02",by_decision_year={"1952": 1,"2013": 1},
              eligible_for_quote_or_text_verification=False,
              provenance=dict(annexure_url=SCI_REGISTER,annexure_sha256=probe["ANNEXURE_SHA"],
                              manifest_sha256=m,reconciliation_sha256=j,
                              metadata_tar_receipts=[dict(partition=y, sha256="a"*64, members=1)
                                                     for y in range(1952,2027)]))
    with sqlite3.connect(catalog) as db:
        db.execute(f"PRAGMA application_id={APP_ID}")
        db.execute(f"PRAGMA user_version={VERSION}")
        db.executescript(builder["SCHEMA"])
        db.execute("INSERT INTO catalog_meta VALUES (?,?)",("summary",json.dumps(info)))
        db.executemany("INSERT INTO citations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
            ("1952 INSC 13","1952-03-07",1952,1952,"",1,513,518,10,120,"1952_1_513_518",'[{"partition":1952}]'),
            ("2013 INSC 1","2013-01-02",2013,2013,"",1,1,8,1689,27703,"2013_1_1_8",'[{"partition":2013}]'),
        ])
    summary.write_text(json.dumps(dict(info,catalog_bytes=catalog.stat().st_size)))
    return dict(catalog=catalog,summary=summary,catalog_sha=h(catalog),summary_sha=h(summary),
                manifest_sha=m,reconciliation_sha=j,rows=2)


def h(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_real_synthetic_runtime_probe_and_immutable_artifact(release):
    result=probe["preflight"](**release)
    assert result["synthetic_signed_in_and_signed_out_probe"]=="passed"
    assert not result["eligible_for_quote_or_text_verification"]
    assert h(release["catalog"])==release["catalog_sha"] and h(release["summary"])==release["summary_sha"]


@pytest.mark.parametrize("bad", ["missing","mismatched_catalog","corrupt","wrong_summary","digest",
                                 "wrong_row_count","false_provenance","sqlite_sidecar","unexpected_schema"])
def test_preflight_fails_closed_before_adoption(release,bad):
    c=release["catalog"]
    if bad=="missing":
        c.unlink()
    elif bad=="mismatched_catalog":
        c.write_bytes(c.read_bytes()+b"tampered")
    elif bad=="corrupt":
        c.write_bytes(b"not SQLite")
        release["catalog_sha"]=h(c)
        s=release["summary"]
        report=json.loads(s.read_bytes())
        report["catalog_bytes"]=c.stat().st_size
        s.write_text(json.dumps(report))
        release["summary_sha"]=h(s)
    elif bad=="wrong_summary":
        s=release["summary"]
        report=json.loads(s.read_bytes())
        report["first_decision_date"]="1952-03-08"
        s.write_text(json.dumps(report))
        release["summary_sha"]=h(s)
    elif bad=="unexpected_schema":
        with sqlite3.connect(c) as db:
            db.execute("CREATE TABLE judgment_text (text TEXT)")
        release["catalog_sha"]=h(c)
        s=release["summary"]
        report=json.loads(s.read_bytes())
        report["catalog_bytes"]=c.stat().st_size
        s.write_text(json.dumps(report))
        release["summary_sha"]=h(s)
    elif bad=="digest":
        release["summary_sha"]="0"*64
    elif bad=="wrong_row_count":
        release["rows"]=3
    elif bad=="false_provenance":
        release["manifest_sha"]="b"*64
    else:
        Path(str(c)+"-wal").touch()
    with pytest.raises((ValueError, sqlite3.Error)):
        probe["preflight"](**release)
