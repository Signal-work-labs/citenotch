import json
import runpy
import sqlite3
import threading
from urllib.parse import urlencode

import pytest

from claimcheck import Corpus
from claimcheck.accounts import Accounts
from claimcheck.corpus import Case
from claimcheck.historical_catalog import APP_ID, VERSION
from claimcheck.web import make_server
from test_web import Site, PASSWORD
from pathlib import Path


@pytest.fixture
def catalog(tmp_path):
    script = Path(__file__).parents[1]/"scripts/historical_citation_catalog.py"
    schema = runpy.run_path(str(script))["SCHEMA"]
    file = tmp_path/"metadata.catalog.sqlite3"
    with sqlite3.connect(file) as db:
        db.execute(f"PRAGMA application_id={APP_ID}")
        db.execute(f"PRAGMA user_version={VERSION}")
        db.executescript(schema)
        summary = {"catalog_entries": 16, "first_decision_date": "1952-03-07", "last_decision_date": "1952-03-07"}
        db.execute("INSERT INTO catalog_meta VALUES (?,?)",("summary",json.dumps(summary)))
        db.executemany("INSERT INTO citations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",[
            (f"1952 INSC {i}", "1952-03-07", 1952,1952,"SUPP." if i==1 else "",1,512+i,519+i,
             10,100+i,f"1952_1_{512+i}_{519+i}",'[{"partition":1952}]') for i in range(1,17)
        ])
    return file


@pytest.fixture
def app(tmp_path,catalog):
    cases = Corpus([Case("local-fixture","Separate check",["2025 insc 15"],"SC",2025,"Synthetic body text.")])
    site = Site.__new__(Site)
    site.accounts = Accounts(tmp_path/"history-accounts.db")
    site.accounts.use_link(site.accounts.make_link("viewer@example.test"),PASSWORD)
    site.server = make_server(("127.0.0.1",0),cases,site.accounts,historical_catalog=catalog)
    threading.Thread(target=site.server.serve_forever,daemon=True).start()
    site.url=f"http://127.0.0.1:{site.server.server_port}"
    cookie=site.sign_in("viewer@example.test")
    yield site, cookie
    site.server.shutdown()
    site.server.server_close()


ROUTE="/historical-citations"


def test_catalog_requires_signin_and_is_discoverable(app):
    site,cookie=app
    assert site.call(ROUTE)[0] == 303
    assert f'href="{ROUTE}"' in site.call("/",cookie=cookie)[1]
    code,body,headers=site.call(ROUTE,cookie=cookie)
    assert code==200 and "Citation metadata only" in body and "cannot verify quotes" in body
    assert 'aria-current="page">Historical citations' in body
    assert headers["Cache-Control"] == "no-store"
    assert "16 matches" in body


@pytest.mark.parametrize("kind,value,contains",[
    ("neutral","1952 INSC 1","[1952] SUPP. 1 SCR 513"),
    ("scr","[1952] 1 SCR 514","1952 INSC 2"),
    ("date","1952-03-07","of 16 exact matches"),
    ("year","1952","of 16 exact matches"),
    ("neutral","1952 INSC 30","No exact match"),
])
def test_catalog_exact_search_and_scope(app,kind,value,contains):
    site,cookie=app
    code,body,_=site.call(ROUTE+"?"+urlencode({"kind":kind,"q":value}),cookie=cookie)
    assert code==200 and contains in body
    assert "Synthetic body text." not in body
    if "No exact" not in contains:
        assert "Open SCI register, PDF page 10" in body


def test_catalog_bounded_page_and_malformed_queries(app):
    site,cookie=app
    code,body,_=site.call(ROUTE+"?kind=year&q=1952&page=2",cookie=cookie)
    assert code==200 and "Showing 16–16 of 16 exact matches" in body
    assert 'rel="prev"' in body and 'rel="next"' not in body
    for query in ("kind=year&q=1952&page=2001","kind=year&q=1952&q=1953",
                  "path=%2Fetc%2Fpasswd","kind=date&q=1952-02-31",
                  "kind=neutral&q=1952+INSC+1%27+OR+1%3D1"):
        code,body,_=site.call(ROUTE+"?"+query,cookie=cookie)
        assert code==400 and "of 16 exact matches" not in body


def test_missing_and_corrupt_catalog_do_not_stop_verifier(app,catalog):
    site,cookie=app
    catalog.unlink()
    for content in (None,b"not sqlite"):
        if content:
            catalog.write_bytes(content)
        code,body,_=site.call(ROUTE,cookie=cookie)
        assert code==503 and "Catalog unavailable" in body and str(catalog) not in body
        assert site.call("/health")[0]==200 and site.call("/",cookie=cookie)[0]==200


def test_unconfigured_catalog_explains_missing(tmp_path):
    site=Site(tmp_path)
    try:
        cookie=site.sign_in("junior@firm.in")
        code,body,_=site.call(ROUTE,cookie=cookie)
        assert code==200 and "not enabled" in body and 'name="q"' not in body
    finally:
        site.server.shutdown()
        site.server.server_close()


def test_review_only_pilot_requires_exact_catalog_identity_and_signin(tmp_path, catalog, monkeypatch):
    import hashlib
    from claimcheck import judis_preview

    with sqlite3.connect(catalog) as db:
        db.execute("INSERT INTO citations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
            "2007 INSC 166", "2007-02-20", 2007, 2007, "", 2, 862, 875, 101, 789,
            "2007_2_862_875", '[{"partition":2007}]'))
    raw = json.dumps({"rows": [{
        "neutral": "2007 INSC 166", "decision_date": "2007-02-20", "archive_id": "2007_2_862_875",
        "scr_register_page": 101, "scr_register_ordinal": 789,
        "pages": [{"pdf_page": 1, "first_line": 8, "last_line": 9, "text": "<script>unsafe</script>\nDisposition."}],
    }]}).encode()
    monkeypatch.setattr(judis_preview, "DIGEST", hashlib.sha256(raw).hexdigest())
    artifact = tmp_path / "preview.json"
    artifact.write_bytes(raw)
    site = Site.__new__(Site)
    site.accounts = Accounts(tmp_path / "preview-accounts.db")
    site.accounts.use_link(site.accounts.make_link("viewer@example.test"), PASSWORD)
    site.server = make_server(("127.0.0.1", 0), Corpus([]), site.accounts,
                              historical_catalog=catalog, historical_judis_preview=artifact)
    threading.Thread(target=site.server.serve_forever, daemon=True).start()
    site.url = f"http://127.0.0.1:{site.server.server_port}"
    url = judis_preview.preview_url("2007 INSC 166")
    search = ROUTE + "?kind=neutral&q=2007+INSC+166"
    try:
        assert site.call(url)[0] == 303
        cookie = site.sign_in("viewer@example.test")
        code, content, headers = site.call(url, cookie=cookie)
        assert code == 200 and "Not verified for quotations." in content
        assert "Official PDF page 1" in content and "28670.pdf" in content
        assert "&lt;script&gt;unsafe&lt;/script&gt;" in content and "<script>unsafe" not in content
        assert headers["Cache-Control"] == "no-store"
        assert url in site.call(search, cookie=cookie)[1]
        assert site.call(judis_preview.preview_url("2007 INSC 607"), cookie=cookie)[0] == 404
        assert site.call(url + "&path=%2Fetc%2Fpasswd", cookie=cookie)[0] == 400
        with sqlite3.connect(catalog) as db:
            db.execute("UPDATE citations SET register_ordinal=790 WHERE neutral='2007 INSC 166'")
        assert url not in site.call(search, cookie=cookie)[1]
        assert site.call(url, cookie=cookie)[0] == 404
        artifact.write_bytes(raw + b" ")
        assert site.call(url, cookie=cookie)[0] == 503
        assert site.call(search, cookie=cookie)[0] == 200
        artifact.unlink()
        code, content, _ = site.call(url, cookie=cookie)
        assert code == 503 and str(artifact) not in content
        assert site.call("/health")[0] == 200
    finally:
        site.server.shutdown()
        site.server.server_close()


def test_judis_preview_without_sidecar(tmp_path):
    from claimcheck.judis_preview import preview_url
    site = Site(tmp_path)
    try:
        cookie = site.sign_in("boss@firm.in")
        assert site.call(preview_url("2007 INSC 166"), cookie=cookie)[0] == 404
    finally:
        site.server.shutdown()
        site.server.server_close()


def test_quick_and_brief_historical_lookup_stay_unverified(app):
    site, cookie = app
    claim = '“Confidential quoted wording has no available text.” 1952 INSC 13.'
    code, raw, headers = site.call("/check", claim.encode(), cookie=cookie, Accept="application/json")
    assert code == 200 and headers["Cache-Control"] == "no-store"
    payload = json.loads(raw)
    finding = payload["report"]["findings"][0]
    followup = finding["source_followup"]
    assert finding["status"] == "not_found" and "source" not in finding
    assert payload["report"]["worst"] == "not_found"
    assert followup["state"] == "matched" and followup["matching"] == 1
    assert followup["eligible_for_quote_or_text_verification"] is False
    assert followup["matches"][0]["neutral"] == "1952 INSC 13"
    assert "Confidential" not in json.dumps(followup)
    assert 'target="_blank" rel="noopener noreferrer"' in payload["html"]
    assert "case name, quotation and legal status remain unverified" in payload["html"]
    assert "SCI register page 10 (new tab)" in payload["html"]
    assert "official_pdf_url" not in followup["matches"][0]
    path = followup["catalog_url"]
    assert site.call(path, cookie=cookie)[0] == 200
    assert site.call(path)[0] == 303
    assert site.call("/check", claim.encode())[0] == 401
    code, body, _ = site.call("/quick-check", {"citation":"[1952] SUPP. 1 SCR 513",
                                             "quote":"A private quoted phrase"}, cookie=cookie)
    assert code == 200
    assert "Historical source follow-up" in body and "1952 INSC 1" in body
    assert "quotation and legal status remain unverified" in body
    assert "Quote mismatch" not in body
    assert "Open exact catalog search (new tab)" in body
    saved = {"title":"Source follow-up", "snapshot":raw, "proof":headers["X-Review-Proof"], "reviews":[]}
    code, data, _ = site.call("/saved-reviews", json.dumps(saved).encode(), cookie=cookie,
                              **{"Content-Type":"application/json"})
    assert code == 200
    review_id = json.loads(data)["id"]
    reopened = json.loads(site.call(f"/saved-reviews/{review_id}/data", cookie=cookie)[1])
    assert reopened["report"]["findings"][0]["source_followup"] == followup
    assert "Historical source follow-up" in reopened["html"]
    assert site.call(f"/saved-reviews/{review_id}/data")[0] == 303
    exported = json.loads(site.call("/saved-reviews/export", cookie=cookie)[1])
    assert exported[0]["report"]["findings"][0]["source_followup"] == followup


def test_missing_and_malformed_catalog_lookup_stay_fail_closed(app, catalog):
    site, cookie = app
    code, body, _ = site.call("/quick-check", {"citation":"1952 INSC 999"}, cookie=cookie)
    assert code == 200 and "No exact number in the historical catalog" in body
    with sqlite3.connect(catalog) as db:
        db.execute("UPDATE citations SET register_page=99999 WHERE neutral='1952 INSC 13'")
    code, body, _ = site.call("/quick-check", {"citation":"1952 INSC 13"}, cookie=cookie)
    assert code == 200 and "Historical catalog unavailable" in body and "99999" not in body
    catalog.unlink()
    code, body, _ = site.call("/quick-check", {"citation":"1952 INSC 13"}, cookie=cookie)
    assert code == 200 and "Historical catalog unavailable" in body
    assert site.call("/health")[0] == 200


def test_reviewed_official_links_reach_quick_and_brief_followup_without_promotion(app, catalog):
    from claimcheck.historical_source_links import REVIEWED
    site, cookie = app
    with sqlite3.connect(catalog) as db:
        for record in REVIEWED:
            year, volume, first, last = map(int, record.archive_id.split("_"))
            db.execute("INSERT INTO citations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
                record.neutral, record.decision_date, year, year, "", volume, first, last,
                record.register_page, record.register_ordinal, record.archive_id, '[{"partition":2007}]'))
    for record in REVIEWED:
        url = f"https://api.sci.gov.in/jonew/judis/{record.jid}.pdf"
        code, body, _ = site.call("/quick-check", {
            "citation":record.neutral, "quote":"Fictional unverified quotation."}, cookie=cookie)
        assert code == 200 and url in body and "quotation and legal status remain unverified" in body
    code, raw, _ = site.call("/check", b"The text is unknown. 2007 INSC 483.",
                             cookie=cookie, Accept="application/json")
    assert code == 200
    finding = json.loads(raw)["report"]["findings"][0]
    assert finding["status"] == "not_found"
    followup = finding["source_followup"]
    assert followup["eligible_for_quote_or_text_verification"] is False
    assert followup["matches"][0]["official_pdf_url"].endswith("/28922.pdf")
    assert "source" not in finding and not finding["evidence"]
