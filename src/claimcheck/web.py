"""Small web page for checking one brief at a time, for invited users. Standard library only; run it behind TLS.

    python -m claimcheck.web --corpus data/insc.db --accounts accounts/accounts.db --audit audit/web.jsonl

Make the first administrator with `python -m claimcheck.accounts`.

Uploads are held in memory. Users may explicitly save a derived review and its excerpts.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import sqlite3
import subprocess
import signal
import tempfile
import sys
import threading
import zipfile
from html import escape
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

from .historical_web import ROUTE as HISTORY_ROUTE, TITLE as HISTORY_TITLE, historical_body, judis_body
from .source_followup import MAX_FINDINGS, MAX_LOOKUPS, historical_followups, followup_html
from .research_web import QUICK, READER, ResearchIndex, ResearchInput, quick_form, quick_result, label_url
from .treatment import ReviewedGraph
from . import judis_preview, source_review_queue, case_research
from .word_addin import PairCodes, secure_origin, manifest as word_manifest, setup_body as word_setup, pane as word_pane
from .mail import Mailer
from .oauth import OAuth, OAuthError
from .accounts import ABSOLUTE, AccountError, Accounts, Busy, Throttled, User
from .audit import AuditLog
from .corpus import OFFICIAL_SEARCH, Case, Corpus
from .models import SEVERITY, Finding, Report, Status
from .pdf import MAX_PAGES, PDFBrief, PDFInputError, read_pdf
from .ocr import available as ocr_available, RAM_DIR
from .saved_reviews import MAX_SAVE, SavedReviews, SaveError
from .verify import Verifier
from .web_assets import APP_ICON, FONT_FILES, SCRIPT, STYLE

MAX_UPLOAD = 5_000_000
MAX_TEXT = 400_000  # characters, roughly a 130-page brief
MAX_FORM = 10_000
COOKIE = "__Host-claimcheck"
STATE_COOKIE = "__Host-claimcheck-signin"
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

_CSP = "default-src 'none'; connect-src 'self'; img-src 'self'; font-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; " + "; ".join(
    f"{kind}-src 'sha256-{base64.b64encode(hashlib.sha256(code.encode()).digest()).decode()}'"
    for kind, code in (("script", SCRIPT), ("style", STYLE))
)


def page(title: str, body: str, user: User | None = None, script: bool = False, heading: str = "", active: str = "") -> str:
    nav = ""
    if user:
        current = active or {"Check a brief": "/", "Your account": "/account", "Users": "/admin",
                             "Saved reviews": "/saved-reviews", HISTORY_TITLE: HISTORY_ROUTE,
                             judis_preview.TITLE: HISTORY_ROUTE, source_review_queue.TITLE: source_review_queue.ROUTE, "Coverage & help": "/coverage",
                             "Quick citation": "/", "Case research": READER, "Judgment reader": READER,
                             "Fictional review": "/"}.get(title)
        def link(url: str, label: str) -> str:
            return (f'<a href="{url}"' + (' aria-current="page"' if url == current else "")
                    + f'>{escape(label)}</a>')
        source_active = ' data-current' if current in (HISTORY_ROUTE, "/coverage", source_review_queue.ROUTE) else ""
        account_active = ' data-current' if current in ("/account", "/admin") else ""
        account = link("/account", "Account") + (link("/admin", "Users") if user.admin else "")
        nav = (
            '<nav class="primary-nav" aria-label="Main">'
            + link("/", "Check a brief") + link(READER, "Case research") + link("/saved-reviews", "Saved reviews") + '</nav>'
            '<nav class="utility-nav" aria-label="Sources and account">'
            f'<details class="nav-menu"{source_active}><summary>Sources &amp; help</summary>'
            '<div class="nav-popover">' + link(HISTORY_ROUTE, HISTORY_TITLE) + link("/coverage", "Coverage & help")
            + (link(source_review_queue.ROUTE, source_review_queue.TITLE) if user.admin else "")
            + '</div></details>'
            f'<details class="nav-menu"{account_active}><summary>Account</summary><div class="nav-popover">'
            + account + '<form method="post" action="/logout"><button type="submit">Sign out</button></form>'
            '</div></details></nav>'
        )
    main_class = {
        "Users": ' class="admin-page"', source_review_queue.TITLE: ' class="register-page source-review-page"', "Check a brief": ' class="brief-page"',
        "Quick citation": ' class="quick-page"', "Case research": ' class="register-page history-page research-page"', "Judgment reader": ' class="reading-page"',
        "Saved reviews": ' class="register-page"', HISTORY_TITLE: ' class="register-page history-page"',
        judis_preview.TITLE: ' class="reading-page"', "Your account": ' class="settings-page"',
        "Coverage & help": ' class="reading-page"', "Fictional review": ' class="sample-page"',
    }.get(title, ' class="auth-page"' if not user else "")
    if not script:
        body = f'<div class="page-card">{body}</div>'
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<link rel="icon" href="/favicon.svg" type="image/svg+xml">'
        f"<title>{escape(title)} | CiteNotch</title><style>{STYLE}</style></head><body>"
        '<a class="skip" href="#main">Skip to content</a>'
        '<header class="masthead"><div class="masthead-inner">'
        '<a class="brand" href="/"><img class="brand-mark" src="/favicon.svg" alt="" width="29" height="29">CiteNotch</a>'
        f'{nav}</div></header><main id="main"{main_class}><h1>{escape(heading or title)}</h1>{body}</main>'
        + (f"<script>{SCRIPT}</script>" if script else "") + "</body></html>"
    )


def _alert(message: str) -> str:
    return f'<p role="alert">{escape(message)}</p>' if message else ""


def _field(label: str, name: str, kind: str = "password", complete: str = "new-password", value: str = "", required: bool = True) -> str:
    return (f'<label for="{name}">{label}</label><input id="{name}" name="{name}" type="{kind}" autocomplete="{complete}" '
            f'value="{escape(value)}"{" required" if required else ""}>')


def home_page(user: User, cases: int, synthetic: int = 0, *, saved: str = "", sample: bool = False, enable_ocr: bool = False, research_text: str = "") -> str:
    example = "Separate trial of a legislator without legal reason is unfair to the accused. Mamman Khan v. State of Haryana, 2025 INSC 1113."
    if synthetic == cases:
        example = "An owner owes independent contractors a duty to inspect loading platforms for latent defects. Hartwell v. Orrin Logistics, 412 Synth. Rep. 118 (Synth. Cir. 2004)."
    sample_text = escape(research_text or (example if sample else ""))
    shortlist_notice = ('<p class="coverage-warning">Loaded your research shortlist: citation numbers only, not a brief, proposition, quotation or legal-status conclusion. Edit or run the check when ready. <a href="/judgments#research-shortlist">Back to shortlist</a>.</p>' if research_text else "")
    coverage = f" ({synthetic:,} fictional)" if synthetic else ""
    case_label = "case" if cases == 1 else "cases"
    ocr_control = ('<label class="ocr-choice"><input type="checkbox" id="use-ocr"> Try local English OCR on '
                   'up to four pages with no extractable text</label><p class="hint">OCR can misread or omit citations; '
                   'all OCR pages need manual review. The original file is processed in memory.</p>') if enable_ocr else ""
    return page("Check a brief", f"""
<div class="workspace-context" id="review-baseline">
  <div id="baseline-control" class="form-row" hidden>
    <span class="hint" id="baseline-label"></span><button id="remove-baseline" type="button">Remove baseline</button>
  </div>
</div>
<div id="intake-view">
  <div class="workspace-tabs"><a href="/" aria-current="page">Full brief</a><a href="/quick-check">Quick citation</a><a href="/judgments">Case research</a></div>{shortlist_notice}
  <p class="lead">Upload a document or paste the passages you want to verify.</p>
  <div id="resume-review" class="form-row workspace-notice" hidden>
    <p id="resume-summary" class="hint">A report is ready to review.</p>
    <button id="view-report" type="button">Return to results</button>
  </div>
  <div class="intake-layout"><form id="brief" class="panel intake-card" method="post" action="/check" aria-label="Brief input">
    <div id="upload-panel" hidden>
      <div id="file-picker">
        <h2>Upload your brief</h2>
        <p class="hint">Choose a document to check its citations against the configured corpus.</p>
        <label class="file-button primary" for="file">
          <svg aria-hidden="true" width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13V3m-4 4 4-4 4 4M3 12v5h14v-5"/></svg>
          <span>Upload a brief</span>
          <input type="file" id="file" accept=".txt,.docx,.pdf" data-max-bytes="{MAX_UPLOAD}" aria-describedby="file-help">
        </label>
      </div>
      <div id="selected-file" class="selected-file" hidden>
        <div><span class="hint">Selected file</span><strong id="file-name"></strong></div>
        <button id="remove-file" type="button" aria-describedby="file-name">Remove file</button>
      </div>
      <p id="file-help" class="hint">TXT, DOCX or text-based PDF. Up to {MAX_UPLOAD // 1_000_000} MB and {MAX_TEXT:,} characters; PDFs up to {MAX_PAGES} pages.</p>{ocr_control}
    </div>
    <div id="paste-panel" hidden>
      <div class="form-row"><label for="text">Brief text</label><span id="count" class="hint" aria-hidden="true"></span></div>
      <textarea id="text" data-max-characters="{MAX_TEXT}" aria-describedby="text-help"
        placeholder="Paste the passages you want to check, including their citations.">{sample_text}</textarea>
      <p id="text-help" class="hint">Up to {MAX_TEXT:,} characters.</p>
    </div>
    <div id="brief-modes" class="intake-links" aria-label="How to add your brief" role="group" hidden>
      <button id="mode-paste" class="quiet-action" type="button" aria-controls="paste-panel">Paste text instead</button>
      <button id="mode-upload" class="quiet-action" type="button" aria-controls="upload-panel" hidden>Use a file instead</button>
    </div>
    <div id="brief-actions" class="form-row brief-actions" hidden><button id="run" type="submit" disabled>Check brief</button><button id="clear" class="quiet-action" type="reset">Clear input</button></div>
    <p id="progress" role="status"></p>
    <a id="renew" href="/login" target="_blank" rel="noopener" hidden>Sign in in a new tab</a>
    <noscript><p>Enable JavaScript to check a brief and view your results.</p></noscript>
    <p class="hint"><a href="/sample-review">Explore a fictional review</a> · No upload needed</p>
  </form>
  <aside class="brief-guardrails hint" aria-label="Coverage and data handling">
    <h2>Before you check</h2>
    <p><strong>Corpus coverage.</strong> {cases:,} {case_label}{coverage}. Check missing citations independently, and review the source before relying on a finding.</p>
    <p><strong>Data handling.</strong> Brief text is processed in memory. Saved reviews can contain excerpts. If enabled, audit logging records check details.</p>
    <p><a href="/coverage">See coverage and limitations</a></p>
  </aside></div>
</div>
<div id="review-view" hidden>
  <div class="form-row review-toolbar">
    <div>
      <p id="review-source" class="review-source"></p>
      <p id="review-stale" class="hint" hidden>These results are from the previous input. Run a new check to include your edits.</p>
    </div>
    <button id="edit-input" type="button">Edit brief</button>
  </div>
  <section id="out" data-saved-review="{escape(saved)}" class="panel" tabindex="-1" aria-label="Check results"></section>
</div>""", user, script=True, heading="Check citations in a brief", active="/saved-reviews" if saved else "/")


def saved_reviews_page(user: User, rows: list, query: str, error: str = "") -> str:
    results = []
    for row in rows:
        title = escape(row["title"])
        remaining = row["unresolved"]
        status = "No pending findings" if remaining == 0 else f"{remaining:,} unresolved"
        review_id = row["id"]
        resume = (f'<a href="/saved-reviews/{review_id}#pending">Resume pending review</a>' if remaining else "")
        results.append(
            f'<li class="register-row"><div class="register-identity"><a href="/saved-reviews/{review_id}"><strong>{title}</strong></a>'
            f'<p class="hint">Updated {escape(row["updated"])} UTC · {status}</p></div>'
            '<div class="register-actions">'
            f'<a href="/saved-reviews/{review_id}#compare">Compare a revision</a>'
            f'{resume}'
            '<details><summary>Rename review</summary>'
            f'<form method="post" action="/saved-reviews/{review_id}/rename">'
            f'<label for="title-{review_id}">Review title</label>'
            f'<input id="title-{review_id}" name="title" required maxlength="120" value="{title}">'
            f'<input type="hidden" name="version" value="{row["version"]}">'
            '<button type="submit">Save title</button></form></details>'
            '<details><summary>Delete review</summary>'
            f'<form method="post" action="/saved-reviews/{review_id}/delete">'
            '<button type="submit">Delete permanently</button></form></details></div></li>'
        )
    listing = f'<ul class="saved-list">{"".join(results)}</ul>' if results else (
        '<p>No saved reviews match your search.</p>' if query else '<p>No saved reviews yet. Save a report after checking a brief.</p>'
    )
    notice = f'<p role="alert">{escape(error)}</p>' if error else ""
    return page("Saved reviews", f"""
{notice}
<p class="privacy-notice">Your saved reports are private to your account. They can contain excerpts and reviewer notes.</p>
<form class="register-search" method="get" action="/saved-reviews">
<label for="review-query">Search by title</label>
<input id="review-query" name="q" maxlength="120" value="{escape(query)}" type="search">
<div><button type="submit">Search</button> <a href="/saved-reviews">Clear search</a></div>
</form>{listing}""", user)


def coverage_page(user: User, count: int, synthetic: int) -> str:
    sample_label = "Try the fictional sample" if synthetic == count else "Try the Supreme Court sample"
    return page("Coverage & help", f"""
<p>The configured corpus contains {count:,} cases, including {synthetic:,} fictional examples.</p>
<nav class="help-index" aria-label="On this page"><a href="#formats">Citation formats</a><a href="#results">Review results</a><a href="#files">Files and saving</a><a href="#historical">Historical citations</a></nav>
<h2 id="formats">Citation formats</h2>
<p>CiteNotch reads full SCR, SCC, SCC OnLine SC, AIR SC and INSC citations, along with reporter citations in the general case format. The configured corpus determines which cases it can verify.</p>
<h2 id="results">Review results</h2>
<p>“Missing from corpus” means the checker could not locate the authority in its loaded index. Verify it against an authoritative source. Unchecked references and unreadable PDF pages need manual review.</p>
<h2 id="files">Files and saving</h2>
<p>Paste text or upload TXT, DOCX or a text-based PDF. Saving keeps the report, excerpts, notes and any comparison baseline. The uploaded file stays out of Saved reviews.</p>
<h2 id="historical">Historical citations</h2><p>The <a href="/historical-citations">historical citation catalog</a> searches exact citation metadata separately from the quote-checking corpus. A review-only judgment draft is not verified evidence for a quote. Check the original official source independently.</p>
<a class="button" href="/?sample=1">{sample_label}</a>""", user)


def login_page(error: str = "", email: str = "", note: str = "", providers: tuple[tuple[str, str], ...] = (), mail: str = "") -> str:
    """mail: "" (no email), "reset" (email only resets passwords) or "open" (anyone may also sign up)."""
    status = f'<p role="status">{escape(note)}</p>' if note else ""
    buttons = "".join(f'<p><a class="button" href="/login/{name}">Sign in with {escape(label)}</a></p>' for name, label in providers)
    if buttons:
        buttons += "<p>Or use your password.</p>"
    return page("Sign in", f"""{_alert(error)}{status}{buttons}<form method="post" action="/login">
{_field("Email", "email", "email", "username", email)}{_field("Password", "password", complete="current-password")}
<div><button>Sign in</button></div></form>{_LOGIN_FOOT[mail]}""")


_LOGIN_FOOT = {
    "": "<p>Accounts are by invitation. If you forgot your password, ask your administrator for a reset link.</p>",
    "reset": '<p>Accounts are by invitation. <a href="/signup">Forgot your password?</a></p>',
    "open": '<p><a href="/signup">Create an account</a> &middot; <a href="/signup">Forgot your password?</a></p>',
}


def signup_page(error: str = "", sent: bool = False) -> str:
    if sent:
        return page("Check your email", "<p>If that address can use CiteNotch, a link is on its way. It works once, for 72 hours, "
                    "and lets you choose your password. Nothing arrived? Check spam, or try again in a few minutes.</p>")
    return page("Choose a password", f"""{_alert(error)}<p>We will email you a link to choose your password.
That proves the address is yours, so nobody can sign up as you.</p><form method="post" action="/signup">{_field("Email", "email", "email", "email")}
<div><button>Email me a link</button></div></form><p><a href="/login">Back to sign in</a></p>""")


def set_password_page(token: str, email: str, error: str = "") -> str:
    return page("Set your password", f"""{_alert(error)}<p>For {escape(email)}. Use at least 12 characters.</p>
<form method="post" action="/set-password"><input type="hidden" name="token" value="{escape(token)}">
{_field("New password", "password")}{_field("Repeat it", "repeat")}<div><button>Save</button></div></form>""")


def account_page(user: User, error: str = "", *, word_enabled: bool = False) -> str:
    word_link = '<h2>Word integration</h2><p><a href="/word/setup">Set up the CiteNotch Word add-in</a></p>' if word_enabled else ""
    return page("Your account", f"""{_alert(error)}<p>Signed in as {escape(user.email)}. Changing the password signs you out on every device.</p>
<form method="post" action="/account">{_field("Current password (empty if you sign in with Google or Microsoft and have none)", "old", complete="current-password", required=False)}
{_field("New password", "password")}{_field("Repeat it", "repeat")}<div><button>Change password</button></div></form>
<h2>Saved review data</h2>
<p><a href="/saved-reviews/export">Download all saved reviews as JSON</a></p>
<details><summary>Delete all saved reviews</summary>
<form method="post" action="/saved-reviews/delete-all">
<label><input type="checkbox" name="confirm" value="yes" required> Permanently delete all of my saved reviews</label>
<div><button type="submit">Delete all reviews</button></div></form></details>{word_link}""", user)


def admin_page(user: User, accounts: Accounts, error: str = "", link: str = "", link_for: str = "") -> str:
    def act(action: str, label: str, name: str, value: str) -> str:
        return (f'<form method="post" action="/admin"><input type="hidden" name="{name}" value="{escape(value)}">'
                f'<button name="action" value="{action}">{label}</button></form> ')

    rows = ""
    for u in accounts.users():
        i = str(u.id)
        buttons = act("reset", "Reset link", "email", u.email) if u.active else ""
        if u.id != user.id:
            buttons += act("member", "Remove admin", "id", i) if u.admin else act("admin", "Make admin", "id", i)
            buttons += act("deactivate", "Deactivate", "id", i) if u.active else act("activate", "Reactivate", "id", i)
        state = ("admin" if u.admin else "member") + ("" if u.active else ", deactivated")
        rows += f"<tr><td>{i}</td><td>{escape(u.email)}</td><td>{state}</td><td>{buttons}</td></tr>"
    for email in accounts.pending():
        rows += f'<tr><td></td><td>{escape(email)}</td><td>invited</td><td>{act("cancel", "Cancel invitation", "email", email)}</td></tr>'
    shown = ""
    if link:
        shown = (f'<p role="status">Send this link privately to {escape(link_for)}. It works once, for 72 hours, and is not shown again:</p>'
                 f'<p class="link"><code>{escape(link)}</code></p>')
    return page("Users", f"""{_alert(error)}{shown}<div class="wide"><table><thead><tr><th>ID</th><th>Email</th><th>Role</th><th>Actions</th></tr></thead>
<tbody>{rows}</tbody></table></div><h2>Invite someone</h2><form method="post" action="/admin">{_field("Email", "email", "email", "off")}
<label><input type="checkbox" name="make_admin" value="1"> Administrator</label>
<div><button name="action" value="invite">Create invitation link</button></div></form>""", user)


class BadInput(ValueError):
    """A problem with the upload that the user can fix."""


def read_document(data: bytes) -> str:
    if data[:4] == b"PK\x03\x04":
        text = _docx_text(data)
    elif data[:5] == b"%PDF-":
        return _read_pdf(data).text
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise BadInput("Upload UTF-8 text, a DOCX file, or a text-based PDF.") from None
    if not text.strip():
        raise BadInput("There is no text to check.")
    if len(text) > MAX_TEXT:
        raise BadInput(f"The brief is too long (limit {MAX_TEXT:,} characters).")
    return text


def _read_pdf(data: bytes) -> PDFBrief:
    try:
        return read_pdf(data, MAX_TEXT)
    except PDFInputError as error:
        raise BadInput(str(error)) from None


def _parse_upload(data: bytes, *, ocr: bool = False) -> tuple[str, PDFBrief | None]:
    """Extract structured uploads in a separate process, never in a request thread."""
    if not data.startswith((b"%PDF-", b"PK\x03\x04")):
        return read_document(data), None
    try:
        cmd = [sys.executable, "-s", "-m", "claimcheck.upload_worker"]
        env = {"PYTHONPATH": str(Path(__file__).resolve().parent.parent), "PYTHONUTF8": "1"}
        if ocr:
            if not ocr_available() or not data.startswith(b"%PDF-"):
                raise BadInput("Local OCR is available only for PDFs on an enabled installation.")
            # The parent cleans the RAM-only directory even after a worker timeout.
            with tempfile.TemporaryDirectory(dir=RAM_DIR, prefix="citenotch-ocr-") as temp:
                process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                           stderr=subprocess.DEVNULL, start_new_session=True,
                                           env={**env, "CITENOTCH_OCR_RAM": temp})
                try:
                    stdout, _ = process.communicate(data, timeout=55)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.communicate()
                    raise
                if process.returncode:
                    raise subprocess.CalledProcessError(process.returncode, cmd)
                payload = json.loads(stdout)
        else:
            done = subprocess.run(cmd, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  timeout=12, check=True, env=env)
            payload = json.loads(done.stdout)
    except (subprocess.SubprocessError, OSError, ValueError):
        raise BadInput("Document processing exceeded its limits or could not finish. Try a smaller TXT copy.") from None
    if "error" in payload:
        raise BadInput(payload["error"])
    if payload["pdf"] is not None:
        pdf = PDFBrief(payload["text"], tuple(payload["pdf"]["page_offsets"]),
                       tuple(payload["pdf"]["unreadable_pages"]), payload["pdf"]["skipped_running_headers"], tuple(payload["pdf"].get("ocr_pages", ())))
        return pdf.text, pdf
    return payload["text"], None


def _docx_text(data: bytes) -> str:
    """Body, then footnotes and endnotes, where briefs often put their citations."""
    out: list[str] = []
    length = 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = set(z.namelist())
            if "word/document.xml" not in names:
                raise BadInput("This is not a .docx file.")
            for part in ("word/document.xml", "word/footnotes.xml", "word/endnotes.xml"):
                if part not in names:
                    continue
                with z.open(part) as fh:
                    xml = fh.read(20_000_001)  # read, not the declared size: a zip bomb can lie about it
                if len(xml) > 20_000_000 or b"<!DOCTYPE" in xml:
                    raise BadInput("This .docx file cannot be read safely.")
                for p in ElementTree.fromstring(xml).iter(f"{_W}p"):
                    bits = {f"{_W}t": None, f"{_W}tab": " ", f"{_W}br": "\n"}
                    paragraph = "".join(
                        (e.text or "") if bits[e.tag] is None else bits[e.tag]
                        for e in p.iter() if e.tag in bits
                    )
                    length += len(paragraph) + (2 if out else 0)
                    if length > MAX_TEXT:
                        raise BadInput(f"The brief is too long (limit {MAX_TEXT:,} characters).")
                    out.append(paragraph)
    except (zipfile.BadZipFile, ElementTree.ParseError, RuntimeError, NotImplementedError, EOFError, OSError) as e:
        raise BadInput("This .docx file is damaged or encrypted.") from e
    return "\n\n".join(out)


_FINDING_LABELS = {
    Status.VERIFIED: ("Verified", "ok"),
    Status.CITATION_EXISTS: ("Citation only", "review"),
    Status.NEEDS_REVIEW: ("Needs review", "review"),
    Status.PROPOSITION_UNSUPPORTED: ("Claim unsupported", "flag"),
    Status.QUOTE_MISMATCH: ("Quote mismatch", "flag"),
    Status.CITATION_MISMATCH: ("Citation mismatch", "flag"),
    Status.NOT_FOUND: ("Not in this corpus", "flag"),
}


def _source_context(finding: Finding) -> str:
    source = finding.source
    if not source:
        return ""
    description = " · ".join(filter(None, (source.court, source.decision_date or str(source.year or ""), source.edition)))
    citations = " · ".join(source.citations)
    mapping = ""
    if source.parallel_citation:
        mapping = (f'<p class="hint">Matched via parallel citation: {escape(source.parallel_citation)}. '
                   'This mapping connects editions; it does not verify the cited edition or its page numbers.</p>')
    elif source.indexed_citation:
        mapping = f'<p class="hint">Direct match in this index: {escape(source.indexed_citation)}</p>'
    if source.pdf_url:
        link = (f'<a href="{escape(source.pdf_url, quote=True)}" target="_blank" rel="noopener noreferrer">'
                'Open archived judgment PDF <span class="hint">(new tab)</span></a>')
    elif not source.fictional and source.court == "Supreme Court of India":
        link = (f'<a href="{OFFICIAL_SEARCH}" target="_blank" rel="noopener noreferrer">Search official e-SCR '
                '<span class="hint">(new tab)</span></a> <span class="hint">No direct link in this index.</span>')
    else:
        link = '<span class="hint">No public judgment link for this record.</span>'
    return (
        '<div class="judgment-source"><strong>' + escape(source.name) + '</strong>'
        + (f'<p class="hint">{escape(description)}</p>' if description else '')
        + (f'<p class="hint">{escape(citations)}</p>' if citations else '')
        + mapping + f'<p>{link}</p><p><a href="{escape(label_url("name", source.name), quote=True)}" target="_blank" rel="noopener noreferrer">Find this judgment in the index (new tab)</a></p></div>'
    )


_UNCHECKED_REASONS = {
    "short_form": ("Short-form references", "Short-form reference. Find the earlier full citation before checking."),
    "unsupported_format": ("Unsupported citation formats", "Citation format not supported. Check the reference in the original source."),
    "case_name_only": ("Case names without a supported full citation", "Case name without a supported full citation. Locate the full citation before checking."),
}


def _unchecked_kind(reference: str) -> str:
    if re.search(r"\b(?:supra|ibid)\b|\bid\.", reference, re.I) or re.search(r"\bat\s+\d+\b", reference):
        return "short_form"
    if not re.search(r"\b(?:v\.?|vs\.?|versus)\s", reference, re.I):
        return "unsupported_format"
    return "case_name_only"


def _unchecked_breakdown(references: list[str]) -> dict[str, int]:
    counts = dict.fromkeys(_UNCHECKED_REASONS, 0)
    for reference in references:
        counts[_unchecked_kind(reference)] += 1
    return {kind: count for kind, count in counts.items() if count}


def _unchecked_reason(reference: str) -> str:
    return _UNCHECKED_REASONS[_unchecked_kind(reference)][1]


def _evidence_html(finding: Finding, *, expanded: bool = False) -> str:
    filing = f'<blockquote>{escape(finding.claim.text)}</blockquote>' if finding.claim.text else "<p>No excerpt available.</p>"
    excerpts = []
    locations = finding.source.evidence_paragraphs if finding.source else []
    for index, passage in enumerate(finding.evidence):
        location = locations[index] if index < len(locations) else None
        label = f'<figcaption class="hint">Extracted text · paragraph {location} (not a court pinpoint)</figcaption>' if location else ""
        excerpts.append(f'<figure class="source-excerpt">{label}<blockquote>{escape(passage)}</blockquote></figure>')
    evidence = "".join(excerpts)
    context = _source_context(finding)
    columns = (
        '<div class="evidence-grid">'
        f'<div class="evidence-pane evidence-brief"><h4>Brief excerpt</h4>{filing}</div>'
        '<div class="evidence-pane evidence-source"><h4>Corpus evidence</h4>'
        f'{context}{evidence or "<p>No comparison passage available.</p>"}</div></div>'
    )
    changes = ""
    if finding.quote_changes:
        rows = "".join(
            f'<tr><td>{f"<del>{escape(change.filing)}</del>" if change.filing else "No words"}</td>'
            f'<td>{f"<ins>{escape(change.source)}</ins>" if change.source else "No words"}</td></tr>'
            for change in finding.quote_changes
        )
        changes = (
            '<table class="quote-changes"><caption>Quotation differences</caption>'
            '<thead><tr><th scope="col">In the brief</th><th scope="col">In the cited case</th></tr></thead>'
            f"<tbody>{rows}</tbody></table>"
        )
    state = " open" if expanded else ""
    return f'<details class="finding-evidence"{state}><summary>Compare brief and evidence</summary>{changes}{columns}</details>'


def _citation_candidates_html(finding: Finding) -> str:
    if not finding.citation_candidates:
        return ""
    rows = []
    for candidate in finding.citation_candidates:
        description = " · ".join(value for value in (candidate.court, str(candidate.year or "")) if value)
        keys = ", ".join(candidate.citation_keys)
        rows.append(f'<li><strong><a href="{escape(label_url("name", candidate.name), quote=True)}" target="_blank" rel="noopener noreferrer">{escape(candidate.name)}</a></strong> {escape(description)}<br>{escape(keys)}</li>')
    return (
        '<details><summary>Possible corpus matches</summary>'
        '<p class="hint">Compare the case and citation with your source before making a correction. '
        'Citation keys use the corpus’s normalized spelling.</p>'
        f'<ul>{"".join(rows)}</ul></details>'
    )


def _review_fields(target: str, index: int) -> str:
    key = f"{target}-{index}"
    return (
        f'<details class="review-entry" data-review-target="{target}" data-review-index="{index}">'
        '<summary>Record review</summary>'
        f'<label for="decision-{key}">Decision</label><select id="decision-{key}" data-decision>'
        '<option value="">No decision</option><option value="confirmed">Confirmed</option>'
        '<option value="corrected">Corrected in brief</option><option value="unresolved">Unresolved</option></select>'
        f'<label for="note-{key}">Reviewer note</label>'
        f'<textarea id="note-{key}" data-review-note rows="3" maxlength="2000"></textarea></details>'
    )


def _reference_pdf_pages(report: Report, reference: str, pdf: PDFBrief | None) -> list[int]:
    if pdf is None:
        return []
    unreadable = set(pdf.unreadable_pages)
    return sorted({page for start, end in report.unchecked_spans.get(reference, ())
                   for page in range(pdf.page(start), pdf.page(end - 1) + 1) if page not in unreadable})


def render_html(report: Report, *, interactive: bool = False, pdf: PDFBrief | None = None,
                source_followups: dict[int, dict] | None = None) -> str:
    checked = len(report.findings)
    verified = report.counts.get(Status.VERIFIED.value, 0)
    unchecked = len(report.unchecked)
    attention = checked - verified + unchecked
    total = checked + unchecked
    focus_attention = interactive and 0 < attention < total
    if not checked:
        summary = "No supported citations were checked. Review the document manually."
    elif pdf and pdf.ocr_pages:
        summary = "OCR transcription requires manual comparison with the original pages."
    elif report.coverage_warnings:
        summary = "Only the pages with extractable text were checked."
    elif not attention:
        summary = "All detected citations passed the checks performed."
    else:
        summary = "Review the findings that need attention before relying on the brief."
    download = (
        '<div class="report-actions"><button type="button" id="open-save">Save review</button><button type="button" id="export-text">Download review</button>'
        '<details class="report-options"><summary>More actions</summary><div>'
        '<button type="button" id="pin-baseline">Use as baseline</button>'
        '<button type="button" id="export-handoff">Download reviewer handoff</button>'
        '<button type="button" id="export">Download JSON</button><button type="button" id="open-authorities">Table of authorities</button></div></details></div>'
        if interactive else ""
    )
    out = [
        '<header class="report-bar"><div>'
        f'<h2>Citation findings</h2><p>{summary}</p></div>{download}</header>',
        f'<dl class="metrics"><div><dt>Flagged or inconclusive</dt><dd>{checked - verified:,}</dd></div>'
        f'<div><dt>Not checked</dt><dd>{unchecked:,}</dd></div>'
        f'<div><dt>Verified</dt><dd>{verified:,}</dd></div></dl>',
    ]
    if interactive:
        out.append(
            '<form id="save-review" class="saved-form" hidden>'
            '<label for="saved-title">Review title</label><input id="saved-title" maxlength="120" required>'
            '<p class="hint">Save the report, excerpts, notes and any comparison baseline to your account.</p>'
            '<button type="submit">Save to my account</button> '
            '<button type="button" id="cancel-save">Cancel</button></form>'
            '<p id="save-status" role="status"></p>'
        )
        out.append('<section id="comparison" aria-label="Version comparison" hidden></section>'
                   '<section id="authorities-panel" aria-label="Table of authorities" hidden>'
                   '<div class="form-row"><h3>Table of authorities</h3><button type="button" id="close-authorities">Close table</button></div>'
                   '<p class="hint">All detected references in this review, including unchecked items. '
                   'This is not filing clearance or a legal-status determination.</p>'
                   '<div id="authorities-table" class="wide"></div><div class="report-actions">'
                   '<button type="button" id="authorities-print">Print / Save PDF</button>'
                   '<button type="button" id="authorities-docx">Download DOCX</button></div></section>')
    if pdf:
        pages = len(pdf.page_offsets)
        extracted = pages - len(pdf.unreadable_pages)
        out.append(
            '<section aria-label="PDF coverage" class="pdf-coverage">'
            f'<p><strong>PDF coverage:</strong> Text extracted from {extracted} of {pages} PDF pages. '
            'CiteNotch checks supported references it detects in that text; it does not check every citation.</p>'
        )
        if pdf.unreadable_pages:
            locations = ", ".join(
                f'<span data-pdf-page="{page}">PDF page {page}</span>' for page in pdf.unreadable_pages
            )
            out.append(
                '<p class="coverage-warning">No text extracted: ' + locations +
                '. Check those pages manually or upload an OCR copy.</p>'
            )
        if pdf.ocr_pages:
            locations = ", ".join(f'<span data-pdf-page="{page}">PDF page {page}</span>' for page in pdf.ocr_pages)
            out.append('<p class="coverage-warning">OCR-transcribed, manually check against the original: ' + locations +
                       '. Recognition can omit or misread citations and quoted words.</p>')
        if pdf.skipped_running_headers:
            out.append(f'<p class="hint">Skipped {pdf.skipped_running_headers} repeated reporter page headers.</p>')
        out.append('</section>')
    for warning in report.coverage_warnings:
        if not pdf or warning not in pdf.warnings():
            out.append(f'<p class="coverage-warning">{escape(warning)}</p>')
    if unchecked:
        items = "".join(
            f"<li>{count:,}: {_UNCHECKED_REASONS[kind][0]}</li>"
            for kind, count in _unchecked_breakdown(report.unchecked).items()
        )
        out.append(
            '<details class="unchecked-summary"><summary>Why references were not checked</summary>'
            f'<ul>{items}</ul><p class="hint">Counts cover distinct detected references, not every occurrence. '
            'No result here is a finding that a citation is invalid.</p></details>'
        )
    if interactive and total:
        selected = " selected" if focus_attention else ""
        shown = attention if focus_attention else total
        out.append(
            f'<p class="hint" id="review-progress" role="status">'
            f'{attention:,} item{"s" if attention != 1 else ""} left for human review. Decisions do not change automated findings.</p>'
            '<div class="filters"><label for="report-filter">Show</label>'
            '<select id="report-filter"><option value="all">All results</option>'
            f'<option value="attention"{selected}>Needs attention</option>'
            '<option value="remaining">Remaining review</option>'
            '<option value="flag">Flagged</option><option value="review">Inconclusive</option>'
            '<option value="unchecked">Not checked</option><option value="ok">Verified</option></select>'
            '<button id="next-pending" type="button" hidden>Next pending item</button>'
            f'<span class="hint" id="filter-status" role="status">{shown:,} of {total:,} shown</span></div>'
        )
    if source_followups:
        out.append(f'<p class="hint">Historical source follow-up covers up to {MAX_FINDINGS} unresolved entries and '
                   f'{MAX_LOOKUPS} distinct catalog lookups. Other references require independent source research. '
                   'Catalog locators do not change automated findings.</p>')
    ranked = sorted(enumerate(report.findings), key=lambda item: -SEVERITY[item[1].status])
    lead = next((i for i, finding in ranked if finding.status is not Status.VERIFIED), None)
    out.append('<div class="findings-list">')
    # Keep the original report index for download and review annotations.
    first_verified = None
    for index, finding in ranked:
        label, tone = _FINDING_LABELS[finding.status]
        citation = finding.claim.citation
        raw_citation = escape(citation.raw)
        location = ""
        if pdf:
            first, last = pdf.page(citation.start), pdf.page(citation.end - 1)
            label_text = f"PDF page {first}" if first == last else f"PDF pages {first}–{last}"
            location = f'<span class="pdf-location" data-pdf-page="{first}">{label_text}</span>'
            if any(page in pdf.ocr_pages for page in range(first, last + 1)):
                location += '<span class="hint">OCR text · check original page</span>'
        reason = finding.reason.partition(": ")[0] if finding.quote_changes else finding.reason
        if tone == "ok" and first_verified is None:
            first_verified = len(out)
        hidden = " hidden" if focus_attention and tone == "ok" else ""
        out.append(
            f'<article class="finding {tone}" data-finding="{tone}" aria-labelledby="finding-title-{index}"{hidden}>'
            f'<header class="finding-header"><h3 id="finding-title-{index}">{raw_citation}</h3>'
            f'<div class="finding-meta"><span class="badge">{label}</span>{location}</div></header>'
            f'<p class="finding-reason">{escape(reason)}</p>'
        )
        out.append(_citation_candidates_html(finding))
        out.append(followup_html((source_followups or {}).get(index), finding))
        if finding.claim.text or finding.evidence or finding.quote_changes or finding.source:
            out.append(_evidence_html(finding, expanded=interactive and index == lead and bool(finding.evidence)))
        if interactive:
            out.append(_review_fields("finding", index))
        out.append("</article>")
    references = []
    for index, reference in enumerate(report.unchecked):
        location = "".join(
            f'<span class="pdf-location" data-pdf-page="{page}">PDF page {page}</span>'
            for page in _reference_pdf_pages(report, reference, pdf)
        )
        references.append(
            f'<article class="finding review" data-finding="unchecked" aria-labelledby="reference-title-{index}">'
            f'<header class="finding-header"><h3 id="reference-title-{index}">{escape(reference)}</h3>'
            f'<div class="finding-meta"><span class="badge">Not checked</span>{location}</div></header>'
            f'<p class="finding-reason">{escape(_unchecked_reason(reference))}</p>'
            + (_review_fields("unchecked", index) if interactive else "") + "</article>"
        )
    position = first_verified if first_verified is not None else len(out)
    out[position:position] = references
    out.append('</div>')
    if interactive and total:
        out.append('<p class="hint report-footnote">Notes and decisions stay in this tab until you save the review. '
                   'Save or download the review before closing it or checking another brief.</p>')
    out.append(f'<p class="hint report-footnote">{escape(report.corpus_note)}</p>')
    if report.corpus_sha256:
        out.append(f'<p class="hint report-footnote">Corpus snapshot: <code>{escape(report.corpus_sha256[:12])}</code>. '
                   'The full ID is included in downloads.</p>')
    return "".join(out)


def sample_review_page(user: User) -> str:
    """Check only fixed fictional text against an isolated fictional record, without audit or saves."""
    report = Verifier(Corpus([Case(
        "fictional-dock", "Hartwell v. Orrin Logistics", ["412 synthrep 118"],
        "Fictional court", 2004, "The owner must inspect the loading dock for hidden hazards before work begins.",
        synthetic=True,
    )])).check_text(
        "The court said, “The owner must inspect the loading dock for hidden hazards before work begins”. "
        "Hartwell v. Orrin Logistics, 412 Synth. Rep. 118 (Synth. Cir. 2004).\n\n"
        "The court said, “The owner may inspect the loading dock for hidden hazards before work begins”. "
        "Hartwell v. Orrin Logistics, 412 Synth. Rep. 118 (Synth. Cir. 2004).\n\n"
        "See Fenwick, supra."
    )
    # The walkthrough isn't a downloadable or comparable review.
    report.corpus_sha256 = ""
    return page("Fictional review", (
        '<p>Practice on a fictional brief and judgment. Nothing is uploaded, saved, or checked against your corpus. '
        'These examples are not case law or filing clearance.</p>'
        '<p>Open <strong>Compare brief and evidence</strong> on each checked result. '
        'Notice what changed between “must” and “may,” and why the short-form reference still needs a full citation.</p>'
        + render_html(report)
        + '<p><a class="button" href="/">Back to check a brief</a></p>'
    ), user)


def make_server(
    address: tuple[str, int], corpus: Corpus, accounts: Accounts, audit: AuditLog | None = None, behind_proxy: bool = False,
    oauth: OAuth | None = None, mailer: Mailer | None = None, public_url: str = "", open_signup: bool = False,
    *, historical_catalog: Path | None = None, historical_judis_preview: Path | None = None,
    source_review_preview: Path | None = None,
) -> ThreadingHTTPServer:
    if mailer and not public_url.startswith("https://"):
        raise ValueError("CLAIMCHECK_PUBLIC_URL must be the site's https:// address when email is set")  # emailed links never trust the Host header
    open_signup = open_signup and mailer is not None
    mail_mode = "open" if open_signup else "reset" if mailer else ""
    providers = tuple((p.name, p.label) for p in oauth.providers.values()) if oauth else ()
    synthetic = sum(case.synthetic for case in corpus.cases)
    saved_reviews = SavedReviews(accounts.path)
    graph, graph_state = None, "not configured"
    graph_path, graph_digest = os.environ.get("CLAIMCHECK_TREATMENT_PATH"), os.environ.get("CLAIMCHECK_TREATMENT_SHA256")
    if graph_path or graph_digest:
        try:
            graph = ReviewedGraph.load(corpus, Path(graph_path or ""), graph_digest or "")
            graph_state = "loaded"
        except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as exc:
            print(f"Reviewed treatment artifact unavailable: {type(exc).__name__}", file=sys.stderr)
            graph_state = "unavailable"
    research = ResearchIndex(corpus, graph, graph_state)
    source_queue = source_review_queue.ReviewQueue(accounts.path)
    shortlist = case_research.Shortlist(accounts.path, research, historical_catalog)
    research_workspace = case_research.Workspace(research, shortlist, historical_catalog)
    enable_ocr = os.environ.get("CLAIMCHECK_ENABLE_OCR") == "1" and ocr_available()
    word_origin = secure_origin(public_url) if os.environ.get("CLAIMCHECK_ENABLE_WORD") == "1" else ""
    word_codes = PairCodes()
    busy = threading.Lock()  # one check at a time: bounds memory

    def record(event: str, **data) -> None:
        if audit:
            audit.append(event, data)  # user ids, not addresses: the log cannot be edited later

    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version = "claimcheck", ""
        timeout = 30

        # -- plumbing ---------------------------------------------------------------------------
        def reply(self, code: int, body: str | bytes, kind: str = "text/plain", **headers: str) -> None:
            raw = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            for k, v in {
                "Content-Type": kind if isinstance(body, bytes) else f"{kind}; charset=utf-8", "Content-Length": str(len(raw)), "Cache-Control": "no-store",
                "Content-Security-Policy": _CSP, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin",
                **{k.replace("_", "-"): v for k, v in headers.items()},
            }.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(raw)

        def html(self, body: str, code: int = 200) -> None:
            self.reply(code, body, "text/html")

        def go(self, to: str, token: str | None = None) -> None:
            """Redirect; a token starts a session and an empty one ends it."""
            extra = {}
            if token is not None:
                life = ABSOLUTE if token else 0
                extra["Set_Cookie"] = f"{COOKIE}={token}; Path=/; Max-Age={life}; Secure; HttpOnly; SameSite=Lax"
            self.reply(303, "", Location=to, **extra)

        def cookie(self, name: str) -> str:
            try:
                morsel = SimpleCookie(self.headers.get("Cookie", "")).get(name)
            except CookieError:
                return ""
            return morsel.value if morsel else ""

        @property
        def token(self) -> str:
            return self.cookie(COOKIE)

        @property
        def ip(self) -> str:
            # The last address is the one our own proxy saw; earlier ones are whatever the client sent.
            forwarded = self.headers.get("X-Forwarded-For", "") if behind_proxy else ""
            return forwarded.split(",")[-1].strip() or self.client_address[0]

        def same_site(self) -> bool:
            site = self.headers.get("Sec-Fetch-Site")
            if site is not None:
                return site == "same-origin"
            origin = self.headers.get("Origin")
            return origin is None or urlsplit(origin).netloc == self.headers.get("Host", "")

        def body(self, limit: int, too_big: str) -> bytes | None:
            length = self.headers.get("Content-Length", "")
            if not (length.isascii() and length.isdigit()):
                self.reply(411, "Length required.")
            elif len(length) > 12 or int(length) > limit:
                self.close_connection = True
                self.reply(413, too_big)
            else:
                return self.rfile.read(int(length))
            return None

        # -- pages ------------------------------------------------------------------------------
        def robots(self) -> None:
            # This deployment is a private workspace. Crawlers get only this
            # constant policy, not a sign-in page, sitemap, or corpus content.
            self.reply(200, "User-agent: *\nDisallow: /\n")

        def do_HEAD(self) -> None:
            if urlsplit(self.path).path == "/robots.txt":
                return self.robots()
            # Preserve the previous unsupported-method behavior for every other route.
            self.send_error(501, "Unsupported method ('HEAD')")

        def do_GET(self) -> None:
            url = urlsplit(self.path)
            if url.path == "/robots.txt":
                return self.robots()

            if url.path == "/word/pane" and word_origin:
                body, policy = word_pane()
                return self.reply(200, body, "text/html", Content_Security_Policy=policy, Referrer_Policy="no-referrer")
            if url.path == "/favicon.svg":
                return self.reply(200, APP_ICON, "image/svg+xml")
            if url.path in FONT_FILES:
                return self.reply(200, FONT_FILES[url.path], "font/woff2", Cache_Control="public, max-age=604800")
            if url.path == "/health":
                return self.reply(200, "ok")
            if url.path == "/set-password":
                token = parse_qs(url.query).get("token", [""])[0]
                email = accounts.link_email(token)
                if email is None:
                    return self.html(page("Link not valid", "<p>This link has expired or was already used. Ask your administrator for a new one.</p>"), 404)
                return self.html(set_password_page(token, email))
            if oauth and url.path.startswith("/login/") and url.path[7:] in oauth.providers:
                try:
                    state, to = oauth.start(url.path[7:])
                except OAuthError as e:
                    return self.html(login_page(str(e), providers=providers, mail=mail_mode), 503)
                return self.reply(303, "", Location=to, Set_Cookie=f"{STATE_COOKIE}={state}; Path=/; Max-Age=600; Secure; HttpOnly; SameSite=Lax")
            if oauth and url.path == "/oauth/callback":
                return self.callback(parse_qs(url.query))
            if url.path == "/signup" and mailer:
                return self.html(signup_page())
            user = accounts.session_user(self.token)
            if url.path == "/login":
                note = "Password saved. Please sign in." if url.query == "saved" else ""
                return self.go("/") if user else self.html(login_page(note=note, providers=providers, mail=mail_mode))
            if user is None:
                return self.go("/login")
            if url.path == "/":
                if url.query == "research=1":
                    try:
                        text = shortlist.brief_text(user.id)
                    except sqlite3.Error:
                        return self.reply(503, "Research shortlist temporarily unavailable.")
                    if not text:
                        return self.go(READER + "#research-shortlist")
                    return self.html(home_page(user, len(corpus), synthetic, enable_ocr=enable_ocr, research_text=text))
                return self.html(home_page(user, len(corpus), synthetic, sample=url.query == "sample=1", enable_ocr=enable_ocr))
            if url.path == QUICK:
                return self.html(page("Quick citation", quick_form(), user))
            if url.path == READER or re.fullmatch(r"/judgments/[0-9a-f]{32}(/citations)?", url.path):
                if not busy.acquire(blocking=False):
                    return self.html(page("Case research", '<p role="alert">Another check is using the index. Try again shortly.</p>', user), 503)
                try:
                    if url.path == READER:
                        if url.query:
                            try:
                                accounts.limit(("research", user.id))
                            except Throttled:
                                return self.reply(429, "Too many case research requests. Try again shortly.")
                        try:
                            code, body = research_workspace.body(user.id, self.token, url.query)
                        except sqlite3.Error:
                            return self.reply(503, "Case research temporarily unavailable.")
                        title = "Case research"
                    elif url.path.endswith("/citations"):
                        if url.query:
                            return self.reply(400, "Unexpected query.")
                        try:
                            accounts.limit(("checks", user.id))
                        except Throttled:
                            return self.reply(429, "Too many research checks. Try again shortly.")
                        code, body = research.later_mentions(url.path.split("/")[2])
                        title = "Judgment reader"
                    else:
                        code, body = research.judgment(url.path.rsplit("/", 1)[1], url.query)
                        title = "Judgment reader"
                    return self.html(page(title, body, user), code)
                finally:
                    busy.release()
            if url.path == "/sample-review":
                return self.html(sample_review_page(user))
            if url.path == HISTORY_ROUTE:
                code, body = historical_body(historical_catalog, url.query, corpus, historical_judis_preview, admin=user.admin)
                return self.html(page(HISTORY_TITLE, body, user), code)
            if url.path == judis_preview.ROUTE:
                code, body = judis_body(historical_catalog, historical_judis_preview, url.query)
                return self.html(page(judis_preview.TITLE, body, user), code)
            if url.path == source_review_queue.ROUTE:
                if not user.admin:
                    return self.reply(404, "Not found.")
                return self.source_review_get(user, url.query)
            if url.path == "/coverage":
                return self.html(coverage_page(user, len(corpus), synthetic))
            if url.path == "/saved-reviews":
                try:
                    query = parse_qs(url.query, max_num_fields=10).get("q", [""])[0].strip()[:120]
                except ValueError:
                    return self.reply(400, "The search could not be read.")
                return self.html(saved_reviews_page(user, saved_reviews.list(user.id, query), query))
            if url.path == "/saved-reviews/export":
                return self.reply(200, json.dumps(saved_reviews.export(user.id)), "application/json",
                                  Content_Disposition='attachment; filename="citenotch-reviews.json"')
            saved_match = re.fullmatch(r"/saved-reviews/([0-9a-f]{32})(/data)?", url.path)
            if saved_match:
                review_id, data_route = saved_match.groups()
                row = saved_reviews.get(user.id, review_id)
                if row is None:
                    return self.reply(404, "Saved review not found.")
                if data_route:
                    payload = {**json.loads(row["snapshot"]), **json.loads(row["annotations"]),
                               "id": review_id, "title": row["title"], "version": row["version"]}
                    return self.reply(200, json.dumps(payload), "application/json")
                return self.html(home_page(user, len(corpus), synthetic, saved=review_id, enable_ocr=enable_ocr))
            if url.path == "/word/setup" and word_origin:
                return self.html(page("Word integration", word_setup(), user, active="/account"))
            if url.path == "/word/manifest.xml" and word_origin:
                return self.reply(200, word_manifest(word_origin), "application/xml",
                                  Content_Disposition='attachment; filename="citenotch-word.xml"')
            if url.path == "/account":
                return self.html(account_page(user, word_enabled=bool(word_origin)))
            if url.path == "/admin" and user.admin:
                return self.html(admin_page(user, accounts))
            self.reply(404, "Not found.")

        def do_POST(self) -> None:
            if not self.same_site():
                return self.reply(403, "Cross-site requests are not allowed.")
            path = urlsplit(self.path).path
            if path == "/word/check":
                return self.word_check() if word_origin else self.reply(404, "Not found.")
            user = accounts.session_user(self.token)
            if path not in ("/login", "/set-password", "/signup") and user is None:
                return self.reply(401, "Please sign in again.")
            if path == "/word/pair" and word_origin:
                try:
                    accounts.limit(("word_pair", user.id))
                    code = word_codes.issue(user.id, self.token)
                except (Throttled, ValueError):
                    return self.html(page("Word integration", _alert("Too many active requests. Try again later.") + word_setup(), user), 429)
                return self.html(page("Word integration", word_setup(code), user, active="/account"))
            if path == "/check":
                return self.check(user)
            if path == QUICK:
                return self.quick_check(user)
            if path == case_research.SHORTLIST:
                if urlsplit(self.path).query:
                    return self.reply(400, "Invalid shortlist request.")
                return self.research_shortlist(user)
            if path == source_review_queue.ROUTE:
                if not user.admin:
                    return self.reply(404, "Not found.")
                if urlsplit(self.path).query:
                    return self.reply(400, "Invalid source review request.")
                return self.source_review_post(user)
            if path == "/saved-reviews":
                return self.save_review(user)
            delete_match = re.fullmatch(r"/saved-reviews/([0-9a-f]{32})/delete", path)
            if delete_match:
                if not saved_reviews.delete(user.id, delete_match[1]):
                    return self.reply(404, "Saved review not found.")
                return self.go("/saved-reviews")
            action = {"/signup": self.signup if mailer else None, "/login": self.login, "/set-password": self.set_password, "/logout": self.logout, "/account": self.account}.get(path)
            if path == "/admin" and user.admin:
                action = self.admin
            rename_match = re.fullmatch(r"/saved-reviews/([0-9a-f]{32})/rename", path)
            if rename_match:
                review_id = rename_match[1]
                def action(user: User, form: dict) -> None:
                    self.rename_review(user, review_id, form)
            if path == "/saved-reviews/delete-all":
                action = self.delete_reviews
            if action is None:
                return self.reply(404, "Not found.")
            raw = self.body(MAX_FORM, "The form is too large.")
            if raw is None:
                return
            try:
                form = {k: v[0] for k, v in parse_qs(raw.decode(), keep_blank_values=True, max_num_fields=20).items()}
            except ValueError:
                return self.reply(400, "The form could not be read.")
            action(user, form)

        def research_shortlist(self, user: User) -> None:
            raw = self.body(MAX_FORM, "The form is too large.")
            if raw is None:
                return
            try:
                accounts.limit(("research", user.id))
                fields = parse_qs(raw.decode(), keep_blank_values=True, strict_parsing=True, max_num_fields=4)
                if set(fields) != {"csrf", "action", "item", "back"} or any(len(v)!=1 for v in fields.values()):
                    raise ValueError
                back = case_research.parse_query(fields["back"][0], research_workspace.courts)
                shortlist.change(user.id, fields["action"][0], fields["item"][0], fields["csrf"][0], self.token)
            except Throttled:
                return self.reply(429, "Too many case research requests. Try again shortly.")
            except PermissionError:
                return self.reply(403, "Shortlist request denied.")
            except case_research.ShortlistError as exc:
                return self.html(page("Case research", _alert(str(exc)) + '<p><a href="/judgments#research-shortlist">Back to case research</a></p>', user), 400)
            except (ValueError, UnicodeError):
                return self.reply(400, "Invalid shortlist form.")
            except sqlite3.Error:
                return self.reply(503, "Research shortlist temporarily unavailable.")
            return self.go(READER + ("?" + back.encoded() if back.encoded() else "") + "#research-shortlist")

        def source_review_get(self, user: User, query: str) -> None:
            try:
                if not query:
                    body = source_review_queue.queue_body(source_queue, user, historical_catalog, source_review_preview)
                    return self.html(page(source_review_queue.TITLE, body, user))
                if len(query) > 160:
                    raise ValueError
                fields = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=2)
                if (set(fields) not in ({"citation"}, {"citation", "receipt"}, {"citation", "draft"}) or any(len(v) != 1 for v in fields.values())
                        or any(fields[k] != ["1"] for k in ("receipt", "draft") if k in fields)):
                    raise ValueError
                packet = source_review_queue.packets().get(fields["citation"][0])
                if packet is None:
                    return self.reply(404, "Source review packet not found.")
                if "receipt" in fields:
                    receipt = source_queue.receipt(user, packet)
                    if receipt is None:
                        return self.reply(404, "Source review receipt not found.")
                    return self.reply(200, json.dumps(receipt), "application/json",
                                      Content_Disposition='attachment; filename="citenotch-source-review.json"')
            except PermissionError:
                return self.reply(404, "Not found.")
            except ValueError:
                return self.reply(400, "Invalid source review query.")
            except sqlite3.Error:
                return self.reply(503, "Source review temporarily unavailable.")
            try:
                draft = source_review_queue.load_draft(packet, historical_catalog, source_review_preview)
            except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
                draft = None
            if "draft" in fields:
                if draft is None:
                    return self.reply(503, "Pinned source draft unavailable.")
                body = (f'<p><a href="{escape(source_review_queue.detail_url(packet.record.neutral))}">Back to review packet</a></p>'
                        + judis_preview.render(draft))
                return self.html(page(source_review_queue.TITLE, body, user, heading="Review-only judgment draft"))
            try:
                body = source_review_queue.detail_body(source_queue, user, packet, draft, self.token)
            except (PermissionError, sqlite3.Error):
                return self.reply(503, "Source review temporarily unavailable.")
            return self.html(page(source_review_queue.TITLE, body, user), 200 if draft else 503)

        def source_review_post(self, user: User) -> None:
            raw = self.body(MAX_FORM, "The form is too large.")
            if raw is None:
                return
            try:
                fields = parse_qs(raw.decode(), keep_blank_values=True, strict_parsing=True, max_num_fields=32)
                citation = fields.pop("citation", [])
                if len(citation) != 1:
                    raise ValueError
                packet = source_review_queue.packets().get(citation[0])
                if packet is None:
                    return self.reply(404, "Source review packet not found.")
                if source_review_queue.load_draft(packet, historical_catalog, source_review_preview) is None:
                    return self.reply(503, "Pinned source packet unavailable. No review was recorded.")
                source_queue.record(user, packet, fields, self.token)
            except PermissionError:
                return self.reply(403, "Source review request denied.")
            except source_review_queue.ReviewError as exc:
                return self.html(page(source_review_queue.TITLE, _alert(str(exc)) +
                                      f'<p><a href="{escape(source_review_queue.detail_url(packet.record.neutral))}">Return to review packet</a></p>', user), 400)
            except (OSError, KeyError, TypeError, sqlite3.Error):
                return self.reply(503, "Source review temporarily unavailable.")
            except ValueError:
                return self.reply(400, "Invalid source review form.")
            return self.go(source_review_queue.detail_url(packet.record.neutral))

        def word_check(self) -> None:
            # This endpoint accepts only one-use scoped bearer codes, not the
            # user's session cookie, and never grants access to saved reviews.
            if self.headers.get("Origin") != word_origin:
                return self.reply(403, "The Word pane must use the configured HTTPS origin.")
            try:
                accounts.limit(("word_guess", self.ip))
            except Throttled:
                self.close_connection = True
                return self.reply(429, "Too many attempts. Try again shortly.")
            authorization = self.headers.get("Authorization", "")
            if not authorization.startswith("Bearer ") or len(authorization) != 50:
                return self.reply(401, "Generate a one-use Word code.")
            if not busy.acquire(blocking=False):
                return self.reply(503, "Another check is running. Try again shortly.")
            try:
                identity = word_codes.consume(authorization[7:])
                if not identity:
                    return self.reply(401, "The code is invalid, expired or already used.")
                user = accounts._session_user_digest(identity[1])
                if user is None or user.id != identity[0]:
                    return self.reply(401, "Sign in again to generate a new Word code.")
                try:
                    accounts.limit(("checks", user.id))
                except Throttled:
                    return self.reply(429, "Too many checks. Try again shortly.")
                raw = self.body(MAX_UPLOAD, "Text is too large.")
                if raw is None:
                    return
                try:
                    text = raw.decode("utf-8")
                    if not text.strip() or len(text) > MAX_TEXT:
                        raise ValueError
                except (UnicodeError, ValueError):
                    return self.reply(400, "Send nonempty UTF-8 text within the limits.")
                report = Verifier(corpus).check_text(text)
                record("word_check_completed", user=user.id, claims=len(report.findings), unchecked=len(report.unchecked), worst=report.worst.value)
                return self.reply(200, json.dumps(report.to_dict()), "application/json")
            except Exception as error:
                print(f"Word check failed: {type(error).__name__}", file=sys.stderr)
                return self.reply(500, "The check failed. Nothing was verified.")
            finally:
                for case in corpus.cases:
                    case.clear_caches()
                busy.release()

        def quick_check(self, user: User) -> None:
            try:
                accounts.limit(("checks", user.id))
            except Throttled:
                self.close_connection = True
                return self.html(page("Quick citation", _alert("Too many checks. Try again in 15 minutes.") + quick_form(), user), 429)
            raw = self.body(MAX_FORM, "The form is too large.")
            if raw is None:
                return
            try:
                fields = parse_qs(raw.decode(), keep_blank_values=True, strict_parsing=True, max_num_fields=2)
                if set(fields) - {"citation", "quote"} or any(len(v) != 1 for v in fields.values()):
                    raise ValueError
                citation, quote = fields.get("citation", [""])[0], fields.get("quote", [""])[0]
            except (ValueError, UnicodeError):
                return self.html(page("Quick citation", _alert("The form could not be read.") + quick_form(), user), 400)
            if not busy.acquire(blocking=False):
                return self.html(page("Quick citation", _alert("Another check is running. Try again shortly.") + quick_form(citation, quote), user), 503)
            try:
                def render(finding: Finding) -> str:
                    label, tone = _FINDING_LABELS[finding.status]
                    return (f'<article class="finding {tone}"><header class="finding-header">'
                            f'<h3>{escape(finding.claim.citation.raw)}</h3><span class="badge">{label}</span></header>'
                            f'<p class="finding-reason">{escape(finding.reason)}</p>'
                            + _citation_candidates_html(finding)
                            + followup_html(historical_followups(historical_catalog, [finding]).get(0), finding)
                            + (_evidence_html(finding, expanded=True) if finding.source or finding.evidence or finding.claim.text else "")
                            + f'<p class="hint report-footnote">{escape(corpus.note())}</p></article>')
                code, body = quick_result(research, citation, quote, render)
                record("quick_check_completed", user=user.id)
                return self.html(page("Quick citation", body, user), code)
            except ResearchInput as e:
                return self.html(page("Quick citation", _alert(str(e)) + quick_form(citation[:240], quote[:1000]), user), 400)
            except Exception as e:
                print(f"quick check failed: {type(e).__name__}", file=sys.stderr)
                return self.html(page("Quick citation", _alert("The check failed. Nothing was verified.") + quick_form(), user), 500)
            finally:
                for case in corpus.cases:
                    case.clear_caches()
                busy.release()

        def save_review(self, user: User) -> None:
            raw = self.body(MAX_SAVE, "The saved review is too large. Download a copy instead.")
            if raw is None:
                return
            try:
                payload = json.loads(raw)
                if not isinstance(payload, dict):
                    raise ValueError
                saved = saved_reviews.save(user.id, payload)
            except SaveError as error:
                return self.reply(400, str(error))
            except (ValueError, RecursionError):
                return self.reply(400, "The saved review could not be read.")
            except KeyError:
                return self.reply(404, "Saved review not found.")
            self.reply(200, json.dumps(saved), "application/json")

        def rename_review(self, user: User, review_id: str, form: dict) -> None:
            try:
                saved_reviews.rename(user.id, review_id, form.get("title", ""), form.get("version", ""))
            except KeyError:
                return self.reply(404, "Saved review not found.")
            except SaveError as error:
                return self.html(saved_reviews_page(user, saved_reviews.list(user.id), "", str(error)), 400)
            self.go("/saved-reviews")

        def delete_reviews(self, user: User, form: dict) -> None:
            if form.get("confirm") != "yes":
                return self.html(account_page(user, "Confirm deletion of your saved reviews."), 400)
            saved_reviews.delete(user.id)
            self.go("/saved-reviews")

        def signup(self, user: User | None, form: dict) -> None:
            try:
                found = accounts.request_link(form.get("email", ""), self.ip, open_signup)
            except Throttled:
                return self.html(signup_page("Too many requests. Please wait 15 minutes."), 429)
            except AccountError as e:
                return self.html(signup_page(str(e)), 400)
            if found:
                email, token = found
                mailer.send(email, "Your CiteNotch link", f"Open this link to choose your CiteNotch password:\n\n"
                            f"{public_url.rstrip('/')}/set-password?token={token}\n\nIt works once, for 72 hours. "
                            "If you did not ask for it, ignore this email: nothing changes until the link is used."
                            + (" Questions? Reply to this email." if mailer.reply_to else ""))
                record("link_emailed", ip=self.ip)
            self.html(signup_page(sent=True))

        def callback(self, query: dict) -> None:
            def refuse(message: str, code: int = 400) -> None:
                self.reply(code, login_page(message, providers=providers, mail=mail_mode), "text/html",
                           Set_Cookie=f"{STATE_COOKIE}=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Lax")

            try:
                provider, subject, email = oauth.finish({k: v[0] for k, v in query.items()}, self.cookie(STATE_COOKIE))
            except OAuthError as e:
                return refuse(str(e))
            done = accounts.sign_in_external(provider.issuer, subject, email, open_signup)
            if done is None:
                record("sign_in_refused", provider=provider.name, ip=self.ip)  # no address: it may be a stranger's
                return refuse(f"There is no CiteNotch account for {email}. Ask your administrator for an invitation.", 403)
            if self.token:
                accounts.sign_out(self.token)
            record("signed_in", user=done[0].id, ip=self.ip, method=provider.name)
            self.go("/", done[1])

        def login(self, user: User | None, form: dict) -> None:
            email = form.get("email", "")
            try:
                done = accounts.sign_in(email, form.get("password", ""), self.ip)
            except Throttled as e:
                return self.html(login_page(str(e), email, providers=providers, mail=mail_mode), 429)
            except Busy as e:
                return self.html(login_page(str(e), email, providers=providers, mail=mail_mode), 503)
            if done is None:
                record("sign_in_failed", ip=self.ip)
                return self.html(login_page("The email or password is wrong.", email, providers=providers, mail=mail_mode), 401)
            if self.token:
                accounts.sign_out(self.token)
            record("signed_in", user=done[0].id, ip=self.ip)
            self.go("/", done[1])

        def logout(self, user: User, form: dict) -> None:
            accounts.sign_out(self.token)
            record("signed_out", user=user.id)
            self.go("/login", "")

        def set_password(self, user: User | None, form: dict) -> None:
            token = form.get("token", "")
            try:
                if form.get("password", "") != form.get("repeat", ""):
                    raise AccountError("The two passwords are not the same.")
                saved = accounts.use_link(token, form.get("password", ""))
            except AccountError as e:
                email = accounts.link_email(token)
                body = set_password_page(token, email, str(e)) if email else page("Link not valid", _alert(str(e)))
                return self.html(body, 400)
            record("password_set_by_link", user=saved.id, ip=self.ip)
            self.go("/login?saved", "")

        def account(self, user: User, form: dict) -> None:
            try:
                if form.get("password", "") != form.get("repeat", ""):
                    raise AccountError("The two passwords are not the same.")
                accounts.change_password(user, form.get("old", ""), form.get("password", ""), self.ip)
            except AccountError as e:
                return self.html(account_page(user, str(e), word_enabled=bool(word_origin)), 400)
            record("password_changed", user=user.id)
            self.go("/login?saved", "")

        def admin(self, user: User, form: dict) -> None:
            what, email, uid = form.get("action", ""), form.get("email", ""), form.get("id", "")
            changes = {"admin": {"admin": True}, "member": {"admin": False}, "activate": {"active": True}, "deactivate": {"active": False}}
            link = ""
            try:
                if what == "invite" and email.strip().lower() in {u.email for u in accounts.users()}:
                    raise AccountError("That person already has an account. Use Reset link instead.")
                if what == "reset" and email not in {u.email for u in accounts.users()}:
                    raise AccountError("No such user.")
                if what in ("invite", "reset"):
                    token = accounts.make_link(email, what == "invite" and form.get("make_admin") == "1")
                    link = f"https://{self.headers.get('Host', '')}/set-password?token={token}"
                    record(f"{what}_link_made", by=user.id, **({"user": next(u.id for u in accounts.users() if u.email == email)} if what == "reset" else {}))
                elif what == "cancel":
                    accounts.cancel_invite(email)
                    record("invitation_cancelled", by=user.id)
                elif what in changes and uid.isascii() and uid.isdigit() and len(uid) < 10:
                    if int(uid) == user.id:
                        raise AccountError("You cannot change your own role or status.")
                    accounts.update(int(uid), **changes[what])
                    record(f"user_{what}", by=user.id, user=int(uid))
                else:
                    raise AccountError("Unknown action.")
            except AccountError as e:
                return self.html(admin_page(user, accounts, str(e)), 400)
            self.html(admin_page(user, accounts, link=link, link_for=email))

        def check(self, user: User) -> None:
            try:
                accounts.limit(("checks", user.id))
            except Throttled:
                self.close_connection = True
                return self.reply(429, "You have checked many briefs in the last 15 minutes. Please wait a little.")
            raw = self.body(MAX_UPLOAD, "The file is too large (limit 5 MB).")
            if raw is None:
                return
            if not busy.acquire(blocking=False):
                return self.reply(503, "Another brief is being checked. Please try again shortly.")
            try:
                requested_ocr = self.headers.get("X-CiteNotch-OCR", "") == "1"
                if requested_ocr and not enable_ocr:
                    raise BadInput("This installation has not enabled local OCR.")
                text, pdf = _parse_upload(raw, ocr=requested_ocr)
                warnings = pdf.warnings() if pdf else []
                record("check_requested", user=user.id)
                report = Verifier(corpus).check_text(text, coverage_warnings=warnings)
                source_followups = historical_followups(historical_catalog, report.findings)
                record("document_checked", user=user.id, claims=len(report.findings), unchecked=len(report.unchecked),
                       worst=report.worst.value)
            except BadInput as e:
                return self.reply(400, str(e))
            except Exception as e:  # say nothing of the brief in logs
                print(f"check failed: {type(e).__name__}", file=sys.stderr)
                return self.reply(500, "The check failed. Nothing was verified.")
            finally:
                for c in corpus.cases:  # caches would otherwise grow until every case is held twice
                    c.clear_caches()
                busy.release()
            if self.headers.get("Accept") == "application/json":
                data = report.to_dict()
                for original, finding in zip(report.findings, data["findings"]):
                    finding["citation_key"] = original.claim.citation.key
                for index, followup in source_followups.items():
                    data["findings"][index]["source_followup"] = followup
                if report.unchecked:
                    data["unchecked_reasons"] = _unchecked_breakdown(report.unchecked)
                if pdf:
                    data["pdf"] = {"pages": len(pdf.page_offsets), "unreadable_pages": pdf.unreadable_pages}
                    if pdf.ocr_pages:
                        data["pdf"]["ocr_pages"] = list(pdf.ocr_pages)
                    if pdf.skipped_running_headers:
                        data["pdf"]["skipped_running_headers"] = pdf.skipped_running_headers
                    unchecked_pages = {index: pages for index, reference in enumerate(report.unchecked)
                                       if (pages := _reference_pdf_pages(report, reference, pdf))}
                    if unchecked_pages:
                        data["pdf"]["unchecked_pages"] = unchecked_pages
                    for finding in data["findings"]:
                        citation = finding["claim"]["citation"]
                        finding["pdf_pages"] = [pdf.page(citation["start"]), pdf.page(citation["end"] - 1)]
                payload = {"html": render_html(report, interactive=True, pdf=pdf, source_followups=source_followups), "report": data}
                snapshot = json.dumps(payload)
                return self.reply(200, snapshot, "application/json", Vary="Accept",
                                  X_Review_Proof=saved_reviews.proof(user.id, snapshot))
            self.reply(200, render_html(report, pdf=pdf, source_followups=source_followups), "text/html", Vary="Accept")

        def log_message(self, *args) -> None:
            pass

    server = ThreadingHTTPServer(address, Handler)
    server.daemon_threads = True
    return server


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", default="data/insc")
    ap.add_argument("--historical-judis-preview", type=Path, help="optional pinned review-only JUDIS sidecar")
    ap.add_argument("--source-review-preview", type=Path, help="optional separately mounted administrator-only expanded JUDIS review sidecar")
    ap.add_argument("--historical-catalog", type=Path, help="optional, separate read-only .catalog.sqlite3")
    ap.add_argument("--audit", help="audit log of its own; never share one with the command line tool")
    ap.add_argument("--accounts", default="accounts/accounts.db")
    ap.add_argument("--behind-proxy", action="store_true", help="take the client address from X-Forwarded-For; only when a proxy sets it")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    try:
        corpus = Corpus.open(args.corpus)
        if not len(corpus):
            raise ValueError(f"no cases found in {args.corpus}")
        audit = AuditLog(args.audit) if args.audit else None
        server = make_server((args.host, args.port), corpus, Accounts(args.accounts), audit, args.behind_proxy,
                             OAuth.from_env(dict(os.environ), log=lambda m: print(m, file=sys.stderr)),
                             Mailer.from_env(dict(os.environ)), os.environ.get("CLAIMCHECK_PUBLIC_URL", ""),
                             os.environ.get("CLAIMCHECK_SIGNUP") == "open", historical_catalog=args.historical_catalog, historical_judis_preview=args.historical_judis_preview,
                             source_review_preview=args.source_review_preview)
    except (OSError, ValueError, sqlite3.Error) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
