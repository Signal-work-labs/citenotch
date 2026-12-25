import json
import re
import threading
from xml.etree import ElementTree

import pytest

from claimcheck import Corpus
from claimcheck.accounts import Accounts
from claimcheck.audit import AuditLog, verify_chain
from claimcheck.corpus import Case
from claimcheck.web import make_server
from claimcheck.word_addin import PairCodes, secure_origin
from test_web import Site, PASSWORD, site


@pytest.fixture
def word_site(tmp_path, monkeypatch, request):
    monkeypatch.setenv("CLAIMCHECK_ENABLE_WORD", "1")
    if getattr(request, "param", False):
        monkeypatch.setenv("CLAIMCHECK_ENABLE_OCR", "1")
        monkeypatch.setattr("claimcheck.web.ocr_available", lambda: True)
    site=Site.__new__(Site)
    site.accounts=Accounts(tmp_path/"a.db")
    site.log=tmp_path/"audit.jsonl"
    site.accounts.use_link(site.accounts.make_link("viewer@example.test"), PASSWORD)
    site.server=make_server(("127.0.0.1",0),Corpus([Case("fictional","Fictional Alder v. Cedar",
        ["2025 insc 1111"],"Fictional court",2025,"The fictional record contains evidence for this test.",synthetic=True)]),
        site.accounts,AuditLog(site.log),public_url="https://citenotch.example.test")
    threading.Thread(target=site.server.serve_forever,daemon=True).start()
    site.url=f"http://127.0.0.1:{site.server.server_port}"
    cookie=site.sign_in("viewer@example.test")
    try:
        yield site,cookie
    finally:
        site.server.shutdown()
        site.server.server_close()


def pair(site,cookie):
    code,body,_=site.call("/word/pair",b"",cookie=cookie)
    assert code==200
    return re.search(r'id="word-code" value="([A-Za-z0-9_-]+)"',body)[1]


def check(site,token,body=b"Fictional Alder v. Cedar, 2025 INSC 1111.",origin="https://citenotch.example.test"):
    return site.call("/word/check",body,Authorization="Bearer "+token,Origin=origin,**{"Sec-Fetch-Site":"same-origin"})


def test_word_manifest_and_separate_pane_policy(word_site):
    site,cookie=word_site
    assert site.call("/word/manifest.xml")[0]==303
    assert "Word integration" in site.call("/account",cookie=cookie)[1]
    code,body,_=site.call("/word/manifest.xml",cookie=cookie)
    assert code==200 and "<Permissions>ReadDocument</Permissions>" in body
    assert "ReadWriteDocument" not in body and 'https://citenotch.example.test/word/pane' in body
    ElementTree.fromstring(body)
    code,body,headers=site.call("/word/pane")
    assert code==200 and "getSelectedDataAsync" in body and "getFileAsync" in body
    assert headers["Cache-Control"]=="no-store"
    assert "officeapis.public.onecdn.static.microsoft" in headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in site.call("/login")[2]["Content-Security-Policy"]
    assert "officeapis.public.onecdn.static.microsoft" not in site.call("/login")[2]["Content-Security-Policy"]


def test_word_code_single_use_session_revocation_and_scope(word_site):
    site,cookie=word_site
    assert site.call("/word/pair",b"")[0]==401
    token=pair(site,cookie)
    assert check(site,token,origin="https://other.example")[0]==403
    status,data,_=check(site,token)
    assert status==200 and json.loads(data)["findings"][0]["status"]=="citation_exists"
    assert check(site,token)[0]==401
    token=pair(site,cookie)
    assert site.call("/saved-reviews/export",Authorization="Bearer "+token)[0]==303
    site.call("/logout",b"",cookie=cookie)
    assert check(site,token)[0]==401


def test_word_new_pair_replaces_old_and_expiry(monkeypatch):
    codes=PairCodes()
    first=codes.issue(1,"session")
    second=codes.issue(1,"session")
    assert not codes.consume(first)
    assert codes.consume(second)[0]==1
    assert not codes.consume(second)
    third=codes.issue(1,"session")
    monkeypatch.setattr("claimcheck.word_addin.time.monotonic",lambda:10**12)
    assert not codes.consume(third)


def test_word_disabled_and_origin_validation(site):
    assert site.call("/word/pane")[0]==303
    assert site.call("/word/check",b"test")[0]==404
    assert secure_origin("https://valid.example/")=="https://valid.example"
    for bad in ("http://valid.example","https://user@valid.example","https://valid.example/path","https://valid.example?q=1"):
        assert not secure_origin(bad)


def test_word_check_audit_scope_and_password_revokes_code(word_site):
    site, cookie = word_site
    code = pair(site, cookie)
    text = b"Fictional private brief marker, Alder v. Cedar, 2025 INSC 1111."
    assert check(site, code, text)[0] == 200
    assert json.loads(site.call("/saved-reviews/export", cookie=cookie)[1]) == []
    assert verify_chain(site.log)[0]
    raw = site.log.read_text()
    completed = [entry["data"] for entry in map(json.loads, raw.splitlines())
                 if entry["event"] == "word_check_completed"]
    assert len(completed) == 1
    assert set(completed[0]) == {"user", "claims", "unchecked", "worst"}
    assert code not in raw and "Fictional private brief marker" not in raw
    assert code.encode() not in site.accounts.path.read_bytes()

    code = pair(site, cookie)
    status, body, _ = site.call("/account", {"old": "wrong", "password": "another fictional passphrase",
                                             "repeat": "different"}, cookie=cookie)
    assert status == 400 and "/word/setup" in body
    assert site.call("/account", {"old": PASSWORD, "password": "another fictional passphrase",
                                  "repeat": "another fictional passphrase"}, cookie=cookie)[0] == 303
    assert check(site, code)[0] == 401


@pytest.mark.parametrize("word_site", [True], indirect=True)
def test_word_and_opt_in_ocr_coexist_on_reopened_review(word_site):
    site, cookie = word_site
    assert 'id="use-ocr"' in site.call("/", cookie=cookie)[1]
    assert "/word/setup" in site.call("/account", cookie=cookie)[1]
    assert site.call("/word/pane")[0] == 200
    status, snapshot, headers = site.call("/check", b"Fictional Alder v. Cedar, 2025 INSC 1111.",
                                           cookie=cookie, Accept="application/json")
    assert status == 200
    payload = {"title": "Fictional review", "snapshot": snapshot, "proof": headers["X-Review-Proof"],
               "reviews": [], "baseline": {"hash": "a" * 64, "entries": []}}
    status, saved, _ = site.call("/saved-reviews", json.dumps(payload).encode(), cookie=cookie,
                                 **{"Content-Type": "application/json"})
    assert status == 200
    saved_id = json.loads(saved)["id"]
    status, body, _ = site.call("/saved-reviews/" + saved_id, cookie=cookie)
    assert status == 200 and 'id="use-ocr"' in body
    assert f'data-saved-review="{saved_id}"' in body
