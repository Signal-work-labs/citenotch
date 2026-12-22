"""Replay exact, visually reviewed legal/numeric spans in an offline SCR draft."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path, limit):
    with path.open("rb") as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError("input exceeds size limit")
    return data


def rect(value):
    if not isinstance(value, list) or len(value) != 4 or not all(
        type(n) in (int, float) and math.isfinite(n) for n in value
    ):
        raise ValueError("invalid scan region")
    x, y, w, h = value
    if not (0 <= x < 1 and 0 <= y < 1 and w > 0 and h > 0 and x+w <= 1 and y+h <= 1):
        raise ValueError("scan region outside physical PDF page")
    return x, y, w, h


def apply(pdf, ocr, receipt, recipe):
    if receipt["status"] != "offline_review_only" or receipt["version"] != 1 or recipe["version"] != 1:
        raise ValueError("unsupported receipt or recipe")
    entries = [e for e in receipt["entries"] if e.get("archive_id") == recipe["archive_id"]
               and e["status"] == "ocr_candidate_pending_word_review"]
    if len(entries) != 1:
        raise ValueError("missing or ambiguous receipt entry")
    entry = entries[0]
    for key, expected in (("pdf_sha256", digest(pdf)), ("ocr_sha256", digest(ocr))):
        if entry[key] != expected or recipe[key] != expected:
            raise ValueError(f"stale {key}")
    originals = ocr.decode("utf-8").split("\n")
    pages = {}
    cursor = 0
    for region in entry["regions"]:
        p = region["pdf_page"]
        count = region["recognized_line_count"]
        end = cursor + count
        if (type(p) is not int or p < 1 or p in pages or type(count) is not int or count < 1
                or end > len(originals) or digest("\n".join(originals[cursor:end]).encode()) != region["ocr_sha256"]):
            raise ValueError("stale page provenance")
        rect(region["rectangle_top_left"])
        pages[p] = (cursor, count, region)
        cursor = end
    if cursor != len(originals):
        raise ValueError("incomplete page provenance")
    claimed = defaultdict(list)
    changes = defaultdict(list)
    counts = Counter()
    for review in recipe["reviews"]:
        p = review["pdf_page"]
        offset, count, region = pages[p]
        line, col = review["line"], review["column"]
        before, after, decision = review["before"], review["after"], review["decision"]
        if type(line) is not int or type(col) is not int or not 1 <= line <= count or col < 1:
            raise ValueError("invalid OCR location")
        x, y, w, h = rect(review["scan_rectangle"])
        px, py, pw, ph = rect(region["rectangle_top_left"])
        if x < px or y < py or x+w > px+pw+1e-9 or y+h > py+ph+1e-9:
            raise ValueError("review region outside OCR crop")
        if (not isinstance(before, str) or not before or "\n" in before
                or (decision == "corrected" and
                    (not isinstance(after, str) or not after or "\n" in after or after == before))
                or (decision == "confirmed" and after != before)
                or (decision == "held" and (after is not None or not review.get("reason")))
                or decision not in {"corrected", "confirmed", "held"}):
            raise ValueError("invalid review decision")
        i, start, end = offset+line-1, col-1, col-1+len(before)
        if originals[i][start:end] != before or any(start < b and a < end for a,b in claimed[i]):
            raise ValueError("stale or overlapping OCR span")
        claimed[i].append((start, end))
        if decision == "corrected":
            changes[i].append((start, end, after))
        counts[decision] += 1
    if not counts:
        raise ValueError("no reviewed spans")
    draft = originals.copy()
    for i, edits in changes.items():
        for start, end, after in sorted(edits, reverse=True):
            draft[i] = draft[i][:start] + after + draft[i][end:]
    text = "\n".join(draft)
    return {"status": "review_only_not_quote_ready", "version": 1,
            "archive_id": recipe["archive_id"], "source": entry, "review_counts": dict(counts),
            "review_scope": "selected spans only; all other text remains unreviewed",
            "reviews": recipe["reviews"], "draft_sha256": digest(text.encode()), "draft_text": text}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pdf", "ocr", "receipt", "recipe", "output"):
        parser.add_argument(name, type=Path)
    a = parser.parse_args()
    try:
        recipe_bytes = read(a.recipe, 160_000)
        receipt_bytes = read(a.receipt, 160_000)
        result = apply(read(a.pdf, 2_000_000), read(a.ocr, 160_000),
                       json.loads(receipt_bytes), json.loads(recipe_bytes))
        result.update(recipe_sha256=digest(recipe_bytes), receipt_sha256=digest(receipt_bytes))
        with a.output.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
    except (ValueError, OSError, KeyError, TypeError) as err:
        parser.exit(2, f"Review held ({type(err).__name__}); inputs remain unchanged.\n")
    print(result["archive_id"], result["review_counts"], result["draft_sha256"])


if __name__ == "__main__":
    main()
