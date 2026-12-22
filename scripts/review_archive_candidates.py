"""Prepare bounded offline review receipts; never emit text or index cases."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import tarfile

import pypdf
from ingest_historical_scr import historical_body
from ingest_insc import MIN_WORDS, has_scr_running_folio, pdf_pages

MAX_BATCH = 24
MAX_PDF = 8 * 1024 * 1024
MAX_TAR = 1024 * 1024 * 1024
MAX_BATCH_TAR_BYTES = 8 * MAX_TAR
MAX_JOIN = 48 * 1024 * 1024
ARCHIVE_ID = re.compile(r"(?:S_)?\d{4}_\d+_\d+_\d+")


def bounded_document(data: bytes) -> list[str]:
    if len(data) > MAX_PDF or not data.startswith(b"%PDF-"):
        raise ValueError("missing/invalid PDF or member exceeds limit")
    from io import BytesIO
    reader = pypdf.PdfReader(BytesIO(data))
    if reader.is_encrypted or not 1 <= len(reader.pages) <= 40:
        raise ValueError("PDF encrypted or page count outside 1–40")
    return pdf_pages(data)


def evaluate(row, copies):
    result = {"archive_id": row["archive_id"], "decision_date": row.get("decision_date"),
              "neutral": row.get("neutral"), "official_rows": row.get("official_rows", []),
              "status": "held", "human_source_review": "not_performed", "pdf_copies": []}
    if row["status"] != "matched_identity":
        return dict(result, reason="archive/register identity is not an exact match")
    expected = {c["partition"] for c in row["archive_copies"]}
    if not copies or set(copies) != expected:
        return dict(result, reason="missing PDF in metadata-observed partition")
    for year, (data, tar_hash) in sorted(copies.items()):
        if not data:
            return dict(result, reason="invalid, missing or oversized archive member")
        result["pdf_copies"].append({"partition": year, "tar_sha256": tar_hash,
                                     "pdf_sha256": hashlib.sha256(data).hexdigest()})
    if len({x["pdf_sha256"] for x in result["pdf_copies"]}) != 1:
        return dict(result, reason="archive PDFs disagree across partitions")
    try:
        pages = bounded_document(next(iter(copies.values()))[0])
        body, detail = historical_body(pages, date.fromisoformat(row["decision_date"]))
    except ValueError as exc:
        return dict(result, reason=str(exc))
    except Exception:
        return dict(result, reason="PDF extraction failed")
    result["pdf_pages"] = len(pages)
    if not body or len(body.split()) < MIN_WORDS:
        return dict(result, reason=detail if not body else "too little delimited body text")
    if has_scr_running_folio(body):
        return dict(result, reason="possible reporter folio inside judgment text")
    return dict(result, status="mechanically_clean_candidate", boundary=detail,
                candidate_text_sha256=hashlib.sha256(body.encode("utf-8")).hexdigest())


def load_tars(root, rows):
    requested = defaultdict(set)
    for row in rows:
        if row["status"] == "matched_identity":
            for copy in row["archive_copies"]:
                year = copy["partition"]
                if type(year) is not int or not 1952 <= year <= 2026:
                    raise ValueError("invalid archive partition")
                requested[year].add(row["archive_id"])
    if sum((root / str(year) / "english.tar").stat().st_size for year in requested) > MAX_BATCH_TAR_BYTES:
        raise ValueError("PDF TAR byte budget exceeded; split batch by partition")
    found = defaultdict(dict)
    for year, ids in sorted(requested.items()):
        tar_path = root / str(year) / "english.tar"
        receipt = json.loads(tar_path.with_suffix(".tar.receipt.json").read_text())
        if tar_path.stat().st_size != receipt["size"] or receipt["size"] > MAX_TAR:
            raise ValueError(f"PDF TAR size mismatch: {year}")
        with tar_path.open("rb") as stream:
            digest = hashlib.sha256()
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
            if digest.hexdigest() != receipt["sha256"]:
                raise ValueError(f"PDF TAR digest mismatch: {year}")
            stream.seek(0)
            members = 0
            with tarfile.open(fileobj=stream, mode="r|") as tar:
                for member in tar:
                    if member.isfile():
                        members += 1
                    ident = member.name.removesuffix("_EN.pdf")
                    if ident == member.name or ident not in ids:
                        continue
                    if year in found[ident] or not member.isfile() or member.size > MAX_PDF:
                        found[ident][year] = (None, receipt["sha256"])
                    else:
                        found[ident][year] = (tar.extractfile(member).read(), receipt["sha256"])
            if members != receipt["members"]:
                raise ValueError(f"PDF TAR member count mismatch: {year}")
    return found


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("join", "cache", "output"):
        cli.add_argument(key, type=Path)
    cli.add_argument("--join-sha256", required=True)
    cli.add_argument("--id", action="append", required=True)
    a = cli.parse_args()
    if len(a.id) > MAX_BATCH or len(set(a.id)) != len(a.id) or any(not ARCHIVE_ID.fullmatch(x) for x in a.id):
        cli.error("Expected 1–24 distinct canonical archive IDs.")
    if pypdf.__version__ != "7.4.1":
        cli.error("Expected pypdf 7.4.1.")
    with a.join.open("rb") as stream:
        data = stream.read(MAX_JOIN + 1)
    if len(data) > MAX_JOIN or hashlib.sha256(data).hexdigest() != a.join_sha256:
        cli.error("Join receipt digest or size mismatch.")
    join = json.loads(data)
    if join["version"] != 1:
        cli.error("Expected version 1 archive reconciliation.")
    selected = {row["archive_id"]: row for row in join["rows"] if row["archive_id"] in a.id}
    if set(selected) != set(a.id):
        cli.error("One or more IDs are absent from pinned join receipt.")
    pdfs = load_tars(a.cache, selected.values())
    results = [evaluate(selected[i], pdfs[i]) for i in a.id]
    counts = dict(Counter(r["status"] for r in results))
    out = {"version": 1, "join_sha256": a.join_sha256, "pypdf": pypdf.__version__,
           "counts": counts, "receipts": results, "source_verified_count": 0}
    with a.output.open("x", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(counts)


if __name__ == "__main__":
    main()
