"""Recover bounded review-only candidates from checksummed 2007–2009 SCR layout PDFs."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re

import pypdf

from claimcheck.corpus import Corpus
from claimcheck.historical_catalog import open_catalog
from claimcheck.historical_coverage import text_coverage
from ingest_insc import MIN_WORDS, has_scr_running_folio
from review_archive_candidates import ARCHIVE_ID, MAX_JOIN, MAX_PDF, load_tars

YEARS = (2007, 2008, 2009)
HASH = re.compile(r"[0-9a-f]{64}")
OPENING = re.compile(r"The (?:following )?(?:Judgment|Order) of the Court was delivered by", re.I)
BYLINE = re.compile(r"(?:[0-9]+\. )?(?:DR\. )?[A-Z][A-Z .,'-]{2,62},? J\.(?:[ :—–-]|$)")
TAIL = re.compile(r"(?:[A-Z]\s*\.\s*){2,3} (?:Appeals?|Petitions?|Applications?|Interlocutory Applications?) "
                  r"(?:dismissed|allowed|partly allowed|disposed of)\.", re.I)
STANDALONE_MARK = re.compile(r"^[ \t]*[A-Ha-h][ \t]*$")
NOISE = re.compile(r"^[^\w]*$")
MONTHS = ("JANUARY","FEBRUARY","MARCH","APRIL","MAY","JUNE","JULY","AUGUST",
          "SEPTEMBER","OCTOBER","NOVEMBER","DECEMBER")
SUSPECT = re.compile(r"\b(?:HELD|HEADNOTES?)\s*:|\b(?:SUPREME COURT REPORTS|CRIMINAL APPELLATE JURISDICTION|"
                     r"CIVIL APPELLATE JURISDICTION)\b|\S\ufffd|(?<![.\w])[B-Hb-h](?![.\w])", re.I)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def pinned(path, expected, limit=None):
    if not HASH.fullmatch(expected):
        raise ValueError("expected full pinned source digest")
    with path.open("rb") as stream:
        if limit:
            data = stream.read(limit + 1)
            if len(data) > limit or sha(data) != expected:
                raise ValueError("pinned source exceeds byte limit or differs from digest")
            return data
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
        if digest.hexdigest() != expected:
            raise ValueError("pinned database differs from digest")


def norm(value):
    return " ".join(value.split())


def cells(line):
    # A detached margin letter is excluded only at a wide layout gutter;
    # an interior/fused mark must never be silently removed.
    old = line
    if STANDALONE_MARK.fullmatch(line):
        return "", 1
    line = re.sub(r"^[ ]{0,7}[A-Ha-h][ ]{3,}(?=\S)", "", line, count=1)
    right = re.search(r"(\S)[ ]{5,}[A-Ha-h][ ]*$", line)
    if right and len(line.rstrip()) >= 65:
        line = line[:right.end(1)]
    return norm(line), int(line != old)


def clean_body(layout, register, *, partial=False):
    # Date and printed SCR on the first physical page provide a second
    # identity check beyond the archive member and reconciliation manifest.
    row = register
    expected_date = date.fromisoformat(row["decision_date"])
    first = [cells(l)[0] for l in layout[0].splitlines() if l.strip()][:14]
    expected_scr = f'[{row["reporter_year"]}] {row["volume"]} S.C.R. {row["first_page"]}'
    expected_stamp = re.compile(rf"{MONTHS[expected_date.month-1]} 0?{expected_date.day}, *{expected_date.year}")
    identity_anchor = "exact first-page SCR"
    if row["supplement"]:
        return None, "supplemental layout not supported in this pilot", {}
    if sum(l == expected_scr for l in first) != 1:
        # This volume often omits the full SCR header on physical page 1.
        # The separately printed first-page folio and a subsequent exact
        # reporter header (folio + year + volume) identify the same span.
        footer = [cells(l)[0] for l in layout[0].splitlines() if l.strip()][-4:]
        confirmed = []
        for p, txt in enumerate(layout[1:], 1):
            next_folio = row["first_page"] + p
            expected = re.compile(rf"{next_folio} SUPREME COURT REPORTS "
                                  rf"\[{row['reporter_year']}\] {row['volume']} S\.C\.R\.?")
            top = [cells(l)[0] for l in txt.splitlines() if l.strip()][:3]
            if any(expected.fullmatch(line) for line in top):
                confirmed.append(p+1)
        # A malformed or different explicit SCR claim cannot fall back.
        if (sum(l == str(row["first_page"]) for l in footer) != 1 or not confirmed
                or any("S.C.R." in line for line in first)):
            return None, "printed SCR identity not independently matched", {}
        identity_anchor = {"first_page_folio": row["first_page"], "verified_running_header_pages": confirmed}
    if sum(bool(expected_stamp.fullmatch(l)) for l in first) != 1:
        return None, "first page does not print unique exact decision date", {}
    pages, margins = [], 0
    for raw in layout:
        lines = []
        for physical, line in enumerate(raw.splitlines(), 1):
            value, removed = cells(line)
            margins += removed
            if value:
                lines.append((physical, value))
        pages.append(lines)
    starts = [(p, i) for p, lines in enumerate(pages) for i, (_, l) in enumerate(lines)
              if OPENING.fullmatch(l)]
    if len(starts) != 1:
        return None, "no unique complete court-delivery line", {}
    start_p, start_i = starts[0]
    start_page = pages[start_p]
    if start_i + 1 >= len(start_page) or not BYLINE.match(start_page[start_i+1][1]):
        return None, "opening has no local judicial byline", {}
    ends = [(p, i) for p in range(start_p,len(pages)) for i, (_, l) in enumerate(pages[p])
            if (p > start_p or i > start_i) and TAIL.fullmatch(l)]
    if len(ends) != 1 or ends[0][0] != len(pages)-1:
        return None, "no unique reporter disposition at document edge", {}
    end_p, end_i = ends[0]
    if any(not NOISE.fullmatch(l) for _, l in pages[end_p][end_i+1:]):
        return None, "text follows terminal disposition", {}
    blocks, spans, withheld = [], [], []
    for p in range(start_p,end_p+1):
        lines = pages[p]
        lo, hi = (start_i+1 if p == start_p else 0), (end_i if p == end_p else len(lines))
        if p != start_p:
            # Continuation pages must start with a recognized SCR folio or
            # caption ending in its expected printed physical folio number.
            first_folio = row["first_page"] + p
            if not lines or not (
                re.fullmatch(rf"{first_folio} SUPREME COURT REPORTS \[{row['reporter_year']}\] "
                             rf"{row['volume']} S\.C\.R\.?", lines[0][1])
                or re.fullmatch(rf"[A-Z0-9 .,'&()/>-]+ v\. [A-Z0-9 .,'&()/\[\]>-]+ {first_folio}",
                                lines[0][1])
            ):
                reason = "continuation folio or case caption uncertain"
                if not partial:
                    return None, reason, {}
                withheld.append({"pdf_page":p+1,"reason":reason})
                continue
            lo = 1
            if lo < hi and re.fullmatch(r"[^a-z]*\[[A-Z .,'-]+ J\.\]", lines[lo][1]):
                lo += 1
        body = lines[lo:hi]
        text = "\n".join(l for _,l in body)
        reason = ""
        if not body or any(NOISE.fullmatch(l) for _,l in body):
            reason = "unresolved layout glyph inside body span"
        elif SUSPECT.search(text) or has_scr_running_folio(text) or OPENING.search(text):
            reason = "possible reporter or margin text inside body"
        if reason:
            if not partial:
                return None, reason, {}
            withheld.append({"pdf_page":p+1,"reason":reason})
            continue
        blocks.append(text)
        spans.append({"pdf_page":p+1, "first_layout_line":body[0][0], "last_layout_line":body[-1][0],
                      "text_sha256":sha(text.encode())})
    # A partial draft must not make non-adjacent text look contiguous.
    result=("\n\n".join(f"[Physical PDF page {meta['pdf_page']}; isolated review span]\n{block}"
                           for meta,block in zip(spans,blocks)) if withheld else "\n\n".join(blocks))
    if sum(len(block.split()) for block in blocks) < MIN_WORDS:
        return None, "too little safely bounded text", {}
    return result, "print identity, delivery and terminal marker matched", {
        "print_identity": identity_anchor,
        "opening_marker": [start_p+1, pages[start_p][start_i][0]],
        "closing_reporter_marker_excluded": [end_p+1, pages[end_p][end_i][0]],
        "detached_margin_lines_touched": margins, "body_spans": spans, "withheld_pages": withheld}


def select(catalog, corpus, per_year):
    if not 10 <= per_year <= 16:
        raise ValueError("sample 10–16 strata per year")
    selected, eligible = [], {}
    with open_catalog(catalog) as db:
        for year in YEARS:
            rows = []
            for sql in db.execute("SELECT * FROM citations WHERE decision_year=? ORDER BY decision_date,neutral",(year,)):
                row=dict(sql)
                row["archive_copies"]=json.loads(row["archive_copies"])
                if text_coverage(corpus,row)=="catalog_only":
                    rows.append(row)
            eligible[year]=len(rows)
            if len(rows)<per_year:
                raise ValueError(f"too few exact catalog-only records in {year}")
            selected += [rows[(2*i+1)*len(rows)//(2*per_year)] for i in range(per_year)]
    return selected,eligible


def recover(row, claim, copies):
    receipt = {"archive_id":row["archive_id"], "neutral":row["neutral"], "decision_date":row["decision_date"],
               "official_register_page":row["register_page"], "official_register_ordinal":row["register_ordinal"],
               "archive_metadata_copies":row["archive_copies"], "status":"held", "pdf_copies":[]}
    if (claim["status"]!="matched_identity" or claim["archive_copies"]!=row["archive_copies"]
            or claim["neutral"]!=row["neutral"] or claim["decision_date"]!=row["decision_date"]
            or claim["scr"]!=[row["reporter_year"],row["supplement"] or None,row["volume"],row["first_page"]]
            or claim["official_rows"]!=[dict(neutral=row["neutral"],decision_date=row["decision_date"],
                                              pdf_page=row["register_page"],ordinal=row["register_ordinal"])]):
        raise ValueError("catalog and pinned exact join disagree")
    if set(copies)!={r["partition"] for r in row["archive_copies"]} or not all(data for data,_ in copies.values()):
        return dict(receipt, reason="missing, duplicate or invalid PDF copy"), None
    receipt["pdf_copies"]=[dict(partition=p,pdf_sha256=sha(data),pdf_tar_sha256=tar)
                           for p,(data,tar) in sorted(copies.items())]
    if len({c["pdf_sha256"] for c in receipt["pdf_copies"]})!=1:
        return dict(receipt,reason="PDF copies disagree"),None
    data=next(iter(copies.values()))[0]
    try:
        if not data.startswith(b"%PDF-") or len(data)>MAX_PDF:
            raise ValueError("wrong PDF input")
        pdf=pypdf.PdfReader(BytesIO(data))
        if pdf.is_encrypted or not 1<=len(pdf.pages)<=40:
            return dict(receipt,reason="encrypted, empty or over 40 physical pages"),None
        if len(pdf.pages)!=row["last_page"]-row["first_page"]+1:
            return dict(receipt,reason="physical page count differs from reporter span"),None
        extracted=[p.extract_text(extraction_mode="layout") for p in pdf.pages]
        if sum(map(len,extracted))>1_000_000:
            return dict(receipt,reason="extracted layout exceeds review cap"),None
        if not any(page.strip() for page in extracted):
            return dict(receipt,reason="no machine-readable layout"),None
        text,reason,evidence=clean_body(extracted,row,partial=True)
    except Exception:
        return dict(receipt,reason="bounded PDF extraction failed"),None
    if not text:
        return dict(receipt,reason=reason),None
    status = ("partial_pages_review_only" if evidence["withheld_pages"]
              else "machine_recovered_review_only")
    return dict(receipt,status=status,reason=reason,evidence=evidence,
                candidate_sha256=sha(text.encode()),words=len(text.split())),text


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("catalog","quote_index","join","cache","new_output_directory"):
        cli.add_argument(name,type=Path)
    for name in ("catalog","quote-index","join"):
        cli.add_argument(f"--{name}-sha256",required=True)
    cli.add_argument("--per-year",type=int,default=12)
    a=cli.parse_args()
    if pypdf.__version__!="7.4.1":
        cli.error("pilot requires pypdf 7.4.1")
    if a.new_output_directory.exists() or a.new_output_directory.is_symlink():
        cli.error("output must be new; never overwrite a pilot")
    pinned(a.catalog,a.catalog_sha256)
    pinned(a.quote_index,a.quote_index_sha256)
    blob=pinned(a.join,a.join_sha256,MAX_JOIN)
    join=json.loads(blob)
    if join["version"]!=1:
        cli.error("expected exact archive reconciliation version 1")
    rows,counts=select(a.catalog,Corpus.open(a.quote_index),a.per_year)
    ids={r["archive_id"] for r in rows}
    if len(ids) != len(rows) or not all(ARCHIVE_ID.fullmatch(x) for x in ids):
        cli.error("expected unique canonical archive identities")
    claims=[c for c in join["rows"] if c["archive_id"] in ids]
    if len(claims)!=len(ids) or {c["archive_id"] for c in claims}!=ids:
        cli.error("selected rows absent from or duplicated in pinned reconciliation")
    claims={c["archive_id"]:c for c in claims}
    found=load_tars(a.cache,claims.values())
    results=[recover(r,claims[r["archive_id"]],found[r["archive_id"]]) for r in rows]
    a.new_output_directory.mkdir(mode=0o700)
    for r,text in results:
        if text:
            # Plain local review draft, never a Case object or index import.
            (a.new_output_directory/(r["archive_id"]+".review-only.txt")).write_text(text,encoding="utf-8")
    receipts=[r for r,_ in results]
    report={"version":1,"status":"offline_review_only","pypdf":pypdf.__version__,
            "catalog_sha256":a.catalog_sha256,"quote_index_sha256":a.quote_index_sha256,
            "join_sha256":a.join_sha256,"eligible_by_year":counts,"sampled":len(results),
            "counts":dict(Counter(r["status"] for r in receipts)),
            "held_reasons":dict(Counter(r["reason"] for r in receipts if r["status"]=="held")),
            "human_approved_count":0,"eligible_for_quote_or_index":False,"receipts":receipts}
    (a.new_output_directory/"pilot-receipt.json").write_text(json.dumps(report,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!="receipts"},indent=2))


if __name__=="__main__":
    main()
