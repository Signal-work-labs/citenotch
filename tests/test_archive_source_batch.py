import importlib
import json
from pathlib import Path
import runpy
import sqlite3
import sys
from types import SimpleNamespace

import pytest

from claimcheck.corpus import Case, Corpus
from claimcheck.historical_catalog import APP_ID, VERSION

SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    batch = importlib.import_module("prepare_archive_source_batch")
    SCHEMA = runpy.run_path(str(SCRIPTS / "historical_citation_catalog.py"))["SCHEMA"]
finally:
    sys.path.pop(0)


PUBLIC_FIXTURES = (
    ("2007 INSC 29", "2007-01-11", 1, 774, 783, 1320, 21218, "2007_1_774_783", 5),
    ("2007 INSC 483", "2007-04-27", 5, 832, 849, 1346, 21672, "2007_5_832_849", 9),
    ("2007 INSC 632", "2007-05-18", 7, 275, 280, 1355, 21821, "2007_7_275_280", 4),
)
# The metadata locators above are already reviewed public identifiers.
# All candidate receipts, PDF digests, corpus data and register row text
# below are synthetic; this is not a real judgment review or attestation.
SECRET_BODY = "FICTIONAL_BODY_MUST_NOT_BE_EXPORTED"


def write_json(path, value):
    raw = json.dumps(value).encode()
    path.write_bytes(raw)
    return batch.digest(raw)


def pin(path):
    return batch.digest(path.read_bytes())


def make_inputs(tmp_path, source_sha, cases=(), entries=PUBLIC_FIXTURES):
    catalog = tmp_path / "metadata.catalog.sqlite3"
    with sqlite3.connect(catalog) as db:
        db.execute(f"PRAGMA application_id={APP_ID}")
        db.execute(f"PRAGMA user_version={VERSION}")
        db.executescript(SCHEMA)
        db.executemany("INSERT INTO citations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
            (n,d,2007,2007,"",v,f,l,p,o,i,'[{"partition":2007}]')
            for n,d,v,f,l,p,o,i,_ in entries
        ])
    corpus = tmp_path / "fictional.db"
    Corpus(list(cases)).write_db(corpus)
    join = tmp_path / "join.json"
    join_sha = write_json(join, {"version":1,"official_source_sha256":source_sha,"official_url":batch.SOURCE,
        "rows":[{"archive_id":i,"neutral":n,"decision_date":d,"scr":[2007,None,v,f],"status":"matched_identity",
                 "official_rows":[{"neutral":n,"decision_date":d,"pdf_page":p,"ordinal":o}],
                 "archive_copies":[{"partition":2007,"member_sha256":"a"*64}]}
                for n,d,v,f,l,p,o,i,_ in entries]})
    rows = [{"archive_id":i,"member":i+"_EN.pdf","status":"raw_review_candidate",
        "metadata_identity":"matched_identity","archive_reporter_range":{"reporter_year":2007,"supplement":None,
        "volume":v,"first_page":f,"last_page":l},"source_pdf_sha256":"b"*64,"artifact_json_sha256":"c"*64,
        "flags":[],"quality_hints":{"physical_pages":pages,"empty_pages":0,"replacement_or_nul_characters":0,
        "possible_reporter_folio":False}, "source_verified":False,"eligible_for_quote_or_index":False,
        "human_source_review":"not_performed"} for n,d,v,f,l,p,o,i,pages in entries]
    audit = tmp_path / "audit.json"
    audit_sha = write_json(audit, {"version":1,"join_sha256":join_sha,"partition":2007,
        "manifest_set_sha256":"d"*64,"acquisition_complete":True,"acquired_pair_partitions":list(range(1952,2027)),
        "source_verified_count":0,"eligible_for_quote_or_index":False,
        "batch":{"offset":0,"processed":len(rows),"total_members":len(rows),"next_offset":None},
        "status_counts":{"raw_review_candidate":len(rows)},"records":rows})
    return [join,join_sha,catalog,pin(catalog),corpus,pin(corpus)], [(audit,audit_sha)]


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    raw = b"synthetic pinned register"
    source = tmp_path / "register.pdf"
    source.write_bytes(raw)
    monkeypatch.setattr(batch, "PINNED_SHA", batch.digest(raw))
    rows = {p: f"{o} FICTIONAL_PARTY {d} [2007] {v} {f} {l} {n}"
            for n,d,v,f,l,p,o,i,_ in PUBLIC_FIXTURES}

    class Pages:
        def __len__(self):
            return batch.PAGE_COUNT
        def __getitem__(self,index):
            return SimpleNamespace(extract_text=lambda **kwargs: rows[index+1])

    monkeypatch.setattr(batch.pypdf,"PdfReader",lambda data,strict: SimpleNamespace(is_encrypted=False,pages=Pages()))
    args,audits = make_inputs(tmp_path,batch.PINNED_SHA)
    return args,source,audits,rows


def run(inputs,limit=12):
    args,source,audits,_ = inputs
    return batch.prepare(*args,source,audits,limit)


def test_cli_held_candidates_with_fixed_links_and_no_text(inputs,tmp_path,monkeypatch):
    args,source,audits,_ = inputs
    output = tmp_path / "worklist.json"
    monkeypatch.setattr(sys,"argv",["review",str(output),"--join",str(args[0]),"--join-sha256",args[1],
        "--catalog",str(args[2]),"--catalog-sha256",args[3],"--corpus",str(args[4]),"--corpus-sha256",args[5],
        "--register",str(source),"--audit",str(audits[0][0]),audits[0][1],"--limit","2"])
    batch.main()
    report=json.loads(output.read_bytes())
    assert [c["neutral"] for c in report["candidates"]] == ["2007 INSC 632","2007 INSC 29"]
    assert report["candidate_count"] == 3 and report["selected_count"] == 2
    assert report["excluded_counts"]["not_selected_batch_limit"] == 1
    assert report["source_verified_count"] == 0 and report["eligible_for_quote_or_index"] is False
    for c in report["candidates"]:
        assert c["status"] == "held_for_original_judgment_review"
        assert c["source_verified"] is False and c["eligible_for_quote_or_index"] is False
        assert c["human_source_review"] == "not_performed"
        assert c["official_register_url"] == batch.SOURCE + "#page=" + str(c["official_register_page"])
        assert c["official_search_url"] == "https://scr.sci.gov.in/scrsearch/"
        assert batch.is_sha(c["official_register_row_sha256"])
    assert "FICTIONAL_PARTY" not in output.read_text()
    assert output.stat().st_mode & 0o777 == 0o600
    with pytest.raises(SystemExit):
        batch.main()
    assert json.loads(output.read_bytes()) == report
    assert pin(args[2]) == args[3] and pin(args[4]) == args[5]


def test_conflicting_register_row_held(inputs):
    args,source,audits,rows=inputs
    rows[1320]=rows[1320].replace("783","784")
    report=run(inputs)
    assert report["selected_count"] == 2
    assert report["excluded_counts"]["official_register_held"] == 1
    assert "2007 INSC 29" not in [r["neutral"] for r in report["candidates"]]


def test_duplicate_official_row_held(inputs):
    args,source,audits,rows=inputs
    rows[1320] += "\n" + rows[1320]
    assert run(inputs)["excluded_counts"]["official_register_held"] == 1


def test_catalog_range_or_partition_changed_is_held(inputs):
    args,source,audits,rows=inputs
    with sqlite3.connect(args[2]) as db:
        db.execute("UPDATE citations SET last_page=784 WHERE neutral='2007 INSC 29'")
        db.execute("UPDATE citations SET archive_copies='[{\"partition\":2008}]' WHERE neutral='2007 INSC 632'")
    args[3]=pin(args[2])
    report=run(inputs)
    assert report["excluded_counts"]["catalog_identity_held"] == 2
    assert report["selected_count"] == 1


def test_existing_or_conflicting_or_alias_only_corpus_excluded(inputs):
    args,source,audits,rows=inputs
    Corpus([
        Case("case1","fixture",["2007 insc 29","2007 1 scr 774"],"SC",2007,SECRET_BODY,decision_date="2007-01-11"),
        Case("case2","fixture",["2007 insc 483"],"SC",2006,SECRET_BODY),
        Case("case3","fixture",[],"SC",2007,SECRET_BODY,aliases=["2007 insc 632"]),
    ]).write_db(args[4])
    args[5]=pin(args[4])
    report=run(inputs)
    assert report["selected_count"] == 0
    assert report["excluded_counts"] == {"corpus_indexed":1,"corpus_conflict":1,"corpus_unknown":1}
    assert SECRET_BODY not in str(report)


def change_audit(inputs,change):
    audits=inputs[2]
    path,_=audits[0]
    data=json.loads(path.read_bytes())
    change(data)
    audits[0]=(path,write_json(path,data))


@pytest.mark.parametrize("change",[
    lambda a:a.update(source_verified_count=1),
    lambda a:a.update(acquisition_complete=False),
    lambda a:a.update(eligible_for_quote_or_index=True),
    lambda a:a["records"][0].update(source_verified=True),
    lambda a:a["records"][0].update(human_source_review="approved"),
    lambda a:a["records"][0].update(eligible_for_quote_or_index=True),
    lambda a:a["records"][0].update(flags=["possible_reporter_folio"]),
    lambda a:a["records"][0]["archive_reporter_range"].update(last_page=999),
    lambda a:a["records"][0].update(member="../unsafe.pdf"),
    lambda a:a.update(source_verified_count=False),
    lambda a:a["records"][0].update(source_pdf_sha256="not-a-pin"),
    lambda a:a["batch"].update(next_offset=100),
])
def test_untrusted_or_inconsistent_receipts_refused(inputs,change):
    change_audit(inputs,change)
    with pytest.raises(batch.Refused):
        run(inputs)


def test_receipt_pin_and_duplicate_ranges_refused(inputs,tmp_path):
    path,sha=inputs[2][0]
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(batch.Refused):
        run(inputs)
    inputs[2][0]=(path,pin(path))
    second=tmp_path/"audit-again.json"
    second.write_bytes(path.read_bytes()+b"\n")
    inputs[2].append((second,pin(second)))
    with pytest.raises(batch.Refused,match="overlapping audit"):
        run(inputs)


def test_snapshot_pin_and_sidecar_refused(inputs):
    args=inputs[0]
    args[5]="f"*64
    with pytest.raises(batch.Refused):
        run(inputs)
    args[5]=pin(args[4])
    Path(str(args[4])+"-wal").touch()
    with pytest.raises(batch.Refused,match="closed SQLite"):
        run(inputs)


def test_no_url_guessed_after_exact_unmapped_identity(inputs):
    args,source,audits,rows=inputs
    entry=PUBLIC_FIXTURES[0]
    n,d,v,f,l,p,o,i,pages=entry
    unknown=n.replace("29","9999")
    # Only compare fixed source link helper for a different neutral, without
    # asserting that this invented locator is an actual judgment.
    with batch.open_catalog(args[2]) as db:
        r=batch.lookup(db,"neutral",n,limit=1,offset=0)["rows"][0]
    assert batch.official_pdf({**r,"neutral":unknown}) == ""


def test_register_sha_mismatch_refuses(inputs):
    inputs[1].write_bytes(b"changed register")
    with pytest.raises(batch.Refused,match="digest"):
        run(inputs)


def test_held_copy_prevents_candidate_from_entering_worklist(inputs,tmp_path):
    audit=json.loads(inputs[2][0][0].read_bytes())
    copy=audit["records"][0]
    audit["partition"]=2008
    audit["records"]=[{**copy,"status":"held_for_review","flags":["possible_reporter_folio"]}]
    audit["batch"]={"offset":0,"processed":1,"total_members":1,"next_offset":None}
    audit["status_counts"]={"held_for_review":1}
    other=tmp_path/"second-partition.json"
    inputs[2].append((other,write_json(other,audit)))
    report=run(inputs)
    assert report["selected_count"]==2
    assert report["excluded_counts"]["candidate_has_held_copy"]==1


def test_differing_candidate_copy_refuses(inputs,tmp_path):
    audit=json.loads(inputs[2][0][0].read_bytes())
    copy=audit["records"][0]
    audit["partition"]=2008
    audit["records"]=[{**copy,"source_pdf_sha256":"f"*64}]
    audit["batch"]={"offset":0,"processed":1,"total_members":1,"next_offset":None}
    audit["status_counts"]={"raw_review_candidate":1}
    other=tmp_path/"second-partition.json"
    inputs[2].append((other,write_json(other,audit)))
    with pytest.raises(batch.Refused,match="copies disagree"):
        run(inputs)
