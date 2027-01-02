"""Three independently cross-checked public source identities, not quote evidence.

These fixed metadata locators are distinct from any judgment-text corpus.
See docs/judis-source-review-packet.md for exact source review scope.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReviewedJUDIS:
    neutral: str
    scr: str
    decision_date: str
    archive_id: str
    register_page: int
    register_ordinal: int
    last_page: int
    jid: str
    docket: str
    register_title: str

    def matches(self, row: dict) -> bool:
        return all(row.get(key) == getattr(self, key) for key in (
            "neutral", "scr", "decision_date", "archive_id",
            "register_page", "register_ordinal", "last_page",
        ))


# Docket, cause title, date and both SCR folios were checked against the
# pinned SCI Phase II annexure and the printed SCR and official JUDIS pages.
# INSC 483 has a spelling difference between editions and a page-2 text
# ordering ambiguity; the link is identity-only and no wording is admitted.
REVIEWED = (
    ReviewedJUDIS("2007 INSC 29", "[2007] 1 SCR 774", "2007-01-11",
                  "2007_1_774_783", 1320, 21218, 783, "31199",
                  "CRIMINAL APPEAL/45/2007", "RATHNASHALVAN Vs STATE OF KARNATAKA"),
    ReviewedJUDIS("2007 INSC 483", "[2007] 5 SCR 832", "2007-04-27",
                  "2007_5_832_849", 1346, 21672, 849, "28922",
                  "CRIMINAL APPEAL/1344/2005", "RAMAPPA HALAPA PUJAR AND ORS. Vs STATE OF KARNATAKA"),
    ReviewedJUDIS("2007 INSC 632", "[2007] 7 SCR 275", "2007-05-18",
                  "2007_7_275_280", 1355, 21821, 280, "29082",
                  "CRIMINAL APPEAL/766/2007", "MANJAPPA Vs STATE OF KARNATAKA"),
)
BY_NEUTRAL = {record.neutral: record for record in REVIEWED}


def reviewed_pdf_id(row: dict) -> str:
    record = BY_NEUTRAL.get(row.get("neutral"))
    return record.jid if record and record.matches(row) else ""
