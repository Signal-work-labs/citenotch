import re
from urllib.parse import urlencode

import pytest

from claimcheck import Corpus
from claimcheck.corpus import Case
from test_web import Site


@pytest.fixture
def research_site(tmp_path):
    case = Case("a", "Fictional Case A v. Case B", ["2025 insc 1113"], "Fictional court", 2025,
                "The fictional court must inspect the loading dock for hidden hazards.\n\n"
                "<script>unsafe</script> Another fictional paragraph.",
                synthetic=True, decision_date="2025-01-03")
    second = Case("b", "Fictional Case C v. Case D", ["2025 insc 2222", "2025 insc 3333"], "Fictional court",
                  2026, "The later fictional record mentions Fictional Case A v. Case B, 2025 INSC 1113.", synthetic=True, decision_date="2026-01-03")
    third = Case("c", "Fictional Case E v. Case F", ["2025 insc 3333"], "Fictional court", 2025,
                 "Other unrelated text.", synthetic=True)
    empty = Case("d", "Fictional metadata", ["2025 insc 4444"], "Fictional court", 2025, "", synthetic=True)
    app = Site(tmp_path, Corpus([case, second, third, empty]))
    cookie = app.sign_in("junior@firm.in")
    try:
        yield app, cookie
    finally:
        app.server.shutdown()
        app.server.server_close()


def test_research_routes_require_auth_and_csrf(research_site):
    app, cookie = research_site
    assert app.call("/quick-check")[0] == 303
    assert app.call("/quick-check", {"citation": "2025 INSC 1113"})[0] == 401
    assert app.call("/judgments")[0] == 303
    assert app.call("/quick-check", {"citation": "2025 INSC 1113"}, cookie=cookie,
                    Origin="https://other.example")[0] == 403
    assert "Quick citation" in app.call("/", cookie=cookie)[1]
    assert "Judgment search" in app.call("/", cookie=cookie)[1]


def test_quick_check_quote_and_ambiguity(research_site):
    app, cookie = research_site
    def check(citation, quote=""):
        return app.call("/quick-check", {"citation":citation,"quote":quote}, cookie=cookie)
    assert "Lookup only" in check("2025 INSC 1113")[1]
    code, text, _ = check("2025 INSC 1113", "The fictional court must inspect the loading dock for hidden hazards.")
    assert code == 200 and "Verified" in text and "word for word" in text
    assert "Quote mismatch" in check("2025 INSC 1113", "The fictional court may inspect the loading dock for hidden hazards.")[1]
    assert "several cases share this citation" in check("2025 INSC 3333")[1]
    assert "not in the corpus" in check("2025 INSC 9999")[1]
    assert "no indexed text is available" in check("2025 INSC 4444", "quoted words test")[1]
    assert "Possible case records" in check("Fictional Case A")[1]
    assert check("2025 INSC 1113", "two words")[0] == 400
    assert check("2025 INSC 1113", "x"*1001)[0] == 400


def test_reverse_quote_and_reader_content(research_site):
    app,cookie = research_site
    code, result, _ = app.call("/quick-check", {"citation":"","quote":"fictional court must inspect the loading dock"}, cookie=cookie)
    assert code == 200 and "Possible source passages" in result and "Fictional Case A" in result
    assert "not a finding" in result
    path = re.search(r'href="(/judgments/[0-9a-f]{32})"', result)[1]
    code, body, headers = app.call(path, cookie=cookie)
    assert code == 200 and "&lt;script&gt;unsafe&lt;/script&gt;" in body and "<script>unsafe" not in body
    assert "not court page or paragraph numbers" in body and headers["Cache-Control"] == "no-store"
    assert "Matching extracted text parts" in app.call(path + "?term=loading", cookie=cookie)[1]
    assert app.call(path + "?part=2", cookie=cookie)[0] == 404
    assert app.call(path + "?path=/etc/passwd", cookie=cookie)[0] == 400
    assert app.call(path)[0] == 303


@pytest.mark.parametrize("kind,query,label", [
    ("citation","2025 INSC 3333","Fictional Case E"),
    ("name","Fictional Case C","Fictional Case C"),
    ("year","2025","Fictional Case A"),
    ("date","2025-01-03","Fictional Case A"),
])
def test_judgment_search_modes(research_site, kind, query, label):
    app,cookie=research_site
    code, body, _=app.call("/judgments?"+urlencode({"kind":kind,"q":query}),cookie=cookie)
    assert code==200 and label in body
    assert "historical metadata catalog" in body
    assert "<script>unsafe" not in body


def test_judgment_invalid_search_does_not_claim_nonexistence(research_site):
    app,cookie=research_site
    assert app.call("/judgments?kind=date&q=2025-02-30",cookie=cookie)[0]==400
    assert app.call("/judgments?kind=name&q=a&q=b",cookie=cookie)[0]==400
    code,body,_=app.call("/judgments?kind=name&q=Unknown+Case",cookie=cookie)
    assert code==200 and "does not establish" in body

def test_later_mentions_are_evidence_not_legal_status(research_site):
    app,cookie=research_site
    _, body, _ = app.call("/judgments?kind=citation&q=2025+INSC+1113",cookie=cookie)
    path=re.search(r'href="(/judgments/[0-9a-f]{32})"',body)[1]
    code, body, _=app.call(path+"/citations",cookie=cookie)
    assert code==200 and "Authority status: Unknown." in body
    assert "Fictional Case C" in body and "Unclassified citation mention" in body
    assert "cannot establish" in body and "Fictional Case E" not in body
    assert app.call(path+"/citations")[0]==303
