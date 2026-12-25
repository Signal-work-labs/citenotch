import json
import re
from copy import deepcopy

import pytest

from claimcheck import Corpus
from claimcheck.corpus import Case
from claimcheck.treatment import ReviewedGraph, candidate_edges, sha, verify_original_pages
from test_pdf import make_pdf
from test_web import Site

EXCERPT="The fictional court referred to Fictional Alder v. Cedar, 2025 INSC 1111, in this example."


@pytest.fixture
def reviewed(tmp_path):
    cited=Case("a","Fictional Alder v. Cedar",["2025 insc 1111"],"Fictional court",2025,"Synthetic original holding.",
               synthetic=True,decision_date="2025-01-01")
    citing=Case("b","Fictional Fir v. Pine",["2026 insc 2222"],"Fictional court",2026,EXCERPT,
                synthetic=True,decision_date="2026-02-01")
    corpus=Corpus([cited,citing])
    pdf=make_pdf(EXCERPT)
    digest=sha(pdf)
    (tmp_path/(digest+".pdf")).write_bytes(pdf)
    edge=dict(cited="2025 insc 1111",citing="2026 insc 2222",treatment="referred",excerpt=EXCERPT,
              cited_text_sha256=sha(cited.text.encode()),citing_text_sha256=sha(citing.text.encode()),
              official_pdf_url="",official_pdf_sha256=digest,pdf_page=1,
              reviewed_at="2025-01-01T00:00:00Z",reviewer_ref="fixture-review-1")
    manifest={"version":1,"scope":"fictional","corpus_sha256":corpus.snapshot_sha256,"edges":[edge]}
    return corpus,manifest


def load(tmp_path,corpus,manifest):
    raw=json.dumps(manifest).encode()
    p=tmp_path/"review.json";p.write_bytes(raw)
    return ReviewedGraph.load(corpus,p,sha(raw))


def test_reviewed_edge_and_original_page(tmp_path,reviewed):
    corpus,manifest=reviewed
    graph=load(tmp_path,corpus,manifest)
    assert verify_original_pages(graph,tmp_path)==1
    assert graph.for_case(corpus.cases[0])[0].treatment=="referred"
    assert graph.scope=="fictional"
    draft=candidate_edges(corpus,"2025 insc 1111")
    assert len(draft["edges"])==1 and draft["edges"][0]["treatment"]==""
    with pytest.raises(ValueError):
        load(tmp_path,corpus,draft)


@pytest.mark.parametrize("field,value",[("reviewer_ref",""),("treatment","good law"),("excerpt","Fabricated quotation, 2025 INSC 1111."),
    ("citing_text_sha256","0"*64),("official_pdf_sha256","wrong"),("pdf_page",0),("reviewed_at","2099-01-01T00:00:00Z"),
    ("cited","2025 insc 9999")])
def test_unsafe_reviewed_edges_fail_closed(tmp_path,reviewed,field,value):
    corpus,manifest=reviewed;manifest["edges"][0][field]=value
    with pytest.raises(ValueError):load(tmp_path,corpus,manifest)


def test_treatment_integrity_and_reader(tmp_path,reviewed,monkeypatch):
    corpus,manifest=reviewed
    graph=load(tmp_path,corpus,manifest)
    p=tmp_path/"review.json"
    with pytest.raises(ValueError):ReviewedGraph.load(corpus,p,"0"*64)
    bad=deepcopy(manifest);bad["edges"].append(deepcopy(bad["edges"][0]))
    with pytest.raises(ValueError):load(tmp_path,corpus,bad)
    bad=deepcopy(manifest);bad["corpus_sha256"]="0"*64
    with pytest.raises(ValueError):load(tmp_path,corpus,bad)
    raw=json.dumps(manifest).encode();p.write_bytes(raw)
    monkeypatch.setenv("CLAIMCHECK_TREATMENT_PATH",str(p));monkeypatch.setenv("CLAIMCHECK_TREATMENT_SHA256",sha(raw))
    site=Site(tmp_path,corpus)
    try:
        cookie=site.sign_in("junior@firm.in")
        _,body,_=site.call("/judgments?kind=citation&q=2025+INSC+1111",cookie=cookie)
        path=re.search(r'href="(/judgments/[0-9a-f]{32})"',body)[1]
        code,body,_=site.call(path+"/citations",cookie=cookie)
        assert code==200 and "Reviewer-supplied relationship:</strong> referred" in body
        assert "Authority status: Unknown." in body and "Fictional review example" in body
        assert "not an overall good-law determination" in body
    finally:
        site.server.shutdown();site.server.server_close()


def test_original_pdf_wrong_page_is_rejected(tmp_path,reviewed):
    corpus,manifest=reviewed
    manifest["edges"][0]["pdf_page"]=2
    graph=load(tmp_path,corpus,manifest)
    with pytest.raises(ValueError):verify_original_pages(graph,tmp_path)



def test_duplicate_fields_and_boolean_version_fail_closed(tmp_path, reviewed):
    corpus, manifest = reviewed
    raw = json.dumps(manifest).replace('"version": 1', '"version": 2, "version": 1').encode()
    path = tmp_path / "ambiguous.json"
    path.write_bytes(raw)
    with pytest.raises(ValueError, match="Duplicate"):
        ReviewedGraph.load(corpus, path, sha(raw))
    manifest["version"] = True
    with pytest.raises(ValueError):
        load(tmp_path, corpus, manifest)


def test_original_pdf_bytes_cannot_be_substituted(tmp_path, reviewed):
    corpus, manifest = reviewed
    graph = load(tmp_path, corpus, manifest)
    path = tmp_path / (manifest["edges"][0]["official_pdf_sha256"] + ".pdf")
    path.write_bytes(make_pdf(EXCERPT + " An altered fictional source."))
    with pytest.raises(ValueError, match="differs"):
        verify_original_pages(graph, tmp_path)


@pytest.mark.parametrize("configured", [None, "bad-pin", "deeply-nested"])
def test_unavailable_graph_never_labels_or_blocks_brief_checks(tmp_path, reviewed, monkeypatch, configured):
    corpus, manifest = reviewed
    if configured:
        raw = (b"[" * 4000 + b"0" + b"]" * 4000 if configured == "deeply-nested"
               else json.dumps(manifest).encode())
        path = tmp_path / "review.json"
        path.write_bytes(raw)
        monkeypatch.setenv("CLAIMCHECK_TREATMENT_PATH", str(path))
        monkeypatch.setenv("CLAIMCHECK_TREATMENT_SHA256", sha(raw) if configured == "deeply-nested" else "0" * 64)
    else:
        monkeypatch.delenv("CLAIMCHECK_TREATMENT_PATH", raising=False)
        monkeypatch.delenv("CLAIMCHECK_TREATMENT_SHA256", raising=False)
    site = Site(tmp_path, corpus)
    try:
        cookie = site.sign_in("junior@firm.in")
        _, body, _ = site.call("/judgments?kind=citation&q=2025+INSC+1111", cookie=cookie)
        target = re.search(r'href="(/judgments/[0-9a-f]{32})"', body)[1]
        code, body, _ = site.call(target + "/citations", cookie=cookie)
        assert code == 200 and "Authority status: Unknown." in body
        assert "Reviewer-supplied relationship:" not in body
        assert ("artifact unavailable" if configured else "artifact not configured") in body
        code, _, _ = site.call("/quick-check", {"citation": "2025 INSC 1111"}, cookie=cookie)
        assert code == 200
    finally:
        site.server.shutdown()
        site.server.server_close()
