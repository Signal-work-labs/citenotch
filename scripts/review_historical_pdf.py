"""Offline historical PDF review receipt; never imports or emits judgment text."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
from pathlib import Path

from pypdf import PdfReader

from ingest_insc import has_scr_running_folio

MAX_BYTES = 8 * 1024 * 1024
MAX_PAGES = 40


def classify(y: float, bottom: float, height: float, rotated: bool) -> str:
    if rotated or not all(math.isfinite(x) for x in (y, bottom, height)) or height <= 0:
        return "unknown"
    position = (y - bottom) / height
    if not 0 <= position <= 1:
        return "unknown"
    return "page-edge" if position <= 0.10 or position >= 0.90 else "interior"


def inspect(data: bytes, expected: str) -> dict:
    digest = hashlib.sha256(data).hexdigest()
    if len(data) > MAX_BYTES or not data.startswith(b"%PDF-") or digest != expected:
        raise ValueError("PDF size, signature, or pinned digest not valid")
    pdf = PdfReader(io.BytesIO(data))
    if pdf.is_encrypted or not 1 <= len(pdf.pages) <= MAX_PAGES:
        raise ValueError("encrypted PDF or unsupported page count")
    pages = []
    for index, page in enumerate(pdf.pages, 1):
        matches: list[str] = []
        bottom = float(page.cropbox.bottom)
        height = float(page.cropbox.height)

        def observe(text, cm, tm, _font, _size):
            if has_scr_running_folio(text):
                y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                matches.append(classify(y, bottom, height, bool(page.rotation) or bool(cm[1] or cm[2])))

        try:
            extracted = page.extract_text(visitor_text=observe) or ""
            pages.append({"pdf_page": index, "characters": len(extracted),
                          "folio_in_extracted_text": has_scr_running_folio(extracted),
                          "observed_folio_positions": matches})
        except Exception:
            pages.append({"pdf_page": index, "failure": "page extraction failed"})
    return {"pdf_sha256": digest, "status": "manual_review_required",
            "reason": "Page coordinates are hints, not verified judgment boundaries.",
            "pages": pages}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    try:
        with args.pdf.open("rb") as stream:
            report = inspect(stream.read(MAX_BYTES + 1), args.sha256)
    except Exception as error:
        parser.exit(2, f"PDF held: {type(error).__name__}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
