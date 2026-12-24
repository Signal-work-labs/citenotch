"""Single-use web document parser. The parent enforces a wall-clock deadline."""
from __future__ import annotations

import json
import sys
import os
from pathlib import Path


def _limit_process() -> None:
    try:
        import resource
    except ImportError:  # Non-POSIX platforms still use the parent deadline.
        return
    for key, ceiling in (("RLIMIT_AS", 512 * 1024 * 1024), ("RLIMIT_CPU", 10), ("RLIMIT_CORE", 0)):
        # macOS exposes RLIMIT_AS but does not reliably enforce it on all kernels.
        # Keep CPU and wall time bounded there; use Linux for a hard memory cap.
        if key == "RLIMIT_AS" and sys.platform == "darwin":
            continue
        kind = getattr(resource, key, None)
        if kind is None:
            continue
        previous_soft, previous_hard = resource.getrlimit(kind)
        candidates = [n for n in (previous_soft, previous_hard, ceiling) if n != resource.RLIM_INFINITY]
        limit = min(candidates)
        resource.setrlimit(kind, (limit, limit))


def main() -> None:
    _limit_process()
    from .web import BadInput, MAX_UPLOAD, _read_pdf, read_document

    raw = sys.stdin.buffer.read(MAX_UPLOAD + 1)
    try:
        if len(raw) > MAX_UPLOAD:
            raise BadInput("The file is too large (limit 5 MB).")
        if raw.startswith(b"%PDF-"):
            if os.environ.get("CITENOTCH_OCR_RAM"):
                from .ocr import LocalOCR
                from .pdf import PDFInputError, read_pdf
                from .web import MAX_TEXT
                try:
                    engine = LocalOCR(raw, Path(os.environ["CITENOTCH_OCR_RAM"]))
                    pdf = read_pdf(raw, MAX_TEXT, ocr=engine.page)
                except (ValueError, PDFInputError) as exc:
                    raise BadInput(str(exc)) from None
            else:
                pdf = _read_pdf(raw)
            result = {"text": pdf.text, "pdf": {
                "page_offsets": pdf.page_offsets, "unreadable_pages": pdf.unreadable_pages,
                "skipped_running_headers": pdf.skipped_running_headers,
                "ocr_pages": pdf.ocr_pages,
            }}
        else:
            result = {"text": read_document(raw), "pdf": None}
    except BadInput as exc:
        result = {"error": str(exc)}
    sys.stdout.write(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
