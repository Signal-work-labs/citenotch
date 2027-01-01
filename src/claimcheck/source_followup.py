"""Bounded metadata locators for unresolved citations; never verifier evidence."""
from __future__ import annotations

import re
import sqlite3
from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import urlencode

from .corpus import OFFICIAL_SEARCH
from .historical_catalog import NEUTRAL, SCR, lookup, open_catalog
from .historical_coverage import official_pdf
from .historical_web import ROUTE, SCI_REGISTER
from .models import Finding, normalise_reporter

MAX_LOOKUPS = 40
MAX_FINDINGS = 100
MAX_MATCHES = 3

_MESSAGES = {
    "matched": "Exact citation number in the historical catalog; case name, quotation and legal status remain unverified.",
    "not_found": "No exact number in the historical catalog. This is not evidence that the case does not exist.",
    "unavailable": "Historical catalog unavailable. Verify independently using the official source.",
    "limited": "Automatic catalog lookup limit reached. Open the exact citation search to continue manually.",
}


def query_for(key: str) -> tuple[str, str] | None:
    if NEUTRAL.fullmatch(key.upper()):
        return "neutral", key.upper()
    match = re.fullmatch(r"(\d{4}) ([1-9]\d{0,4})( supp)? scr ([1-9]\d{0,5})", key)
    if match:
        value = f"[{match[1]}] " + ("SUPP. " if match[3] else "") + f"{match[2]} SCR {match[4]}"
        if SCR.fullmatch(value):
            return "scr", value
    return None


def _locator(row: dict) -> dict:
    """Allow only exact citation/date metadata and fixed official link destinations."""
    neutral, scr, decision = row["neutral"], row["scr"], row["decision_date"]
    page, ordinal = row["register_page"], row["register_ordinal"]
    if (not NEUTRAL.fullmatch(neutral) or not SCR.fullmatch(scr)
            or date.fromisoformat(decision).isoformat() != decision
            or type(page) is not int or not 1 <= page <= 1738
            or type(ordinal) is not int or not 1 <= ordinal <= 28551):
        raise ValueError("invalid historical locator")
    return {
        "neutral": neutral, "scr": scr, "decision_date": decision,
        "court": "Supreme Court of India", "register_page": page, "register_ordinal": ordinal,
        "register_url": f"{SCI_REGISTER}#page={page}",
        **({"official_pdf_url": pdf} if (pdf := official_pdf(row)) else {}),
    }


def historical_followups(path: Path | None, findings: list[Finding]) -> dict[int, dict]:
    """Resolve at most 40 distinct numbers without using brief text or names.

    The matched number is not proof of the asserted identity/quotation. Neither
    automatable finding status nor counts are modified. Catalog failure is a
    local unavailability result, never failure of the brief check.
    """
    requests = {}
    for index, finding in enumerate(findings):
        if finding.source is None and (query := query_for(finding.claim.citation.key)):
            requests[index] = query
            if len(requests) == MAX_FINDINGS:
                break
    if not requests:
        return {}
    unique = list(dict.fromkeys(requests.values()))
    results = {}

    def record(query, state, rows=(), total=0):
        kind, value = query
        return {
            "state": state, "message": _MESSAGES[state],
            "catalog_url": ROUTE + "?" + urlencode({"kind": kind, "q": value}),
            "matches": list(rows), "matching": total,
            "eligible_for_quote_or_text_verification": False,
        }

    for query in unique[MAX_LOOKUPS:]:
        results[query] = record(query, "limited")
    bounded = unique[:MAX_LOOKUPS]
    errors = (OSError, sqlite3.Error, ValueError, TypeError, KeyError)
    if path is not None:
        try:
            with open_catalog(path) as db:
                for query in bounded:
                    try:
                        found = lookup(db, *query, limit=MAX_MATCHES, offset=0)
                        rows = [_locator(row) for row in found["rows"]]
                        total = found["matching"]
                        results[query] = record(query, "matched" if total else "not_found", rows, total)
                    except errors:
                        results[query] = record(query, "unavailable")
        except errors:
            pass
    for query in bounded:
        if query not in results:
            results[query] = record(query, "unavailable")
    return {index: results[query] for index, query in requests.items()}


def followup_html(item: dict | None, finding: Finding) -> str:
    def link(url, label):
        return f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{label}</a>'
    if not item:
        reporter = normalise_reporter(finding.claim.citation.reporter)
        if finding.source is None and reporter in {"insc", "scr", "scconlinesc", "airsc"}:
            return ('<p class="hint">Independently locate the cited judgment: '
                    + link(OFFICIAL_SEARCH, "Search official e-SCR (new tab)")
                    + ' · No exact judgment PDF is confirmed here.</p>')
        return ""
    lines = []
    for row in item["matches"]:
        description = " · ".join((row["neutral"], row["scr"], row["court"], row["decision_date"]))
        page = row["register_page"]
        links = link(row["register_url"], f"SCI register page {page} (new tab)")
        if "official_pdf_url" in row:
            links = link(row["official_pdf_url"], "Open exact official judgment PDF (new tab)") + " · " + links
        lines.append(f'<li><strong>{escape(description)}</strong><br>{links}</li>')
    remaining = item["matching"] - len(lines)
    extra = f'<p class="hint">{remaining} more matches in the catalog.</p>' if remaining > 0 else ""
    return ('<section class="source-followup" aria-label="Historical source follow-up">'
            '<h4>Historical source follow-up</h4>'
            f'<p>{escape(item["message"])}</p>'
            + (f'<ul>{"".join(lines)}</ul>{extra}' if lines else "")
            + f'<p>{link(item["catalog_url"], "Open exact catalog search (new tab)")} · '
              f'{link(OFFICIAL_SEARCH, "Search official e-SCR (new tab)")}</p>'
            '<p class="hint">Compare the case name and original judgment before relying on this citation. The automated finding above is unchanged.</p>'
            '</section>')
