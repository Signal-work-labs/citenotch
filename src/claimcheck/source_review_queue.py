"""Admin-only review receipts for a bounded, pinned historical source packet.

No corpus writer, quote evidence, remote fetching or automatic admission is
available here. Reviewers attest to an independently performed visual review.
"""
from __future__ import annotations

from contextlib import closing, contextmanager
from dataclasses import dataclass
from hashlib import sha256
from html import escape
import hmac
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlencode

from .accounts import User
from .historical_catalog import lookup, open_catalog
from .historical_source_links import REVIEWED, ReviewedJUDIS
from . import judis_preview

ROUTE = "/admin/source-review"
TITLE = "Judgment source review"
# Exact public source and text digest metadata of the reproduced pilot; the
# original documents, extracted text and offline receipt remain outside Git.
# See docs/judis-source-review-packet.md. Updating any pin starts a new packet.
PILOT = {
    "2007 INSC 29": ("1c78ec40f49c6ac44db835bae5c90c00c793749538259175050ccb5bb25140cd", "509ed0472851f400a28edab5102bb375a2cce4441af4a062296585357e92ee06", "4666e6aae240cd23a95ae0bbe4b394fc59c7f611184cc26e7cb312e36f14ca56", 5, ()),
    "2007 INSC 483": ("103e3957531d81c167ec1780376e1f3b940bd8e8346e11f999387a4268f5b8fb", "0fe8ce222e9ed64814101f268f1362f17f428959b0517143cc8aa9a9c3ce5144", "56827dd824711e16cee79c6325a5f600394772df36e85e04e20b90c4ec02bba4", 9, (2,)),
    "2007 INSC 632": ("81661c59e23cc5a6aaac739db459d71c564626ce3cf00ac8cb55c7baddef10ee", "3f8a23787126f68cf07a66e94dec3cef1a3a8080e2059efe56c30296a27a7ec8", "d337fc614a48a9d570998cc041f0c27c75b1d71e976d03257155dbd690187a9f", 4, ()),
}
CHECKS = {"source_bytes": "I confirmed the official download and PDF payload against the pinned hashes using the offline source packet.",
          "identity": "Court, parties, date, docket and edition match the official PDF.",
          "body": "The retained beginning and end, all words, punctuation, digits and units match the rendered pages.",
          "context": "I compared surrounding context, including quoted material and the Court's own reasoning.",
          "edition": "I checked the physical JUDIS pages separately from printed SCR folios.",
          "independent": "I performed this review myself, independently of other reviewers and automated extraction."}
REASONS = {"text": "Text, punctuation, numerical units or line order differ", "identity": "Identity or source edition differs",
           "context": "Context or boundaries are uncertain", "source": "Source inaccessible or changed",
           "rights": "Publication rights or permissions uncertain", "incomplete": "Review incomplete"}
_HASH = re.compile(r"[0-9a-f]{64}")


class ReviewError(ValueError):
    pass


@dataclass(frozen=True)
class Packet:
    record: ReviewedJUDIS
    download: str
    payload: str
    body: str
    pages: int
    mismatches: tuple[int, ...]

    @property
    def source(self) -> str:
        return f"https://api.sci.gov.in/jonew/judis/{self.record.jid}.pdf"

    @property
    def fingerprint(self) -> str:
        value = ["judis-source-review-v1", self.record.__dict__, self.download, self.payload, self.body,
                 self.pages, self.mismatches, judis_preview.EXPANDED_DIGEST, CHECKS, REASONS]
        return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def packets() -> dict[str, Packet]:
    return {r.neutral: Packet(r, *PILOT[r.neutral]) for r in REVIEWED}


def detail_url(citation: str) -> str:
    return ROUTE + "?" + urlencode({"citation": citation})


def load_draft(packet: Packet, catalog: Path | None, preview: Path | None) -> dict | None:
    if catalog is None or preview is None:
        return None
    with open_catalog(catalog) as db:
        found = lookup(db, "neutral", packet.record.neutral, limit=2, offset=0)
    if found["matching"] != 1 or len(found["rows"]) != 1 or not packet.record.matches(found["rows"][0]):
        return None
    # This pilot was reproduced against the expanded preview only. Read and
    # hash the same bounded bytes once; an older valid preview is not the
    # exact reviewed packet.
    with preview.open("rb") as file:
        raw = file.read(judis_preview.CAP + 1)
    if len(raw) > judis_preview.CAP or sha256(raw).hexdigest() != judis_preview.EXPANDED_DIGEST:
        return None
    previews = {row["neutral"]: row for row in json.loads(raw)["rows"]}
    draft = judis_preview.exact_match(previews, found["rows"][0])
    if not draft or (draft.get("source_url"), draft.get("official_download_sha256"),
                     draft.get("pdf_payload_sha256"), draft.get("official_text_sha256")) != (
            packet.source, packet.download, packet.payload, packet.body):
        return None
    pages = draft["pages"]
    if len(pages) != packet.pages or any(p["pdf_page"] != n or sha256(p["text"].encode()).hexdigest() != p["text_sha256"]
                                       for n, p in enumerate(pages, 1)):
        return None
    if sha256("\n\n".join(p["text"] for p in pages).encode()).hexdigest() != packet.body:
        return None
    return draft


def csrf(token: str, packet: Packet) -> str:
    return hmac.digest(token.encode(), ("source-review:" + packet.fingerprint).encode(), "sha256").hex()


def values(packet: Packet, fields: dict[str, list[str]]) -> tuple[str, str, list[int], list[str]]:
    if set(fields) - {"packet", "csrf", "outcome", "reason", "pages", "checks"}:
        raise ReviewError("Unknown form field.")
    for k in ("packet", "csrf", "outcome", "reason"):
        if len(fields.get(k, [])) != 1:
            raise ReviewError("Incomplete or duplicate form field.")
    if fields["packet"][0] != packet.fingerprint:
        raise ReviewError("The source packet changed. Open it again.")
    outcome, reason = fields["outcome"][0], fields["reason"][0]
    supplied = fields.get("pages", [])
    checks = fields.get("checks", [])
    if (len(supplied) != len(set(supplied)) or any(p not in {str(n) for n in range(1, packet.pages + 1)} for p in supplied)
            or len(checks) != len(set(checks)) or set(checks) - set(CHECKS)):
        raise ReviewError("Invalid or duplicate checklist entries.")
    pages = sorted(map(int, supplied))
    if set(pages).intersection(packet.mismatches):
        raise ReviewError("A known discrepancy page cannot be checked as matching.")
    if outcome == "matches":
        if packet.mismatches:
            raise ReviewError("A known extraction discrepancy must remain held until a new packet is prepared.")
        if reason or pages != list(range(1, packet.pages + 1)) or set(checks) != set(CHECKS):
            raise ReviewError("Confirm every page and checklist item before recording a matching review.")
    elif outcome == "hold":
        if reason not in REASONS or "independent" not in checks:
            raise ReviewError("Choose a held reason and confirm you performed the review independently.")
    else:
        raise ReviewError("Choose a review outcome.")
    return outcome, reason, pages, sorted(checks)


class ReviewQueue:
    def __init__(self, path: Path):
        self.path = path
        with self.connection(write=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS historical_source_receipts (
                packet TEXT NOT NULL, reviewer INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                outcome TEXT NOT NULL CHECK(outcome IN ('matches','hold')), reason TEXT NOT NULL,
                pages TEXT NOT NULL, checks TEXT NOT NULL, submitted TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(packet, reviewer))""")

    @contextmanager
    def connection(self, *, write: bool = False):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            if write:
                db.execute("BEGIN IMMEDIATE")
            with db:
                yield db

    def _require_admin(self, db, user: User) -> None:
        if not user.admin or not user.active or not db.execute(
                "SELECT 1 FROM users WHERE id=? AND admin=1 AND active=1", (user.id,)).fetchone():
            raise PermissionError

    def state(self, user: User, packet: Packet) -> dict:
        with self.connection() as db:
            self._require_admin(db, user)
            rows = db.execute("SELECT * FROM historical_source_receipts WHERE packet=? ORDER BY submitted, reviewer",
                              (packet.fingerprint,)).fetchall()
        own = next((dict(r) for r in rows if r["reviewer"] == user.id), None)
        # Blind until this account submits. Never disclose another account ID,
        # checklist, held reason or decision to a reviewer still doing their review.
        state = "Awaiting independent reviews" if not rows else "Awaiting another independent review"
        if len(rows) == 2:
            state = "Two reviews recorded" if own is None else (
                "Held: independent reviews reported a concern" if any(r["outcome"] == "hold" for r in rows)
                else "Two matching reviews; separate admission assessment required")
        if packet.mismatches:
            state = "Held: known extraction discrepancy" + ("; two reviews recorded" if len(rows) == 2 else "")
        return {"count": len(rows), "own": own, "status": state}

    def record(self, user: User, packet: Packet, fields: dict[str, list[str]], token: str) -> None:
        if not user.admin or not user.active:
            raise PermissionError
        proof = fields.get("csrf", [])
        if len(proof) != 1 or not _HASH.fullmatch(proof[0]) or not hmac.compare_digest(proof[0], csrf(token, packet)):
            raise PermissionError
        outcome, reason, pages, checks = values(packet, fields)
        with self.connection(write=True) as db:
            self._require_admin(db, user)
            prior = db.execute("SELECT reviewer FROM historical_source_receipts WHERE packet=?", (packet.fingerprint,)).fetchall()
            if any(r["reviewer"] == user.id for r in prior):
                raise ReviewError("Your receipt is already recorded. A new review packet is required to revise it.")
            if len(prior) >= 2:
                raise ReviewError("Two independent receipts are already recorded for this packet.")
            db.execute("INSERT INTO historical_source_receipts(packet, reviewer, outcome, reason, pages, checks) VALUES (?,?,?,?,?,?)",
                       (packet.fingerprint, user.id, outcome, reason, json.dumps(pages), json.dumps(checks)))

    def receipt(self, user: User, packet: Packet) -> dict | None:
        current = self.state(user, packet)
        own = current["own"]
        if own is None:
            return None
        return {"version": 1, "scope": "historical_source_review_only", "packet_sha256": packet.fingerprint,
                "citation": packet.record.neutral, "scr": packet.record.scr, "date": packet.record.decision_date,
                "official_source": packet.source, "official_download_sha256": packet.download,
                "official_payload_sha256": packet.payload, "review_body_sha256": packet.body,
                "reviewer_account_id": own["reviewer"], "outcome": own["outcome"], "held_reason": own["reason"], "pages_checked": json.loads(own["pages"]),
                "checks": json.loads(own["checks"]), "recorded_at_utc": own["submitted"],
                "known_discrepancy_pages": list(packet.mismatches),
                "source_verified": False, "eligible_for_quote_or_index": False, "admitted_text_count": 0}


def queue_body(queue: ReviewQueue, user: User, catalog: Path | None, preview: Path | None) -> str:
    rows = []
    ready_count = 0
    for packet in packets().values():
        try:
            available = load_draft(packet, catalog, preview) is not None
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            available = False
        ready_count += int(available)
        state = queue.state(user, packet)
        status = state["status"] if available else "Held: pinned draft or catalog identity unavailable"
        link = f'<a href="{escape(detail_url(packet.record.neutral))}">Open review packet</a>'
        rows.append(f'<li><h3>{escape(packet.record.neutral)} · {escape(packet.record.scr)}</h3>'
                    f'<p>{escape(packet.record.register_title)}</p><p><strong>{escape(status)}</strong> · '
                    f'{state["count"]}/2 independent receipts · {packet.pages} pages</p>'
                    f'<p>{link}</p></li>')
    readiness = (f'<p><strong>{ready_count}/{len(rows)} pinned packets ready for independent inspection.</strong></p>'
                 + ('<p role="alert">Review is unavailable for held packets until the exact private read-only expanded JUDIS preview and catalog are enabled. Ask the operator to run the source-review readiness probe. No text or receipt is admitted.</p>'
                    if ready_count < len(rows) else ''))
    return ('<p><strong>Review queue, not the quote-verification corpus.</strong> Three bounded official-source packets. '
            'Two distinct administrator accounts must independently inspect the original rendered PDF. '
            'No receipt admits text; even agreeing receipts require a separately reviewed admission proposal.</p>'
            '<p class="hint">Your own decision is private. Other reviewers’ decisions remain hidden until you record yours. '
            'The first two receipts are immutable for this packet.</p>' + readiness + '<ol class="saved-list history-results">'
            + "".join(rows) + '</ol>')


def detail_body(queue: ReviewQueue, user: User, packet: Packet, draft: dict | None, token: str) -> str:
    state = queue.state(user, packet)
    draft_link = (f' · <a href="{escape(detail_url(packet.record.neutral))}&amp;draft=1" target="_blank" rel="noopener noreferrer">Open pinned review-only draft (new tab)</a>'
                  if draft is not None else "")
    intro = (f'<p><a href="{ROUTE}">Back to source review queue</a></p><h2>{escape(packet.record.neutral)} · '
             f'{escape(packet.record.scr)}</h2><p>{escape(packet.record.register_title)} · {escape(packet.record.decision_date)}</p>'
             '<p><strong>Not verified for quotations or index admission.</strong> Nothing recorded here changes brief checking.</p>'
             f'<p><a href="{packet.source}" target="_blank" rel="noopener noreferrer">Open original official PDF (new tab)</a>{draft_link}</p>'
             f'<p><strong>{escape(state["status"])}</strong> · {state["count"]}/2 independent receipts.</p>')
    if draft is None:
        export = (f'<p><a href="{escape(detail_url(packet.record.neutral))}&amp;receipt=1">Download my review receipt (JSON)</a></p>'
                  if state["own"] else "")
        return intro + '<p role="alert">Pinned catalog or draft is unavailable or differs from the packet. No receipt can be submitted.</p>' + export
    known = (f'<p role="alert">Known cross-extractor text disagreement on page {", ".join(map(str, packet.mismatches))}. '
             'This packet must remain held until a corrected independently reviewed packet exists.</p>' if packet.mismatches else
             '<p class="hint">Extractor agreement is not evidence of correctness. Compare each retained word against the rendered PDF.</p>')
    hashes = ('<details><summary>Exact source pins and register identity</summary><dl>'
              f'<dt>Official download SHA-256</dt><dd><code>{packet.download}</code></dd>'
              f'<dt>Official payload SHA-256</dt><dd><code>{packet.payload}</code></dd>'
              f'<dt>Retained draft SHA-256</dt><dd><code>{packet.body}</code></dd>'
              f'<dt>Packet fingerprint</dt><dd><code>{packet.fingerprint}</code></dd>'
              f'<dt>Register locator</dt><dd>PDF page {packet.record.register_page}, row {packet.record.register_ordinal}</dd></dl></details>')
    own = state["own"]
    if own:
        reason = REASONS.get(own["reason"], "None recorded")
        return (intro + known + f'<p>Your immutable receipt: <strong>{escape(own["outcome"])}</strong> · {escape(reason)}.</p>'
                f'<p><a href="{escape(detail_url(packet.record.neutral))}&amp;receipt=1">Download my review receipt (JSON)</a></p>' + hashes)
    if state["count"] >= 2:
        return intro + known + '<p>This packet already has two independent receipts. No new receipt can be submitted.</p>' + hashes
    pages = ''.join('<li>' + (f'<strong>Page {n}: known discrepancy, held</strong> ' if n in packet.mismatches else
                    f'<label><input type="checkbox" name="pages" value="{n}"> Page {n}: reviewed and matching</label> ') +
                    f'<a href="{packet.source}#page={n}" target="_blank" rel="noopener noreferrer">Official page {n}</a></li>'
                    for n in range(1,packet.pages + 1))
    checks = ''.join(f'<label><input type="checkbox" name="checks" value="{key}"> {escape(label)}</label>' for key,label in CHECKS.items())
    reasons = ''.join(f'<option value="{key}">{escape(label)}</option>' for key,label in REASONS.items())
    match = '' if packet.mismatches else '<label><input type="radio" name="outcome" value="matches" required> All pages match independently</label>'
    return (intro + known + hashes + f'<form method="post" action="{ROUTE}">'
            f'<input type="hidden" name="citation" value="{escape(packet.record.neutral)}">'
            f'<input type="hidden" name="packet" value="{packet.fingerprint}"><input type="hidden" name="csrf" value="{csrf(token,packet)}">'
            '<fieldset><legend>1. Review each retained physical page</legend><ol>'+pages+'</ol></fieldset>'
            '<fieldset><legend>2. Confirm independent source review</legend>'+checks+'</fieldset>'
            '<fieldset><legend>3. Record outcome (cannot be edited)</legend>'+match+
            '<label><input type="radio" name="outcome" value="hold" required> Hold for further review</label>'
            '<label for="held-reason">Held reason (choose only if held)</label><select name="reason" id="held-reason"><option value="">None — all pages match</option>' + reasons + '</select></fieldset>'
            '<p class="hint">Do not attest for another person. A matching receipt is not a quote-verification decision or a permission to publish text.</p>'
            '<button type="submit">Record my independent review</button></form>')
