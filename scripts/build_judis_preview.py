"""Build the optional read-only historical JUDIS preview from the pinned #71 pilot."""
import argparse
import json
from pathlib import Path

from pilot_missing_judgments import pinned, sha
from review_official_judis_pilot import RECIPES, URL

RECEIPT = "dd9986c3db302078e39d46eac3e47d0d8cb382bb213615388b56521b8803d7ee"
EXPECTED = {"28670": "2007 INSC 166", "28804": "2007 INSC 386", "29538": "2007 INSC 937"}


def build(directory):
    result = json.loads(pinned(directory / "pilot-receipt.json", RECEIPT, 64 * 1024))
    if (result["status"] != "offline_review_only" or result["eligible_for_quote_or_index"] is not False
            or result["verified_content_count"] != 0):
        raise ValueError("expected the review-only pilot")
    rows = []
    for row in result["receipts"]:
        if row["status"] != "official_bounded_review_only":
            continue
        url = row["source_url"]
        jid = url.removeprefix(URL).removesuffix(".pdf")
        recipe = next(r for r in RECIPES if r[0] == jid)
        if (row["neutral"] != EXPECTED[jid] or url != URL + jid + ".pdf"
                or row["official_download_sha256"] != recipe[1]
                or (row["archive_id"], row["decision_date"]) != recipe[2:4]):
            raise ValueError("unexpected pilot identity")
        draft = pinned(directory / (recipe[2] + ".judis-review-only.txt"),
                       row["official_text_sha256"], 96 * 1024).decode("utf-8")
        pages = draft.split("\n\n")
        evidence = row["evidence"]
        if len(pages) != len(evidence) or len(pages) < 1 or len(pages) > 40:
            raise ValueError("draft doesn't preserve full physical page spans")
        for page_no, (page, span) in enumerate(zip(pages, evidence), 1):
            if (not page or span["pdf_page"] != page_no
                    or not 1 <= span["first_line"] <= span["last_line"]
                    or sha(page.encode()) != span["text_sha256"]):
                raise ValueError("page draft or provenance differs from receipt")
        preview = {k: row[k] for k in ("neutral", "decision_date", "archive_id", "scr_register_page",
                   "scr_register_ordinal", "source_url", "official_download_sha256",
                   "pdf_payload_sha256", "official_text_sha256")}
        preview["pages"] = [dict(span, text=page) for page, span in zip(pages, evidence)]
        rows.append(preview)
    if len(rows) != len(EXPECTED) or {r["neutral"] for r in rows} != set(EXPECTED.values()):
        raise ValueError("incomplete or duplicate pilot")
    return (json.dumps({"version": 1, "pilot_sha256": RECEIPT, "rows": rows},
                       ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pilot_directory", type=Path)
    parser.add_argument("new_preview_file", type=Path)
    args = parser.parse_args()
    raw = build(args.pilot_directory)
    with args.new_preview_file.open("xb") as out:
        out.write(raw)
    print(f"3 review-only drafts; SHA-256 {sha(raw)}")


if __name__ == "__main__":
    main()
