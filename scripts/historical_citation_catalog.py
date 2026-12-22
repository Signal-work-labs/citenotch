"""Build and search an offline metadata-only historical citation catalog."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
from contextlib import closing

APP_ID = 0x434E4354  # CNCT, not a judgment corpus
VERSION = 1
SCOPE = "Metadata only: exact citation/date reconciliation, not text or quote verification."
NEUTRAL = re.compile(r"(19[5-9][0-9]|200[0-9]|201[0-3]) INSC ([1-9][0-9]{0,5})")
SCR = re.compile(r"\[([0-9]{4})\] (SUPP\. )?([1-9][0-9]{0,4}) SCR ([1-9][0-9]{0,5})")
HASH = re.compile(r"[0-9a-f]{64}")
CATALOG_SUFFIX = ".catalog.sqlite3"

SCHEMA = """
CREATE TABLE catalog_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE citations (
  neutral TEXT PRIMARY KEY,
  decision_date TEXT NOT NULL,
  decision_year INTEGER NOT NULL,
  reporter_year INTEGER NOT NULL, supplement TEXT NOT NULL,
  volume INTEGER NOT NULL, first_page INTEGER NOT NULL, last_page INTEGER NOT NULL,
  register_page INTEGER NOT NULL, register_ordinal INTEGER NOT NULL UNIQUE,
  archive_id TEXT NOT NULL UNIQUE, archive_copies TEXT NOT NULL,
  UNIQUE (reporter_year, supplement, volume, first_page)
) WITHOUT ROWID;
CREATE INDEX dates ON citations (decision_date, neutral);
CREATE INDEX years ON citations (decision_year, decision_date, neutral);
"""


def digest_json(path, expected, limit):
    if not HASH.fullmatch(expected):
        raise ValueError("expected exact source SHA-256 digest")
    with path.open("rb") as handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit or sha256(raw).hexdigest() != expected:
        raise ValueError("source exceeds size bound or differs from expected digest")
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate keys in source JSON")
        return result
    return json.loads(raw, object_pairs_hook=unique)


def parse_iso_date(value):
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("expected exact YYYY-MM-DD date")
    return parsed


def check_receipts(cache, manifest, join, manifest_digest):
    # Read-only replay: these are the same metadata TAR checks and identity
    # rules as the reconciliation report, not a weaker display-only import.
    from build_official_annexure_manifest import LAST_ORDINAL, PAGE_COUNT, PINNED_SHA, SOURCE
    from reconcile_official_archive import load_partitions, reconcile
    all_official = manifest["candidates"] + manifest["withheld"]
    if (manifest["version"] != 3 or manifest["source_sha256"] != PINNED_SHA
            or manifest["source_url"] != SOURCE or manifest["pdf_pages"] != PAGE_COUNT
            or manifest["page_errors"] or manifest["missing_observed_ordinals"]
            or len(all_official) != LAST_ORDINAL
            or {r["ordinal"] for r in all_official} != set(range(1, LAST_ORDINAL+1))
            or join["version"] != 1 or join["official_manifest_sha256"] != manifest_digest
            or join["official_source_sha256"] != PINNED_SHA or join["official_url"] != SOURCE):
        raise ValueError("SCI register/reconciliation receipts do not describe the pinned complete extraction")
    groups, tar_receipts, unsupported, all_claims = load_partitions(cache)
    held = defaultdict(list)
    for row in manifest["withheld"]:
        held[row["neutral"]].append(row)
    rows = reconcile(groups, manifest["candidates"], held)
    # Tuples in in-memory SCR keys are arrays in the JSON receipt.
    fresh_rows = json.loads(json.dumps(rows))
    absent = [r for r in manifest["candidates"] if r["neutral"] not in all_claims]
    if (tar_receipts != join["archive_metadata_tar_receipts"]
            or unsupported != join["unsupported_archive_members"]
            or fresh_rows != join["rows"]
            or Counter(r["status"] for r in rows) != join["status_counts"]
            or sum(r["status"] == "matched_identity" for r in rows) != join["official_matched_count"]
            or absent != join["official_without_archive_neutral_claim"]):
        raise ValueError("reconciliation receipt did not match a fresh checksummed metadata replay")
    return rows, tar_receipts


def catalog_entries(official, rows, partitions):
    by_neutral = defaultdict(list)
    by_scr = Counter()
    for r in official:
        by_neutral[r["neutral"]].append(r)
        by_scr[(r["reporter_year"], r.get("scr_supplement_marker"), r["scr_volume"], r["scr_first"])] += 1
    matches = [r for r in rows if r["status"] == "matched_identity"]
    for field in ("neutral", "archive_id"):
        if len({r[field] for r in matches}) != len(matches):
            raise ValueError("duplicate matched identity")
    for r in matches:
        neutral = r["neutral"]
        parsed = parse_iso_date(r["decision_date"])
        got = by_neutral[neutral]
        if not NEUTRAL.fullmatch(neutral) or len(got) != 1 or parsed.year != int(neutral[:4]):
            raise ValueError("identity is not unique and exact")
        target = got[0]
        scr = target["reporter_year"], target.get("scr_supplement_marker"), target["scr_volume"], target["scr_first"]
        cites = [{k: target[k] for k in ("neutral", "pdf_page", "ordinal", "decision_date")}]
        if (target["decision_year"] != parsed.year or target["decision_date"] != parsed.isoformat()
                or tuple(r["scr"]) != scr or by_scr[scr] != 1 or r["official_rows"] != cites
                or scr[1] not in (None, "SUPP.") or not 1 <= scr[3] <= target["scr_last"]
                or not re.fullmatch(r"(?:S_)?[0-9]{4}_[0-9]+_[0-9]+_[0-9]+", r["archive_id"])):
            raise ValueError("citation or official provenance mismatch")
        copies = r["archive_copies"]
        if (not copies or len(copies) != len({copy["partition"] for copy in copies})
                or any(copy["partition"] not in partitions or not HASH.fullmatch(copy["member_sha256"])
                       for copy in copies)):
            raise ValueError("archive metadata provenance missing")
        yield (neutral, parsed.isoformat(), parsed.year, scr[0], scr[1] or "", scr[2], scr[3],
               target["scr_last"], target["pdf_page"], target["ordinal"], r["archive_id"],
               json.dumps(copies, sort_keys=True, separators=(",", ":")))


def require_path(path):
    if not path.name.endswith(CATALOG_SUFFIX):
        raise ValueError(f"catalog file must end in {CATALOG_SUFFIX}")


def build(args):
    require_path(args.output)
    if args.output.exists() or args.output.is_symlink():
        raise FileExistsError("catalog output must be new")
    m = digest_json(args.manifest, args.manifest_sha256, 24 * 1024**2)
    j = digest_json(args.reconciliation, args.reconciliation_sha256, 40 * 1024**2)
    rows, receipts = check_receipts(args.cache, m, j, args.manifest_sha256)
    records = list(catalog_entries(m["candidates"], rows, {r["partition"] for r in receipts}))
    if not records:
        raise ValueError("no exact archive matches")
    archives = Counter(row["status"] for row in rows)
    years = Counter(record[2] for record in records)
    first_date = min(record[1] for record in records)
    last_date = max(record[1] for record in records)
    info = {
        "scope": SCOPE, "eligible_for_quote_or_text_verification": False,
        "catalog_entries": len(records), "first_decision_date": first_date, "last_decision_date": last_date,
        "by_decision_year": dict(sorted(years.items())),
        "official_matched": len(records), "official_parsed_not_catalogued": len(m["candidates"]) - len(records),
        "official_withheld_by_parser": len(m["withheld"]),
        "archive_not_matched": len(rows) - len(records), "archive_reconciliation_states": dict(archives),
        "unsupported_archive_members": len(j["unsupported_archive_members"]),
        "provenance": {"annexure_url": m["source_url"], "annexure_sha256": m["source_sha256"],
                       "manifest_sha256": args.manifest_sha256,
                       "reconciliation_sha256": args.reconciliation_sha256,
                       "metadata_tar_receipts": receipts},
    }
    with tempfile.TemporaryDirectory(prefix=".citation-catalog-", dir=args.output.parent) as temp:
        path = Path(temp) / "catalog.sqlite3"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.execute(f"PRAGMA user_version={VERSION}")
            db.executescript(SCHEMA)
            db.executemany("INSERT INTO citations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", records)
            db.execute("INSERT INTO catalog_meta VALUES (?,?)", ("summary", json.dumps(info, sort_keys=True)))
            if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise ValueError("catalog integrity check failed")
        os.link(path, args.output)  # Complete artifact published atomically, never overwrite.
    return {"catalog_bytes": args.output.stat().st_size, **info}


def query(db, args):
    if args.neutral:
        value = " ".join(args.neutral.upper().split())
        if not NEUTRAL.fullmatch(value):
            raise ValueError("expected exact historical neutral citation, e.g. 1952 INSC 13")
        where, params = "neutral = ?", (value,)
    elif args.scr:
        value = " ".join(args.scr.upper().split())
        match = SCR.fullmatch(value)
        if not match:
            raise ValueError("expected exact SCR citation, e.g. [1952] 1 SCR 513 or [1963] SUPP. 1 SCR 5")
        year, supplement, volume, first = match.groups()
        where, params = ("reporter_year = ? AND supplement = ? AND volume = ? AND first_page = ?",
                         (int(year), (supplement or "").strip(), int(volume), int(first)))
    elif args.date:
        value = parse_iso_date(args.date).isoformat()
        where, params = "decision_date = ?", (value,)
    elif args.year is not None:
        if not 1950 <= args.year <= 2013:
            raise ValueError("decision year outside official register coverage")
        where, params = "decision_year = ?", (args.year,)
    else:
        raise ValueError("query required")
    if not 1 <= args.limit <= 100 or not 0 <= args.offset <= 30_000:
        raise ValueError("pagination outside supported range")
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


def read_catalog(args):
    require_path(args.catalog)
    uri = args.catalog.resolve(strict=True).as_uri()
    with closing(sqlite3.connect(uri + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        if (db.execute("PRAGMA application_id").fetchone()[0] != APP_ID
                or db.execute("PRAGMA user_version").fetchone()[0] != VERSION):
            raise ValueError("not a supported citation metadata catalog")
        db.row_factory = sqlite3.Row
        if args.action == "summary":
            info = json.loads(db.execute("SELECT value FROM catalog_meta WHERE key='summary'").fetchone()[0])
            return {"catalog_bytes": args.catalog.stat().st_size, **info}
        return query(db, args)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    b = sub.add_parser("build")
    for name in ("cache", "manifest", "reconciliation", "output"):
        b.add_argument(name, type=Path)
    b.add_argument("--manifest-sha256", required=True)
    b.add_argument("--reconciliation-sha256", required=True)
    s = sub.add_parser("search")
    s.add_argument("catalog", type=Path)
    filters = s.add_mutually_exclusive_group(required=True)
    filters.add_argument("--neutral")
    filters.add_argument("--scr")
    filters.add_argument("--date")
    filters.add_argument("--year", type=int)
    s.add_argument("--limit", type=int, default=20)
    s.add_argument("--offset", type=int, default=0)
    sub.add_parser("summary").add_argument("catalog", type=Path)
    args = cli.parse_args()
    try:
        result = build(args) if args.action == "build" else read_catalog(args)
    except (ValueError, TypeError, OSError, KeyError, sqlite3.Error) as err:
        cli.exit(2, f"Historical citation catalog held: {err}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
