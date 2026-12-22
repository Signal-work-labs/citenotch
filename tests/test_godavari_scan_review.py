import importlib
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    review = importlib.import_module("apply_godavari_scan_review")
finally:
    sys.path.pop(0)


def setup_case(monkeypatch):
    monkeypatch.setattr(review, "EDITS", ((2, 1, "befit", "benefit"),))
    monkeypatch.setattr(review, "read_scr", lambda lines, _: [(2, 1, lines[0])])
    source = {"regions": [{"pdf_page": 2}]}
    docket = {"status": "review_only", "scr_pdf_sha256": review.SCR,
              "scr_ocr_sha256": review.OCR, "judis_pdf_sha256": review.JUDIS,
              "scr_regions": source["regions"], "discrepancies": [{
                  "kind": "word_or_segmentation", "scr": [["befit", 2, 1, 5, " "]],
                  "judis": [["absolutely not trusted"]], "discrepancy_sha256": "derived"
              }]}
    return source, docket


def test_exact_scan_patch_never_uses_secondary_text(monkeypatch):
    source, docket = setup_case(monkeypatch)
    receipt = review.apply(["One befit here."], source, docket, "docket")
    assert receipt["draft_text"] == "One benefit here."
    assert receipt["status"] == "review_only_not_quote_ready"
    assert receipt["edits"][0]["discrepancy_sha256"] == "derived"
    assert receipt["independent_word_level_review_completed"] is False


def test_stale_ambiguous_and_wrong_docket_refuse(monkeypatch):
    source, docket = setup_case(monkeypatch)
    for content in ("One benefits here.", "One befit and befit here."):
        with pytest.raises(ValueError, match="stale or ambiguous"):
            review.apply([content], source, docket, "docket")
    with pytest.raises(ValueError, match="stale"):
        review.apply(["One befit here."], source, dict(docket, judis_pdf_sha256="different"), "docket")
    with pytest.raises(ValueError, match="discrepancy"):
        review.apply(["Moved befit here."], source, docket, "docket")
