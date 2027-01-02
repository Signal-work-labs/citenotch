from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import re
import runpy
import sqlite3
from pathlib import Path
from urllib.parse import urlencode

import pytest

from claimcheck import Corpus, judis_preview, source_review_queue as review
from claimcheck.historical_source_links import REVIEWED
from test_historical_web import catalog
from test_web import Site, PASSWORD


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture
def source_fixture(tmp_path, catalog, monkeypatch):
    rows, pins = [], {}
    for item in REVIEWED:
        neutral = item.neutral
        n = review.PILOT[neutral][3]
        pages = [{"pdf_page": i, "first_line": 1, "last_line": 1,
                  "text": f"Fictional review example <script> {neutral} page {i}"} for i in range(1, n+1)]
        for page in pages:
            page["text_sha256"] = digest(page["text"])
        download, payload, body = digest(neutral+" download"), digest(neutral+" payload"), digest("\n\n".join(p["text"] for p in pages))
        pins[neutral] = (download, payload, body, n, review.PILOT[neutral][4])
        rows.append({"neutral": neutral, "decision_date": item.decision_date, "archive_id": item.archive_id,
                     "scr_register_page": item.register_page, "scr_register_ordinal": item.register_ordinal,
                     "source_url": f"https://api.sci.gov.in/jonew/judis/{item.jid}.pdf",
                     "official_download_sha256": download, "pdf_payload_sha256": payload,
                     "official_text_sha256": body, "pages": pages})
        first = int(item.scr.rsplit(" ", 1)[-1]); volume = int(item.scr.split()[1])
        with sqlite3.connect(catalog) as db:
            db.execute("INSERT INTO citations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
                neutral, item.decision_date, 2007, 2007, "", volume, first, item.last_page, item.register_page,
                item.register_ordinal, item.archive_id, '[{"partition":2007}]'))
    raw = json.dumps({"rows": rows}).encode()
    preview = tmp_path / "synthetic-preview.json"
    preview.write_bytes(raw)
    monkeypatch.setattr(review, "PILOT", pins)
    monkeypatch.setattr(judis_preview, "EXPANDED_DIGEST", hashlib.sha256(raw).hexdigest())
    corpus = Corpus([])
    site = Site(tmp_path, corpus, historical_catalog=catalog, source_review_preview=preview)
    for email in ("second@firm.in", "third@firm.in"):
        site.accounts.use_link(site.accounts.make_link(email, True), PASSWORD)
    yield site, catalog, preview, raw
    site.server.shutdown()
    site.server.server_close()


def form(site, cookie, packet, outcome="matches", reason=""):
    code, body, _ = site.call(review.detail_url(packet.record.neutral), cookie=cookie)
    assert code == 200
    proof = re.search(r'name="csrf" value="([0-9a-f]+)"', body)[1]
    return {"citation": packet.record.neutral, "packet": packet.fingerprint, "csrf": proof,
            "outcome": outcome, "reason": reason, "pages": [str(n) for n in range(1, packet.pages + 1) if n not in packet.mismatches],
            "checks": list(review.CHECKS)}


def post(site, cookie, data, **headers):
    return site.call(review.ROUTE, urlencode(data, doseq=True).encode(), cookie, **headers)


def test_source_queue_two_blind_independent_receipts_never_admit(source_fixture):
    site, catalog, preview, raw = source_fixture
    a, b, c = (site.sign_in(email) for email in ("boss@firm.in", "second@firm.in", "third@firm.in"))
    member = site.sign_in("junior@firm.in")
    packet = review.packets()["2007 INSC 29"]
    url = review.detail_url(packet.record.neutral)
    export = url + "&receipt=1"
    search = "/historical-citations?"+urlencode({"kind":"neutral", "q":packet.record.neutral})
    assert site.call(review.ROUTE)[0] == 303
    assert site.call(review.ROUTE, cookie=member)[0] == 404
    assert review.ROUTE not in site.call("/", cookie=member)[1]
    assert review.ROUTE in site.call("/", cookie=a)[1]
    assert url.replace("&", "&amp;") in site.call(search,cookie=a)[1]
    assert url not in site.call(search,cookie=member)[1]
    code, body, headers = site.call(url,cookie=a)
    assert code == 200 and headers["Cache-Control"] == "no-store"
    assert "Not verified for quotations or index admission" in body
    assert "Fictional review example" not in body
    first = form(site,a,packet)
    assert site.call(export,cookie=a)[0] == 404
    assert post(site,a,first)[0] == 303
    receipt = json.loads(site.call(export,cookie=a)[1])
    assert receipt["outcome"] == "matches" and receipt["pages_checked"] == list(range(1, packet.pages+1))
    assert receipt["source_verified"] is False and receipt["eligible_for_quote_or_index"] is False and receipt["admitted_text_count"] == 0
    assert receipt["packet_sha256"] == packet.fingerprint and isinstance(receipt["reviewer_account_id"], int)
    assert site.call(export,cookie=b)[0] == 404
    other = site.call(url,cookie=b)[1]
    assert "Your immutable receipt" not in other and "Awaiting another independent review" in other
    assert "boss@firm.in" not in other
    assert post(site,a,first)[0] == 400
    second = form(site,b,packet)
    assert post(site,b,second)[0] == 303
    assert "Two matching reviews; separate admission assessment required" in site.call(url,cookie=a)[1]
    assert json.loads(site.call(export,cookie=a)[1]) == receipt  # immutable own export after second vote
    assert "Two matching reviews; separate admission assessment required" not in site.call(url,cookie=c)[1]
    assert "No new receipt can be submitted" in site.call(url,cookie=c)[1]
    assert site.call(export,cookie=c)[0] == 404
    assert post(site,c,{**second,"csrf":review.csrf(c.partition("=")[2],packet)})[0] == 400
    assert "Not verified for quotations" in site.call(url+"&draft=1",cookie=a)[1]
    assert site.call(url+"&draft=1",cookie=member)[0] == 404
    # Enabling the administrator-only artifact must not enable the general member preview.
    assert site.call(judis_preview.preview_url(packet.record.neutral),cookie=member)[0] == 404
    code,text,_ = site.call("/check", b"2007 INSC 29. 'Fictional review example'.",cookie=a,Accept="application/json")
    assert code == 200 and "Fictional review example <script>" not in text
    assert preview.read_bytes() == raw


def test_source_review_csrf_and_fail_closed_inputs(source_fixture):
    site,catalog,preview,raw=source_fixture
    a,b = (site.sign_in(email) for email in ("boss@firm.in","second@firm.in"))
    member = site.sign_in("junior@firm.in")
    packet = review.packets()["2007 INSC 632"]
    data = form(site,a,packet)
    url = review.detail_url(packet.record.neutral)
    assert post(site,"",data)[0] == 401
    assert post(site,member,data)[0] == 404
    assert post(site,b,data)[0] == 403
    assert post(site,a,data,**{"Sec-Fetch-Site":"cross-site"})[0] == 403
    for invalid in ({**data,"unknown":"x"},{**data,"pages":[]},{**data,"pages":["1","1"]},
                    {**data,"checks":["independent"]},{**data,"packet":"f"*64},
                    {**data,"citation":[packet.record.neutral,packet.record.neutral]},
                    {**data,"reason":"text"}):
        assert post(site,a,invalid)[0] == 400
    assert post(site,a,{**data,"csrf":"f"*64})[0] == 403
    assert site.call(url+"&path=%2Fetc%2Fpasswd",cookie=a)[0] == 400
    assert site.call(url+"&draft=1&receipt=1",cookie=a)[0] == 400
    assert site.call(url+"&receipt=1",cookie=member)[0] == 404
    preview.write_bytes(raw+b" ")
    assert site.call(url,cookie=a)[0] == 503 and post(site,a,data)[0] == 503
    preview.write_bytes(raw)
    with sqlite3.connect(catalog) as db:
        db.execute("UPDATE citations SET register_ordinal=1 WHERE neutral=?",(packet.record.neutral,))
    assert site.call(url,cookie=a)[0] == 503 and post(site,a,data)[0] == 503
    assert site.call(url+"&receipt=1",cookie=a)[0] == 404
    assert "Held: pinned draft or catalog identity unavailable" in site.call(review.ROUTE,cookie=a)[1]
    assert site.call("/health")[0] == 200


def test_known_discrepancy_held_and_review_reason_required(source_fixture):
    site, _, _, _ = source_fixture
    a,b = (site.sign_in(email) for email in ("boss@firm.in","second@firm.in"))
    packet = review.packets()["2007 INSC 483"]
    url = review.detail_url(packet.record.neutral)
    code, body, _ = site.call(url,cookie=a)
    assert code == 200 and 'Page 2: known discrepancy, held' in body and 'value="matches"' not in body
    data = form(site,a,packet,"hold","text")
    assert post(site,a,{**data,"outcome":"matches","reason":""})[0] == 400
    assert post(site,a,{**data,"reason":""})[0] == 400
    assert post(site,a,{**data,"checks":[]})[0] == 400
    assert post(site,a,{**data,"pages":[*data["pages"],"2"]})[0] == 400
    assert post(site,a,data)[0] == 303
    second = form(site,b,packet,"hold","context")
    assert post(site,b,second)[0] == 303
    receipt = json.loads(site.call(url+"&receipt=1",cookie=a)[1])
    assert receipt["held_reason"] == "text" and receipt["known_discrepancy_pages"] == [2]
    assert receipt["source_verified"] is False and receipt["admitted_text_count"] == 0
    assert "Held: known extraction discrepancy" in site.call(url,cookie=b)[1]


def test_source_queue_readiness_probe_and_unconfigured_preview(source_fixture):
    site, catalog, preview, raw = source_fixture
    probe = runpy.run_path(str(Path(__file__).parents[1]/"scripts/preflight_source_review_queue.py"))["readiness"]
    ready = probe(catalog, preview)
    assert ready["ready"] == ready["total"] == 3 and ready["admitted_text_count"] == 0
    assert all(not r["source_verified"] and not r["eligible_for_quote_or_index"] for r in ready["records"])
    assert "Fictional review example" not in json.dumps(ready)
    preview.unlink()
    assert probe(catalog, preview)["ready"] == 0
    a = site.sign_in("boss@firm.in")
    code, body, _ = site.call(review.ROUTE, cookie=a)
    assert code == 200 and "0/3 pinned packets ready" in body
    assert "Review is unavailable for held packets" in body
    assert str(preview) not in body


def test_stale_admin_and_two_receipt_cap_are_transactional(source_fixture):
    site, _, _, _ = source_fixture
    packet = review.packets()["2007 INSC 29"]
    accounts = {u.email: u for u in site.accounts.users()}
    a = site.sign_in("boss@firm.in")
    former = accounts["second@firm.in"]
    b = site.sign_in(former.email)
    # A role revoked after the page was rendered must not write even through
    # the storage API that received the stale user object.
    data = form(site,b,packet)
    site.accounts.update(former.id, admin=False)
    queue = review.ReviewQueue(site.accounts.path)
    fields = {k: v if isinstance(v,list) else [v] for k,v in data.items() if k != "citation"}
    with pytest.raises(PermissionError):
        queue.record(former, packet, fields, b.partition("=")[2])
    assert post(site,b,data)[0] in (401,404)
    assert "0/2 independent receipts" in site.call(review.detail_url(packet.record.neutral),cookie=a)[1]


def test_concurrent_distinct_administrators_cannot_record_third_receipt(source_fixture):
    site, _, _, _ = source_fixture
    packet = review.packets()["2007 INSC 29"]
    admins = [u for u in site.accounts.users() if u.admin]
    queue = review.ReviewQueue(site.accounts.path)
    def attempt(user):
        token = "synthetic-session-" + str(user.id)
        fields = {"packet": [packet.fingerprint], "csrf": [review.csrf(token,packet)], "outcome": ["matches"],
                  "reason": [""], "pages": [str(n) for n in range(1,packet.pages+1)], "checks": list(review.CHECKS)}
        try:
            queue.record(user,packet,fields,token)
            return True
        except review.ReviewError:
            return False
    with ThreadPoolExecutor(max_workers=3) as pool:
        assert sorted(pool.map(attempt, admins)) == [False,True,True]
    assert all(queue.state(u,packet)["count"] == 2 for u in admins)
