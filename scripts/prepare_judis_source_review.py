"""Prepare a bounded, offline source-review receipt for three pinned judgments.

No publication, quote evidence, activation or corpus admission is supported.
Source PDFs and reviewer text stay in an operator-owned local cache.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess

import pypdf

from claimcheck.historical_catalog import lookup, open_catalog
from claimcheck.historical_source_links import REVIEWED, ReviewedJUDIS
from claimcheck.judis_preview import EXPANDED_DIGEST, exact_match, read_preview
from build_official_annexure_manifest import PINNED_SHA
from build_judis_preview_expansion import RECIPES, extract
from pilot_missing_judgments import norm, pinned, sha
from review_archive_candidates import bounded_document
from review_official_judis_pilot import URL, unwrap

CATALOG_SHA = "9caba4d350f0acf35ea5ec24de33db1c16b79d3c510779e4cad200d2166f8108"
SCR = re.compile(r"(\[\d{4}\] \d+) SCR (\d+)")
MAX_OFFICIAL = 4 * 1024 * 1024
MAX_SCR = 8 * 1024 * 1024
MAX_TEXT = 1_000_000


def expected_register_row(record: ReviewedJUDIS) -> str:
    m = SCR.fullmatch(record.scr)
    if not m:
        raise ValueError("unsupported reviewed SCR layout")
    return norm(f"{record.register_ordinal} {record.docket} {record.register_title} "
                f"{record.decision_date} {m[1]} {m[2]} {record.last_page} {record.neutral}")


def verify_register_page(record: ReviewedJUDIS, page: str) -> str:
    if len(page) > 100_000:
        raise ValueError("register page exceeds text bound")
    lines = [norm(line) for line in page.splitlines() if line.strip()]
    starts = [i for i, line in enumerate(lines) if line.startswith(f"{record.register_ordinal} ")]
    if len(starts) != 1:
        raise ValueError("register row not unique")
    start = starts[0]
    stop = next((i for i in range(start + 1, len(lines)) if re.match(r"\d{5}\s", lines[i])), len(lines))
    row = norm(" ".join(lines[start:stop]))
    if row != expected_register_row(record):
        raise ValueError("register docket/title/date/folio/neutral fields differ from reviewed row")
    return sha(row.encode())


def compare_pages(primary: list[str], secondary: dict, payload_sha256: str, spans: list[dict]) -> list[dict]:
    """Exact whitespace-only normalization; no fuzzy score or text corrections."""
    pages = secondary.get("pages")
    if (secondary.get("payload_sha256") != payload_sha256
            or not isinstance(pages, list) or not 1 <= len(primary) <= 40
            or len(primary) != len(pages) or len(primary) != len(spans)
            or any(not isinstance(text, str) or not text.strip() for text in primary + pages)
            or sum(len(text.encode()) for text in pages) > MAX_TEXT
            or sum(len(text.encode()) for text in primary) > MAX_TEXT):
        raise ValueError("independent extraction receipt or page sequence differs")
    evidence = []
    for number, (original, independent, body) in enumerate(zip(primary, pages, spans), 1):
        if (body["pdf_page"] != number or sha(body["text"].encode()) != body["text_sha256"]):
            raise ValueError("preview text/page digest differs")
        a, b = norm(original), norm(independent)
        evidence.append({
            "official_physical_page": number,
            "review_body_first_extracted_line": body["first_line"],
            "review_body_last_extracted_line": body["last_line"],
            "review_body_sha256": body["text_sha256"],
            "pypdf_whitespace_normalized_page_sha256": sha(a.encode()),
            "pdfkit_whitespace_normalized_page_sha256": sha(b.encode()),
            "cross_extractor_exact": a == b,
        })
    return evidence


def independent_extract(path: Path, raw_sha: str) -> dict:
    result = subprocess.run(
        ["swift", str(Path(__file__).with_name("extract_judis_pdfkit.swift")), str(path), raw_sha],
        capture_output=True, timeout=60, check=True,
    )
    if len(result.stdout) > 2 * MAX_TEXT:
        raise ValueError("independent extraction output exceeds size bound")
    return json.loads(result.stdout)


def review(record, row, preview, register, source_dir, scr_dir, extractor=independent_extract):
    recipe = next(r for r in json.loads(RECIPES.read_text()) if r["neutral"] == record.neutral)
    if not record.matches(row) or recipe["jid"] != record.jid or recipe["archive_id"] != record.archive_id:
        raise ValueError("reviewed catalog or recipe identity differs")
    draft = exact_match(preview, row)
    if not draft or draft["source_url"] != URL + record.jid + ".pdf":
        raise ValueError("no exact independently pinned preview identity")
    register_sha = verify_register_page(record, register.pages[record.register_page - 1].extract_text())
    official_path = source_dir / (record.jid + ".pdf")
    raw = pinned(official_path, recipe["download_sha256"], MAX_OFFICIAL)
    payload, delivery = unwrap(raw)
    payload_sha = sha(payload)
    if sha(raw) != draft["official_download_sha256"] or payload_sha != draft["pdf_payload_sha256"]:
        raise ValueError("official source response or PDF differs from pinned preview")
    official = pypdf.PdfReader(BytesIO(payload), strict=True)
    if official.is_encrypted or len(official.pages) != recipe["pages"]:
        raise ValueError("official PDF locked or physical page count changed")
    primary = [p.extract_text() for p in official.pages]
    if sum(len(p.encode()) for p in primary) > MAX_TEXT:
        raise ValueError("official extraction exceeds byte limit")
    spans = extract(primary, recipe)
    if spans != draft["pages"] or sha("\n\n".join(p["text"] for p in spans).encode()) != draft["official_text_sha256"]:
        raise ValueError("official page body differs from pinned preview")

    # Recheck the separately retrieved SCR scan by its prior exact byte pin.
    # The printed docket and folios were visually spot-checked independently
    # of OCR. Do not use JUDIS physical page numbers as SCR pinpoints.
    scr_raw = pinned(scr_dir / (record.archive_id + ".pdf"), draft["scr_pdf_sha256"], MAX_SCR)
    scr = [norm(page.partition("\f")[0]) for page in bounded_document(scr_raw)]
    if (not 1 <= recipe["scr_page"] <= len(scr)
            or not all(anchor in scr[0].casefold() for anchor in recipe["scr_parties"])
            or recipe["scr_docket"].casefold() not in scr[recipe["scr_page"] - 1].casefold()):
        raise ValueError("SCR scan no longer reproduces reviewed identity anchors")
    match = SCR.fullmatch(record.scr)
    if not match or len(scr) != record.last_page - int(match[2]) + 1:
        raise ValueError("SCR physical page count differs from the reviewed folio span")

    evidence = compare_pages(primary, extractor(official_path, sha(raw)), payload_sha, spans)
    disagree = [p["official_physical_page"] for p in evidence if not p["cross_extractor_exact"]]
    return {
        **asdict(record),
        "source_url": draft["source_url"],
        "register_row_sha256": register_sha,
        "official_download_sha256": sha(raw),
        "official_payload_sha256": payload_sha,
        "delivery_wrapper": delivery,
        "official_review_body_sha256": draft["official_text_sha256"],
        "scr_pdf_sha256": sha(scr_raw),
        "scr_physical_pages": len(scr),
        "scr_docket_physical_page": recipe["scr_page"],
        "scr_first_and_last_folio_scope": "visually cross-checked, not JUDIS pinpoint correspondence",
        "official_physical_pages": len(spans),
        "pages": evidence,
        "cross_extractor_mismatch_pages": disagree,
        "source_identity_reconciled": True,
        "human_source_review": "not_performed",
        "source_verified": False,
        "eligible_for_quote_or_index": False,
        "status": "held_for_source_review",
        "held_reasons": (["cross_extractor_text_order_disagreement"] if disagree else []) + [
            "independent_full_word_and_edition_review_required", "no_republication_rights_claim",
        ],
    }


def run(catalog, preview_path, register_path, source_dir, scr_dir):
    if pypdf.__version__ != "7.4.2":
        raise ValueError("use the reviewed lockfile pypdf 7.4.2")
    pinned(catalog, CATALOG_SHA, 16 * 1024 * 1024)
    pinned(preview_path, EXPANDED_DIGEST, 256 * 1024)
    previews = read_preview(preview_path)
    register = pypdf.PdfReader(BytesIO(pinned(register_path, PINNED_SHA, 8 * 1024 * 1024)), strict=True)
    if register.is_encrypted or len(register.pages) != 1738:
        raise ValueError("official register page count differs")
    records = []
    with open_catalog(catalog) as db:
        for record in REVIEWED:
            try:
                found = lookup(db, "neutral", record.neutral, limit=2, offset=0)
                if found["matching"] != 1:
                    raise ValueError("reviewed catalog identity is not unique")
                records.append(review(record, found["rows"][0], previews, register, source_dir, scr_dir))
            except (KeyError, ValueError, OSError, pypdf.errors.PyPdfError, subprocess.SubprocessError) as exc:
                # Deliberately do not copy arbitrary third-party PDF/exception
                # text, input paths or source snippets into the receipt.
                records.append({
                    **asdict(record), "status": "held_for_source_review",
                    "source_identity_reconciled": False, "source_verified": False,
                    "human_source_review": "not_performed", "eligible_for_quote_or_index": False,
                    "held_reasons": ["source_recheck_failed:" + type(exc).__name__],
                })
    return {
        "version": 1, "scope": "offline_review_only", "source_verified": False,
        "eligible_for_quote_or_index": False, "catalog_sha256": CATALOG_SHA,
        "preview_sha256": EXPANDED_DIGEST, "official_register_sha256": PINNED_SHA,
        "records": records,
        "identity_reconciled_count": sum(r["source_identity_reconciled"] for r in records),
        "independent_page_count": sum(len(r.get("pages", [])) for r in records),
        "independent_exact_page_count": sum(p["cross_extractor_exact"] for r in records for p in r.get("pages", [])),
        "admitted_text_count": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("catalog", "preview", "register", "official_source_dir", "scr_dir", "new_receipt"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    if (args.new_receipt.exists() or args.new_receipt.is_symlink()
            or args.new_receipt.resolve().is_relative_to(Path(__file__).resolve().parents[1])):
        parser.error("choose a new receipt file outside Git; never overwrite")
    receipt = run(args.catalog, args.preview, args.register, args.official_source_dir, args.scr_dir)
    fd = os.open(args.new_receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(receipt, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.write("\n")
    print(f'Identities reconciled: {receipt["identity_reconciled_count"]}/{len(REVIEWED)}; '
          f'cross-extractor exact pages: {receipt["independent_exact_page_count"]}/{receipt["independent_page_count"]}; '
          'no admission')


if __name__ == "__main__":
    main()
