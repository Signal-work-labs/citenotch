"""Conservative reconciliation against the existing verifier corpus, for display only."""
from __future__ import annotations

import re

from .corpus import ARCHIVE, Corpus
from .historical_source_links import reviewed_pdf_id

# Each exact citation+date tuple was checked against the official annexure row
# and the identically dated SCR citation/title on page 1 of the SCI JUDIS PDF.
# These are not links synthesized from an archive ID or from user input.
JUDIS = {
    ("1952 INSC 13", "[1952] 1 SCR 513", "1952-03-07"): "1144",
    ("1952 INSC 36", "[1952] 1 SCR 674", "1952-05-26"): "1124",
    ("1952 INSC 63", "[1953] 1 SCR 210", "1952-12-05"): "1093",
}
LABELS = {
    "indexed": "Judgment text indexed",
    "catalog_only": "Catalog only",
    "conflict": "Citation conflict",
    "unknown": "Text coverage unconfirmed",
}
REASONS = {
    "indexed": "Exact identity matched to the existing text index. This does not verify a quote.",
    "catalog_only": "No matching citation is in the current text index.",
    "conflict": "The text index has a competing record or contradictory citation details.",
    "unknown": "The text index does not have enough matching primary details to link the text safely.",
}
SCR_KEY = re.compile(r"[0-9]{4} (?:[1-9][0-9]*(?: supp)?|supp\. [1-9][0-9]*|supp) scr [1-9][0-9]*")


def official_pdf(row: dict) -> str:
    identifier = JUDIS.get((row["neutral"], row["scr"], row["decision_date"])) or reviewed_pdf_id(row)
    return f"https://api.sci.gov.in/jonew/judis/{identifier}.pdf" if identifier else ""


def text_coverage(corpus: Corpus | None, row: dict) -> str:
    if corpus is None:
        return "unknown"
    neutral = row["neutral"].lower()
    supplement = " supp" if row["supplement"] else ""
    scr = f'{row["reporter_year"]} {row["volume"]}{supplement} scr {row["first_page"]}'
    # Including aliases when looking for a possible competing match is
    # conservative. Alias keys cannot establish a positive link by themselves.
    # A legacy supplement key cannot prove identity, but a competing record
    # under that spelling must still block a positive match.
    legacy = f'{row["reporter_year"]} supp. {row["volume"]} scr {row["first_page"]}' if supplement else ""
    candidates = {id(c): c for key in (neutral, scr, legacy) if key for c in corpus.at(key) if not c.synthetic}
    if not candidates:
        return "catalog_only"
    if len(candidates) != 1:
        return "conflict"
    case = next(iter(candidates.values()))
    if (case.year != row["decision_year"]
            or (case.decision_date and case.decision_date != row["decision_date"])
            or any(SCR_KEY.fullmatch(key) and key != scr for key in case.citations)
            or any(re.fullmatch(r"[0-9]{4} insc [1-9][0-9]*", key) and key != neutral for key in case.citations)):
        return "conflict"
    partition_matches = (type(case.archive_partition) is int
                         and any(c["partition"] == case.archive_partition for c in row["archive_copies"]))
    if case.source == ARCHIVE and (case.id != row["archive_id"]
                                  or (case.archive_partition is not None and not partition_matches)):
        return "conflict"
    pinned_archive = (case.source == ARCHIVE and partition_matches
                      and case.decision_date == row["decision_date"])
    if (case.court not in {"SC", "Supreme Court of India"}
            or neutral not in case.citations or (scr not in case.citations and not pinned_archive)):
        return "unknown"
    return "indexed" if case.has_indexed_text() else "unknown"
