"""Expand the opt-in JUDIS previews offline from checksum-pinned public sources."""
from __future__ import annotations

import argparse
from datetime import date
from io import BytesIO
import json
from pathlib import Path

from pilot_missing_judgments import norm, pinned, sha
from review_archive_candidates import bounded_document, load_tars
from review_official_judis_pilot import HEADER, URL, pypdf, shingle_overlap, unwrap

BASE = "701a8a5419680c73e11d13831c992ec5ac643a57b546dbd3c19f43f102d8a58b"
JOIN = "1779d1e57ebb202cfb9bf1c9d8ee03d62671d08af6e6a8be9c5223b3ce14a69a"
RECIPES = Path(__file__).with_name("review_recipes") / "judis-preview-expansion.json"
MARKERS = {"JUDGMENT:", "JUDGMENT", "J U D G M E N T", "HEADNOTE:", "BENCH:", "O R D E R",
           "DIGITAL PERFORMA", "DIGITAL PROFORMA"}


def extract(pages, recipe):
    if not 1 <= len(pages) <= 40 or len(pages) != recipe["pages"] or sum(map(len, pages)) > 1000000:
        raise ValueError("wrong physical page count or extraction exceeds limits")
    spans = []
    for number, page in enumerate(pages, 1):
        lines = [(i, norm(line)) for i, line in enumerate(page.splitlines(), 1) if line.strip()]
        if not lines or not (counter := HEADER.fullmatch(lines[0][1])) or (
                int(counter[1]), int(counter[2])) != (number, len(pages)):
            raise ValueError("missing or wrong physical page sequence")
        if number == 1:
            start = recipe["start_nonempty_line_index"]
            preface = [line for _, line in lines[1:start]]
            if (len(lines) <= start or preface.count("JUDGMENT:") != 1
                    or f"DATE OF JUDGMENT: {date.fromisoformat(recipe['decision_date']):%d/%m/%Y}" not in preface
                    or sha("\n".join(preface).encode()) != recipe["official_header_sha256"]
                    or sha(lines[start][1].encode()) != recipe["first_body_sha256"]):
                raise ValueError("official caption, date or judgment start changed")
            lines = lines[start:]
        else:
            lines = lines[1:]
        if not lines or any(line.upper() in MARKERS or HEADER.fullmatch(line) for _, line in lines):
            raise ValueError("empty page or possible secondary text boundary")
        if number == len(pages) and sha(lines[-1][1].encode()) != recipe["final_body_sha256"]:
            raise ValueError("terminal disposition changed")
        text = "\n".join(line for _, line in lines)
        spans.append(dict(pdf_page=number, first_line=lines[0][0], last_line=lines[-1][0],
                          text_sha256=sha(text.encode()), text=text))
    return spans


def validate_claim(claim, recipe):
    if (
        claim["status"] != "matched_identity"
        or claim["neutral"] != recipe["neutral"]
        or claim["decision_date"] != recipe["decision_date"]
        or len(claim["official_rows"]) != 1
        or claim["official_rows"][0]["neutral"] != recipe["neutral"]
        or claim["official_rows"][0]["decision_date"] != recipe["decision_date"]
    ):
        raise ValueError("official register identity mismatch")


def review(recipe, claim, copies, directory):
    validate_claim(claim, recipe)
    if (set(copies) != {x["partition"] for x in claim["archive_copies"]}
            or not copies or any(raw is None for raw, _ in copies.values())
            or len({sha(raw) for raw, _ in copies.values()}) != 1):
        raise ValueError("missing or conflicting SCR copies")
    title, docket = recipe["scr_parties"], recipe["scr_docket"].casefold()
    scr_raw = next(iter(copies.values()))[0]
    scr = [norm(p.partition("\f")[0]) for p in bounded_document(scr_raw)]
    if (not 1 <= recipe["scr_page"] <= len(scr) or not all(t in scr[0].casefold() for t in title)
            or docket not in scr[recipe["scr_page"] - 1].casefold()):
        raise ValueError("SCR identity requires the pinned title and docket page")
    jid = recipe["jid"]
    raw = pinned(directory / (jid + ".pdf"), recipe["download_sha256"], 4 * 1024 * 1024)
    payload, _ = unwrap(raw)
    pdf = pypdf.PdfReader(BytesIO(payload), strict=True)
    if pdf.is_encrypted or len(pdf.pages) != recipe["pages"]:
        raise ValueError("unexpected or locked source")
    pages = extract([p.extract_text() for p in pdf.pages], recipe)
    body = "\n\n".join(page["text"] for page in pages)
    overlap = shingle_overlap(body, "\n".join(scr))
    total, same = overlap["official_unique_five_token_spans"], overlap["also_seen_in_scr_layout"]
    if total < 100 or same / total < 0.55:
        raise ValueError(f"low extracted overlap with SCR: {same}/{total}")
    register = claim["official_rows"][0]
    return dict(neutral=claim["neutral"], decision_date=claim["decision_date"], archive_id=claim["archive_id"],
                scr_register_page=register["pdf_page"], scr_register_ordinal=register["ordinal"],
                source_url=f"{URL}{jid}.pdf", official_download_sha256=sha(raw), pdf_payload_sha256=sha(payload),
                official_text_sha256=sha(body.encode()), pages=pages, comparison=overlap,
                scr_docket_pdf_page=recipe["scr_page"], scr_pdf_sha256=sha(scr_raw),
                scr_pdf_tar_sha256s={str(y): h for y, (_, h) in sorted(copies.items())})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("previous_preview", "reconciled_join", "archive_cache", "official_sources", "new_preview"):
        parser.add_argument(field, type=Path)
    a = parser.parse_args()
    if pypdf.__version__ != "7.4.1":
        parser.error("requires pypdf 7.4.1")
    base = json.loads(pinned(a.previous_preview, BASE, 256 * 1024))
    source = json.loads(pinned(a.reconciled_join, JOIN, 32 * 1024 * 1024))
    recipes = json.loads(RECIPES.read_text())
    wanted = {r["archive_id"] for r in recipes}
    claims = {row["archive_id"]: row for row in source["rows"] if row["archive_id"] in wanted}
    if len(claims) != len(recipes) or any(not str(r["jid"]).isdigit() for r in recipes):
        parser.error("incomplete or duplicate exact identity recipes")
    copies = load_tars(a.archive_cache, claims.values())
    rows = list(base["rows"])
    for recipe in recipes:
        key = recipe["archive_id"]
        try:
            row = review(recipe, claims[key], copies[key], a.official_sources)
        except (KeyError, OSError, ValueError, pypdf.errors.PyPdfError) as exc:
            parser.error(f"{recipe['jid']} held: {exc}; no artifact written")
        if any(existing["neutral"] == row["neutral"] for existing in rows):
            parser.error("duplicate preview identity")
        rows.append(row)
    raw = (json.dumps(dict(version=2, previous_preview_sha256=BASE, reconcile_sha256=JOIN, rows=rows),
                      ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    with a.new_preview.open("xb") as out:
        out.write(raw)
    print(f"{len(rows)} review-only drafts; SHA-256 {sha(raw)}")


if __name__ == "__main__":
    main()
