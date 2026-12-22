"""The pinned JUDIS pilot is display-only; nothing here enters the verifier."""
from __future__ import annotations

import hashlib
import json
from html import escape
from pathlib import Path
from urllib.parse import urlencode

ROUTE = "/historical-citations/judis"
TITLE = "Historical judgment draft"
DIGEST = "701a8a5419680c73e11d13831c992ec5ac643a57b546dbd3c19f43f102d8a58b"
EXPANDED_DIGEST = "bb35c1e4ecdace02bbabad1d8c5815afec75de2410b398cd0888752895d6398a"
IDS = {
    "2007 INSC 29": "31199", "2007 INSC 34": "28478", "2007 INSC 156": "28650",
    "2007 INSC 166": "28670", "2007 INSC 171": "28608", "2007 INSC 176": "28661",
    "2007 INSC 386": "28804", "2007 INSC 483": "28922", "2007 INSC 632": "29082",
    "2007 INSC 937": "29538", "2008 INSC 95": "30176", "2008 INSC 184": "30354",
    "2008 INSC 342": "30824", "2008 INSC 593": "31430",
}
IDENTITY = ("neutral", "decision_date", "archive_id")
CAP = 256 * 1024


def read_preview(path: Path | None) -> dict:
    if path is None:
        return {}
    with path.open("rb") as file:
        raw = file.read(CAP + 1)
    if len(raw) > CAP or hashlib.sha256(raw).hexdigest() not in {DIGEST, EXPANDED_DIGEST}:
        raise ValueError("JUDIS preview differs from the pinned artifact")
    return {row["neutral"]: row for row in json.loads(raw)["rows"]}


def exact_match(previews: dict, row: dict) -> dict | None:
    draft = previews.get(row["neutral"])
    if (draft and all(row[k] == draft[k] for k in IDENTITY)
            and row["register_page"] == draft["scr_register_page"]
            and row["register_ordinal"] == draft["scr_register_ordinal"]):
        return draft
    return None


def preview_url(neutral: str) -> str:
    return ROUTE + "?" + urlencode({"citation": neutral})


def render(draft: dict) -> str:
    neutral = draft["neutral"]
    source = "https://api.sci.gov.in/jonew/judis/" + IDS[neutral] + ".pdf"
    back = "/historical-citations?" + urlencode({"kind": "neutral", "q": neutral})
    pages = "".join(
        f'<section class="history-draft-page"><h3>Official PDF page {int(p["pdf_page"])}</h3>'
        f'<p class="hint">Extracted lines {int(p["first_line"])}–{int(p["last_line"])} '
        '(not printed line numbers)</p>'
        f'<div class="history-draft-text">{escape(p["text"])}</div></section>'
        for p in draft["pages"])
    return (f'<p><a href="{escape(back)}">Back to citation record</a></p>'
            f'<h2>{escape(neutral)}</h2><p>Decision date: {escape(draft["decision_date"])}</p>'
            '<p><strong>Review-only draft. Not verified for quotations.</strong> '
            'Text was extracted from the official JUDIS edition and may differ from the printed report. '
            'Check the PDF itself before quoting or relying on this transcription. '
            'This draft is not used by brief checking.</p>'
            f'<p><a href="{source}">Open official Supreme Court JUDIS PDF</a></p>{pages}')
