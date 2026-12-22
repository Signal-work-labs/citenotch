"""Offline, fail-closed pilot importer for reviewed English SCR archive objects from the 1950s."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
from datetime import date
from pathlib import Path

from claimcheck.corpus import ARCHIVE
from claimcheck.extract import find_citations
from ingest_insc import MIN_WORDS, _START, clean_judgment, has_scr_running_folio, parse_metadata, pdf_pages

_ID = re.compile(r"(195[0-9])_([1-9][0-9]{0,2})_([1-9][0-9]{0,5})_([1-9][0-9]{0,5})")
_SHA = re.compile(r"[0-9a-f]{64}")
_MAX_PDF = 8 * 1024 * 1024
_MAX_METADATA = 500 * 1024
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December")


def match_partition(case_id: str, partition: int) -> re.Match[str]:
    identity = _ID.fullmatch(case_id)
    if identity is None or type(partition) is not int or not 1950 <= partition <= 1959:
        raise ValueError("unsupported historical identifier or partition")
    year, _, first, last = map(int, identity.groups())
    if partition not in (year, year - 1) or first > last:
        raise ValueError("archive identity disagrees with partition or page range")
    return identity


# A short standalone reporter disposition is usable only at the document edge:
# an explicit agent credit must follow it, or it must be the last visible line.
_DISPOSITION = re.compile(
    r"(?im)^[ \t]*(?:(?:the[ \t]+)?(?:application|appeals?|petition)[ \t]+(?:allowed|dismissed)"
    r"|order[. \t]+of[ \t]+high[ \t]+court[ \t]+set[ \t]+aside)\.[ \t]*$"
)
_AGENT = re.compile(r"(?i)^agents?[ \t]+for[ \t]+the[ \t]+(?:appellants?|respondents?|petitioners?)\s*:")


def historical_end(pages: list[str], heading: re.Pattern[str]) -> list[str] | None:
    # Never append the small-text stream, whose placement cannot be established.
    start = next((i for i, page in enumerate(pages) if heading.search(page)), len(pages))
    marks = []
    for i in range(start, len(pages)):
        page = pages[i]
        beginning = heading.search(page).end() if i == start else 0
        for match in _DISPOSITION.finditer(page, beginning):
            after = [line.strip() for line in page[match.end():].splitlines()
                     if re.search(r"[A-Za-z]", line)]
            if (after and _AGENT.match(after[0])) or (not after and i == len(pages) - 1):
                marks.append((i, match.end()))
    if len(marks) != 1:
        return None
    i, end = marks[0]
    # A marker on an earlier page could be an order quoted inside the opinion.
    if i != len(pages) - 1:
        return None
    return pages[:i] + [pages[i][:end]]


def historical_body(pages: list[str], decision: date) -> tuple[str | None, str]:
    """Return historical reasoning only when both boundaries can be established."""
    visible = [page.partition("\f")[0] for page in pages]
    existing = [match for page in visible for match in _START.finditer(page)]
    if len(existing) > 1:
        return None, "ambiguous judgment headings"
    month = _MONTHS[decision.month - 1]
    # The historic SCR sample has "Februarv"; allow this observed OCR error only in the anchor.
    printed_month = r"Februar[yv]" if decision.month == 2 else month
    corroborated = re.compile(rf"(?i)^[ \t]*{decision.year}[ \t]*\.[ \t]+{printed_month}[ \t]+0?{decision.day}[ \t]*\."
                              r"[ \t]+the[ \t]+judgment[ \t]+of[ \t]+the[ \t]+court\b")
    if existing:
        if not corroborated.match(existing[0].group()):
            return None, "judgment heading date does not match source metadata"
        bounded = historical_end(visible, _START)
        if bounded is None:
            return None, "no unique terminal judgment boundary"
        return clean_judgment(bounded), "existing judgment heading"
    # Do not change editorial/body text: the spelling tolerance applies to the separator only.
    # A dated line, the complete court-delivery phrase, and a following upper-case judge heading
    # are all required; no fuzzy inference from duties, outcomes, or generic occurrences of "judgment".
    date_prefix = rf"{decision.year}[ \t]*\.[ \t]+{month}[ \t]+0?{decision.day}[ \t]*\."
    separator = re.compile(
        rf"(?im)^[ \t]*{date_prefix}[ \t]+the[ \t]+j[ \t]*udgm[ec]nt[ \t]+of[ \t]+the[ \t]+court"
        r"[ \t\n]+was[ \t\n]+delivered[ \t\n]+by[ \t]*$"
    )
    # On the Godavari scan the OCR emits the delivery phrase in reverse line order.
    reverse = re.compile(
        rf"(?im)^[ \t]*{date_prefix}[ \t]*\n[ \t]*was delivered by[ \t]*"
        r"\n[ \t]*the judgment of the court[ \t]*$"
    )
    forward_hits = sum(len(list(separator.finditer(page))) for page in visible)
    reverse_hits = sum(len(list(reverse.finditer(page))) for page in visible)
    if reverse_hits and (forward_hits or reverse_hits != 1):
        return None, "ambiguous judgment headings"
    if reverse_hits:
        bounded = historical_end(visible, reverse)
        if bounded is None:
            return None, "no unique terminal judgment boundary"
        # Require observed judge transition in the same page before keeping reasoning.
        page = next(p for p in visible if reverse.search(p))
        after = page[reverse.search(page).end():].lstrip()
        if not re.match(r"[A-Z][A-Z -]{1,32} J\.[–—-]", after):
            return None, "reordered heading has no reliable judge byline"
        return clean_judgment(bounded, start_pattern=reverse), "dated reordered OCR heading"

    hits = [(page, m) for page in visible for m in separator.finditer(page)]
    if len(hits) != 1:
        return None, "no unique dated judgment heading"
    page, found = hits[0]
    following = [line.strip() for line in page[found.end():].splitlines() if line.strip()]
    if (len(following) < 2
            or not re.fullmatch(r"[A-Z][A-Z .,'-]{2,50}", following[0])
            or len(re.findall(r"[A-Za-z]{2,}", following[1])) < 4):
        return None, "dated heading has no reliable judge/byline transition"
    bounded = historical_end(visible, separator)
    if bounded is None:
        return None, "no unique terminal judgment boundary"
    text = clean_judgment(bounded, start_pattern=separator)
    if not text:
        return None, "dated heading lost during page cleanup"
    # The older font extractor can drop a short prefix at the start of the first paragraph.
    # Ignore the first sentence, rather than quote a potentially clipped opening as complete.
    sentence_end = re.search(r"(?<!\b[A-Z])(?<!\b[A-Z][a-z])(?<!\b[A-Z][a-z][a-z])[.!?](?=\s+[A-Z])", text)
    if not sentence_end:
        return None, "no safe sentence boundary after the dated heading"
    # It may not skip enough text to enter a second opinion or an unrelated passage.
    if sentence_end.end() > 900:
        return None, "no early safe sentence boundary after the dated heading"
    return text[sentence_end.end():].lstrip(), "dated OCR delivery heading; clipped opening withheld"


def build_historical(case_id: str, partition: int, pdf: bytes, raw_html: str) -> tuple[dict | None, str]:
    identity = match_partition(case_id, partition)
    meta = parse_metadata(raw_html)
    if not meta or not meta.get("decision_date"):
        return None, "missing valid decision date or citation metadata"
    decision = date.fromisoformat(meta["decision_date"])
    if decision.year not in (partition, partition - 1):
        return None, "decision date outside the reviewed historical partition range"
    year, volume, page, _ = identity.groups()
    keys = []
    for raw in meta["citations"]:
        found = find_citations(raw)
        if len(found) != 1 or found[0].key.split()[-2] not in {"insc", "scr"}:
            return None, "unrecognized historical citation format"
        keys.append(found[0].key)
    if (f"{year} {volume} scr {page}" not in keys or len(set(keys)) != len(keys)
            or any(k.split()[-2] == "insc" and k.split()[0] != str(decision.year) for k in keys)):
        return None, "historical citation metadata conflicts with record identity"
    if not pdf.startswith(b"%PDF-"):
        return None, "input is not a PDF"
    try:
        pages = pdf_pages(pdf)
    except Exception as exc:  # isolate one unreadable source without importing it
        return None, f"unreadable PDF: {type(exc).__name__}"
    if sum(len(page.split()) for page in pages) < MIN_WORDS:
        return None, "insufficient extractable text; scan/OCR needs separate review"
    body, reason = historical_body(pages, decision)
    if not body or len(body.split()) < MIN_WORDS:
        return None, reason if not body else "too little safely delimited judgment text"
    if has_scr_running_folio(body):
        return None, "possible SCR running folio within judgment text"
    return {
        "id": case_id, **meta, "court": "Supreme Court of India", "text": body,
        "source": ARCHIVE, "license": "CC-BY-4.0", "archive_partition": partition,
    }, reason


def pinned(path: Path, expected: str, limit: int) -> bytes:
    if not isinstance(expected, str) or not _SHA.fullmatch(expected):
        raise ValueError("missing or invalid pinned source digest")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit or hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("source exceeds byte cap or differs from its pinned digest")
    return data


def identical_parsed_metadata(copies: list[bytes]) -> bool:
    """Permit wrapper differences only when all importer-visible facts agree."""
    parsed = []
    for raw in copies:
        payload = json.loads(raw)
        if not isinstance(payload, dict) or not isinstance(payload.get("raw_html"), str):
            return False
        fields = parse_metadata(payload["raw_html"])
        if not fields or not fields.get("decision_date"):
            return False
        parsed.append(fields)
    return bool(parsed) and all(fields == parsed[0] for fields in parsed)


def stage(manifest: Path, assets: Path, output: Path) -> dict:
    # Dedicated local stage. A pre-existing output or user index is never touched.
    rows = json.loads(manifest.read_text(encoding="utf-8"))
    groups = collections.defaultdict(list)
    seen = set()
    for row in rows:
        ident, partition = row["id"], row["archive_partition"]
        match_partition(ident, partition)
        if (ident, partition) in seen:
            raise ValueError("duplicate manifest entry")
        seen.add((ident, partition))
        groups[ident].append(row)
    output.mkdir(exist_ok=False)
    accepted, withheld, keys = {}, {}, collections.defaultdict(set)
    for ident, alternatives in sorted(groups.items()):
        try:
            pdf_editions, metadata_editions = set(), set()
            choices = []
            for row in alternatives:
                partition = row["archive_partition"]
                pdf_digest, md_digest = row["pdf_sha256"], row["metadata_sha256"]
                pdf = pinned(assets / str(partition) / f"{ident}.pdf", pdf_digest, _MAX_PDF)
                meta = pinned(assets / str(partition) / f"{ident}.json", md_digest, _MAX_METADATA)
                pdf_editions.add(pdf_digest)
                metadata_editions.add(md_digest)
                choices.append((partition, pdf, meta))
            if len(pdf_editions) != 1 or (len(metadata_editions) > 1
                    and not identical_parsed_metadata([raw for _, _, raw in choices])):
                raise ValueError("cross-partition copies differ; needs manual reconciliation")
            partition, pdf, raw = max(choices, key=lambda entry: entry[0])
            case, message = build_historical(ident, partition, pdf, json.loads(raw)["raw_html"])
            if not case:
                raise ValueError(message)
            for raw_citation in case["citations"]:
                keys[find_citations(raw_citation)[0].key].add(ident)
            accepted[ident] = (case, message)
        except (OSError, ValueError, KeyError) as exc:
            withheld[ident] = str(exc)
    for owners in keys.values():
        if len(owners) > 1:
            for ident in owners:
                withheld[ident] = "citation key claimed by more than one archive record"
                accepted.pop(ident, None)
    records = output / "records"
    records.mkdir()
    for ident, (case, _) in accepted.items():
        (records / f"{ident}.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    report = {
        "manifest_rows": len(rows), "unique_ids": len(groups),
        "accepted": {k: {"archive_partition": case["archive_partition"], "decision_date": case["decision_date"],
                         "citations": case["citations"], "boundary": message}
                     for k, (case, message) in accepted.items()},
        "withheld": withheld,
    }
    (output / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = stage(args.manifest, args.assets, args.out)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
