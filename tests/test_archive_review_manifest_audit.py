"""Synthetic coverage/provenance fixtures; no legal judgment text or live corpus."""
import gzip
import hashlib
import importlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    audit = importlib.import_module("audit_archive_review")
finally:
    sys.path.pop(0)

ID = "1953_1_100_101"
ID2 = "1953_1_200_201"
PDF = hashlib.sha256(b"fictional PDF A").hexdigest()
PDF2 = hashlib.sha256(b"fictional PDF B").hexdigest()
MD = hashlib.sha256(b"fictional metadata A").hexdigest()
MD2 = hashlib.sha256(b"fictional metadata B").hexdigest()
TEXT = ("1953. February 27. The Judgment of the Court was delivered by\n"
        + "SYNTHETIC REASONING NEVER SOURCE VERIFIED. " * 28 + "\nAppeal dismissed.")


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")
    return audit.digest(path.read_bytes())


def read(path):
    return json.loads(path.read_text())


def inventory(root, year, kind, rows):
    h = audit.digest(f"{year}/{kind} fixture".encode())
    label = kind + ".tar.receipt.json"
    suffix = "_EN.pdf" if kind == "english" else ".json"
    members = [{"id": ident, "member": ident + suffix, "sha256": sha, "bytes": 16} for ident, sha in rows]
    url = audit.HOST + (f"data/tar/year={year}/english/english.tar" if kind == "english"
                        else f"metadata/tar/year={year}/metadata.tar")
    write(root / "bulk" / str(year) / label, {"url": url, "sha256": h, "size": 1024, "members": len(rows)})
    result = {"tar_sha256": h, "regular_members": len(rows), "unexpected_ids": 0,
              "duplicate_member_names": len(rows)-len(set(i for i, _ in rows)), "members": members}
    write(root / "inventory" / f"{year}-{kind}.json", result)
    return result


def artifact(root, pdf, texts, held_reason=None):
    value = {"version": 1, "source_pdf_sha256": pdf, "pypdf": "7.4.2",
             "source_verified": False, "eligible_for_quote_or_index": False}
    if held_reason:
        value.update(status="held", reason=held_reason)
    else:
        value.update(status="raw_text_review_only", physical_pages=len(texts),
                     empty_pages=sum(not t.strip() for t in texts), extracted_chars=sum(map(len, texts)),
                     pages=[{"physical_pdf_page": i, "text": text, "text_sha256": audit.digest(text.encode())}
                            for i, text in enumerate(texts, 1)])
    path = root / "review-only" / "pdf-text" / (pdf + ".json.gz")
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        json.dump(value, stream)
    return path


def build_fixture(root, conflicting_pdf=False):
    # Both source partitions carry the same archive identity; the second ID occurs only in 1953.
    groups = {
        1952: ([(ID, PDF if not conflicting_pdf else PDF2)], [(ID, MD)]),
        1953: ([(ID, PDF), (ID2, PDF2)], [(ID, MD), (ID2, MD2)]),
    }
    metadata_tar_receipts = []
    for year, (en, md) in groups.items():
        en_inv = inventory(root, year, "english", en)
        md_inv = inventory(root, year, "metadata", md)
        metadata_tar_receipts.append({"partition": year, "sha256": md_inv["tar_sha256"],
                                      "members": len(md)})
        p, m = set(i for i, _ in en), set(i for i, _ in md)
        write(root / "inventory" / f"{year}-paired.json", {"partition": year, "pdf_count": len(p),
              "metadata_count": len(m), "paired_ids": sorted(p&m), "pdf_only": sorted(p-m),
              "metadata_only": sorted(m-p), "status": "source_inventory_only"})
    write(root / "progress.json", {"version": 1, "status": "running", "verified_files": 4,
          "partitions": 2, "failed": {}, "completed": [f"{y}/{k}" for y in groups for k in ("english","metadata")]})
    rows = []
    for ident, first, number, copies in (
            (ID, 100, 17, [(1952, MD), (1953, MD)]), (ID2, 200, 18, [(1953, MD2)])):
        neutral = f"1953 INSC {number}"
        rows.append({"archive_id": ident, "status": "matched_identity", "decision_date": "1953-02-27",
                     "neutral": neutral, "scr": [1953, None, 1, first],
                     "official_rows": [{"neutral": neutral, "pdf_page": 15, "ordinal": number,
                                       "decision_date": "1953-02-27"}],
                     "archive_copies": [{"partition": year, "member_sha256": h} for year, h in copies]})
    join = {"version": 1, "official_source_sha256": audit.PINNED_SHA,
            "archive_metadata_tar_receipts": metadata_tar_receipts, "rows": rows}
    pin = write(root / "archive-register-join-v1.json", join)
    records = []
    for row, member in zip(rows, en_inv["members"]):
        records.append({"archive_id": member["id"], "member": member["member"], "bytes": member["bytes"],
                        "sha256": member["sha256"], "status": "raw_text_review_only", "reason": None,
                        "official_identity": {k: row[k] for k in ("status", "decision_date", "neutral", "official_rows")},
                        "artifact": member["sha256"] + ".json.gz"})
    write(root / "review-only" / "partitions" / "1953.json", {
        "version": 1, "partition": 1953, "source_tar_sha256": en_inv["tar_sha256"], "member_count": 2,
        "counts": {"raw_text_review_only": 2}, "records": records, "source_verified_count": 0,
        "eligible_for_quote_or_index": False})
    artifact(root, PDF, [TEXT])
    artifact(root, PDF2, [TEXT])
    return pin


def test_review_candidate_and_bounded_resume(tmp_path):
    pin = build_fixture(tmp_path)
    first = audit.audit(tmp_path, pin, 1953, limit=1)
    assert first["batch"] == {"offset": 0, "processed": 1, "total_members": 2, "next_offset": 1}
    record = first["records"][0]
    assert record["status"] == "raw_review_candidate", record
    assert record["source_verified"] is False and record["eligible_for_quote_or_index"] is False
    assert record["human_source_review"] == "not_performed"
    assert record["quality_hints"]["body_boundary"] == "historical_body_rule_hint_only"
    # Physical page count is a diagnostic, not proof of the printed page range.
    assert record["quality_hints"]["physical_pages_equal_archive_reporter_span"] is False
    assert "SYNTHETIC REASONING" not in json.dumps(first)
    assert first == audit.audit(tmp_path, pin, 1953, limit=1)
    second = audit.audit(tmp_path, pin, 1953, offset=1, limit=1,
                         expected_manifest_sha=first["manifest_set_sha256"])
    assert second["records"][0]["archive_id"] == ID2
    assert second["batch"]["next_offset"] is None
    assert second["manifest_sha256"] == first["manifest_sha256"]
    with pytest.raises(audit.InvalidReceipt, match="resume"):
        audit.audit(tmp_path, pin, 1953, offset=1)
    path = tmp_path / "progress.json"
    write(path, {**read(path), "updated_utc": "changed"})
    with pytest.raises(audit.InvalidReceipt, match="manifest set changed"):
        audit.audit(tmp_path, pin, 1953, offset=1, expected_manifest_sha=first["manifest_set_sha256"])


def test_cross_partition_pdf_disagreement_and_reporter_identity_conflict(tmp_path):
    pin = build_fixture(tmp_path, conflicting_pdf=True)
    join_path = tmp_path / "archive-register-join-v1.json"
    join = read(join_path)
    join["rows"][0]["scr"][3] = 999
    pin = write(join_path, join)
    result = audit.audit(tmp_path, pin, 1953)
    record = result["records"][0]
    assert record["status"] == "held_for_review"
    assert {"pdf_copies_disagree", "archive_scr_first_page_identity_conflict"} <= set(record["flags"])
    assert result["source_verified_count"] == 0
    assert not result["eligible_for_quote_or_index"]


def test_missing_identity_and_mismatched_join_provenance(tmp_path):
    pin = build_fixture(tmp_path)
    path = tmp_path / "archive-register-join-v1.json"
    joined = read(path)
    joined["rows"][0]["archive_copies"][0]["member_sha256"] = "0" * 64
    joined["rows"][1]["status"] = "unknown_official_fields"
    pin = write(path, joined)
    result = audit.audit(tmp_path, pin, 1953)
    assert "metadata_copy_provenance_conflict" in result["records"][0]["flags"]
    assert {"review_join_identity_conflict", "official_identity_not_exact"} <= set(result["records"][1]["flags"])


def test_quality_flags_and_hash_conflicts_without_text_output(tmp_path):
    pin = build_fixture(tmp_path)
    path = artifact(tmp_path, PDF, ["SUPREME COURT REPORTS 899 truncated\ufffd", ""])
    result = audit.audit(tmp_path, pin, 1953)
    flags = result["records"][0]["flags"]
    assert {"blank_physical_pages", "low_extracted_word_count", "replacement_or_nul_characters",
            "possible_reporter_folio", "historical_body_boundary_not_established"} <= set(flags)
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        value = json.load(stream)
    value["pages"][0]["text"] = "tampered synthetic text"
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        json.dump(value, stream)
    record = audit.audit(tmp_path, pin, 1953)["records"][0]
    assert record["status"] == "held_for_review"
    assert "artifact_page_hash_or_sequence_conflict" in record["flags"]
    assert record["quality_hints"] is None
    assert "tampered synthetic text" not in json.dumps(record)


def test_extraction_held_reason_and_provenance(tmp_path):
    pin = build_fixture(tmp_path)
    reason = "bounded per-document timeout"
    artifact(tmp_path, PDF, [], held_reason=reason)
    report = tmp_path / "review-only" / "partitions" / "1953.json"
    value = read(report)
    value["records"][0].update(status="held", reason=reason)
    value["counts"] = {"held": 1, "raw_text_review_only": 1}
    write(report, value)
    rec = audit.audit(tmp_path, pin, 1953)["records"][0]
    assert rec["flags"] == ["extractor_pdf_timeout"]
    assert rec["status"] == "held_for_review" and rec["quality_hints"] is None


@pytest.mark.parametrize("flag", ["source_verified", "eligible_for_quote_or_index"])
def test_no_promotion_at_any_stage(tmp_path, flag):
    pin = build_fixture(tmp_path)
    path = tmp_path / "review-only" / "pdf-text" / (PDF + ".json.gz")
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        value = json.load(stream)
    value[flag] = True
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        json.dump(value, stream)
    with pytest.raises(audit.InvalidReceipt, match="verification or index eligibility"):
        audit.audit(tmp_path, pin, 1953)


def test_report_member_mismatch_or_unverified_pair_refused(tmp_path):
    pin = build_fixture(tmp_path)
    path = tmp_path / "review-only" / "partitions" / "1953.json"
    data = read(path)
    data["records"][0]["sha256"] = "0" * 64
    write(path, data)
    with pytest.raises(audit.InvalidReceipt, match="exact acquired PDF members"):
        audit.audit(tmp_path, pin, 1953)
    progress = tmp_path / "progress.json"
    data = read(progress)
    data["completed"].remove("1953/metadata")
    data["verified_files"] = 3
    data["partitions"] = 1
    write(progress, data)
    with pytest.raises(audit.InvalidReceipt, match="not fully acquired"):
        audit.audit(tmp_path, pin, 1953)


def test_pinned_join_output_and_bounds(tmp_path):
    pin = build_fixture(tmp_path)
    with pytest.raises(audit.InvalidReceipt, match="join SHA"):
        audit.audit(tmp_path, "0" * 64, 1953)
    with pytest.raises(audit.InvalidReceipt, match="batch limit"):
        audit.audit(tmp_path, pin, 1953, limit=65)
    value = audit.audit(tmp_path, pin, 1953)
    out = tmp_path / "new-receipt.json"
    audit.write_new(out, value)
    saved = out.read_bytes()
    assert read(out)["source_verified_count"] == 0
    with pytest.raises(audit.InvalidReceipt, match="new JSON"):
        audit.write_new(out, {"unsafe": True})
    assert out.read_bytes() == saved


def test_cli_writes_receipt_and_refuses_bad_resume(tmp_path):
    import os
    import subprocess
    pin = build_fixture(tmp_path)
    repo = Path(__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": str(repo / "src")}
    command = [sys.executable, str(repo / "scripts" / "audit_archive_review.py"), str(tmp_path)]
    out = tmp_path / "receipt.json"
    result = subprocess.run(command + [str(out), "--join-sha256", pin, "--year", "1953", "--limit", "1"],
                            env=env, capture_output=True, text=True, check=True)
    receipt = read(out)
    assert json.loads(result.stdout)["batch"]["next_offset"] == 1
    assert receipt["source_verified_count"] == 0
    bad = tmp_path / "bad.json"
    refused = subprocess.run(command + [str(bad), "--join-sha256", pin, "--year", "1953", "--offset", "1",
                                         "--expect-manifest-set-sha256", "0" * 64],
                             env=env, capture_output=True, text=True)
    assert refused.returncode != 0 and not bad.exists()
    assert "manifest set changed" in refused.stderr


def test_corrupt_artifact_and_false_verified_partition(tmp_path):
    pin = build_fixture(tmp_path)
    path = tmp_path / "review-only" / "pdf-text" / (PDF + ".json.gz")
    path.write_bytes(b"not a gzip artifact")
    rec = audit.audit(tmp_path, pin, 1953)["records"][0]
    assert "artifact_unreadable_or_over_limit" in rec["flags"]
    report = tmp_path / "review-only" / "partitions" / "1953.json"
    value = read(report)
    value["source_verified_count"] = 1
    write(report, value)
    with pytest.raises(audit.InvalidReceipt, match="source verification claim"):
        audit.audit(tmp_path, pin, 1953)


def test_individual_report_cannot_claim_verified_source(tmp_path):
    pin = build_fixture(tmp_path)
    report = tmp_path / "review-only" / "partitions" / "1953.json"
    value = read(report)
    value["records"][0]["eligible_for_quote_or_index"] = True
    write(report, value)
    with pytest.raises(audit.InvalidReceipt, match="per-record source verification"):
        audit.audit(tmp_path, pin, 1953)


def test_complete_75_partition_snapshot_reconciles_exact_total(tmp_path):
    # Exercise the production acquisition-complete branch using tiny synthetic
    # manifests for all 75 year partitions, with no TAR/PDF files created.
    build_fixture(tmp_path)
    join_path = tmp_path / "archive-register-join-v1.json"
    joined = read(join_path)
    for year in range(1954, 2027):
        ident = f"{year}_1_400_401"
        inventory(tmp_path, year, "english", [(ident, PDF)])
        md = inventory(tmp_path, year, "metadata", [(ident, MD)])
        joined["archive_metadata_tar_receipts"].append(
            {"partition": year, "sha256": md["tar_sha256"], "members": 1})
        write(tmp_path / "inventory" / f"{year}-paired.json", {
            "partition": year, "pdf_count": 1, "metadata_count": 1, "paired_ids": [ident],
            "pdf_only": [], "metadata_only": [], "status": "source_inventory_only"})
    pin = write(join_path, joined)
    progress = tmp_path / "progress.json"
    data = {"version": 1, "status": "complete", "expected_files": 150, "verified_files": 150,
            "expected_bytes": 150 * 1024, "verified_bytes": 150 * 1024, "partitions": 75, "failed": {},
            "completed": [f"{y}/{kind}" for y in range(1952, 2027) for kind in ("english", "metadata")]}
    write(progress, data)
    result = audit.audit(tmp_path, pin, 1953, limit=1)
    assert result["acquisition_complete"] is True
    assert result["acquired_pair_partitions"] == list(range(1952, 2027))
    assert result["records"][0]["status"] == "raw_review_candidate"
    assert result["source_verified_count"] == 0
    data["expected_bytes"] += 1
    write(progress, data)
    with pytest.raises(audit.InvalidReceipt, match="byte count differs"):
        audit.audit(tmp_path, pin, 1953)
