"""Private case research over the existing text index and exact metadata catalog.

Search extracts lexical matches, never holdings or legal conclusions. An
unlinked index record or historical catalog match does not supply evidence.
"""
from __future__ import annotations

from collections import Counter, deque
from contextlib import closing, contextmanager
from dataclasses import dataclass
from hashlib import sha256
from html import escape
import hmac
import re
import sqlite3
from pathlib import Path
from urllib.parse import parse_qs, urlencode

from .corpus import Case, OFFICIAL_SEARCH
from .historical_catalog import NEUTRAL, lookup, open_catalog
from .research_web import CHUNK, MAX_QUERY, MAX_RESULTS, MAX_LOCATED_PASSAGE, READER, ResearchIndex, ResearchInput, _valid, single_citation
from .source_followup import query_for, _locator
from .textutil import STOPWORDS, words

SHORTLIST = READER + "/shortlist"
MAX_SAVED = 20
MAX_CANDIDATES = 100
MAX_CASE_CHARS = 1_000_000
MAX_SCAN_CHARS = 8_000_000
MAX_PASSAGE_CHARS = MAX_LOCATED_PASSAGE
MAX_TERM_WINDOW = 520
MAX_TERMS = 12
_WORD = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z]+)?")
_KEY = re.compile(r"case:[0-9a-f]{32}|catalog:(?:19[5-9][0-9]|200[0-9]|201[0-3]) INSC [1-9][0-9]{0,5}")
MODES = {"issue":"Legal issue / keywords", "phrase":"Exact word sequence", "citation":"Exact citation",
         "name":"Case name", "date":"Decision date", "year":"Decision year"}


@dataclass(frozen=True)
class Query:
    kind: str = "issue"
    q: str = ""
    court: str = ""
    year: str = ""

    def encoded(self) -> str:
        return urlencode({"kind":self.kind,"q":self.q,"court":self.court,"year":self.year}) if self.q else ""

    def retains(self, case: Case) -> bool:
        return (not self.court or case.court == self.court) and (not self.year or case.year == int(self.year))


def parse_query(raw: str, courts: set[str]) -> Query:
    if len(raw) > 1200:
        raise ResearchInput("Search is too long.")
    try:
        fields = parse_qs(raw, keep_blank_values=True, strict_parsing=True, max_num_fields=4) if raw else {}
    except ValueError as exc:
        raise ResearchInput("Use one search value and at most one court and year filter.") from exc
    if set(fields) - {"kind","q","court","year"} or any(len(v)!=1 for v in fields.values()):
        raise ResearchInput("Use one search value and at most one court and year filter.")
    kind = fields.get("kind",["issue"])[0]
    value = _valid(fields.get("q",[""])[0],MAX_QUERY)
    court = fields.get("court",[""])[0]
    year = fields.get("year",[""])[0]
    if (kind not in MODES or (court and court not in courts) or
            (year and (not re.fullmatch(r"[0-9]{4}",year) or not 1850<=int(year)<=2100))):
        raise ResearchInput("Choose a supported search type, court and year.")
    if raw and not value:
        raise ResearchInput("Enter a legal issue, phrase, citation, case name, date or year.")
    return Query(kind,value,court,year)


@dataclass(frozen=True)
class Passage:
    start: int
    end: int
    text: str
    exact_phrase: bool

    @property
    def digest(self) -> str:
        return sha256(self.text.encode()).hexdigest()


@dataclass(frozen=True)
class Result:
    case: Case
    passage: Passage | None = None


def _token(value: str) -> str:
    return value.replace("’","'").lower()


def _terms(query: Query) -> tuple[list[str], list[str]]:
    raw = words(query.q)
    if query.kind == "phrase":
        if not 2 <= len(raw) <= MAX_TERMS:
            raise ResearchInput("Enter 2 to 12 words for an exact word sequence.")
        tokens = raw
    else:
        tokens = list(dict.fromkeys(t for t in raw if t not in STOPWORDS and (len(t)>=2 or t.isdigit())))
        if not 1 <= len(tokens) <= MAX_TERMS:
            raise ResearchInput("Enter 1 to 12 meaningful legal keywords.")
    # FTS5 contentless detail=none cannot match an apostrophe-split phrase;
    # use simple ASCII alphanumeric terms only for candidate discovery.
    fts = sorted({t for t in tokens if t.isascii() and t.isalnum()})
    if not fts:
        raise ResearchInput("Enter searchable letters or numbers.")
    return tokens, fts


def _excerpt(text: str, first: int, last: int, exact: bool) -> Passage:
    # Cap context and never normalize the emitted text or its character offsets.
    start=max(0, first-95); end=min(len(text), last+110, start+MAX_PASSAGE_CHARS)
    if first-start>0 and start>0:
        space=text.find(' ',start,first)
        if space!=-1: start=space+1
    if end<len(text) and end>last:
        space=text.rfind(' ',last,end)
        if space!=-1: end=space
    return Passage(start,end,text[start:end],exact)


def _find_passage(text: str, tokens: list[str], *, phrase: bool) -> Passage | None:
    if phrase:
        queue=deque(maxlen=len(tokens))
        for match in _WORD.finditer(text):
            queue.append((_token(match.group()),match.start(),match.end()))
            if len(queue)==len(tokens) and [x[0] for x in queue]==tokens:
                first,last=queue[0][1],queue[-1][2]
                if last-first<=MAX_TERM_WINDOW: return _excerpt(text,first,last,True)
        return None
    required=set(tokens); window=deque(); counts=Counter(); best=None
    # A keyword hit must contain all terms in one bounded source window, not
    # scattered across the decision. Prefer the shortest matched span.
    for match in _WORD.finditer(text):
        tok=_token(match.group())
        if tok not in required: continue
        item=(tok,match.start(),match.end());window.append(item);counts[tok]+=1
        while window and item[2]-window[0][1]>MAX_TERM_WINDOW:
            old=window.popleft();counts[old[0]]-=1
            if not counts[old[0]]: del counts[old[0]]
        while window and counts[window[0][0]]>1:
            old=window.popleft();counts[old[0]]-=1
        if len(counts)==len(required):
            first,last=window[0][1],item[2]
            if best is None or last-first<best[1]-best[0]: best=(first,last)
    return _excerpt(text,*best,False) if best else None


def source_linked(index: ResearchIndex, case: Case) -> bool:
    # The existing source metadata is the sole authority for the edition URL.
    # Do not construct a link from arbitrary IDs, or accept a competing
    # citation as source identity. Fictional records are labeled separately.
    return bool(case.judgment_source([]).pdf_url and any(index.corpus.at(key)==[case] for key in case.citations))


def canonical_citation(index: ResearchIndex, case: Case) -> str:
    source=case.judgment_source([])
    ordered=sorted(zip(case.citations,source.citations),key=lambda k:not bool(re.fullmatch(r"\d{4} insc \d+",k[0])))
    for key, display in ordered:
        cite=single_citation(display)
        if cite and cite.key==key and index.corpus.at(key)==[case]:
            return display
    return ""


def text_search(index: ResearchIndex, query: Query) -> tuple[list[Result], bool]:
    tokens,fts=_terms(query)
    # The live FTS index is contentless and read-only. For in-memory samples,
    # avoid an unbounded all-case text scan in this new user-facing path.
    if index.corpus._db is None:
        candidates=[c for c in index.corpus.cases if query.retains(c)]
    else:
        candidates=[c for c in index.corpus._containing(fts) if query.retains(c)]
    # Reviewed source links first, newest within each tier. This is a bounded
    # exploration sample, not a claim of global relevance or completeness.
    candidates.sort(key=lambda c:(not source_linked(index,c),-c.year,c.name))
    limited=len(candidates)>MAX_CANDIDATES; scanned=0; hits=[]
    for case in candidates[:MAX_CANDIDATES]:
        try:
            length=case.indexed_text_length()
            if not length: continue
            if length>MAX_CASE_CHARS or scanned+length>MAX_SCAN_CHARS:
                limited=True;continue
            text=case.text
            scanned+=length
            match=_find_passage(text,tokens,phrase=query.kind=='phrase')
            if match:
                # Withhold excerpts for unlinked records. The emitted match
                # for a fictional fixture is explicitly labeled as such.
                hits.append(Result(case,match if source_linked(index,case) or case.synthetic else None))
            if len(hits)>=MAX_RESULTS:
                limited=True;break
        finally:
            case.clear_caches()
    return hits,limited


def metadata_search(index: ResearchIndex, query: Query) -> tuple[list[Result], bool]:
    found, limited = index.search(query.kind, query.q, predicate=query.retains)
    return [Result(case) for case in found], limited


def catalog_matches(path: Path | None, query: Query) -> tuple[list[dict], bool]:
    if query.kind!='citation': return [],False
    cite=single_citation(query.q)
    key=query_for(cite.key) if cite else None
    if key is None: return [],False
    if path is None: return [],True
    try:
        with open_catalog(path) as db:
            found=lookup(db,*key,limit=3,offset=0)
        rows=[_locator(r) for r in found['rows'] if (not query.court or query.court=='Supreme Court of India') and
              (not query.year or r['decision_year']==int(query.year))]
        # A citation match is not a case name or text confirmation.
        return rows,found['matching']>3
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        return [],True


def catalog_item(path: Path | None, neutral: str) -> dict | None:
    if path is None or not NEUTRAL.fullmatch(neutral): return None
    try:
        with open_catalog(path) as db:
            found=lookup(db,'neutral',neutral,limit=2,offset=0)
        return _locator(found['rows'][0]) if found['matching']==1 else None
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error): return None


class ShortlistError(ValueError): pass


class Shortlist:
    """Owner-scoped opt-in citation identifiers. No query, quote or brief text saved."""
    def __init__(self,path: Path,index: ResearchIndex,catalog: Path|None):
        self.path,self.index,self.catalog=path,index,catalog
        with self.connection(write=True) as db:
            db.execute('CREATE TABLE IF NOT EXISTS case_research_shortlist (owner INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, item TEXT NOT NULL, citation TEXT NOT NULL, added INTEGER PRIMARY KEY AUTOINCREMENT, UNIQUE(owner,item))')

    @contextmanager
    def connection(self,*,write=False):
        with closing(sqlite3.connect(self.path,timeout=10)) as db:
            db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON');db.execute('PRAGMA secure_delete=ON')
            if write: db.execute('BEGIN IMMEDIATE')
            with db: yield db

    @staticmethod
    def csrf(token:str)->str:
        return hmac.digest(token.encode(),b'case-research-shortlist-v1','sha256').hex()

    def resolve(self,item:str)->tuple[str,str,str]|None:
        if not _KEY.fullmatch(item):return None
        kind,key=item.split(':',1)
        if kind=='case':
            case=self.index.keys.get(key)
            if case is None:return None
            citation=canonical_citation(self.index,case)
            return (citation,case.name,self.index.url(case)) if citation else None
        row=catalog_item(self.catalog,key)
        return (row['neutral'],'Historical metadata only','/historical-citations?'+urlencode({'kind':'neutral','q':key})) if row else None

    def list(self,owner:int)->list[dict]:
        with self.connection() as db:
            rows=db.execute('SELECT item,citation FROM case_research_shortlist WHERE owner=? ORDER BY added',(owner,)).fetchall()
        return [{'item':r['item'],'citation':r['citation'],'resolved':self.resolve(r['item'])} for r in rows]

    def change(self,owner:int,action:str,item:str,proof:str,token:str)->None:
        if not re.fullmatch(r'[0-9a-f]{64}',proof) or not hmac.compare_digest(proof,self.csrf(token)):
            raise PermissionError
        if action not in ('add','remove') or not _KEY.fullmatch(item):raise ShortlistError('Invalid shortlist action.')
        current=self.resolve(item) if action=='add' else None
        if action=='add' and current is None:raise ShortlistError('This citation is unavailable or ambiguous in the current index.')
        with self.connection(write=True) as db:
            if not db.execute('SELECT 1 FROM users WHERE id=? AND active=1',(owner,)).fetchone():raise PermissionError
            if action=='remove':
                db.execute('DELETE FROM case_research_shortlist WHERE owner=? AND item=?',(owner,item));return
            if db.execute('SELECT 1 FROM case_research_shortlist WHERE owner=? AND (item=? OR citation=?)',(owner,item,current[0])).fetchone():return
            if db.execute('SELECT count(*) FROM case_research_shortlist WHERE owner=?',(owner,)).fetchone()[0]>=MAX_SAVED:
                raise ShortlistError(f'Save up to {MAX_SAVED} citations. Remove an item first.')
            db.execute('INSERT INTO case_research_shortlist(owner,item,citation) VALUES (?,?,?)',(owner,item,current[0]))

    def brief_text(self,owner:int)->str:
        # Copy only canonical citations whose current identity still matches
        # the saved citation, never generated propositions or source excerpts.
        return '\n'.join(dict.fromkeys(r['citation']+'.' for r in self.list(owner) if r['resolved'] and r['resolved'][0]==r['citation']))


def _action(item:str,proof:str,query:Query,action:str,label:str)->str:
    return (f'<form class="shortlist-action" method="post" action="{SHORTLIST}">'
            f'<input type="hidden" name="csrf" value="{proof}"><input type="hidden" name="item" value="{escape(item)}">'
            f'<input type="hidden" name="action" value="{action}"><input type="hidden" name="back" value="{escape(query.encoded())}">'
            f'<button type="submit">{label}</button></form>')


def _shortlist(rows:list[dict],proof:str,query:Query)->str:
    items=[];valid=0
    for row in rows:
        resolved=row['resolved'];citation=escape(row['citation'])
        if resolved and resolved[0]==row['citation']:
            valid+=1; name=escape(resolved[1]);label=f'<a href="{escape(resolved[2])}">{citation}</a> · {name}'
        else:label=citation+' · <strong>Unavailable in current index; not carried into brief.</strong>'
        items.append(f'<li>{label}'+_action(row['item'],proof,query,'remove','Remove')+'</li>')
    carry=('<p><a class="button primary" href="/?research=1">Check shortlist citations</a></p>' if valid else '')
    return (f'<aside id="research-shortlist" class="research-shortlist"><h2>My citation shortlist ({len(rows)}/{MAX_SAVED})</h2>'
            '<p class="hint">Private to your account. Saves citations, not queries or excerpts. You can check citation existence together; '
            'no legal proposition or quotation is implied.</p>'+(f'<ol class="saved-list">{"".join(items)}</ol>' if items else '<p>No citations saved. Add a result to build your shortlist.</p>')+carry+'</aside>')


class Workspace:
    def __init__(self,index:ResearchIndex,shortlist:Shortlist,catalog:Path|None):
        self.index,self.shortlist,self.catalog=index,shortlist,catalog
        self.courts={c.court for c in index.corpus.cases if c.court}|({'Supreme Court of India'} if catalog else set())
        self.linked=sum(source_linked(index,c) for c in index.corpus.cases)

    def body(self,owner:int,token:str,raw:str)->tuple[int,str]:
        proof=self.shortlist.csrf(token); rows=self.shortlist.list(owner); saved={r['item'] for r in rows}; saved_citations={r['citation'] for r in rows}
        query=Query();output='';status=200
        try:
            query=parse_query(raw,self.courts)
            if query.q:
                results,limited=(text_search(self.index,query) if query.kind in ('issue','phrase') else metadata_search(self.index,query))
                catalog,catalog_limited=catalog_matches(self.catalog,query)
                output=self._results(results,catalog,limited,catalog_limited,query,proof,saved,saved_citations)
        except (ResearchInput,ValueError) as exc:
            status=400;output=f'<p role="alert">{escape(str(exc))}</p>'
        options=''.join(f'<option value="{key}"{" selected" if key==query.kind else ""}>{label}</option>' for key,label in MODES.items())
        courts='<option value="">All indexed courts</option>'+''.join(f'<option value="{escape(c)}"{" selected" if c==query.court else ""}>{escape(c)}</option>' for c in sorted(self.courts))
        form=(f'<form class="history-form research-form" method="get" action="{READER}"><div><label for="research-kind">Search by</label><select name="kind" id="research-kind">{options}</select></div>'
              f'<div><label for="research-query">Query</label><input id="research-query" name="q" type="search" maxlength="{MAX_QUERY}" value="{escape(query.q)}" required placeholder="e.g. natural justice hearing"></div>'
              f'<div><label for="research-court">Court</label><select name="court" id="research-court">{courts}</select></div>'
              f'<div><label for="research-year">Decision year (optional)</label><input id="research-year" name="year" inputmode="numeric" maxlength="4" pattern="[0-9]{{4}}" value="{escape(query.year)}"></div><button type="submit">Search</button></form>')
        examples=' · '.join(f'<a href="{READER}?{escape(Query(k,q).encoded())}">{escape(label)}</a>' for k,q,label in [('issue','natural justice hearing','Natural justice hearing'),('phrase','reasonable opportunity','Exact phrase: reasonable opportunity'),('citation','2025 INSC 1113','2025 INSC 1113')])
        body=('<div class="workspace-tabs"><a href="/">Check a brief</a><a href="/quick-check">Quick citation</a><a href="/judgments" aria-current="page">Case research</a></div>'
              '<p class="lead">Find candidate judgments, inspect actual source passages, and carry selected citations into verification.</p>'
              f'<p class="hint">{len(self.index.corpus):,} indexed records; {self.linked:,} have a uniquely indexed citation and recognizable archive PDF link. '
              'Unlinked records do not supply research excerpts. This is bounded lexical search, not legal advice or a citator. Search terms can remain in your browser URL/history; use short terms, not private briefs.</p>'+form+f'<p class="hint">Try: {examples}.</p>'
              '<div class="research-layout"><section>'+output+'<aside class="privacy-notice"><strong>Missing a case?</strong> '
              '<a href="/historical-citations">Search the historical metadata catalog</a> or <a target="_blank" rel="noopener noreferrer" href="'+OFFICIAL_SEARCH+'">search official e-SCR</a>. '
              'A catalog match alone does not verify quoted text.</aside></section>'+_shortlist(rows,proof,query)+'</div>')
        return status,body

    def _results(self,results,catalog,limited,catalog_limited,query,proof,saved,saved_citations):
        cards=[]
        for hit in results:
            case=hit.case;src=case.judgment_source([]);citation=canonical_citation(self.index,case)
            key='case:'+self.index.ids[id(case)];linked=source_linked(self.index,case)
            label='Fictional sample' if case.synthetic else ('Archive-linked indexed text' if linked else 'Indexed record · source link unavailable')
            if not case.has_indexed_text() and not case.synthetic:label='Metadata only · no indexed text'
            case.clear_caches()
            reader=(f'<a href="{self.index.url(case)}">{escape(case.name)}</a>' if linked or case.synthetic or query.kind not in ('issue','phrase') else escape(case.name))
            source=(f'<a href="{escape(src.pdf_url)}" target="_blank" rel="noopener noreferrer">Open archived PDF</a>' if linked else
                    f'<a href="{OFFICIAL_SEARCH}" target="_blank" rel="noopener noreferrer">Search official e-SCR</a>' if src.court=='Supreme Court of India' else '')
            passage=''
            if hit.passage:
                p=hit.passage; part=p.start//CHUNK+1;loc=urlencode({'part':part,'span':f'{p.start}:{p.end}'})
                passage=(f'<blockquote class="research-passage">{escape(p.text)}</blockquote><p class="hint">{"Exact normalized word sequence" if p.exact_phrase else "All keywords occur in this window"}; '
                         f'extracted character offsets {p.start}–{p.end} (zero-based, end exclusive), not a court pinpoint. <a href="{self.index.url(case)}?{escape(loc)}#located-extract">Open exact extracted passage</a></p>')
            elif query.kind in ('issue','phrase'):
                passage='<p class="hint">Lexical match in the existing index. Excerpt withheld because the source edition is not linked.</p>'
            save=('<p class="hint">Saved to shortlist</p>' if key in saved or citation in saved_citations else _action(key,proof,query,'add','Save citation')) if citation else '<p class="hint">No unique supported citation to save.</p>'
            cards.append(f'<li><h3>{reader}</h3><p class="hint">{escape(src.court)} · {escape(src.decision_date or str(src.year))} · <strong>{label}</strong></p><p>{escape(" · ".join(src.citations))}</p>{passage}<p>{source}</p>{save}</li>')
        result=('<h2>Indexed judgments</h2>'+ (f'<p class="hint">{len(cards)} results shown. Passage matches do not establish relevance, authority or legal status.</p><ul class="saved-list history-results">{"".join(cards)}</ul>' if cards else '<p class="coverage-warning">No matching indexed record within the search. This does not establish that a judgment does not exist. Try fewer keywords, another citation or the official source.</p>'))
        if limited:result+='<p class="coverage-warning">Search is bounded; other records may match. Refine your terms or filters.</p>'
        if catalog:
            entries=[]
            for row in catalog:
                key='catalog:'+row['neutral'];source=row.get('official_pdf_url') or row['register_url'];label='Open official judgment PDF' if row.get('official_pdf_url') else 'Open official register locator'
                save='<p class="hint">Saved to shortlist</p>' if key in saved or row['neutral'] in saved_citations else _action(key,proof,query,'add','Save citation')
                entries.append(f'<li><h3>{escape(row["neutral"])} · {escape(row["scr"])}</h3><p><strong>Historical metadata only</strong> · {escape(row["decision_date"])}. Not eligible for quotation verification.</p><p><a href="{escape(source)}" target="_blank" rel="noopener noreferrer">{label}</a></p>{save}</li>')
            result+='<h2>Exact historical catalog matches</h2><ul class="saved-list history-results">'+''.join(entries)+'</ul>'
        if catalog_limited:result+='<p class="hint">Historical catalog unavailable or limited. Use the official court search independently.</p>'
        return result
