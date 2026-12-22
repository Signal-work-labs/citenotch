"""Offline discrepancy docket for one source-pinned judgement, not correction."""
from __future__ import annotations

import argparse
from collections import Counter
from difflib import SequenceMatcher
import hashlib
import io
import json
from pathlib import Path
import re

import pypdf

SCR = "92ee66752f7fb972d3c1f22f74275ad9431b22e2e6ba9dd3161e4c35b74eb30c"
JUDIS = "63a37f62c379be94f865c68fa54248ea1e16b69bf799d464b478711ce91c207d"
URL = "https://api.sci.gov.in/jonew/judis/1093.pdf"
OCR = "49a436932630b1cb7636f21d8e8aa3355abdf817632d9a6f3fc08de17bf6c70b"
OPENING = re.compile(r"(?i)^BOSE J\.[—– -]+This is a habeas corpus petition\b")
END = "The application is dismissed."
TOKEN = re.compile(r"\w+|[^\w\s]", re.UNICODE)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path, cap, expected=None):
    with path.open("rb") as f:
        data = f.read(cap + 1)
    if len(data) > cap or (expected is not None and digest(data) != expected):
        raise ValueError("unexpected input size or edition digest")
    return data


def read_scr(lines, receipt):
    if (receipt.get("pdf_sha256") != SCR or receipt.get("ocr_sha256") != OCR
            or receipt.get("status") != "ocr_candidate_pending_word_review"):
        raise ValueError("SCR receipt is not the pinned OCR snapshot")
    pages = []
    for region in receipt["regions"]:
        page, count = region["pdf_page"], region["recognized_line_count"]
        if not isinstance(count, int) or not 1 <= count <= 100:
            raise ValueError("invalid OCR line count")
        pages.append((page, count))
    if [page for page, _ in pages] != [2, 3, 4, 5, 6] or sum(n for _, n in pages) != len(lines):
        raise ValueError("SCR region map does not cover the pinned transcript")
    annotated = []
    for page, n in pages:
        annotated.extend((page, i + 1, text) for i, text in enumerate(lines[:n]))
        lines = lines[n:]
    return annotated


def judis_spans(pages):
    if len(pages) != 4:
        raise ValueError("unexpected JUDIS page count")
    annotated = [(page, i + 1, t.strip()) for page, lines in enumerate(pages, 1)
                 for i, t in enumerate(lines.splitlines()) if t.strip() and "http://JUDIS.NIC.IN" not in t]
    start = [i for i, (pg, _, text) in enumerate(annotated) if pg == 2 and OPENING.match(text)]
    end = [i for i, (pg, _, text) in enumerate(annotated) if pg == 4 and text == END]
    if len(start) != 1 or len(end) != 1 or start[0] >= end[0]:
        raise ValueError("JUDIS body boundaries are ambiguous")
    return annotated[start[0]:end[0] + 1]


def tokenize(lines):
    tokens = []
    for page, line, text in lines:
        last = 0
        for m in TOKEN.finditer(text):
            space = text[last:m.start()]
            if last == 0 and tokens:
                space = "\n" + space
            tokens.append((m[0], page, line, m.start() + 1, space))
            last = m.end()
    if not 1 <= len(tokens) <= 3800:
        raise ValueError("comparison token count outside supported bound")
    return tokens


def compare(left, right):
    a, b = tokenize(left), tokenize(right)
    matcher = SequenceMatcher(None, [x[0].casefold() for x in a], [x[0].casefold() for x in b], autojunk=False)
    if matcher.ratio() < 0.75:
        raise ValueError("edition alignment is too uncertain")
    ops = matcher.get_opcodes()
    records = []

    def add(kind, xs, ys, certain):
        if max(len(xs), len(ys)) > 40:
            certain = False
        core = {"kind": kind, "scr": xs, "judis": ys, "alignment": "anchored" if certain else "uncertain"}
        ident = digest(json.dumps(core, sort_keys=True).encode("utf-8"))
        records.append({"discrepancy_sha256": ident, **core, "reviewer_decision": None})

    for index, (tag, i, j, k, l) in enumerate(ops):
        if tag == "equal":
            for x, y in zip(a[i:j], b[k:l]):
                if x[0] != y[0]:
                    add("case_or_spelling", [x], [y], j - i >= 4)
                if x[4] != y[4]:
                    add("spacing_or_linebreak", [x], [y], j - i >= 4)
            continue
        xs, ys = a[i:j], b[k:l]
        anchors = (0 < index < len(ops) - 1 and ops[index - 1][0] == ops[index + 1][0] == "equal"
                   and ops[index - 1][2] - ops[index - 1][1] >= 3
                   and ops[index + 1][2] - ops[index + 1][1] >= 3)
        kind = ("punctuation" if all(not re.search(r"\w", x[0]) for x in xs + ys) else
                "word_in_one_edition" if tag != "replace" else "word_or_segmentation")
        add(kind, xs, ys, anchors)
    return {"token_counts": [len(a), len(b)], "alignment_ratio": matcher.ratio(),
            "counts": Counter(r["kind"] for r in records),
            "uncertain_discrepancies": sum(r["alignment"] == "uncertain" for r in records),
            "discrepancies": records}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("scr_ocr", "scr_receipt", "judis_pdf", "output"):
        cli.add_argument(key, type=Path)
    a = cli.parse_args()
    if pypdf.__version__ != "7.4.1":
        cli.error("Expected pypdf 7.4.1.")
    raw = read(a.judis_pdf, 2_000_000, JUDIS)
    pdf = pypdf.PdfReader(io.BytesIO(raw))
    if len(pdf.pages) != 4:
        cli.error("Unexpected JUDIS source length")
    alt = judis_spans([page.extract_text() or "" for page in pdf.pages])
    receipt = json.loads(read(a.scr_receipt, 64_000))
    original = read_scr(read(a.scr_ocr, 64_000, OCR).decode("utf-8").splitlines(), receipt)
    result = compare(original, alt)
    with a.output.open("x", encoding="utf-8") as f:
        json.dump({"schema_version": 1, "status": "review_only", "judis_url": URL,
                   "judis_pdf_sha256": JUDIS, "scr_pdf_sha256": SCR, "scr_ocr_sha256": OCR,
                   "scr_regions": receipt["regions"], "token_fields": ["lexeme", "page", "line", "column", "preceding_spacing"],
                   "pypdf_version": pypdf.__version__, **result}, f, ensure_ascii=False, indent=2)
    print({k: v for k, v in result.items() if k != "discrepancies"})


if __name__ == "__main__":
    main()
