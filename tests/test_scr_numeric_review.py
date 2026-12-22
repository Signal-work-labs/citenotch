import runpy
from pathlib import Path

import pytest

mod = runpy.run_path(str(Path(__file__).parents[1] / "scripts/apply_scr_numeric_review.py"))
apply, digest = mod["apply"], mod["digest"]


@pytest.fixture
def args():
    pdf, ocr = b"pinned source", b"No. 1V of 1950\nArticle 166(1)"
    identity = dict(archive_id="scan", pdf_sha256=digest(pdf), ocr_sha256=digest(ocr))
    entry = dict(identity, status="ocr_candidate_pending_word_review",
                 regions=[dict(pdf_page=4, recognized_line_count=2, ocr_sha256=digest(ocr),
                               rectangle_top_left=[0.1, 0.1, 0.8, 0.8])])
    review = dict(pdf_page=4, line=1, column=5, before="1V", after="IV", decision="corrected",
                  scan_rectangle=[0.2, 0.2, 0.1, 0.05])
    return [pdf, ocr, dict(version=1, status="offline_review_only", entries=[entry]),
            dict(identity, version=1, reviews=[review])]


def test_exact_edit_and_no_promotion(args):
    result = apply(*args)
    assert result["draft_text"] == "No. IV of 1950\nArticle 166(1)"
    assert result["status"] == "review_only_not_quote_ready"
    assert result["review_counts"] == {"corrected": 1}


@pytest.mark.parametrize("change", ["pdf", "ocr", "page", "line", "rectangle", "overlap"])
def test_blocks_stale_or_ambiguous_spans(args, change):
    recipe = args[3]
    if change == "pdf":
        args[0] += b"!"
    elif change == "ocr":
        args[1] += b"!"
    elif change == "page":
        args[2]["entries"][0]["regions"][0]["ocr_sha256"] = "0" * 64
    elif change == "line":
        recipe["reviews"][0]["column"] = 6
    elif change == "rectangle":
        recipe["reviews"][0]["scan_rectangle"][0] = 0
    else:
        recipe["reviews"].append(recipe["reviews"][0].copy())
    with pytest.raises(ValueError):
        apply(*args)


def test_hold_does_not_mutate_ocr(args):
    args[3]["reviews"][0].update(decision="held", after=None, reason="unclear scan")
    result = apply(*args)
    assert result["draft_text"] == args[1].decode()
    assert result["review_counts"] == {"held": 1}
