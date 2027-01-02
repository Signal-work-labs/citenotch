import json
import re
import sqlite3
from pathlib import Path
from urllib.parse import urlencode

import pytest

from claimcheck import Corpus
from claimcheck.corpus import ARCHIVE, Case
from claimcheck import case_research as cr
from claimcheck.research_web import ResearchIndex
from test_historical_web import catalog
from test_web import Site


@pytest.fixture
def case_site(tmp_path,catalog):
    # Fictional contents for route/source-policy tests. The recognizable archive
    # source field simulates a real admitted indexed record without contacting it.
    linked=Case('2026_2_47_61','Fixture Linked Ltd v. Fixture Party',['2026 insc 22','2026 2 scr 47'],
                'Supreme Court of India',2026,'First paragraph.\n\nA reasonable opportunity for hearing follows the rule of natural justice. <script>escaped</script>.\n\nFinal paragraph.',source=ARCHIVE,decision_date='2026-01-06')
    unlinked=Case('b','Fixture Unlinked v. Other',['2025 insc 200'],'Supreme Court of India',2025,
                  'Natural justice includes opportunity for hearing. Unlinked secret fixture phrase.',decision_date='2025-01-06')
    high=Case('h','Fixture Fictional Court',['2024 insc 33'],'Fictional High Court',2024,
              'Natural justice requires hearing.',synthetic=True)
    blank=Case('empty','Fixture Metadata',['2025 insc 500'],'Supreme Court of India',2025,'')
    competing=Case('2026_2_62_70','Fixture Competing A',['2026 insc 999'],'Supreme Court of India',2026,
                   'Natural justice hearing. Conflicting source text.',source=ARCHIVE)
    competing2=Case('2026_2_71_80','Fixture Competing B',['2026 insc 999'],'Supreme Court of India',2026,
                   'Natural justice hearing. Competing second source.',source=ARCHIVE)
    # FTS DB executes the production-style path, not only the in-memory fixture.
    path=tmp_path/'corpus.db';Corpus([linked,unlinked,high,blank,competing,competing2]).write_db(path)
    corpus=Corpus.open(path);site=Site(tmp_path,corpus,historical_catalog=catalog)
    a=site.sign_in('junior@firm.in');b=site.sign_in('boss@firm.in')
    try:yield site,a,b,path,corpus
    finally:site.server.shutdown();site.server.server_close();corpus._db.close()


def search(site,cookie,kind,q,**kwargs):
    return site.call('/judgments?'+urlencode({'kind':kind,'q':q,**kwargs}),cookie=cookie)


def add(site,cookie,path,item,back):
    _,body,_=site.call(path,cookie=cookie)
    proof=re.search(r'name="csrf" value="([0-9a-f]{64})"',body)[1]
    return site.call(cr.SHORTLIST,{'action':'add','item':item,'csrf':proof,'back':back},cookie=cookie)


def test_issue_phrase_filters_source_status_and_exact_passage(case_site):
    site,a,_,path,corpus=case_site
    before=path.read_bytes()
    code,body,headers=search(site,a,'issue','natural justice hearing')
    assert code==200 and headers['Cache-Control']=='no-store'
    assert 'Fixture Linked' in body and 'Fixture Unlinked' in body and 'Fixture Fictional Court' in body
    assert 'Archive-linked indexed text' in body and 'Fictional sample' in body
    assert 'Indexed record · source link unavailable' in body and 'Excerpt withheld' in body
    assert 'Unlinked secret fixture phrase' not in body and 'Conflicting source text' not in body and 'Competing second source' not in body
    assert '<script>escaped</script>' not in body and '&lt;script&gt;escaped&lt;/script&gt;' in body
    result=re.search(r'href="(/judgments/[0-9a-f]{32}\?part=\d+&amp;span=\d+%3A\d+#located-extract)"',body)[1].replace('&amp;','&')
    code,reader,_=site.call(result,cookie=a)
    assert code==200 and 'Located extracted passage' in reader and 'not a court pinpoint' in reader
    assert 'A reasonable opportunity for hearing follows the rule of natural justice.' in reader
    assert site.call(result.replace('span=','span=99999999%3A'),cookie=a)[0]==400
    code,b,_=search(site,a,'phrase','reasonable opportunity for hearing',court='Supreme Court of India',year='2026')
    assert code==200 and 'Exact normalized word sequence' in b and 'Fixture Linked' in b and 'Fixture Unlinked' not in b
    assert 'Fixture Fictional Court' not in b
    assert search(site,a,'phrase','hearing natural justice')[1].count('No matching indexed record')==1
    code,b,_=search(site,a,'citation','2026 INSC 999')
    assert code==200 and 'Fixture Competing A' in b and 'Fixture Competing B' in b and 'No unique supported citation to save.' in b
    assert search(site,a,'issue','a and the')[0]==400
    assert search(site,a,'phrase','one')[0]==400
    assert search(site,a,'issue','justice',court='Invalid')[0]==400
    assert search(site,a,'issue','justice',year='202x')[0]==400
    assert site.call('/judgments?kind=issue&q=justice&q=hearing',cookie=a)[0]==400
    assert path.read_bytes()==before


def test_catalog_exact_metadata_official_only(case_site):
    site,a,_,_,_=case_site
    code,body,_=search(site,a,'citation','1952 INSC 13')
    assert code==200 and 'Exact historical catalog matches' in body and 'Historical metadata only' in body
    assert '1952 INSC 13' in body and 'Not eligible for quotation verification' in body and 'Open official register locator' in body
    assert 'research-passage' not in body.split('<main',1)[1]
    assert 'catalog:1952 INSC 13' in body


def test_shortlist_private_citation_handoff_and_csrf(case_site):
    site,a,b,_,corpus=case_site
    query=urlencode({'kind':'issue','q':'natural justice hearing','court':'Supreme Court of India','year':'2026'})
    path='/judgments?'+query
    _,body,_=site.call(path,cookie=a)
    item=re.search(r'name="item" value="(case:[0-9a-f]{32})"',body)[1]
    proof=re.search(r'name="csrf" value="([0-9a-f]{64})"',body)[1]
    request={'action':'add','item':item,'csrf':proof,'back':query}
    assert site.call(cr.SHORTLIST,request)[0]==401
    assert site.call(cr.SHORTLIST,request,cookie=b)[0]==403
    assert site.call(cr.SHORTLIST,request,cookie=a,Origin='https://other.example')[0]==403
    assert site.call(cr.SHORTLIST,{**request,'back':'https://other.example'},cookie=a)[0]==400
    assert site.call(cr.SHORTLIST,{**request,'item':'case:'+'f'*32},cookie=a)[0]==400
    assert site.call(cr.SHORTLIST,{**request,'unknown':'private brief'},cookie=a)[0]==400
    code,_,headers=site.call(cr.SHORTLIST,request,cookie=a)
    assert code==303 and headers['Location'].startswith('/judgments?') and headers['Location'].endswith('#research-shortlist')
    assert site.call(cr.SHORTLIST,request,cookie=a)[0]==303 # idempotent
    assert 'My citation shortlist (1/20)' in site.call('/judgments',cookie=a)[1]
    assert 'My citation shortlist (0/20)' in site.call('/judgments',cookie=b)[1]
    assert site.call('/?research=1',cookie=b)[0]==303
    # Metadata-only exact catalog citation can be carried as a citation, not text.
    catq=urlencode({'kind':'citation','q':'1952 INSC 13'})
    assert add(site,a,'/judgments?'+catq,'catalog:1952 INSC 13',catq)[0]==303
    code,home,headers=site.call('/?research=1',cookie=a)
    assert code==200 and headers['Cache-Control']=='no-store' and 'Loaded your research shortlist' in home
    textarea=re.search(r'<textarea id="text".*?>(.*?)</textarea>',home,re.S)[1]
    assert textarea=='2026 INSC 22.\n1952 INSC 13.'
    assert 'natural justice' not in textarea
    code,body,_=site.call('/check',textarea.encode(),cookie=a,Accept='application/json')
    assert code==200 and len(json.loads(body)['report']['findings'])==2
    with sqlite3.connect(site.accounts.path) as db:
        records=db.execute('SELECT item,citation FROM case_research_shortlist').fetchall()
    assert len(records)==2 and all('justice' not in repr(r) and 'Fixture' not in repr(r) for r in records)
    # Cross-owner remove cannot remove the owner's entry, even with valid own proof.
    _,other,_=site.call(path,cookie=b)
    bproof=re.search(r'name="csrf" value="([0-9a-f]{64})"',other)[1]
    assert site.call(cr.SHORTLIST,{**request,'action':'remove','csrf':bproof},cookie=b)[0]==303
    assert 'My citation shortlist (2/20)' in site.call('/judgments',cookie=a)[1]
    assert site.call(cr.SHORTLIST,{**request,'action':'remove'},cookie=a)[0]==303
    assert 'My citation shortlist (1/20)' in site.call('/judgments',cookie=a)[1]


def test_query_candidate_and_passage_bounds(monkeypatch):
    cases=[Case(str(n),f'Fixture {n}',['2025 insc '+str(n+1)],'Fictional court',2025,'natural justice hearing',synthetic=True) for n in range(12)]
    i=ResearchIndex(Corpus(cases));monkeypatch.setattr(cr,'MAX_CANDIDATES',3)
    hits,limited=cr.text_search(i,cr.Query('issue','natural justice hearing'))
    assert limited and len(hits)==3
    monkeypatch.setattr(cr,'MAX_CASE_CHARS',2)
    assert cr.text_search(i,cr.Query('issue','natural justice hearing'))==([],True)
    assert cr._find_passage('natural '+'x '*300+'justice hearing',['natural','justice','hearing'],phrase=False) is None
    p=cr._find_passage('prefix  Natural JUSTICE hearing suffix',['natural','justice','hearing'],phrase=True)
    assert p and 'Natural JUSTICE hearing' in p.text


def test_shortlist_cap_duplicate_and_stale_snapshot_fail_closed(case_site,monkeypatch):
    site,a,_,_,corpus=case_site
    monkeypatch.setattr(cr,'MAX_SAVED',1)
    index=ResearchIndex(corpus); shortlist=cr.Shortlist(site.accounts.path,index,None)
    owner=next(u.id for u in site.accounts.users() if u.email=='junior@firm.in')
    first='case:'+index.ids[id(corpus.cases[0])]
    second='case:'+index.ids[id(corpus.cases[1])]
    proof=shortlist.csrf('synthetic-token')
    shortlist.change(owner,'add',first,proof,'synthetic-token')
    shortlist.change(owner,'add',first,proof,'synthetic-token')
    with pytest.raises(cr.ShortlistError,match='Save up to 1 citations'):
        shortlist.change(owner,'add',second,proof,'synthetic-token')
    assert shortlist.brief_text(owner)=='2026 INSC 22.'
    # Simulates a newly loaded corpus snapshot in which the pinned case no
    # longer resolves. The previous selection is retained but not carried.
    index.keys.pop(first[5:])
    assert shortlist.list(owner)[0]['resolved'] is None
    assert shortlist.brief_text(owner)==''
    shortlist.change(owner,'remove',first,proof,'synthetic-token')
    assert shortlist.list(owner)==[]
