"""Bounded offline identity check against three manually reviewed SCI rows."""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
import re

SOURCE = ("https://cdnbbsr.s3waas.gov.in/s3ec0490f1f4972d133619a60c30f3559e"
          "/documents/notices-circulars/27092023_103142.pdf#page=15")
# Neutral citation, canonical SCR first-page citation, date, annexure row number.
ROWS = (
    ("1953 INSC 16", "[1953] 1 SCR 1144", "1953-02-27", 204),
    ("1953 INSC 17", "[1953] 1 SCR 1159", "1953-02-27", 205),
    ("1953 INSC 18", "[1953] 1 SCR 1009", "1953-02-27", 206),
)


REVIEWED_ROWS_SHA256 = hashlib.sha256(json.dumps(ROWS, separators=(",", ":")).encode("ascii")).hexdigest()


def assess(neutral: str, scr: str, decision_date: str) -> dict:
    if not re.fullmatch(r"\d{4} INSC [1-9]\d*", neutral):
        raise ValueError("Expected canonical INSC citation.")
    if not re.fullmatch(r"\[\d{4}\] [1-9]\d* SCR [1-9]\d*", scr):
        raise ValueError("Expected canonical SCR first-page citation.")
    if date.fromisoformat(decision_date).isoformat() != decision_date:
        raise ValueError("Expected ISO decision date.")
    hits = [row for row in ROWS if neutral == row[0] or scr == row[1]]
    status = "absent_from_sample"
    if hits:
        status = "matched" if len(hits) == 1 and hits[0][:3] == (neutral, scr, decision_date) else "conflicting"
    return {"status": status, "source": SOURCE, "official_row_numbers": [row[3] for row in hits],
            "reviewed_rows_sha256": REVIEWED_ROWS_SHA256,
            "scope": "three reviewed annexure rows; not a text verification or admission decision"}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("neutral")
    p.add_argument("scr")
    p.add_argument("decision_date")
    args = p.parse_args()
    try:
        result = assess(args.neutral, args.scr, args.decision_date)
    except ValueError as exc:
        p.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
