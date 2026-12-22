"""Read-only metadata reconciliation, never a judgment admission decision."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import tarfile

from build_official_annexure_manifest import PINNED_SHA
from ingest_insc import _NC, _plain, parse_metadata

SCR = re.compile(r"\[(\d{4})\]\s*(?:(SUPP\.)\s*)?(\d+)\s*S\.?\s*C\.?\s*R\.?\s*(\d+)", re.I)
INSC = re.compile(r"\d{4} INSC [1-9]\d*")
ID = re.compile(r"(?:S_)?\d{4}_\d+_\d+_\d+\.json")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fields(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get("raw_html"), str):
        return None
    parsed = parse_metadata(raw["raw_html"])
    if not parsed or not parsed.get("decision_date"):
        return None
    values = parsed["citations"]
    neutral = [s.upper() for s in values if INSC.fullmatch(s.upper())]
    scr = [m for s in values if (m := SCR.fullmatch(s))]
    if len(neutral) != 1 or len(scr) != 1 or len(values) != 2:
        return None
    year, supplement, volume, page = scr[0].groups()
    return (neutral[0], parsed["decision_date"],
            (int(year), supplement.upper() if supplement else None, int(volume), int(page)),
            parsed["name"])


def official_key(row):
    return (row["reporter_year"], row.get("scr_supplement_marker"), row["scr_volume"], row["scr_first"])


def reconcile(groups, official, held):
    by_neutral = defaultdict(list)
    by_scr = defaultdict(list)
    claims = defaultdict(set)
    for row in official:
        by_neutral[row["neutral"]].append(row)
        by_scr[official_key(row)].append(row)
    for ident, copies in groups.items():
        for _, _, extracted in copies:
            if extracted:
                claims[extracted[0]].add(ident)
    output = []
    for ident, copies in sorted(groups.items()):
        raw_provenance = [{"partition": p, "member_sha256": h} for p, h, _ in copies]
        values = {v for _, _, v in copies}
        row = {"archive_id": ident, "archive_copies": raw_provenance}
        if len(values) != 1 or len({p for p, _, _ in copies}) != len(copies):
            status = "ambiguous_archive_copies"
            # Retain differing claims without exposing party strings.
            row["claims"] = sorted({(v[0], v[1], str(v[2])) for v in values if v})
        elif None in values:
            status = "unknown_archive_metadata"
        else:
            neutral, date, scr, _ = next(iter(values))
            row.update(neutral=neutral, decision_date=date, scr=scr)
            direct = by_neutral[neutral]
            reverse = by_scr[scr]
            row["official_rows"] = [
                {k: a.get(k) for k in ("neutral", "pdf_page", "ordinal", "decision_date")}
                for a in sorted({a["ordinal"]: a for a in direct + reverse + held.get(neutral, [])}.values(),
                                key=lambda a: a["ordinal"])
            ]
            if not 1950 <= int(date[:4]) <= 2013:
                status = ("outside_register_years" if neutral[:4] == date[:4]
                          else "outside_register_conflicting_metadata")
            elif neutral[:4] != date[:4]:
                status = "conflicting_identity"
            elif len(claims[neutral]) > 1 or len(direct) > 1:
                status = "ambiguous_identity"
            elif held.get(neutral):
                status = "unknown_official_fields"
            elif not direct:
                status = "conflicting_identity" if reverse else "absent_from_register"
            elif direct[0]["decision_date"] != date or official_key(direct[0]) != scr:
                status = "conflicting_identity"
            elif len(reverse) != 1:
                status = "ambiguous_identity"
            else:
                status = "matched_identity"
        row["status"] = status
        output.append(row)
    return output


def load_partitions(cache):
    groups = defaultdict(list)
    receipts = []
    unsupported = []
    all_neutral_claims = set()
    for year in range(1952, 2027):
        path = cache / str(year) / "metadata.tar"
        receipt = json.loads(path.with_suffix(".tar.receipt.json").read_text())
        if path.stat().st_size != receipt["size"] or path.stat().st_size > 20 * 1024 * 1024:
            raise ValueError(f"Invalid archive size: {year}")
        with path.open("rb") as f:
            digest = hashlib.sha256()
            for block in iter(lambda: f.read(128 * 1024), b""):
                digest.update(block)
            if digest.hexdigest() != receipt["sha256"]:
                raise ValueError(f"Archive receipt mismatch: {year}")
            f.seek(0)
            members = 0
            with tarfile.open(fileobj=f, mode="r|") as tar:
                for member in tar:
                    if not member.isfile():
                        continue
                    members += 1
                    if not ID.fullmatch(member.name):
                        unsupported.append({"partition": year, "member": member.name if re.fullmatch(r"[A-Za-z0-9_.-]+", member.name) else None})
                        continue
                    if member.size > 500 * 1024:
                        raise ValueError(f"Oversized archive metadata: {year}")
                    raw = tar.extractfile(member).read()
                    try:
                        payload = json.loads(raw)
                        parsed = fields(payload)
                        if isinstance(payload, dict) and isinstance(payload.get("raw_html"), str):
                            all_neutral_claims.update(
                                claim for span in _NC.findall(payload["raw_html"])
                                if INSC.fullmatch(claim := _plain(span).upper())
                            )
                    except (ValueError, TypeError):
                        parsed = None
                    groups[member.name[:-5]].append((year, sha(raw), parsed))
            if members != receipt["members"]:
                raise ValueError(f"Archive receipt member count mismatch: {year}")
        receipts.append({"partition": year, "sha256": receipt["sha256"], "members": members})
    return groups, receipts, unsupported, all_neutral_claims


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for k in ("cache", "manifest", "output"):
        cli.add_argument(k, type=Path)
    cli.add_argument("--manifest-sha256", required=True)
    a = cli.parse_args()
    with a.manifest.open("rb") as f:
        raw = f.read(24 * 1024 * 1024 + 1)
    if len(raw) > 24 * 1024 * 1024 or sha(raw) != a.manifest_sha256:
        cli.error("Official identity manifest digest or size mismatch")
    m = json.loads(raw)
    if (m["source_sha256"] != PINNED_SHA or m["version"] != 3 or m["page_errors"]
            or m["missing_observed_ordinals"]):
        cli.error("Expected complete version 3 extraction receipt for the pinned annexure")
    held = defaultdict(list)
    for r in m["withheld"]:
        held[r["neutral"]].append(r)
    groups, receipts, unsupported, all_neutral_claims = load_partitions(a.cache)
    rows = reconcile(groups, m["candidates"], held)
    matched = {r["neutral"] for r in rows if r["status"] == "matched_identity"}
    absent = [r for r in m["candidates"] if r["neutral"] not in all_neutral_claims]
    by_year = defaultdict(Counter)
    for row in rows:
        by_year[row.get("decision_date", "unknown")[:4] if row.get("decision_date") else "unknown"][row["status"]] += 1
    report = {"version": 1, "official_url": m["source_url"], "official_source_sha256": PINNED_SHA,
              "official_manifest_sha256": a.manifest_sha256, "archive_metadata_tar_receipts": receipts,
              "scope": "identity only; no PDF, party or case-number cross-check; not corpus admission",
              "unsupported_archive_members": unsupported,
              "status_counts": Counter(r["status"] for r in rows), "by_decision_year": by_year,
              "official_matched_count": len(matched), "official_without_archive_neutral_claim": absent,
              "official_without_archive_neutral_claim_by_year": Counter(r["decision_year"] for r in absent),
              "rows": rows}
    with a.output.open("x", encoding="utf-8") as out:
        json.dump(report, out, indent=2)
    print(dict(report["status_counts"]), "official without any parsed archive neutral claim:", len(absent))


if __name__ == "__main__":
    main()
