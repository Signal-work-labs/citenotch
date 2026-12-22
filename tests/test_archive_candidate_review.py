import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    review = importlib.import_module("review_archive_candidates")
finally:
    sys.path.pop(0)

ROW = {"archive_id": "1953_1_100_104", "decision_date": "1953-02-27",
       "status": "matched_identity", "archive_copies": [{"partition": 1952}, {"partition": 1953}]}


def test_differing_and_incomplete_copies_never_reach_parser():
    assert "disagree" in review.evaluate(ROW, {1952: (b"A", "x"), 1953: (b"B", "y")})["reason"]
    assert "missing" in review.evaluate(ROW, {1952: (b"A", "x")})["reason"]
    assert "identity" in review.evaluate(dict(ROW, status="conflicting_identity"), {})["reason"]


def test_human_review_not_automatically_promoted_and_no_text_leaked(monkeypatch):
    copies = {1952: (b"A", "x"), 1953: (b"A", "y")}
    monkeypatch.setattr(review, "bounded_document", lambda _: ["placeholder"])
    body = "Fictional reasoning contains relevant words. " * 30
    monkeypatch.setattr(review, "historical_body", lambda *_: (body, "bounded"))
    receipt = review.evaluate(ROW, copies)
    assert receipt["status"] == "mechanically_clean_candidate"
    assert receipt["human_source_review"] == "not_performed"
    assert body not in str(receipt) and len(receipt["candidate_text_sha256"]) == 64
    monkeypatch.setattr(review, "historical_body", lambda *_: (body + " SUPREME COURT REPORTS 899 oops", "bounded"))
    assert "folio" in review.evaluate(ROW, copies)["reason"]
    monkeypatch.setattr(review, "historical_body", lambda *_: (None, "no terminal marker"))
    assert review.evaluate(ROW, copies)["status"] == "held"
