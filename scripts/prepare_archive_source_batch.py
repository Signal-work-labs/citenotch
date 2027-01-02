"""Build a private, bounded source-review worklist, never an admission receipt."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import re
import sqlite3
import stat
import tempfile
from urllib.parse import urlencode

import pypdf

from build_official_annexure_manifest import PINNED_SHA, PAGE_COUNT, LAST_ORDINAL, SOURCE, parse_page
from claimcheck.corpus import Corpus, OFFICIAL_SEARCH
from claimcheck.historical_catalog import NEUTRAL, open_catalog, lookup
from claimcheck.historical_coverage import text_coverage, official_pdf
from claimcheck.historical_web import ROUTE

MAX_AUDITS = 32
MAX_PER_AUDIT = 64
MAX_AUDIT_BYTES = 1024**2
MAX_JOIN_BYTES = 48 * 1024**2
MAX_CATALOG_BYTES = 16 * 1024**2
MAX_CORPUS_BYTES = 4 * 1024**3
MAX_REGISTER_BYTES = 8 * 1024**2
MAX_SELECTED = 24
MAX_REGISTER_PAGE_CHARS = 100_000
SHA = re.compile(r"[0-9a-f]{64}")
JOIN_ID = re.compile(r"(?:S_)?[0-9]{4}_[0-9]+_[0-9]+_[0-9]+")
ARCHIVE_ID = re.compile(r"(S_)?([0-9]{4})_([1-9][0-9]{0,4})_([1-9][0-9]{0,5})_([1-9][0-9]{0,5})")


class Refused(ValueError):
    """Invalid or inconsistent pinned input; do not publish a worklist."""


def require(condition, message):
    if not condition:
        raise Refused(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def is_sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def integer(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def unique_object(pairs):
    out = {}
    for k, v in pairs:
        require(k not in out, "duplicate JSON key")
        out[k] = v
    return out


def pinned_bytes(path, expected, limit):
    require(is_sha(expected), "expected a separately pinned SHA-256")
    require(not path.is_symlink() and stat.S_ISREG(path.stat().st_mode), "expected regular input")
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    require(len(raw) <= limit and digest(raw) == expected, "input digest or size differs")
    return raw


def pinned_snapshot(path, expected, limit):
    """Hash a closed immutable database snapshot without loading it into RAM."""
    require(is_sha(expected), "expected a separately pinned snapshot SHA-256")
    require(not path.is_symlink() and stat.S_ISREG(path.stat().st_mode), "expected regular snapshot")
    require(not Path(str(path) + "-wal").exists() and not Path(str(path) + "-journal").exists(),
            "use a closed SQLite snapshot without sidecars")
    with path.open("rb") as f:
        before = os.fstat(f.fileno())
        require(0 < before.st_size <= limit, "snapshot size outside bound")
        h = hashlib.sha256()
        total = 0
        while (block := f.read(1024**2)):
            total += len(block)
            require(total <= limit, "snapshot grew beyond byte limit")
            h.update(block)
        after = os.fstat(f.fileno())
    require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) ==
            (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
            and total == before.st_size and h.hexdigest() == expected,
            "snapshot changed or digest differs")
    return before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns


def ensure_unchanged(path, identity):
    s = path.stat()
    require((s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns) == identity
            and not Path(str(path) + "-wal").exists() and not Path(str(path) + "-journal").exists(),
            "snapshot changed during review batch")


def load_json(raw):
    data = json.loads(raw, object_pairs_hook=unique_object)
    require(isinstance(data, dict), "expected JSON object")
    return data


def load_join(raw):
    obj = load_json(raw)
    rows = obj.get("rows")
    require(obj.get("version") == 1 and obj.get("official_source_sha256") == PINNED_SHA
            and obj.get("official_url") == SOURCE and isinstance(rows, list)
            and 0 < len(rows) <= 100_000, "invalid pinned register join")
    by_id, by_neutral, by_scr = {}, Counter(), Counter()
    for row in rows:
        ident = row["archive_id"]
        require(isinstance(ident, str) and JOIN_ID.fullmatch(ident) and ident not in by_id,
                "invalid or duplicate join identity")
        by_id[ident] = row
        if row.get("status") == "matched_identity":
            neutral, scr = row["neutral"], row["scr"]
            require(isinstance(neutral, str) and NEUTRAL.fullmatch(neutral)
                    and isinstance(scr, list) and len(scr) == 4
                    and integer(scr[0], 1950, 2026) and scr[1] in (None, "SUPP.")
                    and integer(scr[2], 1, 99999) and integer(scr[3], 1, 999999),
                    "invalid matched join fields")
            by_neutral[neutral] += 1
            by_scr[tuple(scr)] += 1
    return by_id, by_neutral, by_scr


def read_audits(audits, join_sha):
    require(1 <= len(audits) <= MAX_AUDITS, "select one to 32 pinned audit batches")
    supplied, records, batch_members, manifest_by_partition, ranges = set(), {}, set(), {}, {}
    held_ids = set()
    excluded = Counter()
    for item, pin in audits:
        require(pin not in supplied, "duplicate audit digest")
        supplied.add(pin)
        audit = load_json(pinned_bytes(item, pin, MAX_AUDIT_BYTES))
        batch, rows = audit["batch"], audit["records"]
        partition, manifest = audit["partition"], audit["manifest_set_sha256"]
        require(audit.get("version") == 1 and audit.get("join_sha256") == join_sha
                and integer(audit.get("source_verified_count"), 0, 0)
                and audit.get("eligible_for_quote_or_index") is False
                and audit.get("acquisition_complete") is True
                and audit.get("acquired_pair_partitions") == list(range(1952, 2027))
                and integer(partition, 1952, 2026) and is_sha(manifest)
                and isinstance(rows, list) and 1 <= len(rows) <= MAX_PER_AUDIT
                and integer(batch["offset"], 0, 100_000)
                and integer(batch["total_members"], 1, 100_000)
                and integer(batch["processed"], len(rows), len(rows))
                and batch["offset"] + len(rows) <= batch["total_members"]
                and batch["next_offset"] == (batch["offset"] + len(rows)
                    if batch["offset"] + len(rows) < batch["total_members"] else None),
                "invalid audit batch, scope or source-eligibility claim")
        require(audit.get("status_counts") == dict(Counter(r["status"] for r in rows)),
                "audit status counts disagree")
        old = manifest_by_partition.setdefault(partition, manifest)
        require(old == manifest, "mixed manifest versions for partition")
        total, used = ranges.setdefault(partition, (batch["total_members"], set()))
        offsets = set(range(batch["offset"], batch["offset"] + len(rows)))
        require(total == batch["total_members"] and not used.intersection(offsets), "overlapping audit ranges")
        used.update(offsets)
        for record in rows:
            require(record.get("source_verified") is False
                    and record.get("eligible_for_quote_or_index") is False
                    and record.get("human_source_review") == "not_performed"
                    and record["status"] in ("raw_review_candidate", "held_for_review")
                    and isinstance(record["flags"], list)
                    and isinstance(record["member"], str)
                    and 0 < len(record["member"]) <= 1024
                    and not PurePosixPath(record["member"]).is_absolute()
                    and ".." not in PurePosixPath(record["member"]).parts
                    and (partition,record["member"]) not in batch_members,
                    "unexpected source-review claim or duplicate member")
            batch_members.add((partition, record["member"]))
            if record["status"] != "raw_review_candidate":
                if isinstance(record.get("archive_id"), str):
                    held_ids.add(record["archive_id"])
                excluded["already_held"] += 1
                continue
            ident = record["archive_id"]
            match = ARCHIVE_ID.fullmatch(ident) if isinstance(ident, str) else None
            quality = record["quality_hints"]
            require(match and not record["flags"] and record["metadata_identity"] == "matched_identity"
                    and is_sha(record["source_pdf_sha256"]) and is_sha(record["artifact_json_sha256"])
                    and integer(quality["physical_pages"], 1, 40) and integer(quality["empty_pages"],0,0)
                    and integer(quality["replacement_or_nul_characters"],0,0)
                    and quality["possible_reporter_folio"] is False
                    and Path(record["member"]).name == ident + "_EN.pdf",
                    "raw candidate contradicts mechanical receipt")
            prefix, reporter, volume, first, last = match.groups()
            expected_range = {"reporter_year": int(reporter), "supplement": "SUPP." if prefix else None,
                              "volume": int(volume), "first_page": int(first), "last_page": int(last)}
            require(int(first) <= int(last) and record["archive_reporter_range"] == expected_range,
                    "candidate audit reporter range differs from archive ID")
            # A second copy must agree; one candidate per logical archive identity.
            claim = (record["source_pdf_sha256"], record["artifact_json_sha256"], quality["physical_pages"])
            if ident in records:
                require(records[ident]["claim"] == claim, "candidate copies disagree")
                records[ident]["audit_sources"].append({"partition": partition, "audit_sha256": pin})
                excluded["duplicate_agreeing_candidate"] += 1
            else:
                records[ident] = {"claim": claim, "audit_sources": [{"partition": partition, "audit_sha256": pin}]}
    for ident in held_ids.intersection(records):
        del records[ident]
        excluded["candidate_has_held_copy"] += 1
    return records, excluded


def exact_catalog_row(catalog, joined, ident):
    neutral, scr, decision, rows = joined["neutral"], joined["scr"], joined["decision_date"], joined["official_rows"]
    found = lookup(catalog, "neutral", neutral, limit=2, offset=0)
    require(len(rows) == 1 and found["matching"] == 1 and len(found["rows"]) == 1, "nonunique catalog/register identity")
    row, official = found["rows"][0], rows[0]
    # Archive ID's last folio was not part of the original join; compare it independently here.
    match = ARCHIVE_ID.fullmatch(ident)
    supplement, year, volume, first, last = match.groups()
    expected_scr = [int(year), "SUPP." if supplement else None, int(volume), int(first)]
    require(date.fromisoformat(decision).isoformat() == decision
            and decision[:4] == neutral[:4] and scr == expected_scr
            and row["neutral"] == official["neutral"] == neutral
            and row["decision_date"] == official["decision_date"] == decision
            and row["decision_year"] == int(neutral[:4])
            and [row["reporter_year"], row["supplement"] or None, row["volume"], row["first_page"]] == scr
            and row["last_page"] == int(last) >= int(first)
            and row["archive_id"] == ident
            and row["register_page"] == official["pdf_page"]
            and integer(row["register_page"], 3, PAGE_COUNT)
            and row["register_ordinal"] == official["ordinal"]
            and integer(row["register_ordinal"], 1, LAST_ORDINAL),
            "catalog, official locator or archive range differs")
    parts = sorted(r["partition"] for r in joined["archive_copies"])
    row_parts = sorted(r["partition"] for r in row["archive_copies"])
    require(parts == row_parts and parts and len(parts) == len(set(parts)), "catalog archive partitions differ")
    return row


def verify_register(row, parsed):
    """Re-read the exact official physical page, not a cached summary of the join."""
    relevant = [(candidate,error) for candidate,error in parsed
                if candidate["neutral"] == row["neutral"] or candidate["ordinal"] == row["register_ordinal"]]
    require(len(relevant) == 1 and relevant[0][1] is None, "official register row ambiguous or incomplete")
    candidate = relevant[0][0]
    require(candidate["pdf_page"] == row["register_page"] and candidate["ordinal"] == row["register_ordinal"]
            and candidate["neutral"] == row["neutral"] and candidate["decision_date"] == row["decision_date"]
            and candidate["reporter_year"] == row["reporter_year"]
            and (candidate.get("scr_supplement_marker") or "") == row["supplement"]
            and candidate["scr_volume"] == row["volume"] and candidate["scr_first"] == row["first_page"]
            and candidate["scr_last"] == row["last_page"],
            "official register identity or folio differs")
    # Only identity metadata and its digest, not source wording, leave the parser.
    return digest(json.dumps(candidate, sort_keys=True, separators=(",", ":")).encode())


def build_candidates(records, counts, join, catalog, corpus, reader, limit):
    by_id, neutrals, scrs = join
    # Prefer the smallest raw extraction workload; this is not legal importance or likelihood of correctness.
    ordered = sorted(records, key=lambda ident: (records[ident]["claim"][2], ident))
    checked = []
    page_cache = {}
    for ident in ordered:
        if len(checked) >= limit:
            counts["not_selected_batch_limit"] += 1
            continue
        item = records[ident]
        joined = by_id.get(ident)
        if not joined or joined.get("status") != "matched_identity":
            counts["missing_exact_join"] += 1
            continue
        if neutrals[joined["neutral"]] != 1 or scrs[tuple(joined["scr"])] != 1:
            counts["ambiguous_join"] += 1
            continue
        try:
            row = exact_catalog_row(catalog, joined, ident)
            parts = {x["partition"] for x in row["archive_copies"]}
            require(all(s["partition"] in parts for s in item["audit_sources"]), "audit partition differs from join")
        except (KeyError, Refused, ValueError, TypeError):
            counts["catalog_identity_held"] += 1
            continue
        coverage = text_coverage(corpus, row)
        if coverage != "catalog_only":
            counts["corpus_" + coverage] += 1
            continue
        # Bound distinct register page parsing, including unsuccessful candidates.
        page = row["register_page"]
        if page not in page_cache:
            if len(page_cache) >= limit:
                counts["register_page_budget"] += 1
                continue
            try:
                raw = reader.pages[page-1].extract_text(extraction_mode="layout")
                require(isinstance(raw, str) and 0 < len(raw) <= MAX_REGISTER_PAGE_CHARS, "register page exceeds bound")
                page_cache[page] = (digest(raw.encode()), list(parse_page(raw, page)))
            except (ValueError, TypeError, pypdf.errors.PyPdfError):
                page_cache[page] = None
        if page_cache[page] is None:
            counts["official_register_held"] += 1
            continue
        page_sha, parsed = page_cache[page]
        try:
            row_sha = verify_register(row, parsed)
        except (KeyError, TypeError, ValueError):
            counts["official_register_held"] += 1
            continue
        pdf_sha, artifact_sha, pages = item["claim"]
        checked.append({
            "archive_id": ident, "neutral": row["neutral"], "scr": row["scr"],
            "decision_date": row["decision_date"], "last_reporter_page": row["last_page"],
            "archive_physical_pages": pages, "source_pdf_sha256": pdf_sha,
            "artifact_json_sha256": artifact_sha,
            "audit_sources": sorted(item["audit_sources"], key=lambda a: a["partition"]),
            "official_register_page": page, "official_register_row": row["register_ordinal"],
            "official_register_page_layout_sha256": page_sha, "official_register_row_sha256": row_sha,
            "official_register_url": f"{SOURCE}#page={page}",
            "catalog_locator": ROUTE + "?" + urlencode({"kind": "neutral", "q": row["neutral"]}),
            "official_search_url": OFFICIAL_SEARCH,
            "exact_official_judgment_url": official_pdf(row) or None,
            "corpus_coverage_at_snapshot": "catalog_only",
            "status": "held_for_original_judgment_review",
            "human_source_review": "not_performed", "source_verified": False,
            "eligible_for_quote_or_index": False,
        })
    return checked


def prepare(join_path, join_sha, catalog_path, catalog_sha, corpus_path, corpus_sha, register_path, audits, limit):
    require(integer(limit, 1, MAX_SELECTED), "batch limit outside 1–24")
    join = load_join(pinned_bytes(join_path, join_sha, MAX_JOIN_BYTES))
    records, counts = read_audits(audits, join_sha)
    cat_id = pinned_snapshot(catalog_path, catalog_sha, MAX_CATALOG_BYTES)
    corpus_id = pinned_snapshot(corpus_path, corpus_sha, MAX_CORPUS_BYTES)
    require(cat_id[:2] != corpus_id[:2], "catalog and corpus must be separate snapshots")
    require(pypdf.__version__ == "7.4.2", "use the pinned pypdf 7.4.2 environment")
    reader = pypdf.PdfReader(BytesIO(pinned_bytes(register_path, PINNED_SHA, MAX_REGISTER_BYTES)), strict=True)
    require(not reader.is_encrypted and len(reader.pages) == PAGE_COUNT, "register page count differs")
    with open_catalog(catalog_path) as catalog:
        corpus = Corpus.from_db(corpus_path)
        try:
            candidates = build_candidates(records, counts, join, catalog, corpus, reader, limit)
        finally:
            if corpus._db is not None:
                corpus._db.close()
    ensure_unchanged(catalog_path,cat_id)
    ensure_unchanged(corpus_path,corpus_id)
    return {
        "version": 1, "scope": "private identity and review worklist only; not corpus admission or quote evidence",
        "join_sha256": join_sha, "catalog_sha256": catalog_sha, "corpus_sha256": corpus_sha,
        "official_register_sha256": PINNED_SHA, "pypdf": pypdf.__version__,
        "audit_sha256": sorted(pin for _,pin in audits), "selection_order": "fewest archive pages, then archive ID",
        "candidate_count": len(records), "selected_count": len(candidates), "excluded_counts": dict(counts),
        "review_checklist": [
            "Open the exact official register row; independently confirm docket, case title, date and both reporter folios.",
            "Find the original official judgment via the official search; an absent URL is not an absent judgment. Never infer a PDF identifier.",
            "Pin the exact downloaded PDF and confirm edition/rights, identity, original physical page sequence and full body boundaries.",
            "Two genuinely independent reviewers must inspect original rendered pages, including numbers, punctuation, quotations and layout.",
            "Hold discrepancies. Consider separate explicit admission proposal only after adjudication and coverage/quotation-regression checks.",
        ],
        "candidates": candidates, "source_verified_count": 0, "eligible_for_quote_or_index": False,
    }


def write_new(path, output):
    require(path.suffix == ".json" and not path.exists() and not path.is_symlink(), "output must be a new JSON file")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            json.dump(output, f, indent=2, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
            os.link(temp, path)
        finally:
            temp.unlink()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    for name in ("join", "catalog", "corpus"):
        p.add_argument("--" + name, type=Path, required=True)
        p.add_argument("--" + name + "-sha256", required=True)
    p.add_argument("--register", type=Path, required=True)
    p.add_argument("--audit", action="append", nargs=2, metavar=("PATH","SHA256"), required=True)
    p.add_argument("--limit", type=int, default=12)
    a = p.parse_args()
    try:
        report = prepare(a.join,a.join_sha256,a.catalog,a.catalog_sha256,a.corpus,a.corpus_sha256,
                         a.register,[(Path(path),pin) for path,pin in a.audit],a.limit)
        write_new(a.output,report)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, pypdf.errors.PyPdfError):
        p.error("pinned input or identity validation failed; no worklist published")
    print(json.dumps({"selected_count": report["selected_count"], "excluded_counts": report["excluded_counts"],
                      "source_verified_count": 0}, sort_keys=True))


if __name__ == "__main__":
    main()
