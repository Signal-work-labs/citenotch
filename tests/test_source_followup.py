import pytest
from claimcheck.extract import find_citations
from claimcheck.models import Claim, Finding, Status
from claimcheck.source_followup import historical_followups, MAX_LOOKUPS, MAX_FINDINGS, query_for, followup_html
from claimcheck import Corpus, Verifier
from claimcheck.corpus import Case
from test_historical_web import catalog


def missing(number):
    return Finding(Claim(find_citations(f"1952 INSC {number}")[0], "private text"),
                   Status.NOT_FOUND, .7, "unresolved")


def test_bound_lookup_and_deduplicate(catalog, monkeypatch):
    from claimcheck import source_followup
    orig = source_followup.lookup
    calls = []
    def lookup(db, kind, citation, **kwargs):
        calls.append(citation)
        return orig(db, kind, citation, **kwargs)
    monkeypatch.setattr(source_followup, "lookup", lookup)
    findings = [missing(n) for n in range(1, MAX_LOOKUPS+6)] + [missing(1)]
    items = historical_followups(catalog, findings)
    assert len(calls) == MAX_LOOKUPS
    assert items[0] == items[len(findings)-1]
    assert items[MAX_LOOKUPS]["state"] == "limited"
    assert all(f.status is Status.NOT_FOUND for f in findings)
    assert query_for("1952 1 supp scr 513") == ("scr", "[1952] SUPP. 1 SCR 513")
    assert query_for("1952 1 scc 513") is None


def test_bound_report_metadata(catalog):
    assert len(historical_followups(catalog, [missing(1)] * (MAX_FINDINGS + 5))) == MAX_FINDINGS


def test_missing_judgment_text_is_not_a_negative_quote_check():
    case = Case("missing", "Fictional v. Example", ["1952 insc 13"], "SC", 1952, "")
    citation = find_citations("1952 INSC 13")[0]
    claim = Claim(citation, "unavailable quote", ["Some words attributed to this court"])
    result = Verifier(Corpus([case])).check_claim(claim)
    assert result.status is Status.NEEDS_REVIEW
    assert "judgment text is unavailable" in result.reason and not result.evidence


def test_newer_sc_citation_can_open_official_search_without_brief_query():
    citation = find_citations("2025 INSC 9999")[0]
    finding = Finding(Claim(citation, "PRIVATE WORDS"), Status.NOT_FOUND, .7, "unresolved")
    html = followup_html(None, finding)
    assert "Search official e-SCR (new tab)" in html
    assert "PRIVATE WORDS" not in html and "9999" not in html
    assert "No exact judgment PDF is confirmed" in html
