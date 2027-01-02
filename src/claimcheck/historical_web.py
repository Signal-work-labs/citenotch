"""Render and serve bounded lookups from an operator-mounted catalog."""
from __future__ import annotations

import sqlite3
from collections import Counter
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, urlencode

from .corpus import Corpus
from . import judis_preview, source_review_queue
from .historical_coverage import LABELS, REASONS, official_pdf, text_coverage
from .historical_catalog import QueryInput, catalog_summary, lookup, open_catalog

TITLE = "Historical citations"
ROUTE = "/historical-citations"
PAGE_SIZE = 15
SCI_REGISTER = ("https://cdnbbsr.s3waas.gov.in/s3ec0490f1f4972d133619a60c30f3559e"
                "/documents/notices-circulars/27092023_103142.pdf")
MODES = {"neutral": "Neutral citation", "scr": "SCR citation", "date": "Decision date",
         "year": "Decision year"}
SAMPLES = {"neutral": "1952 INSC 13", "scr": "[1952] 1 SCR 674",
           "date": "1952-03-07", "year": "1952"}
GUIDANCE = {
    "neutral": "Enter the complete neutral citation, such as 1952 INSC 13.",
    "scr": "Enter the complete SCR citation, such as [1952] 1 SCR 674.",
    "date": "Enter a real date in YYYY-MM-DD format.",
    "year": "Enter a decision year from 1950 to 2013.",
}


def _url(kind: str, value: str, *, page: int = 1) -> str:
    return ROUTE + "?" + urlencode({"kind": kind, "q": value, "page": page})


def _search_controls(kind: str, value: str) -> str:
    options = "".join(f'<option value="{key}"' + (" selected" if key == kind else "")
                      + f'>{label}</option>' for key, label in MODES.items())
    samples = " · ".join(f'<a href="{escape(_url(key, val))}">{escape(val)}</a>'
                         for key, val in SAMPLES.items())
    return f"""
<form class="history-form" method="get" action="{ROUTE}">
  <div><label for="history-kind">Search by</label><select id="history-kind" name="kind">{options}</select></div>
  <div><label for="history-query">Exact citation, date or year</label>
  <input id="history-query" name="q" type="search" maxlength="90" value="{escape(value)}"
         aria-describedby="history-examples" required></div>
  <button type="submit">Search catalog</button>
</form>
<p class="hint" id="history-examples">Try an example: {samples}.</p>
"""


def _results(found: dict, kind: str, value: str, page_number: int, corpus: Corpus | None, previews: dict, *, admin: bool = False) -> str:
    total, rows = found["matching"], found["rows"]
    if not total:
        return ('<h2>No exact match</h2><p>This citation or date was not found in this catalog. '
                'That does not mean the judgment does not exist.</p>')
    if not rows:
        return f'<h2>No results on this page</h2><p><a href="{escape(_url(kind, value))}">Back to the first page</a></p>'
    cards = []
    states = Counter()
    for r in rows:
        # Both locators are integers, and the link destination is fixed; no URL is taken from the DB.
        pdf_page, ordinal = int(r["register_page"]), int(r["register_ordinal"])
        if not 1 <= pdf_page <= 1738 or not 1 <= ordinal <= 28551:
            raise ValueError("invalid official register locator")
        partitions = ", ".join(str(int(c["partition"])) for c in r["archive_copies"])
        state = text_coverage(corpus, r)
        states[state] += 1
        exact_pdf = official_pdf(r)
        source_link = (f'<a href="{exact_pdf}">Open official judgment PDF</a> · ' if exact_pdf
                       else 'No exact judgment PDF link confirmed here. ')
        draft = judis_preview.exact_match(previews, r)
        draft_link = (f'<p><a href="{escape(judis_preview.preview_url(r["neutral"]))}">'
                      'Read review-only judgment draft</a></p>' if draft else "")
        review_packet = source_review_queue.packets().get(r["neutral"]) if admin else None
        review_link = (f'<p><a href="{escape(source_review_queue.detail_url(r["neutral"]))}">Open independent source review</a></p>'
                       if review_packet and review_packet.record.matches(r) else "")
        cards.append(f"""
<li>
<h3>{escape(r["neutral"])}</h3><p>{escape(r["scr"])} · Decision date: {escape(r["decision_date"])}</p>
<p class="hint">SCI register row {ordinal:,} · Archive partition {escape(partitions)} · Member {escape(r["archive_id"])}</p>
<p class="history-availability"><strong>{LABELS[state]}</strong> · {REASONS[state]}</p>
<p>{source_link}<a href="{SCI_REGISTER}#page={pdf_page}">Open SCI register, PDF page {pdf_page}</a></p>{draft_link}{review_link}
</li>""")
    start = found["offset"] + 1
    end = start + len(rows) - 1
    pagination = ""
    if page_number > 1 or end < total:
        prev = f'<a rel="prev" href="{escape(_url(kind,value,page=page_number-1))}">Previous</a>' if page_number > 1 else ""
        nex = f'<a rel="next" href="{escape(_url(kind,value,page=page_number+1))}">Next</a>' if end < total else ""
        pagination = (f'<nav class="history-pagination" aria-label="Catalog pages">{prev}'
                      f'<span>Page {page_number}</span>{nex}</nav>')
    status = "1 exact match." if total == 1 else f"Showing {start:,}–{end:,} of {total:,} exact matches."
    counts = " · ".join(f"{states[key]} {LABELS[key].lower()}" for key in LABELS if states[key])
    return (f'<h2>Catalog results</h2><p>{status}</p><p class="hint">On this page: {counts}.</p>'
            f'<ol class="saved-list history-results" start="{start}">{"".join(cards)}</ol>{pagination}')


def historical_body(path: Path | None, raw_query: str, corpus: Corpus | None = None, preview: Path | None = None, *, admin: bool = False) -> tuple[int, str]:
    intro = ("<p><strong>Citation metadata only.</strong> Find historical Supreme Court citations "
             "by number or decision date. The catalog does not contain judgment text and cannot verify quotes. Text availability is checked separately against your brief-checking index.</p>")
    if path is None:
        return 200, intro + ("<h2>Catalog unavailable</h2><p>This installation has not enabled the "
                             "historical catalog. <a href='/coverage'>See current brief-checking coverage</a>.</p>")
    kind, value, page_number = "neutral", "", 1
    try:
        if len(raw_query) > 480:
            raise ValueError("query too long")
        # Python 3.10 strict parsing treats a bare empty query as an invalid field.
        fields = (parse_qs(raw_query, keep_blank_values=True, strict_parsing=True, max_num_fields=3)
                  if raw_query else {})
        if set(fields) - {"kind", "q", "page"} or any(len(v) != 1 for v in fields.values()):
            raise ValueError("invalid filters")
        kind = fields.get("kind", ["neutral"])[0]
        value = fields.get("q", [""])[0].strip()
        cursor = fields.get("page", ["1"])[0]
        if (kind not in MODES or len(value) > 90 or any(ord(c) < 32 for c in value)
                or not cursor.isascii() or not cursor.isdigit() or len(cursor) > 4
                or not 1 <= int(cursor) <= 2000 or (bool(fields) and not value)):
            raise ValueError("invalid query")
        page_number = int(cursor)
    except ValueError:
        return 400, intro + _search_controls("neutral", "") + '<p role="alert">Enter one exact search value.</p>'
    try:
        with open_catalog(path) as db:
            summary = catalog_summary(db)
            coverage = (f'<p class="hint">{summary["catalog_entries"]:,} matches · Decision dates '
                        f'{escape(summary["first_decision_date"])} to {escape(summary["last_decision_date"])}. '
                        'This is not a complete court index.</p>')
            body = intro + coverage + _search_controls(kind, value)
            if not value:
                return 200, body
            try:
                found = lookup(db, kind, value, limit=PAGE_SIZE, offset=(page_number-1)*PAGE_SIZE)
            except QueryInput:
                return 400, body + f'<p role="alert">{GUIDANCE[kind]}</p>'
            try:
                previews = judis_preview.read_preview(preview)
            except (OSError, ValueError, KeyError, TypeError):
                previews = {}
            return 200, body + _results(found, kind, value, page_number, corpus, previews, admin=admin)
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
        return 503, intro + ("<h2>Catalog unavailable</h2><p>The historical catalog cannot be opened right now. "
                             "Brief checking is unaffected.</p>")


def judis_body(path: Path | None, preview: Path | None, query: str) -> tuple[int, str]:
    unavailable = ('<p>No review-only draft is available for this citation. '
                   'Brief checking is unaffected.</p><p><a href="/historical-citations">Back to catalog</a></p>')
    try:
        if not query or len(query) > 100:
            return 400, unavailable
        fields = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=1)
        if set(fields) != {"citation"} or len(fields["citation"]) != 1:
            return 400, unavailable
        neutral = fields["citation"][0]
    except ValueError:
        return 400, unavailable
    if neutral not in judis_preview.IDS or path is None or preview is None:
        return 404, unavailable
    try:
        previews = judis_preview.read_preview(preview)
        with open_catalog(path) as db:
            rows = lookup(db, "neutral", neutral, limit=2, offset=0)["rows"]
        draft = judis_preview.exact_match(previews, rows[0]) if len(rows) == 1 else None
        return (200, judis_preview.render(draft)) if draft else (404, unavailable)
    except (OSError, ValueError, sqlite3.Error, KeyError, TypeError):
        return 503, unavailable
