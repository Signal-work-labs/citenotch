import io
import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import pytest

from claimcheck import Corpus
from claimcheck.accounts import AccountError, Accounts
from claimcheck.audit import AuditLog, verify_chain
from claimcheck.corpus import Case
from claimcheck.web import COOKIE, MAX_TEXT, BadInput, make_server, read_document

PASSWORD = "correct horse battery"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


class Site:
    def __init__(self, tmp, corpus=None, **server_options):
        case = Case("k", "Mamman Khan versus State of Haryana", ["2025 insc 1113"], "SC", 2025,
                    "Separate trial of a legislator without legal reason is unfair to the accused.")
        self.accounts = Accounts(tmp / "a.db")
        self.log = tmp / "audit.jsonl"
        for who, admin in (("boss@firm.in", True), ("junior@firm.in", False)):
            self.accounts.use_link(self.accounts.make_link(who, admin), PASSWORD)
        self.server = make_server(("127.0.0.1", 0), corpus if corpus is not None else Corpus([case]), self.accounts, AuditLog(self.log), **server_options)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def call(self, path, data=None, cookie="", *, method=None, **headers):
        if isinstance(data, dict):
            data = urllib.parse.urlencode(data).encode()
        if cookie:
            headers["Cookie"] = cookie
        try:
            with OPENER.open(urllib.request.Request(self.url + path, data=data, method=method, headers=headers)) as r:
                return r.status, r.read().decode(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), e.headers

    def sign_in(self, email, password=PASSWORD):
        code, _, headers = self.call("/login", {"email": email, "password": password})
        return headers["Set-Cookie"].split(";")[0] if code == 303 else None


@pytest.fixture
def site(tmp_path):
    s = Site(tmp_path)
    yield s
    s.server.shutdown()
    s.server.server_close()


def docx(body, extra=None):
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f"<w:document {ns}><w:p><w:r><w:t>{body}</w:t></w:r></w:p></w:document>")
        for name, text in (extra or {}).items():
            z.writestr(name, f"<w:x {ns}><w:p><w:t>{text}</w:t></w:p></w:x>")
    return buf.getvalue()


def test_nothing_but_health_and_sign_in_is_open(site):
    assert site.call("/health")[0] == 200 and site.call("/login")[0] == 200
    for path in ("/", "/account", "/admin", "/nope"):
        for cookie in ("", COOKIE + "=wrong", 'x="', COOKIE + "="):
            code, _, headers = site.call(path, cookie=cookie)
            assert (code, headers["Location"]) == (303, "/login")
    for path in ("/check", "/account", "/admin", "/logout", "/nope"):
        assert site.call(path, b"x")[0] == 401


def test_private_robots_policy_has_get_and_head_without_session(site):
    policy = "User-agent: *\nDisallow: /\n"
    # Requests reach the same handler that production uses, without following redirects.
    for cookie in ("", COOKIE + "=wrong", site.sign_in("junior@firm.in")):
        for method in ("GET", "HEAD"):
            code, body, headers = site.call("/robots.txt", cookie=cookie, method=method)
            assert code == 200
            assert headers["Content-Type"] == "text/plain; charset=utf-8"
            assert headers["Content-Length"] == str(len(policy))
            assert headers["Cache-Control"] == "no-store"
            assert "Set-Cookie" not in headers and "Location" not in headers
            assert body == (policy if method == "GET" else "")


def test_robots_exception_does_not_open_private_routes(site):
    review_id = "0" * 32
    for path in ("/", "/sitemap.xml", "/robots.txt/extra", "/robots.txt.bak",
                 "/judgments", f"/judgments/{review_id}", "/saved-reviews",
                 f"/saved-reviews/{review_id}/data", "/saved-reviews/export"):
        code, body, headers = site.call(path)
        assert code == 303 and headers["Location"] == "/login" and not body
        code, body, _ = site.call(path, method="HEAD")
        assert code == 501 and not body
    assert site.call("/check", b"private brief")[0] == 401
    assert site.call("/robots.txt", b"")[:2] == (401, "Please sign in again.")


def test_app_brand_and_public_icon_do_not_change_session_contract(site):
    code, body, headers = site.call("/login")
    assert code == 200 and "<title>Sign in | CiteNotch</title>" in body
    assert '<link rel="icon" href="/favicon.svg" type="image/svg+xml">' in body
    assert '<img class="brand-mark" src="/favicon.svg" alt=""' in body
    assert "img-src 'self'" in headers["Content-Security-Policy"]
    code, icon, headers = site.call("/favicon.svg")
    assert code == 200 and headers.get_content_type() == "image/svg+xml"
    assert icon.startswith("<svg") and "#216553" in icon
    assert "Set-Cookie" not in headers
    assert site.sign_in("junior@firm.in").startswith("__Host-claimcheck=")


def test_sign_in_sets_a_locked_down_cookie_and_sign_out_ends_it(site):
    code, _, headers = site.call("/login", {"email": " Junior@Firm.in ", "password": PASSWORD})
    cookie = headers["Set-Cookie"]
    assert code == 303 and cookie.startswith("__Host-") and all(x in cookie for x in ("Secure", "HttpOnly", "SameSite=Lax", "Path=/"))
    cookie = cookie.split(";")[0]
    assert site.call("/", cookie=cookie)[0] == 200
    assert cookie.split("=")[1].encode() not in site.accounts.path.read_bytes()
    assert site.call("/logout", b"", cookie=cookie)[0] == 303
    assert site.call("/", cookie=cookie)[0] == 303  # dead on the server, not only in the browser


def test_wrong_password_and_unknown_user_look_the_same(site):
    a = site.call("/login", {"email": "junior@firm.in", "password": "not the password"})
    b = site.call("/login", {"email": "nobody@firm.in", "password": "not the password"})
    assert a[0] == b[0] == 401 and a[1].replace("junior", "nobody") == b[1]


def test_cross_site_posts_are_refused(site):
    cookie = site.sign_in("boss@firm.in")
    for bad in ({"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Origin": "https://evil.example"}, {"Origin": "null"}):
        for path in ("/login", "/logout", "/check", "/admin", "/account", "/set-password"):
            assert site.call(path, b"action=invite", cookie=cookie, **bad)[0] == 403
    assert site.call("/", cookie=cookie)[0] == 200


def test_members_cannot_administer(site):
    cookie = site.sign_in("junior@firm.in")
    assert site.call("/admin", cookie=cookie)[0] == 404
    assert site.call("/admin", {"action": "admin", "id": "2"}, cookie=cookie)[0] == 404
    assert "Users" not in site.call("/", cookie=cookie)[1]
    assert not site.accounts.users()[1].admin


def test_invitation_to_first_check(site):
    boss = site.sign_in("boss@firm.in")
    code, body, _ = site.call("/admin", {"action": "invite", "email": "new@firm.in"}, cookie=boss)
    path = "/set-password?token=" + re.search(r"token=([\w-]+)", body)[1]
    assert code == 200 and "new@firm.in" in site.call(path)[1]
    token = path.split("=")[1]
    form = {"token": token, "password": "a long enough phrase", "repeat": "a long enough phrase"}
    assert site.call("/set-password", {**form, "repeat": "different"})[0] == 400
    assert site.call("/set-password", {**form, "password": "short", "repeat": "short"})[0] == 400
    assert site.call("/set-password", form)[0] == 303
    assert site.call("/set-password", form)[0] == 400 and site.call(path)[0] == 404  # once only
    cookie = site.sign_in("new@firm.in", "a long enough phrase")
    assert site.call("/check", b"Mamman Khan v. State of Haryana, 2025 INSC 1113.", cookie=cookie)[0] == 200
    log = site.log.read_text()
    assert verify_chain(site.log)[0] and '"check_requested"' in log and "firm.in" not in log and "enough phrase" not in log


def test_deactivation_and_reset_end_sessions_at_once(site):
    boss, junior = site.sign_in("boss@firm.in"), site.sign_in("junior@firm.in")
    assert site.call("/admin", {"action": "deactivate", "id": "2"}, cookie=boss)[0] == 200
    assert site.call("/", cookie=junior)[0] == 303 and site.sign_in("junior@firm.in") is None
    assert site.call("/admin", {"action": "reset", "email": "junior@firm.in"}, cookie=boss)[0] == 400
    assert site.call("/admin", {"action": "activate", "id": "2"}, cookie=boss)[0] == 200
    junior = site.sign_in("junior@firm.in")
    body = site.call("/admin", {"action": "reset", "email": "junior@firm.in", "make_admin": "1"}, cookie=boss)[1]
    site.accounts.use_link(re.search(r"token=([\w-]+)", body)[1], "another good phrase")
    assert site.call("/", cookie=junior)[0] == 303 and site.sign_in("junior@firm.in") is None
    assert site.sign_in("junior@firm.in", "another good phrase") and not site.accounts.users()[1].admin


def test_admins_cannot_lock_everyone_out_or_break_the_page(site):
    boss = site.sign_in("boss@firm.in")
    for form in ({"action": "deactivate", "id": "1"}, {"action": "member", "id": "1"}, {"action": "deactivate", "id": "99"},
                 {"action": "deactivate", "id": "x"}, {"action": "nope"}, {"action": "invite", "email": "junior@firm.in"},
                 {"action": "invite", "email": "<script>@x.in"}, {"action": "reset", "email": "ghost@firm.in"}):
        code, body, _ = site.call("/admin", form, cookie=boss)
        assert code == 400 and "<script>@" not in body
    with pytest.raises(AccountError):
        site.accounts.update(1, admin=False)
    assert site.accounts.users()[0].admin


def test_change_password(site):
    cookie, other = site.sign_in("junior@firm.in"), site.sign_in("junior@firm.in")
    new = {"password": "a brand new phrase", "repeat": "a brand new phrase"}
    assert site.call("/account", {"old": "wrong one here", **new}, cookie=cookie)[0] == 400
    assert site.call("/account", {"old": PASSWORD, **new}, cookie=cookie)[0] == 303
    assert site.call("/", cookie=cookie)[0] == site.call("/", cookie=other)[0] == 303
    assert site.sign_in("junior@firm.in") is None and site.sign_in("junior@firm.in", "a brand new phrase")


def test_check_reports_and_escapes(site):
    cookie = site.sign_in("junior@firm.in")
    code, body, _ = site.call("/check", b"Separate trial of a legislator without legal reason is unfair to the accused. "
                              b"Mamman Khan v. State of Haryana, 2025 INSC 1113. As in <script>alert(1)</script> (2026) 4 XYZ 9 and Fake <b> (supra).",
                              cookie=cookie)
    assert code == 200 and 'data-finding="ok"' in body and "Not checked" in body
    assert re.search(r'<h3 id="finding-title-\d+">Mamman Khan', body)
    assert '<span class="badge">Verified</span>' in body
    assert "<script" not in body and "<b>" not in body



def test_brief_intake_exposes_two_inputs_and_keeps_javascript_fallback_safe(site):
    cookie = site.sign_in("junior@firm.in")
    code, html, headers = site.call("/", cookie=cookie)
    assert code == 200
    assert '<main id="main" class="brief-page"><h1>Check citations in a brief</h1>' in html
    assert "Submit a brief" not in html
    assert 'aria-controls="paste-panel">Paste text instead' in html
    assert '<div id="paste-panel" hidden>' in html
    assert 'aria-controls="upload-panel" hidden>Use a file instead' in html
    assert 'id="brief-actions" class="form-row brief-actions" hidden' in html
    assert '<a href="/sample-review">Explore a fictional review</a>' in html
    assert '<span>Upload a brief</span>' in html
    assert 'aria-describedby="text-help"' in html and 'aria-describedby="file-help"' in html
    assert 'id="run" type="submit" disabled' in html
    assert 'Enable JavaScript to check a brief' in html
    assert "Check missing citations independently" in html and "Data handling" in html
    assert "script-src 'sha256-" in headers["Content-Security-Policy"]

    # Both the paste and the file mode send the existing raw UTF-8 payload.
    brief = "Mamman Khan v. State of Haryana, 2025 INSC 1113.".encode("utf-8")
    for content_type in ("application/octet-stream", "text/plain"):
        code, report, _ = site.call(
            "/check", brief, cookie=cookie, Accept="application/json",
            **{"Content-Type": content_type},
        )
        assert code == 200 and "findings" in json.loads(report)["report"]


def test_intake_and_report_are_separate_views(site):
    cookie = site.sign_in("junior@firm.in")
    code, html, _ = site.call("/", cookie=cookie)
    assert code == 200
    assert '<div id="intake-view">' in html and '<div id="review-view" hidden>' in html
    assert 'id="resume-review" class="form-row workspace-notice" hidden' in html
    assert html.index('id="baseline-control"') < html.index('id="intake-view"')
    assert html.index('id="edit-input"') < html.index('id="out"')
    assert "These results are from the previous input" in html


def test_check_workspace_report_includes_export_and_filter_categories(site):
    cookie = site.sign_in("junior@firm.in")
    text = (b"Separate trial of a legislator without legal reason is unfair to the accused. "
            b"Mamman Khan v. State of Haryana, 2025 INSC 1113. "
            b"Unknown v. Other, 2025 INSC 9988. As stated earlier, ibid.")
    code, body, headers = site.call("/check", text, cookie=cookie, Accept="application/json")
    assert code == 200 and headers.get_content_type() == "application/json"
    payload = json.loads(body)
    html, report = payload["html"], payload["report"]
    assert report["counts"] == {"verified": 1, "not_found": 1}
    assert report["unchecked"]
    assert html.index('data-finding="flag"') < html.index('data-finding="unchecked"') < html.index('data-finding="ok"')
    assert '<option value="attention" selected>Needs attention</option>' in html
    assert re.search(r'<article [^>]*data-finding="ok"[^>]* hidden>', html)
    assert f'{1 + len(report["unchecked"])} of {2 + len(report["unchecked"])} shown' in html
    assert "All detected citations passed" not in html
    assert 'data-finding="unchecked"' in html and 'id="export"' in html
    assert "Brief excerpt" in html
    assert headers["Cache-Control"] == "no-store"


def test_verified_citation_does_not_hide_unchecked_reference_warning(site):
    cookie = site.sign_in("junior@firm.in")
    brief = (b"Separate trial of a legislator without legal reason is unfair to the accused. "
             b"Mamman Khan v. State of Haryana, 2025 INSC 1113. As stated earlier, ibid.")
    code, body, _ = site.call("/check", brief, cookie=cookie, Accept="application/json")
    assert code == 200
    payload = json.loads(body)
    assert payload["report"]["counts"] == {"verified": 1}
    assert payload["report"]["unchecked"]
    assert "Review the findings that need attention" in payload["html"]
    assert "All detected citations passed" not in payload["html"]


@pytest.fixture
def synthetic_site(tmp_path):
    corpus = Corpus.from_dir(Path(__file__).resolve().parent.parent / "data" / "corpus")
    s = Site(tmp_path, corpus)
    yield s
    s.server.shutdown()
    s.server.server_close()


def test_workspace_keeps_brief_first_and_preserves_word_diff_and_review_actions(synthetic_site):
    cookie = synthetic_site.sign_in("junior@firm.in")
    brief = (b'The standard: "A property owner who invites independent contractors onto a loading dock may inspect '
             b'the structure for hidden hazards before work begins." '
             b'Hartwell v. Orrin Logistics, 412 Synth. Rep. 118 (Synth. Cir. 2004).')
    code, body, _ = synthetic_site.call("/check", brief, cookie=cookie, Accept="application/json")
    assert code == 200
    payload = json.loads(body)
    assert payload["report"]["counts"] == {"quote_mismatch": 1}
    html = payload["html"]
    assert "<del>may</del>" in html and "<ins>must</ins>" in html
    assert '<details class="finding-evidence" open>' in html
    assert '<option value="attention" selected>' not in html
    assert html.index('class="evidence-pane evidence-brief"') < html.index('class="evidence-pane evidence-source"')
    assert html.index("<h4>Brief excerpt</h4>") < html.index("<h4>Corpus evidence</h4>") < html.index("Record review")
    assert 'id="export-text"' in html and 'id="export"' in html and 'id="pin-baseline"' in html


def test_check_with_no_citations_requires_manual_review(site):
    cookie = site.sign_in("junior@firm.in")
    code, body, _ = site.call("/check", b"A document with no citations.", cookie=cookie, Accept="application/json")
    payload = json.loads(body)
    assert code == 200 and payload["report"]["worst"] == "needs_review"
    assert "No supported citations were checked" in payload["html"]


def test_docx_limits_combined_body_and_notes():
    data = docx("a" * (MAX_TEXT // 2), {"word/endnotes.xml": "b" * (MAX_TEXT // 2)})
    with pytest.raises(BadInput, match="too long"):
        read_document(data)


def test_bad_requests(site):
    c = site.sign_in("junior@firm.in")
    assert site.call("/check", b"  ", c)[0] == 400
    assert site.call("/check", b"%PDF-1.7", c)[0] == 400
    assert site.call("/check", b"a", c, **{"Content-Length": "5000001"})[0] == 413  # refused before the body is read
    assert site.call("/login", b"a", **{"Content-Length": "10001"})[0] == 413
    assert site.call("/login", b"\xff\xfe=%zz")[0] == 400
    assert site.call("/login", "&".join("a=1" for _ in range(50)).encode())[0] == 400


def test_docx_includes_footnotes():
    text = read_document(docx("Body.", {"word/footnotes.xml": "Ram v. Shyam, 2025 INSC 1"}))
    assert "Body." in text and "2025 INSC 1" in text


@pytest.mark.parametrize("data", [b"PK\x03\x04junk", docx("x")[:-30], b"\xff\xfe\x00", docx("<!DOCTYPE a>")])
def test_unreadable_files_are_rejected(data):
    with pytest.raises(BadInput):
        read_document(data)


def test_possible_corpus_match_retains_automated_outcome(site):
    cookie = site.sign_in("junior@firm.in")
    brief = b"Mamman Khan v. State of Haryana, 2025 INSC 9999. See also ibid."
    code, body, _ = site.call("/check", brief, cookie=cookie, Accept="application/json")
    assert code == 200
    payload = json.loads(body)
    finding = payload["report"]["findings"][0]
    assert finding["status"] == "citation_mismatch"
    assert finding["citation_candidates"] == [{
        "name": "Mamman Khan versus State of Haryana",
        "court": "SC", "year": 2025, "citation_keys": ["2025 insc 1113"],
    }]
    assert 'data-review-target="finding" data-review-index="0"' in payload["html"]
    assert 'data-review-target="unchecked" data-review-index="0"' in payload["html"]


def test_check_returns_original_source_excerpt_for_a_verified_quote(site):
    cookie = site.sign_in("junior@firm.in")
    data = (b'"Separate trial of a legislator without legal reason is unfair to the accused." '
            b"Mamman Khan v. State of Haryana, 2025 INSC 1113.")
    code, body, _ = site.call("/check", data, cookie=cookie, Accept="application/json")
    assert code == 200
    excerpt = "Separate trial of a legislator without legal reason is unfair to the accused"
    payload = json.loads(body)
    finding = payload["report"]["findings"][0]
    assert f"<blockquote>{excerpt}</blockquote>" in payload["html"]
    assert finding["status"] == "verified"
    assert finding["evidence"] == [excerpt]
    code, body, _ = site.call("/check", data, cookie=cookie)
    assert code == 200 and f"<blockquote>{excerpt}</blockquote>" in body


def test_check_flags_reordered_ellipsis_quote_in_review(site):
    cookie = site.sign_in("junior@firm.in")
    data = (b'"is unfair to the accused ... Separate trial of a legislator." '
            b"Mamman Khan v. State of Haryana, 2025 INSC 1113.")
    code, body, _ = site.call("/check", data, cookie=cookie, Accept="application/json")
    assert code == 200
    payload = json.loads(body)
    finding = payload["report"]["findings"][0]
    assert finding["status"] == "quote_mismatch"
    assert finding["evidence"] == ["Separate trial of a legislator", "is unfair to the accused"]
    assert "not in that order" in payload["html"]


def test_upload_quota_runs_before_document_parser(site, monkeypatch):
    from claimcheck import web
    from claimcheck.accounts import LIMITS

    monkeypatch.setitem(LIMITS, "checks", 1)
    cookie = site.sign_in("junior@firm.in")
    assert site.call("/check", b"plain text", cookie=cookie)[0] == 200

    def should_not_parse(_):
        pytest.fail("over-quota uploads must not be parsed")

    monkeypatch.setattr(web, "_parse_upload", should_not_parse)
    assert site.call("/check", docx("A sample brief"), cookie=cookie)[0] == 429


def test_web_audit_does_not_store_document_details(site):
    cookie = site.sign_in("junior@firm.in")
    code, _, _ = site.call("/check", docx("Mamman Khan v. State of Haryana, 2025 INSC 1113."), cookie=cookie)
    assert code == 200
    events = [json.loads(line) for line in site.log.read_text().splitlines()]
    checked = [event["data"] for event in events if event["event"] == "document_checked"]
    assert len(checked) == 1 and checked[0]["claims"] == 1
    assert set(checked[0]) == {"user", "claims", "unchecked", "worst"}
    assert all("doc_sha256" not in event["data"] for event in events)
    assert verify_chain(site.log)[0]


def test_worker_timeout_reports_generic_error(monkeypatch):
    from claimcheck import web

    def timeout(*args, **kwargs):
        assert "CLAIMCHECK_SMTP_PASSWORD" not in kwargs["env"]
        raise web.subprocess.TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr(web.subprocess, "run", timeout)
    with pytest.raises(BadInput, match="exceeded its limits"):
        web._parse_upload(docx("A sample brief"))


def test_reviewer_handoff_is_offered_alongside_full_exports(site):
    cookie = site.sign_in("junior@firm.in")
    code, body, _ = site.call("/check", b"Orchid v. Pine, 2025 INSC 9998.", cookie=cookie, Accept="application/json")
    assert code == 200
    html = json.loads(body)["html"]
    assert 'id="export-handoff">Download reviewer handoff' in html
    assert 'id="export-text">Download review' in html
    assert 'id="export">Download JSON' in html


def test_review_queue_is_distinct_from_automated_result(site):
    cookie = site.sign_in("junior@firm.in")
    code, body, _ = site.call("/check", b"Orchid v. Pine, 2025 INSC 9998.", cookie=cookie, Accept="application/json")
    assert code == 200
    payload = json.loads(body)
    assert '1 item' in payload["html"]
    assert 'value="remaining">Remaining review' in payload["html"]
    assert 'id="next-pending" type="button" hidden>Next pending item' in payload["html"]
    assert 'Decisions do not change automated findings' in payload["html"]
    assert payload["report"]["worst"] != "verified"


def test_fictional_walkthrough_is_isolated_and_shows_distinct_results(site):
    assert site.call("/sample-review")[0] == 303
    cookie = site.sign_in("junior@firm.in")
    before = site.log.read_bytes() if site.log.exists() else None
    code, html, _ = site.call("/sample-review", cookie=cookie)
    assert code == 200
    assert "Nothing is uploaded, saved, or checked against your corpus" in html
    assert '<span class="badge">Verified</span>' in html
    assert '<span class="badge">Quote mismatch</span>' in html
    assert '<span class="badge">Not checked</span>' in html
    assert "<del>may</del>" in html and "<ins>must</ins>" in html
    assert "Mamman Khan" not in html and 'id="open-save"' not in html
    assert (site.log.read_bytes() if site.log.exists() else None) == before
    assert json.loads(site.call("/saved-reviews/export", cookie=cookie)[1]) == []


def test_unchecked_reason_summary_keeps_distinct_references_and_does_not_invent_invalidity(site):
    cookie = site.sign_in("junior@firm.in")
    code, body, _ = site.call(
        "/check", b"As held earlier, ibid. Also in 2023:DHC:123. Again 2023:DHC:123.",
        cookie=cookie, Accept="application/json",
    )
    assert code == 200
    report = json.loads(body)
    assert report["report"]["unchecked_reasons"] == {"short_form": 1, "unsupported_format": 1}
    assert "Why references were not checked" in report["html"]
    assert "<li>1: Short-form references</li>" in report["html"]
    assert "<li>1: Unsupported citation formats</li>" in report["html"]
    assert "Counts cover distinct detected references" in report["html"]
    assert "Not in this corpus" not in report["html"]


def test_stitch_primary_navigation_keeps_secondary_tools_and_admin_separate(site):
    member = site.sign_in("junior@firm.in")
    code, body, _ = site.call("/", cookie=member)
    assert code == 200
    primary = body.split('<nav class="primary-nav"', 1)[1].split("</nav>", 1)[0]
    assert 'href="/"' in primary and 'href="/saved-reviews"' in primary
    assert "/historical-citations" not in primary and "/admin" not in primary
    utility = body.split('<nav class="utility-nav"', 1)[1].split("</nav>", 1)[0]
    assert "Sources &amp; help" in utility and 'href="/historical-citations"' in utility
    assert 'href="/coverage"' in utility and 'href="/account"' in utility
    assert 'href="/admin"' not in utility
    admin = site.sign_in("boss@firm.in")
    assert 'href="/admin"' in site.call("/", cookie=admin)[1]
    assert site.call("/historical-citations", cookie=member)[0] == 200


def test_stitch_fonts_are_local_allowlisted_and_csp_remains_restrictive(site):
    code, body, headers = site.call("/login")
    assert code == 200
    policy = headers["Content-Security-Policy"]
    assert "default-src 'none'" in policy and "font-src 'self'" in policy
    assert "script-src 'sha256-" in policy and "style-src 'sha256-" in policy
    assert "fonts.googleapis.com" not in body and "cdn.tailwindcss.com" not in body
    for filename in ("source-sans-3.woff2", "source-serif-4.woff2"):
        with OPENER.open(site.url + "/fonts/" + filename) as response:
            assert response.headers.get_content_type() == "font/woff2"
            assert response.headers.get("Set-Cookie") is None
            assert response.read(4) == b"wOF2"
    assert site.call("/fonts/../../web.py")[0] == 303
