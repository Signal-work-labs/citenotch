"""Apply only visually confirmed OCR edits; emit an offline review draft."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from compare_godavari_editions import JUDIS, OCR, SCR, digest, read, read_scr

DOCKET_SHA256 = "1c67dbde42fa84fd855b91548df2e8afb0068a4e4ec62bf6bc30424a03957585"

# Physical SCR PDF page, local OCR line, exact erroneous token, scan reading.
# These are narrow transcriptions from the scan, never inferred from JUDIS.
EDITS = (
    (2, 13, "specifed", "specified"),
    (2, 32, "confrmed", "confirmed"),
    (3, 42, "qualifes", "qualifies"),
    (4, 4, "tormer", "former"),
    (4, 6, "ortortwelvemonths", "or for twelve months"),
    (5, 1, "beneft", "benefit"),
    (5, 16, "171", "17½"),
    (5, 19, "1954", "1952"),
)


def apply(lines, older_receipt, docket, docket_sha):
    if (docket.get("status"), docket.get("scr_pdf_sha256"), docket.get("scr_ocr_sha256"),
            docket.get("judis_pdf_sha256")) != ("review_only", SCR, OCR, JUDIS):
        raise ValueError("docket edition or transcript is stale")
    if docket.get("scr_regions") != older_receipt.get("regions"):
        raise ValueError("docket region provenance changed")
    annotated = read_scr(lines, older_receipt)
    by_line = {(page, line): i for i, (page, line, _) in enumerate(annotated)}
    originals = [text for _, _, text in annotated]
    edits = []
    for page, line, before, after in EDITS:
        i = by_line[page, line]
        text = originals[i]
        exact = list(re.finditer(r"(?<!\w)" + re.escape(before) + r"(?!\w)", text))
        if len(exact) != 1:
            raise ValueError(f"stale or ambiguous OCR token at page {page}, line {line}")
        found = exact[0]
        # Match the original docket lexeme and start column. Review only the
        # token, not any other part of a multi-token discrepancy.
        hits = [row for row in docket["discrepancies"] if row["kind"] in
                {"word_in_one_edition", "word_or_segmentation"}
                and [before, page, line, found.start() + 1] in [t[:4] for t in row["scr"]]]
        if len(hits) != 1:
            raise ValueError(f"missing or ambiguous discrepancy at page {page}, line {line}")
        edits.append((i, found.start(), found.end(), {
            "pdf_page": page, "ocr_line": line, "ocr_column": found.start() + 1,
            "before": before, "after": after, "decision": "scan_confirmed_token_edit",
            "discrepancy_sha256": hits[0]["discrepancy_sha256"],
        }))
    if len({i for i, _, _, _ in edits}) != len(edits):
        raise ValueError("review recipe attempts multiple edits on the same line")
    corrected = originals.copy()
    for i, start, end, entry in edits:
        corrected[i] = originals[i][:start] + entry["after"] + originals[i][end:]
    draft = "\n".join(corrected)
    return {
        "version": 1, "status": "review_only_not_quote_ready",
        "scr_pdf_sha256": SCR, "input_ocr_sha256": OCR, "docket_sha256": docket_sha,
        "scr_regions": older_receipt["regions"], "draft_sha256": digest(draft.encode("utf-8")),
        "edits": [entry for _, _, _, entry in edits], "unresolved_docket_entries": len(docket["discrepancies"]) - len(edits),
        "linked_docket_entries_with_possible_residual_differences": len(edits),
        "independent_word_level_review_completed": False, "draft_text": draft,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("ocr", "receipt", "docket", "output"):
        parser.add_argument(arg, type=Path)
    a = parser.parse_args()
    src = read(a.ocr, 64_000, OCR).decode("utf-8")
    receipt = json.loads(read(a.receipt, 64_000))
    docket = read(a.docket, 2_000_000, DOCKET_SHA256)
    result = apply(src.splitlines(), receipt, json.loads(docket), digest(docket))
    with a.output.open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"{len(result['edits'])} scan-confirmed token edits; review only; draft digest {result['draft_sha256']}")


if __name__ == "__main__":
    main()
