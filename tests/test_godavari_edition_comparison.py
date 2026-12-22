import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    compare = importlib.import_module("compare_godavari_editions")
finally:
    sys.path.pop(0)


def test_edition_hash_and_body_boundary_fail_closed(tmp_path):
    doc = tmp_path / "different.pdf"
    doc.write_bytes(b"%PDF- wrong edition")
    with pytest.raises(ValueError, match="edition digest"):
        compare.read(doc, 1000, compare.JUDIS)
    opening = "Bose J.-This is a habeas corpus petition under"
    pages = ["headnote", f"JUDGMENT:\n{opening}\nrest", "further reasons",
             f"conclusion\n{compare.END}\neditor's summary"]
    bounded = compare.judis_spans(pages)
    assert bounded[0] == (2, 2, opening)
    assert bounded[-1] == (4, 2, compare.END)
    with pytest.raises(ValueError, match="ambiguous"):
        compare.judis_spans([pages[0], opening + "\n" + opening, *pages[2:]])


def test_discrepancies_keep_source_position_and_no_decision():
    a = [(2, 9, "Long opening context with several identical words before this wrong token, and several words after.")]
    b = [(3, 5, "Long opening context with several identical words before this right token; and several words after.")]
    result = compare.compare(a, b)
    assert result["counts"]["word_or_segmentation"] == 1
    assert result["counts"]["punctuation"] == 1
    word = next(row for row in result["discrepancies"] if row["kind"] == "word_or_segmentation")
    assert word["scr"][0][1:3] == (2, 9) and word["judis"][0][1:3] == (3, 5)
    assert word["reviewer_decision"] is None and len(word["discrepancy_sha256"]) == 64
    with pytest.raises(ValueError, match="uncertain"):
        compare.compare(a, [(4, 2, "Unrelated source")])
