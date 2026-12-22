import base64
import importlib
import sys
from pathlib import Path

import pytest


@pytest.fixture
def module(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    return importlib.import_module("build_scr_review_queue")


@pytest.fixture
def evidence(module):
    pdf, ocr = b"pinned edition", b"<script>bad</script> No. 1V"
    source = {"archive_id": "fake", "archive_member": "<img src=evil>", "neutral": "1952 INSC 1",
              "pdf_sha256": module.digest(pdf), "ocr_sha256": module.digest(ocr)}
    recipe = {**source, "version": 1, "reviews": [{
        "pdf_page": 1, "line": 1, "column": 26, "before": "1V", "after": "IV",
        "kind": "act", "decision": "corrected", "scan_rectangle": [0.2, 0.2, 0.4, 0.1],
    }]}
    receipt = {"status": "offline_review_only", "version": 1, "entries": [{
        **source, "status": "ocr_candidate_pending_word_review", "regions": [{
            "pdf_page": 1, "recognized_line_count": 1, "ocr_sha256": module.digest(ocr),
            "rectangle_top_left": [0.1, 0.1, 0.8, 0.8],
        }],
    }]}
    assert ocr[25:] == b"1V"
    return pdf, ocr, receipt, recipe


def test_offline_document_escapes_untrusted_sources(module, evidence):
    source, rows, clips = module.queue(*evidence)
    assert len(rows) == len(clips) == 1
    page = module.document(source, rows, clips, [base64.b64encode(module.PNG).decode()])
    assert "<script>" not in page and "&lt;script&gt;bad&lt;/script&gt;" in page
    assert "&lt;img src=evil&gt;" in page and "src=\"data:image/png;base64," in page
    assert "default-src 'none'" in page and "Not ready to quote" in page
    assert "No. IV" in page and "No. 1V" in page


def test_held_note_only_from_exact_pinned_case(module, evidence, monkeypatch):
    pdf, ocr, receipt, recipe = evidence
    recipe["reviews"][0].update(decision="held", after=None, reason="Missing note", kind="reporter_citation")
    monkeypatch.setitem(module.LINKS, ("fake", module.digest(pdf)), (1, "1V", [0.3, 0.9, 0.3, 0.03], "Note"))
    source, rows, clips = module.queue(*evidence)
    assert rows[0]["note"]["index"] == 1 and len(clips) == 2
    assert rows[0]["original_line"] == rows[0]["draft_line"]
    monkeypatch.delitem(module.LINKS, ("fake", module.digest(pdf)))
    _, rows, clips = module.queue(*evidence)
    assert "note" not in rows[0] and len(clips) == 1


def test_wrong_source_and_geometry_refused(module, evidence):
    pdf, ocr, receipt, recipe = evidence
    with pytest.raises(ValueError, match="stale"):
        module.queue(pdf+b"!", ocr, receipt, recipe)
    recipe["reviews"][0]["scan_rectangle"] = [0.0, 0.0, 0.6, 0.2]
    with pytest.raises(ValueError, match="outside OCR crop"):
        module.queue(*evidence)


def test_unsafe_or_missing_raster_rejected(module, evidence):
    sourced = module.queue(*evidence)
    for raster in ([], ["aHR0cHM6Ly9ldmlsLmNvbQ=="], ['" onerror="evil()']):
        with pytest.raises(ValueError):
            module.document(*sourced, raster)
