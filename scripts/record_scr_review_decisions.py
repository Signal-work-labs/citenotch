"""Record explicit offline decisions without certifying a citation, quote or judgment."""
from __future__ import annotations

import argparse
import base64
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from apply_scr_numeric_review import digest, read

HEX = re.compile(r"[0-9a-f]{64}")


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode()


def unique_object(items):
    data = dict(items)
    if len(data) != len(items):
        raise ValueError("duplicate JSON object keys")
    return data


def load(data):
    return json.loads(data, object_pairs_hook=unique_object)


def bounded_text(value, limit):
    if (not isinstance(value, str) or not 0 < len(value) <= limit or not value.strip()
            or any(ord(c) < 32 for c in value)):
        raise ValueError("invalid decision text")
    return value


def safe_reference(value):
    value = bounded_text(value, 700)
    uri = urlsplit(value)
    if (not value.startswith("https://") or not uri.hostname or uri.username is not None
            or uri.password is not None or "\\" in value or any(c.isspace() for c in value)):
        raise ValueError("invalid reference URL")
    return value


def build_packet(source, rows, clips, images, draft_sha, queue_sha, receipt_sha, recipe_sha):
    bindings = dict(draft_sha256=draft_sha, queue_sha256=queue_sha, receipt_sha256=receipt_sha,
                    recipe_sha256=recipe_sha, pdf_sha256=source["pdf_sha256"], ocr_sha256=source["ocr_sha256"])
    def clip_pin(i):
        return {**clips[i], "png_sha256": digest(base64.b64decode(images[i], validate=True))}
    entries = []
    for i, row in enumerate(rows, 1):
        evidence = {"location": {k: row[k] for k in ("pdf_page", "line", "column", "kind")},
                    "queue_entry": i, "previous_status": row["decision"],
                    "scan_clip": clip_pin(row["scan_index"]),
                    "ocr_line_sha256": digest(row["original_line"].encode()),
                    "draft_line_sha256": digest(row["draft_line"].encode())}
        if "note" in row:
            evidence["footnote_clip"] = clip_pin(row["note"]["index"])
            evidence["printed_reading"] = row["note"]["reading"]
        entries.append({"evidence_sha256": digest(canonical([bindings, evidence])), **evidence})
    return {"version": 1, "status": "offline_review_packet", "archive_id": source["archive_id"],
            "bindings": bindings, "entries": entries}


def exact_packet(packet_bytes, expected, html_bytes):
    if not HEX.fullmatch(expected) or digest(packet_bytes) != expected:
        raise ValueError("packet bytes differ from pinned digest")
    packet = load(packet_bytes)
    if packet["version"] != 1 or packet["status"] != "offline_review_packet":
        raise ValueError("not a review packet")
    bindings = packet["bindings"]
    if (set(bindings) != {"draft_sha256", "queue_sha256", "receipt_sha256", "recipe_sha256",
                          "pdf_sha256", "ocr_sha256"}
            or not all(isinstance(x, str) and HEX.fullmatch(x) for x in bindings.values())
            or bindings["queue_sha256"] != digest(html_bytes)):
        raise ValueError("queue or provenance mismatch")
    seen = {}
    for entry in packet["entries"]:
        key = entry["evidence_sha256"]
        evidence = {k: v for k, v in entry.items() if k != "evidence_sha256"}
        if key in seen or digest(canonical([bindings, evidence])) != key:
            raise ValueError("ambiguous or stale evidence")
        seen[key] = entry
    return packet, seen


def template(packet_digest, packet, entries):
    return {"version": 1, "packet_sha256": packet_digest, "draft_sha256": packet["bindings"]["draft_sha256"],
            "decisions": [{"evidence_sha256": key, "queue_entry": entry["queue_entry"],
                           "source_print": None, "target_identity": None, "reason": "",
                           "target_references": []}
                          for key, entry in entries.items() if "footnote_clip" in entry]}


def record(packet_digest, packet, entries, choices, target_artifact=None):
    if (set(choices) != {"version", "packet_sha256", "draft_sha256", "decisions"}
            or choices["version"] != 1 or choices["packet_sha256"] != packet_digest
            or choices["draft_sha256"] != packet["bindings"]["draft_sha256"]
            or not 1 <= len(choices["decisions"]) <= 32):
        raise ValueError("wrong draft, packet or decision count")
    seen = set()
    decisions = []
    counts = Counter()
    for choice in choices["decisions"]:
        if set(choice) != {"evidence_sha256", "queue_entry", "source_print", "target_identity",
                           "reason", "target_references"}:
            raise ValueError("unexpected decision keys")
        key = choice["evidence_sha256"]
        entry = entries[key]
        if key in seen or choice["queue_entry"] != entry["queue_entry"]:
            raise ValueError("duplicate or mismatched evidence decision")
        seen.add(key)
        print_status, target = choice["source_print"], choice["target_identity"]
        if print_status not in {"accept_as_printed", "hold"}:
            raise ValueError("source print decision required")
        if target not in {"hold", "corroborated_only", "accept_identity_only", "not_applicable"}:
            raise ValueError("external outcome required")
        if (("footnote_clip" in entry) == (target == "not_applicable")
                or (target == "accept_identity_only" and print_status != "accept_as_printed")):
            raise ValueError("target outcome does not match selected evidence")
        reason = bounded_text(choice["reason"], 500)
        refs = choice["target_references"]
        if not isinstance(refs, list) or len(refs) > 5:
            raise ValueError("invalid sources")
        target_check = False
        supporting = False
        for ref in refs:
            if set(ref) not in ({"url","locator","kind"}, {"url","locator","kind","artifact_sha256"}):
                raise ValueError("invalid reference")
            safe_reference(ref["url"])
            bounded_text(ref["locator"], 300)
            kind = ref["kind"]
            if kind not in {"court_corroboration", "catalog_only", "direct_target"}:
                raise ValueError("invalid source kind")
            if target == "not_applicable" or ("artifact_sha256" in ref) != (kind == "direct_target"):
                raise ValueError("unexpected reference metadata")
            if kind == "direct_target":
                if target_artifact is None or ref["artifact_sha256"] != digest(target_artifact):
                    raise ValueError("exact external artifact required")
                target_check = True
            supporting |= kind == "court_corroboration"
        if (target == "accept_identity_only" and not target_check
                or target != "accept_identity_only" and target_check
                or target == "corroborated_only" and not supporting):
            raise ValueError("target decision lacks appropriate evidence")
        counts[target] += 1
        decisions.append({**choice, "reason": reason, "evidence": entry,
                          "proposition_status": "not_reviewed", "quote_status": "not_reviewed"})
    if target_artifact is not None and counts["accept_identity_only"] != 1:
        raise ValueError("one direct-target artifact per recorded identity")
    return {"version": 1, "status": "offline_review_decisions_only",
            "archive_id": packet["archive_id"], "packet_sha256": packet_digest,
            "bindings": packet["bindings"], "counts_by_target_outcome": dict(counts),
            "input_decisions_digest": digest(canonical(choices)),
            "decisions": decisions, "unrecorded_entries": len(entries) - len(seen),
            "attestation": "explicit local operator decisions; not authenticated or independently verified",
            "eligible_for_quote": False, "eligible_for_index": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("packet", "queue", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--packet-sha256", required=True)
    p.add_argument("--decisions", type=Path, help="record explicit choices instead of writing a blank template")
    p.add_argument("--target-artifact", type=Path, help="already obtained exact original target document, if applicable")
    a = p.parse_args()
    try:
        packet, entries = exact_packet(read(a.packet, 300_000), a.packet_sha256, read(a.queue, 8_000_000))
        if a.decisions:
            choices = load(read(a.decisions, 100_000))
            artifact = read(a.target_artifact, 8_000_000) if a.target_artifact else None
            result = record(a.packet_sha256, packet, entries, choices, artifact)
        else:
            if a.target_artifact:
                raise ValueError("target artifact requires explicit decisions")
            result = template(a.packet_sha256, packet, entries)
        with a.output.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
    except (ValueError, OSError, TypeError, KeyError) as err:
        p.exit(2, f"Decision write held ({type(err).__name__}); inputs unchanged.\n")
    print("Offline review only; no citation or quote certified.")


if __name__ == "__main__":
    main()
