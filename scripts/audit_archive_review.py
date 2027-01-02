"""Audit checksummed archive inventories and extracted review receipts, never admit text.

Reads no TAR or PDF bytes and never touches an index. The pinned register join
and acquisition receipts are provenance evidence, not independent source review.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
import zlib

from build_official_annexure_manifest import PINNED_SHA
from ingest_historical_scr import historical_body
from ingest_insc import MIN_WORDS, _START, has_scr_running_folio

SHA = re.compile(r"[0-9a-f]{64}\Z")
ID = re.compile(r"(S_)?([0-9]{4})_([0-9]+)_([0-9]+)_([0-9]+)\Z")
NEUTRAL = re.compile(r"([0-9]{4}) INSC [1-9][0-9]*\Z")
PART = re.compile(r"(?:19[5-9][0-9]|20[0-2][0-9])/(?:english|metadata)\Z")
FIRST, LAST = 1952, 2026
HOST = "https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/"
MAX_JOIN = 48 * 1024**2
MAX_MANIFEST = 16 * 1024**2
MAX_MANIFEST_TOTAL = 128 * 1024**2
MAX_ARTIFACT = 8 * 1024**2
MAX_PDF = 8 * 1024**2
MAX_TEXT = 1_000_000
MAX_PAGES = 40
MAX_BATCH = 64
EXTRACTION_REASONS = {
    "unrecognized archive ID": "unrecognized_archive_id",
    "PDF exceeds current 8 MiB review limit": "oversized_pdf",
    "oversize/invalid PDF": "oversize_or_invalid_pdf",
    "encrypted or page count outside 1–40": "encrypted_or_page_limit",
    "extracted text exceeds bounded review limit": "text_limit",
    "no machine-readable text; OCR/manual review required": "no_machine_readable_text",
    "bounded PDF extraction error": "pdf_extraction_error",
    "bounded per-document timeout": "pdf_timeout",
    "isolated PDF extraction process failed": "extraction_process_failed",
}


class InvalidReceipt(ValueError):
    """A structural or manifest-level inconsistency; no audit output is written."""


def require(condition, message):
    if not condition:
        raise InvalidReceipt(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical_digest(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def is_hash(value):
    return isinstance(value, str) and bool(SHA.fullmatch(value))


def integer(value, lo=0, hi=10**9):
    return type(value) is int and lo <= value <= hi


def unique_object(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, "duplicate JSON object key")
        out[key] = value
    return out


def decode(raw):
    value = json.loads(raw, object_pairs_hook=unique_object)
    require(isinstance(value, dict), "expected JSON object")
    return value


def bounded_file(root, name, limit):
    """Only fixed paths under the archive root; do not follow symlink components."""
    rel = PurePosixPath(name)
    require(not rel.is_absolute() and ".." not in rel.parts, "unsafe input path")
    path = root
    for part in rel.parts:
        path = path / part
        require(not path.is_symlink(), "symlink in archive input")
    require(stat.S_ISREG(path.stat().st_mode), "expected regular input file")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, "input exceeds byte limit")
    return data


class ManifestReader:
    def __init__(self, root):
        self.root = root
        self.files = {}
        self.total = 0

    def read(self, name, limit=MAX_MANIFEST, pin=None):
        raw = bounded_file(self.root, name, min(limit, MAX_MANIFEST_TOTAL - self.total))
        self.total += len(raw)
        h = digest(raw)
        require(pin is None or h == pin, "pinned join SHA-256 mismatch")
        self.files[name] = h
        return decode(raw)


def canonical_id(member, kind):
    suffix = "_EN.pdf" if kind == "english" else ".json"
    name = PurePosixPath(member).name
    return name[:-len(suffix)] if name.endswith(suffix) and ID.fullmatch(name[:-len(suffix)]) else None


def member_tuple(row, id_field="id"):
    return row["member"], row[id_field], row["bytes"], row["sha256"]


def load_inventory(reader, year, kind):
    receipt = reader.read(f"bulk/{year}/{kind}.tar.receipt.json", 16 * 1024)
    inv = reader.read(f"inventory/{year}-{kind}.json")
    url = HOST + (
        f"data/tar/year={year}/english/english.tar" if kind == "english"
        else f"metadata/tar/year={year}/metadata.tar"
    )
    require(receipt["url"] == url and is_hash(receipt["sha256"])
            and integer(receipt["size"], 1, 1024**3)
            and integer(receipt["members"], 1, 100_000), "invalid acquisition receipt")
    members = inv["members"]
    require(isinstance(members, list) and inv["tar_sha256"] == receipt["sha256"]
            and type(inv["regular_members"]) is int
            and len(members) == inv["regular_members"] == receipt["members"],
            "TAR inventory disagrees with acquisition receipt")
    names = Counter()
    for row in members:
        name, ident, size, h = member_tuple(row)
        require(isinstance(name, str) and 0 < len(name) <= 1024
                and not PurePosixPath(name).is_absolute() and ".." not in PurePosixPath(name).parts
                and ident == canonical_id(name, kind) and integer(size, 0, receipt["size"])
                and is_hash(h), "invalid inventory member identity or provenance")
        names[name] += 1
    require(type(inv["unexpected_ids"]) is int
            and inv["unexpected_ids"] == sum(row["id"] is None for row in members)
            and type(inv["duplicate_member_names"]) is int
            and inv["duplicate_member_names"] == sum(n - 1 for n in names.values()),
            "inventory anomaly counts disagree with its members")
    return receipt, inv


def load_sources(reader, join_sha, year):
    require(is_hash(join_sha), "missing or invalid join digest")
    join = reader.read("archive-register-join-v1.json", MAX_JOIN, join_sha)
    require(join["version"] == 1 and join["official_source_sha256"] == PINNED_SHA,
            "expected version 1 join to the pinned SCI Phase II annexure")
    by_id, neutral_claims, reporter_claims = {}, defaultdict(set), defaultdict(set)
    for row in join["rows"]:
        ident = row["archive_id"]
        require(isinstance(ident, str) and ID.fullmatch(ident) and ident not in by_id,
                "invalid or duplicate archive ID in join")
        by_id[ident] = row
        if row["status"] == "matched_identity":
            require(isinstance(row.get("neutral"), str) and isinstance(row.get("scr"), list)
                    and len(row["scr"]) == 4, "invalid matched identity fields")
            neutral_claims[row["neutral"]].add(ident)
            reporter_claims[tuple(row["scr"])].add(ident)
    join_receipts = {}
    for r in join["archive_metadata_tar_receipts"]:
        y = r["partition"]
        require(integer(y, FIRST, LAST) and y not in join_receipts and is_hash(r["sha256"])
                and integer(r["members"], 1, 100_000), "invalid metadata TAR reference in join")
        join_receipts[y] = r
    progress = reader.read("progress.json", 128 * 1024)
    completed = progress["completed"]
    require(progress["version"] == 1 and progress["status"] in {"running", "held", "complete"}
            and isinstance(completed, list)
            and all(isinstance(k, str) and PART.fullmatch(k) and FIRST <= int(k[:4]) <= LAST for k in completed)
            and integer(progress["verified_files"], 0, 150)
            and integer(progress["partitions"], 0, 75)
            and len(set(completed)) == progress["verified_files"] == len(completed)
            and isinstance(progress["failed"], dict)
            and not set(completed) & set(progress["failed"]),
            "acquisition progress is inconsistent")
    pairs = [y for y in range(FIRST, LAST + 1)
             if {f"{y}/english", f"{y}/metadata"}.issubset(completed)]
    require(year in pairs and progress["partitions"] == len(pairs),
            "selected partition not fully acquired or pair count inconsistent")
    if progress["status"] == "complete":
        require(len(pairs) == LAST - FIRST + 1 and len(completed) == progress["expected_files"] == 150
                and not progress["failed"],
                "complete acquisition does not account for all 150 TARs")
    pdfs, metadata = defaultdict(list), defaultdict(list)
    selected = None
    size_sum = 0
    for y in pairs:
        en_receipt, english = load_inventory(reader, y, "english")
        md_receipt, md = load_inventory(reader, y, "metadata")
        j = join_receipts.get(y)
        require(j is not None and j["sha256"] == md_receipt["sha256"]
                and j["members"] == md_receipt["members"], "metadata TAR differs from pinned join")
        size_sum += en_receipt["size"] + md_receipt["size"]
        ids = [{r["id"] for r in group["members"] if r["id"]} for group in (english, md)]
        paired = reader.read(f"inventory/{y}-paired.json")
        expected = {"partition": y, "pdf_count": len(ids[0]), "metadata_count": len(ids[1]),
                    "paired_ids": sorted(ids[0] & ids[1]), "pdf_only": sorted(ids[0] - ids[1]),
                    "metadata_only": sorted(ids[1] - ids[0]), "status": "source_inventory_only"}
        require(paired == expected, "pair inventory differs from recomputed member ID sets")
        for index, group in ((pdfs, english), (metadata, md)):
            for row in group["members"]:
                if row["id"]:
                    index[row["id"]].append((y, row["sha256"]))
        if y == year:
            selected = english, paired, len(md["members"])
    if progress["status"] == "complete":
        require(size_sum == progress["verified_bytes"] == progress["expected_bytes"],
                "acquired byte count differs from receipts")
    return (by_id, neutral_claims, reporter_claims, pdfs, metadata, selected, pairs,
            progress["status"] == "complete")


def load_report(reader, year, english):
    report = reader.read(f"review-only/partitions/{year}.json")
    require(report["version"] == 1 and report["partition"] == year
            and report["source_tar_sha256"] == english["tar_sha256"]
            and type(report["source_verified_count"]) is int and report["source_verified_count"] == 0
            and report["eligible_for_quote_or_index"] is False,
            "unexpected review report provenance or source verification claim")
    records = report["records"]
    require(isinstance(records, list) and len(records) == report["member_count"] == len(english["members"])
            and Counter(member_tuple(r, "archive_id") for r in records)
            == Counter(member_tuple(r) for r in english["members"]),
            "review records do not account for the exact acquired PDF members")
    for row in records:
        require(row.get("source_verified", False) is False
                and row.get("eligible_for_quote_or_index", False) is False
                and row.get("human_source_review", "not_performed") == "not_performed",
                "unexpected per-record source verification or index eligibility claim")
        require((row["status"] == "raw_text_review_only" and row.get("reason") is None)
                or (row["status"] == "held" and isinstance(row.get("reason"), str)),
                "inconsistent extraction status and held reason")
    counts = Counter(r["status"] for r in records)
    require(set(counts) <= {"held", "raw_text_review_only"} and report["counts"] == dict(counts),
            "review status counts disagree with records")
    # Stable across manifest member ordering; identical duplicate records still count.
    return sorted(records, key=lambda r: (r["member"], r["sha256"], r["bytes"])), dict(counts)


def check_identity(record, joined, neutral_claims, reporter_claims, pdfs, metadata):
    flags = set()
    ident = record["archive_id"]
    if ident is None:
        return {"unrecognized_archive_id"}, None
    match = ID.fullmatch(ident)
    require(match is not None, "invalid reviewed archive ID")
    supplement, y, volume, first, last = match.groups()
    y, volume, first, last = map(int, (y, volume, first, last))
    span = {"reporter_year": y, "supplement": "SUPP." if supplement else None,
            "volume": volume, "first_page": first, "last_page": last}
    if not 1 <= volume or not 1 <= first <= last:
        flags.add("invalid_archive_reporter_range")
    expected_identity = ({k: joined.get(k) for k in ("status", "decision_date", "neutral", "official_rows")}
                         if joined is not None else {"status": "not_in_pinned_join"})
    if record.get("official_identity") != expected_identity:
        flags.add("review_join_identity_conflict")
    pdf_copies, md_copies = pdfs[ident], metadata[ident]
    if any(n > 1 for n in Counter(y for y, _ in pdf_copies).values()):
        flags.add("duplicate_pdf_id_in_partition")
    if any(n > 1 for n in Counter(y for y, _ in md_copies).values()):
        flags.add("duplicate_metadata_id_in_partition")
    if len({h for _, h in pdf_copies}) != 1:
        flags.add("pdf_copies_disagree")
    if {y for y, _ in pdf_copies} != {y for y, _ in md_copies}:
        flags.add("pdf_metadata_partition_mismatch")
    if joined is not None:
        expected_md = [(r["partition"], r["member_sha256"]) for r in joined["archive_copies"]]
        if Counter(expected_md) != Counter(md_copies):
            flags.add("metadata_copy_provenance_conflict")
    if joined is None or joined["status"] != "matched_identity":
        flags.add("official_identity_not_exact")
        return flags, span
    scr, neutral, official = joined["scr"], joined["neutral"], joined.get("official_rows")
    if scr != [y, span["supplement"], volume, first]:
        flags.add("archive_scr_first_page_identity_conflict")
    if len(neutral_claims[neutral]) != 1 or len(reporter_claims[tuple(scr)]) != 1:
        flags.add("nonunique_matched_citation_identity")
    try:
        decision = date.fromisoformat(joined["decision_date"])
        n = NEUTRAL.fullmatch(neutral)
        exact = (n is not None and decision.isoformat() == joined["decision_date"]
                 and decision.year == int(n.group(1)) and isinstance(official, list) and len(official) == 1
                 and official[0]["neutral"] == neutral and official[0]["decision_date"] == joined["decision_date"]
                 and integer(official[0]["pdf_page"], 1, 1738)
                 and integer(official[0]["ordinal"], 1, 28551))
    except (KeyError, TypeError, ValueError):
        exact = False
    if not exact:
        flags.add("official_row_locator_conflict")
    return flags, span


def artifact_receipt(root, record, joined, span):
    flags, metrics, artifact_sha = set(), None, None
    reason_code = EXTRACTION_REASONS.get(record.get("reason"), "unrecognized_extraction_reason")
    if record["status"] == "held":
        flags.add("extractor_" + reason_code)
    artifact = record.get("artifact")
    if artifact is None:
        require(record["status"] == "held" and
                (record["archive_id"] is None or record["bytes"] > MAX_PDF),
                "missing artifact for extracted or bounded recognized PDF")
        return flags, metrics, artifact_sha
    require(artifact == record["sha256"] + ".json.gz", "artifact name differs from acquired PDF digest")
    path = "review-only/pdf-text/" + artifact
    try:
        raw_gzip = bounded_file(root, path, MAX_ARTIFACT)
        import io
        with gzip.GzipFile(fileobj=io.BytesIO(raw_gzip)) as stream:
            raw = stream.read(MAX_ARTIFACT + 1)
        require(len(raw) <= MAX_ARTIFACT, "review artifact exceeds decompressed byte cap")
        value = decode(raw)
    except (OSError, EOFError, ValueError, zlib.error):
        return flags | {"artifact_unreadable_or_over_limit"}, None, None
    artifact_sha = digest(raw)
    require(value.get("source_verified") is False and value.get("eligible_for_quote_or_index") is False,
            "unexpected artifact source verification or index eligibility claim")
    if (value.get("version") != 1 or value.get("pypdf") != "7.4.2"
            or value.get("source_pdf_sha256") != record["sha256"]
            or value.get("status") != record["status"]
            or value.get("reason") != record.get("reason")):
        return flags | {"artifact_provenance_conflict"}, None, artifact_sha
    if value["status"] == "held":
        return flags, None, artifact_sha
    pages = value.get("pages")
    if (not isinstance(pages, list) or not integer(value.get("physical_pages"), 1, MAX_PAGES)
            or len(pages) != value["physical_pages"]):
        return flags | {"artifact_page_sequence_conflict"}, None, artifact_sha
    texts = []
    for i, page in enumerate(pages, 1):
        if not (isinstance(page, dict) and integer(page.get("physical_pdf_page"), i, i)
                and isinstance(page.get("text"), str)
                and digest(page["text"].encode("utf-8")) == page.get("text_sha256")):
            return flags | {"artifact_page_hash_or_sequence_conflict"}, None, artifact_sha
        texts.append(page["text"])
    chars = sum(len(t) for t in texts)
    blank = sum(not t.strip() for t in texts)
    if (chars > MAX_TEXT or not integer(value.get("extracted_chars"), chars, chars)
            or not integer(value.get("empty_pages"), blank, blank) or blank == len(texts)):
        return flags | {"artifact_text_counts_conflict"}, None, artifact_sha
    words = sum(len(t.split()) for t in texts)
    replacement = sum(t.count("\ufffd") + t.count("\x00") for t in texts)
    headings = sum(len(list(_START.finditer(t))) for t in texts)
    folio = any(has_scr_running_folio(t) for t in texts)
    if blank:
        flags.add("blank_physical_pages")
    if words < MIN_WORDS:
        flags.add("low_extracted_word_count")
    if replacement:
        flags.add("replacement_or_nul_characters")
    if folio:
        flags.add("possible_reporter_folio")
    boundary = "not_established_by_raw_extraction"
    # Existing historically conservative checks remain a diagnostic only.
    # Raw pypdf page strings do NOT contain the layout/footnote separation
    # expected by the original body reviewer, so a positive hint is not proof.
    if joined and joined["status"] == "matched_identity":
        try:
            decision = date.fromisoformat(joined["decision_date"])
            if decision.year <= 1959:
                body, _ = historical_body(texts, decision)
                if body and len(body.split()) >= MIN_WORDS and not has_scr_running_folio(body):
                    boundary = "historical_body_rule_hint_only"
                else:
                    flags.add("historical_body_boundary_not_established")
        except (TypeError, ValueError):
            flags.add("historical_body_boundary_not_established")
    if boundary == "not_established_by_raw_extraction" and headings != 1:
        flags.add("nonunique_or_missing_judgment_heading")
    metrics = {"physical_pages": len(texts), "empty_pages": blank, "extracted_chars": chars,
               "whitespace_words": words, "replacement_or_nul_characters": replacement,
               "judgment_heading_hits": headings, "possible_reporter_folio": folio,
               "body_boundary": boundary,
               # A physical PDF page count need not equal a printed reporter span.
               "physical_pages_equal_archive_reporter_span":
                   len(texts) == span["last_page"] - span["first_page"] + 1 if span else None}
    return flags, metrics, artifact_sha


def audit(root, join_sha, year, offset=0, limit=32, expected_manifest_sha=None):
    require(integer(year, FIRST, LAST) and integer(offset) and integer(limit, 1, MAX_BATCH),
            "invalid partition, offset or batch limit")
    require(offset == 0 or is_hash(expected_manifest_sha), "resume requires the previous manifest-set digest")
    reader = ManifestReader(root.resolve(strict=True))
    (join, neutral, reporter, pdfs, md, selected, pairs, complete) = load_sources(reader, join_sha, year)
    english, paired, metadata_members = selected
    records, extraction = load_report(reader, year, english)
    manifest_sha = canonical_digest(reader.files)
    require(expected_manifest_sha is None or expected_manifest_sha == manifest_sha,
            "manifest set changed; restart instead of combining stale receipts")
    require(offset < len(records), "offset is beyond review members")
    results = []
    for record in records[offset:offset + limit]:
        ident = record["archive_id"]
        joined = join.get(ident)
        flags, span = check_identity(record, joined, neutral, reporter, pdfs, md)
        quality_flags, quality, artifact_sha = artifact_receipt(reader.root, record, joined, span)
        flags.update(quality_flags)
        results.append({"archive_id": ident, "member": record["member"],
                        "source_pdf_sha256": record["sha256"], "artifact_json_sha256": artifact_sha,
                        "archive_reporter_range": span,
                        "metadata_identity": joined["status"] if joined else "not_in_pinned_join",
                        "status": "held_for_review" if flags else "raw_review_candidate",
                        "flags": sorted(flags), "quality_hints": quality,
                        "human_source_review": "not_performed", "source_verified": False,
                        "eligible_for_quote_or_index": False})
    end = offset + len(results)
    return {"version": 1, "scope": "manifest-integrity and raw extraction review queue only; not corpus admission",
            "partition": year, "acquisition_complete": complete,
            "acquired_pair_partitions": pairs, "join_sha256": join_sha,
            "manifest_set_sha256": manifest_sha, "manifest_sha256": dict(sorted(reader.files.items())),
            "partition_inventory": {"pdf_members": len(records), "metadata_members": metadata_members,
                                    "paired_ids": len(paired["paired_ids"]),
                                    "pdf_only_ids": len(paired["pdf_only"]), "metadata_only_ids": len(paired["metadata_only"]),
                                    "extraction_status_counts": extraction},
            "batch": {"offset": offset, "processed": len(results), "total_members": len(records),
                      "next_offset": end if end < len(records) else None},
            "status_counts": dict(Counter(r["status"] for r in results)),
            "flag_counts": dict(Counter(f for r in results for f in r["flags"])),
            "source_verified_count": 0, "eligible_for_quote_or_index": False,
            "records": results}


def write_new(path, value):
    require(path.suffix == ".json" and not path.exists() and not path.is_symlink(), "output must be a new JSON file")
    # Write completely before publishing; link fails rather than replacing an existing output.
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            os.link(temporary, path)
        finally:
            temporary.unlink()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--join-sha256", required=True)
    cli.add_argument("--year", type=int, required=True)
    cli.add_argument("--offset", type=int, default=0)
    cli.add_argument("--limit", type=int, default=32)
    cli.add_argument("--expect-manifest-set-sha256")
    args = cli.parse_args()
    try:
        out = audit(args.root, args.join_sha256, args.year, args.offset, args.limit,
                    args.expect_manifest_set_sha256)
        write_new(args.output, out)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        cli.error(f"review audit refused: {exc}")
    print(json.dumps({"partition": out["partition"], "batch": out["batch"],
                      "status_counts": out["status_counts"], "manifest_set_sha256": out["manifest_set_sha256"],
                      "source_verified_count": 0}, sort_keys=True))


if __name__ == "__main__":
    main()
