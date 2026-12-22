"""Read the separate metadata-only catalog without loading judgment text."""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import date
from pathlib import Path
from types import SimpleNamespace


APP_ID = 0x434E4354  # CNCT, not a judgment corpus
VERSION = 1
SCOPE = "Metadata only: exact citation/date reconciliation, not text or quote verification."
NEUTRAL = re.compile(r"(19[5-9][0-9]|200[0-9]|201[0-3]) INSC ([1-9][0-9]{0,5})")
SCR = re.compile(r"\[([0-9]{4})\] (SUPP\. )?([1-9][0-9]{0,4}) SCR ([1-9][0-9]{0,5})")
CATALOG_SUFFIX = ".catalog.sqlite3"


class QueryInput(ValueError):
    """Search syntax or pagination is invalid, not a catalog failure."""

def parse_iso_date(value):
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("expected exact YYYY-MM-DD date")
    return parsed


def require_path(path):
    if not path.name.endswith(CATALOG_SUFFIX):
        raise ValueError(f"catalog file must end in {CATALOG_SUFFIX}")


def query(db, args):
    if args.neutral:
        value = " ".join(args.neutral.upper().split())
        if not NEUTRAL.fullmatch(value):
            raise QueryInput("expected exact historical neutral citation, e.g. 1952 INSC 13")
        where, params = "neutral = ?", (value,)
    elif args.scr:
        value = " ".join(args.scr.upper().split())
        match = SCR.fullmatch(value)
        if not match:
            raise QueryInput("expected exact SCR citation, e.g. [1952] 1 SCR 513 or [1963] SUPP. 1 SCR 5")
        year, supplement, volume, first = match.groups()
        where, params = ("reporter_year = ? AND supplement = ? AND volume = ? AND first_page = ?",
                         (int(year), (supplement or "").strip(), int(volume), int(first)))
    elif args.date:
        try:
            value = parse_iso_date(args.date).isoformat()
        except ValueError as exc:
            raise QueryInput("expected a valid YYYY-MM-DD decision date") from exc
        where, params = "decision_date = ?", (value,)
    elif args.year is not None:
        if not 1950 <= args.year <= 2013:
            raise QueryInput("decision year outside official register coverage")
        where, params = "decision_year = ?", (args.year,)
    else:
        raise QueryInput("query required")
    if not 1 <= args.limit <= 100 or not 0 <= args.offset <= 30_000:
        raise QueryInput("pagination outside supported range")
    matching = db.execute(f"SELECT count(*) FROM citations WHERE {where}", params).fetchone()[0]
    rows = []
    for r in db.execute(f"SELECT * FROM citations WHERE {where} ORDER BY decision_date,neutral LIMIT ? OFFSET ?",
                        (*params, args.limit, args.offset)):
        row = dict(r)
        row["archive_copies"] = json.loads(row["archive_copies"])
        row["scr"] = f"[{row['reporter_year']}] " + (
            f"{row['supplement']} " if row["supplement"] else "") + f"{row['volume']} SCR {row['first_page']}"
        rows.append(row)
    return {"scope": SCOPE, "eligible_for_quote_or_text_verification": False,
            "matching": matching, "offset": args.offset, "rows": rows}


@contextmanager
def open_catalog(path: Path):
    require_path(path)
    candidate = path.resolve(strict=True)
    if not candidate.is_file():
        raise ValueError("catalog must be a regular file")
    uri = candidate.as_uri()
    with closing(sqlite3.connect(uri + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        if (db.execute("PRAGMA application_id").fetchone()[0] != APP_ID
                or db.execute("PRAGMA user_version").fetchone()[0] != VERSION):
            raise ValueError("not a supported citation metadata catalog")
        db.row_factory = sqlite3.Row
        yield db


def catalog_summary(db):
    info = json.loads(db.execute("SELECT value FROM catalog_meta WHERE key='summary'").fetchone()[0])
    if (not isinstance(info, dict) or type(info.get("catalog_entries")) is not int or not 1 <= info["catalog_entries"] <= 30_000
            or parse_iso_date(info["first_decision_date"]) > parse_iso_date(info["last_decision_date"])):
        raise ValueError("invalid catalog summary")
    return info


def lookup(db, kind: str, value: str, *, limit: int, offset: int) -> dict:
    if kind not in ("neutral", "scr", "date", "year"):
        raise QueryInput("unknown citation search type")
    if kind == "year" and not re.fullmatch(r"[0-9]{4}", value):
        raise QueryInput("enter the four-digit decision year")
    args = SimpleNamespace(neutral=None, scr=None, date=None, year=None, limit=limit, offset=offset)
    setattr(args, kind, int(value) if kind == "year" else value)
    return query(db, args)


def read_catalog(args):
    with open_catalog(args.catalog) as db:
        if args.action == "summary":
            return {"catalog_bytes": args.catalog.stat().st_size, **catalog_summary(db)}
        return query(db, args)
