import hashlib
import json
from pathlib import Path

import pytest

from claimcheck import judis_preview


def test_recipes_match_expanded_routes():
    path = Path(__file__).resolve().parents[1] / "scripts" / "review_recipes" / "judis-preview-expansion.json"
    recipes = json.loads(path.read_text())
    assert len(recipes) == 11
    assert len({r["archive_id"] for r in recipes}) == 11
    assert len({r["neutral"] for r in recipes}) == 11
    assert all(judis_preview.IDS[r["neutral"]] == r["jid"] for r in recipes)
    assert "2007 INSC 558" not in judis_preview.IDS   # paired opinion not reviewed
    assert "2008 INSC 560" not in judis_preview.IDS   # printed SCR volume differs
    assert "2009 INSC 830" not in judis_preview.IDS   # appeal year differs


def test_expansion_refuses_wrong_identity_or_page_boundaries(monkeypatch):
    pytest.importorskip("pypdf")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from build_judis_preview_expansion import extract, validate_claim

    def digest(text):
        return hashlib.sha256(text.encode()).hexdigest()

    recipe = {
        "pages": 2, "start_nonempty_line_index": 4, "neutral": "2008 INSC 184",
        "decision_date": "2008-02-13",
        "official_header_sha256": digest("DATE OF JUDGMENT: 13/02/2008\nJUDGMENT:\nJ U D G M E N T"),
        "first_body_sha256": digest("Judge byline"),
        "final_body_sha256": digest("Matter dismissed."),
    }
    claim = {"status": "matched_identity", "neutral": recipe["neutral"], "decision_date": recipe["decision_date"],
             "official_rows": [{"neutral": recipe["neutral"], "decision_date": recipe["decision_date"]}]}
    validate_claim(claim, recipe)
    with pytest.raises(ValueError, match="identity"):
        validate_claim(dict(claim, official_rows=[dict(claim["official_rows"][0], neutral="2008 INSC 185")]), recipe)
    first = ("http://JUDIS.NIC.IN SUPREME COURT OF INDIA Page 1 of 2\n\n"
             "DATE OF JUDGMENT: 13/02/2008\nJUDGMENT:\nJ U D G M E N T\nJudge byline\nReasons.")
    last = "http://JUDIS.NIC.IN SUPREME COURT OF INDIA Page 2 of 2\nMatter dismissed."
    assert extract([first, last], recipe)[0]["first_line"] == 6
    for pages in ([first, last.replace("Page 2", "Page 1")], [first, last + "\nExtra"], [first],
                  [first.replace("13/02", "14/02"), last], [first, last.replace("Matter", "HEADNOTE:\nMatter")]):
        with pytest.raises(ValueError):
            extract(pages, recipe)
