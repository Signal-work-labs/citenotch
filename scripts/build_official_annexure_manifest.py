"""Build an offline identity manifest from the pinned SCI Phase II annexure."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import hashlib
import io
import json
from pathlib import Path
import re

import pypdf

from probe_official_citation_identity import SOURCE

SOURCE = SOURCE.split("#")[0]
PINNED_SHA = "70ec8d62e1d6e7cd26cab7295fc4310b9aa55c61fcda8bb5f3ff5e97f7b29030"
LIMIT = 8 * 1024 * 1024
PAGE_COUNT = 1738
LAST_ORDINAL = 28551  # final printed ordinal on PDF page 1738
NEUTRAL = re.compile(r"(?P<year>19\d\d|20\d\d) INSC (?P<serial>[1-9]\d*)\s*$")
ROW = re.compile(
    r"^\s*(?P<ordinal>[1-9]\d*)\s+.*?\s+(?P<date>\d{4}-\d{2}-\d{2})\s+"
    r"\[(?P<reporter>\d{4})\]\s*(?:(?P<supp>SUPP\.)\s+)?(?P<vol>[1-9]\d*)\s+"
    r"(?P<first>[1-9]\d*)\s+(?P<last>[1-9]\d*)\s+"
    + NEUTRAL.pattern
)
ORDINAL = re.compile(r"^\s*([1-9]\d*)\s+")


# For an explicitly formatted split SCR range, the dated/numbered row supplies only the
# last page. Its directly preceding continuation supplies year/volume/first.
SPLIT_END = re.compile(
    r"^\s*(?P<ordinal>[1-9]\d*)\s+.*?\s+(?P<date>\d{4}-\d{2}-\d{2})"
    r"[ \t]{2,}(?P<last>[1-9]\d*)[ \t]{2,}" + NEUTRAL.pattern
)
SPLIT_START = re.compile(r"\[(?P<reporter>\d{4})\][ \t]+(?:(?P<supp>SUPP\.)[ \t]+)?(?P<vol>[1-9]\d*)[ \t]+(?P<first>[1-9]\d*)[ \t]*$")
SPLIT_SUPP_START = re.compile(r"\[(?P<reporter>\d{4})\][ \t]+(?P<supp>SUPP\.)[ \t]+(?P<vol>[1-9]\d*)[ \t]*$")
SPLIT_SUPP_END = re.compile(
    r"^\s*(?P<ordinal>[1-9]\d*)\s+.*?\s+(?P<date>\d{4}-\d{2}-\d{2})"
    r"[ \t]{2,}(?P<first>[1-9]\d*)[ \t]+(?P<last>[1-9]\d*)[ \t]{2,}" + NEUTRAL.pattern
)
SUPPLEMENT = re.compile(r"\[\d{4}\]\s*SUPP\.", re.IGNORECASE)


def wrapped_metadata(lines, index, columns):
    if index == 0 or columns is None:
        return None
    date_column, scr_column, neutral_column = columns
    prior = lines[index - 1]
    if ORDINAL.match(prior) or " INSC " in prior or re.search(r"\d{4}-\d{2}-\d{2}", prior):
        return None
    end = SPLIT_END.fullmatch(lines[index])
    start = SPLIT_START.search(prior)
    range_on_end = not (end and start)
    if range_on_end:
        end = SPLIT_SUPP_END.fullmatch(lines[index])
        start = SPLIT_SUPP_START.search(prior)
    if not end or not start:
        return None
    first_group = end if range_on_end else start
    if not (abs(end.start("date") - date_column) <= 4
            and scr_column - (4 if start["supp"] else 3) <= start.start() < neutral_column
            and start.end("vol" if range_on_end else "first") < neutral_column
            and (not range_on_end or scr_column - 4 <= end.start("first") < end.start("last"))
            and scr_column <= end.start("last") < neutral_column
            and abs(end.start("year") - neutral_column) <= 4):
        return None
    supplement = start["supp"] + " " if start["supp"] else ""
    canonical = (f"{end['ordinal']} VERIFIED-COLUMNS {end['date']} [{start['reporter']}] "
                 f"{supplement}{start['vol']} {first_group['first']} {end['last']} {end['year']} INSC {end['serial']}")
    return ROW.fullmatch(canonical)


def parse_page(lines: str, page: int):
    lines = lines.splitlines()
    header = next((line for line in lines if "Date of Disposal" in line and "SCR Citation" in line
                   and "Neutral Citation" in line), None)
    columns = tuple(header.index(x) for x in ("Date of Disposal", "SCR Citation", "Neutral Citation")) if header else None
    for index, line in enumerate(lines):
        neutral = NEUTRAL.search(line)
        if not neutral:
            continue
        ord_match = ORDINAL.match(line)
        ordinal = int(ord_match[1]) if ord_match and ord_match.end() < neutral.start() else None
        record = {"pdf_page": page, "ordinal": ordinal,
                  "neutral": f"{neutral['year']} INSC {neutral['serial']}",
                  "decision_year": int(neutral["year"])}
        match = ROW.fullmatch(line)
        if not match:
            match = wrapped_metadata(lines, index, columns)
            if not match:
                prior = lines[index - 1] if index else ""
                reason = ("unsupported supplemental SCR format" if SUPPLEMENT.search(line + " " + prior)
                          else "incomplete or wrapped row")
                yield record, reason
                continue
            raw = lines[index - 1:index + 1]
            record["layout_provenance"] = {
                "lines_1_based": [index, index + 1],
                "lines_sha256": hashlib.sha256("\n".join(raw).encode("utf-8")).hexdigest(),
            }
        try:
            valid = (date.fromisoformat(match["date"]).year == record["decision_year"]
                     and 1950 <= record["decision_year"] <= 2013
                     and int(match["first"]) <= int(match["last"]))
        except ValueError:
            valid = False
        if not valid:
            yield record, "invalid date, year, or SCR page range"
            continue
        record.update(decision_date=match["date"], reporter_year=int(match["reporter"]),
                      scr_volume=int(match["vol"]), scr_first=int(match["first"]),
                      scr_last=int(match["last"]))
        if match["supp"]:
            record["scr_supplement_marker"] = match["supp"]
        yield record, None


def summarize(probed):
    counts = Counter(row["neutral"] for row, _ in probed)
    ordinal_counts = Counter(row["ordinal"] for row, _ in probed if row["ordinal"] is not None)
    complete, withheld = [], []
    for row, error in probed:
        if counts[row["neutral"]] != 1 or ordinal_counts[row["ordinal"]] > 1:
            error = "duplicate neutral citation or row ordinal"
        (complete if error is None else withheld).append(row if error is None else {**row, "reason": error})
    return complete, withheld


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pdf", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    with args.pdf.open("rb") as f:
        source = f.read(LIMIT + 1)
    if len(source) > LIMIT or hashlib.sha256(source).hexdigest() != PINNED_SHA:
        cli.error("SCI annexure digest or size mismatch")
    if pypdf.__version__ != "7.4.1":
        cli.error("Manifest v3 requires pypdf 7.4.1")
    pdf = pypdf.PdfReader(io.BytesIO(source))
    if len(pdf.pages) != PAGE_COUNT:
        cli.error("Unexpected annexure page count")
    probed = []
    page_errors = []
    # PDF pages 1-2 are the introductory circular, not the numbered register.
    for page in range(3, PAGE_COUNT + 1):
        try:
            probed.extend(parse_page(pdf.pages[page - 1].extract_text(extraction_mode="layout"), page))
        except Exception as error:
            page_errors.append({"pdf_page": page, "reason": type(error).__name__})
    complete, held = summarize(probed)
    summary = {"version": 3, "source_url": SOURCE, "source_sha256": PINNED_SHA,
               "pypdf": pypdf.__version__, "pdf_pages": PAGE_COUNT,
               "scope": "machine-extracted identity candidates only; not court completeness or quote validation",
               "complete_fields_by_year": dict(sorted(Counter(row["decision_year"] for row in complete).items())),
               "withheld_by_year": dict(sorted(Counter(row["decision_year"] for row in held).items())),
               "missing_observed_ordinals": sorted(set(range(1, LAST_ORDINAL + 1)) - {row["ordinal"] for row, _ in probed}),
               "page_errors": page_errors, "candidates": complete, "withheld": held}
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(summary, output, indent=2)
        output.write("\n")
    print(f"{len(complete)} candidates; {len(held)} withheld; {len(page_errors)} page errors")


if __name__ == "__main__":
    main()
