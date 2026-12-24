"""Bounded, authenticated research over the same configured corpus.

Lookup and reverse quote discovery are never legal-status determinations.
No historical catalog records are promoted to text verification.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from html import escape
from urllib.parse import urlencode, parse_qs

from .corpus import Case, Corpus, find_subsequence, OFFICIAL_SEARCH, name_similarity
from .extract import find_citations
from .models import Claim
from .textutil import words, word_excerpt
from .verify import Verifier
from .treatment import ReviewedGraph, source_case

QUICK = "/quick-check"
READER = "/judgments"
MAX_QUERY = 240
MAX_QUOTE = 1000
MAX_RESULTS = 35
MAX_QUOTE_CANDIDATES = 50
CHUNK = 24_000


class ResearchInput(ValueError):
    pass


def _valid(value: str, limit: int, *, multiline: bool = False) -> str:
    value = value.strip()
    if len(value) > limit or any(ord(c) < 32 and not (multiline and c in "\r\n\t") for c in value):
        raise ResearchInput("Use a shorter, readable query.")
    return value


def single_citation(value: str):
    cites = find_citations(value)
    if len(cites) != 1 or value[:cites[0].start].strip() or value[cites[0].end:].strip(" ,;."):
        return None
    return cites[0]


def label_url(kind: str, value: str) -> str:
    return READER + "?" + urlencode({"kind": kind, "q": value})


class ResearchIndex:
    def __init__(self, corpus: Corpus, reviewed: ReviewedGraph | None = None, graph_state: str = "not configured"):
        self.corpus = corpus
        self.reviewed = reviewed or ReviewedGraph()
        self.graph_state = graph_state
        self.keys = {}
        self.ids = {}
        for ordinal, case in enumerate(corpus.cases):
            # Bound a reader link to the record identity and position in the current snapshot.
            token = hashlib.sha256(json.dumps([ordinal, case.id, case.citations, case.name, case.year],
                                               ensure_ascii=False).encode()).hexdigest()[:32]
            self.keys[token] = case
            self.ids[id(case)] = token

    def url(self, case: Case) -> str:
        return READER + "/" + self.ids[id(case)]

    def search(self, kind: str, query: str) -> tuple[list[Case], bool]:
        query = _valid(query, MAX_QUERY)
        if not query:
            raise ResearchInput("Enter a case name, citation, date or year.")
        if kind == "citation":
            cite = single_citation(query)
            if not cite:
                raise ResearchInput("Enter one complete supported citation, for example 2025 INSC 1113.")
            matches = self.corpus.at(cite.key)
        elif kind == "name":
            parts = words(query)
            if len(query) < 3 or not parts:
                raise ResearchInput("Enter at least three characters of the case name.")
            needle = " ".join(parts)
            matches = [case for case in self.corpus.cases if needle in " ".join(words(case.name))]
        elif kind == "date":
            try:
                if date.fromisoformat(query).isoformat() != query:
                    raise ValueError
            except ValueError as exc:
                raise ResearchInput("Enter a date in YYYY-MM-DD format.") from exc
            matches = [case for case in self.corpus.cases if case.decision_date == query]
        elif kind == "year":
            if not re.fullmatch(r"[0-9]{4}", query) or not 1850 <= int(query) <= 2100:
                raise ResearchInput("Enter a four-digit decision year.")
            matches = [case for case in self.corpus.cases if case.year == int(query)]
        else:
            raise ResearchInput("Choose a supported search type.")
        return matches[:MAX_RESULTS], len(matches) > MAX_RESULTS

    def quote_discovery(self, quote: str) -> tuple[list[tuple[Case, str]], bool]:
        tokens = words(_valid(quote, MAX_QUOTE, multiline=True))
        if len(tokens) < 5:
            raise ResearchInput("Enter at least five words to locate an exact quotation.")
        terms = sorted({t for t in tokens if t.isalnum()}, key=lambda t: (-len(t), t))[:8]
        if not terms:
            raise ResearchInput("Enter a quotation with searchable words.")
        candidates = self.corpus._containing(terms)
        limited = len(candidates) > MAX_QUOTE_CANDIDATES
        matches = []
        for case in candidates[:MAX_QUOTE_CANDIDATES]:
            try:
                if len(case.text) > 2_000_000:
                    limited = True
                    continue
                offset = find_subsequence(case.tokens, tokens)
                if offset >= 0:
                    matches.append((case, word_excerpt(case.text, offset, tokens)))
            finally:
                case.clear_caches()
            if len(matches) >= MAX_RESULTS:
                limited = True
                break
        return matches, limited

    def cards(self, matches: list[Case], more: bool = False) -> str:
        items = []
        for case in matches:
            src = case.judgment_source([])
            metadata = " · ".join(filter(None, (src.court, src.decision_date or str(src.year or ""), "Fictional sample" if src.fictional else "")))
            citations = " · ".join(src.citations)
            items.append(f'<li><h3><a href="{self.url(case)}">{escape(case.name)}</a></h3>'
                         f'<p class="hint">{escape(metadata)}</p><p>{escape(citations)}</p></li>')
        if not items:
            return ('<p class="coverage-warning">No matching record in this loaded index. This does not establish '
                    'that the judgment is nonexistent. Try the historical catalog or an authoritative court source.</p>')
        limit = '<p class="hint">Showing the first 35 matches. Refine your search to see other records.</p>' if more else ""
        return f'<p class="hint">{len(items)} matching record{"s" if len(items)!=1 else ""} shown.</p>{limit}<ul class="saved-list history-results">{"".join(items)}</ul>'

    def later_mentions(self, token: str) -> tuple[int, str]:
        target = self.keys.get(token)
        if target is None:
            return 404, '<p>No such judgment in the current index.</p>'
        # Only uniquely indexed neutral citations are eligible. Parallel aliases,
        # fuzzy matches and court-treatment semantics cannot assert a relationship.
        keys = [key for key in target.citations if re.fullmatch(r"\d{4} insc \d+", key)
                and self.corpus.at(key) == [target]]
        header = (f'<a href="{self.url(target)}">Back to judgment</a><h2>{escape(target.name)}</h2>'
                  '<p class="coverage-warning"><strong>Authority status: Unknown.</strong> Later citation mentions are not '
                  'validated findings of following, distinguishing or overruling. This bounded search is not a citator '
                  'and cannot establish whether the case remains good law.</p>')
        reviewed = self.reviewed.for_case(target)
        if reviewed:
            entries = []
            for edge in reviewed:
                citing = source_case(self.corpus,edge.citing)
                link = (f'<a href="{escape(edge.official_pdf_url,quote=True)}#page={edge.pdf_page}" target="_blank" rel="noopener noreferrer">Open reviewed original PDF page {edge.pdf_page}</a>'
                        if edge.official_pdf_url else '<p>Fictional review example, not case law.</p>')
                entries.append(f'<li><h3><a href="{self.url(citing)}">{escape(citing.name)}</a></h3>'
                               f'<p><strong>Reviewer-supplied relationship:</strong> {escape(edge.treatment)}</p>'
                               f'<p class="hint">Review record {escape(edge.reviewer_ref)} · {escape(edge.reviewed_at)}</p>'
                               f'<blockquote>{escape(edge.excerpt)}</blockquote>{link}</li>')
            header += ('<h3>Reviewed relationships</h3><p>Labels apply only to these reviewed citing passages from the pinned evidence artifact. '
                       'They are not an overall good-law determination or a complete coverage guarantee.</p>'
                       f'<ul class="saved-list history-results">{"".join(entries)}</ul>')
        else:
            header += f'<p class="hint">No reviewer-approved relationships available for this citation (artifact {escape(self.graph_state)}).</p>'
        if not keys:
            return 200, header + '<p>No unique directly indexed neutral citation is available for this research search.</p>'
        candidates = {}
        for key in keys:
            for case in self.corpus._containing(key.split()):
                if case is target:
                    continue
                later = (case.decision_date > target.decision_date if case.decision_date and target.decision_date
                         else case.year > target.year)
                if later:
                    candidates[id(case)] = case
        ordered = sorted(candidates.values(), key=lambda case: (case.year, case.decision_date, case.name), reverse=True)
        limited = len(ordered) > 40
        rows = []
        for case in ordered[:40]:
            try:
                if len(case.text) > 1_000_000:
                    limited = True
                    continue
                for cite in find_citations(case.text):
                    if cite.key not in keys or (cite.case_name and not target.matches_published_name(cite.key, cite.case_name)
                                               and name_similarity(cite.case_name, target.name) < .8):
                        continue
                    snippet = case.text[max(0,cite.start-160):cite.end+200]
                    rows.append(f'<li><h3><a href="{self.url(case)}">{escape(case.name)}</a></h3>'
                                f'<p class="hint">{escape(case.decision_date or str(case.year))} · '
                                'Unclassified citation mention in extracted text</p>'
                                f'<blockquote>{escape(snippet)}</blockquote></li>')
                    break
                if len(rows) >= 20:
                    limited = True
                    break
            finally:
                case.clear_caches()
        body = '<h3>Later citation mentions</h3>'
        body += '<ul class="saved-list history-results">' + "".join(rows) + '</ul>' if rows else (
            '<p>No matching later mentions were found within this bounded search. That is not evidence that no later decisions exist.</p>')
        if limited:
            body += '<p class="hint">Search inspected at most 40 later candidate records, skipped oversized text and displayed at most 20 results.</p>'
        return 200, header + body

    def judgment(self, token: str, raw_query: str) -> tuple[int, str]:
        case = self.keys.get(token)
        if case is None:
            return 404, '<p>No record at this link in the current loaded index. <a href="/judgments">Search again.</a></p>'
        try:
            fields = parse_qs(raw_query, keep_blank_values=True, strict_parsing=True, max_num_fields=2) if raw_query else {}
            if set(fields) - {"part", "term"} or any(len(v) != 1 for v in fields.values()):
                raise ResearchInput("Use one page or one search term.")
            p = fields.get("part", ["1"])[0]
            if not re.fullmatch(r"[1-9][0-9]{0,5}", p):
                raise ResearchInput("Choose a valid part.")
            part = int(p)
            term = _valid(fields.get("term", [""])[0], 100)
        except (ValueError, ResearchInput):
            return 400, '<p role="alert">Invalid reading location or search term.</p><a href="/judgments">Back to search</a>'
        try:
            src = case.judgment_source([])
            text = case.text or ""
            # Bound each response and escape the entire body; offsets denote extracted text, not a court page.
            sections = max(1, (len(text) + CHUNK - 1) // CHUNK)
            if part > sections:
                return 404, '<p>No such part in this extracted record.</p>'
            link = (f'<a href="{escape(src.pdf_url, quote=True)}" rel="noopener noreferrer" target="_blank">Open archived PDF</a>'
                    if src.pdf_url else f'<a href="{OFFICIAL_SEARCH}" rel="noopener noreferrer" target="_blank">Search official e-SCR</a>'
                    if not src.fictional and src.court == "Supreme Court of India" else '<span class="hint">No public PDF link in this record.</span>')
            metadata = " · ".join(filter(None, (src.court, src.decision_date or str(src.year or ""), src.edition)))
            results = ""
            if term:
                places = []
                pattern = re.compile(re.escape(term), re.IGNORECASE)
                for found in pattern.finditer(text):
                    bucket = found.start() // CHUNK + 1
                    if bucket not in places:
                        places.append(bucket)
                    if len(places) >= 50:
                        break
                results = ('<p class="hint">Matching extracted text parts (up to 50): '
                           + (" · ".join(f'<a href="{self.url(case)}?part={n}">{n}</a>' for n in places) or "None") + '.</p>')
            pagination = '<nav class="history-pagination" aria-label="Extracted text parts">'
            if part > 1:
                pagination += f'<a href="{self.url(case)}?part={part-1}">Previous part</a>'
            pagination += f'<span>Part {part} of {sections}</span>'
            if part < sections:
                pagination += f'<a href="{self.url(case)}?part={part+1}">Next part</a>'
            pagination += "</nav>"
            extract = (f'<div class="history-draft-text">{escape(text[(part-1)*CHUNK:part*CHUNK])}</div>' if text.strip()
                       else '<p>No indexed judgment text is available for this record.</p>')
            return 200, (f'<a href="/judgments">Back to judgment search</a><h2>{escape(case.name)}</h2><p class="hint">{escape(metadata)}</p>'
                         f'<p>{escape(" · ".join(src.citations))}</p><p>{link}</p><p><a href="{self.url(case)}/citations">Explore later citation mentions</a></p>'
                         '<p class="coverage-warning">Indexed extracted text, not a certified edition. Parts are not court page or paragraph numbers. '
                         'Check the original document before relying on a passage. Legal status has not been assessed.</p>'
                         f'<form class="history-form" method="get" action="{self.url(case)}"><div><label for="reader-term">Find text in this judgment</label>'
                         f'<input name="term" id="reader-term" type="search" maxlength="100" value="{escape(term, quote=True)}"></div>'
                         '<button type="submit">Find text</button></form>' + results + pagination + extract + pagination)
        finally:
            case.clear_caches()


def search_body(index: ResearchIndex, raw_query: str) -> tuple[int, str]:
    kind, query, output, status = "citation", "", "", 200
    try:
        fields = parse_qs(raw_query, keep_blank_values=True, strict_parsing=True, max_num_fields=2) if raw_query else {}
        if set(fields) - {"kind", "q"} or any(len(v) != 1 for v in fields.values()):
            raise ResearchInput("Use one search value.")
        kind, query = fields.get("kind", ["citation"])[0], _valid(fields.get("q", [""])[0], MAX_QUERY)
        if raw_query:
            matches, more = index.search(kind, query)
            output = '<h2>Indexed judgments</h2>' + index.cards(matches, more)
    except (ResearchInput, ValueError) as exc:
        output, status = f'<p role="alert">{escape(str(exc))}</p>', 400
    options = "".join(f'<option value="{key}"{" selected" if key==kind else ""}>{label}</option>'
                      for key,label in (("citation","Exact citation"),("name","Case name"),("date","Decision date"),("year","Decision year")))
    form = (f'<form class="history-form" method="get" action="{READER}"><div><label for="research-kind">Search by</label>'
            f'<select name="kind" id="research-kind">{options}</select></div><div><label for="research-query">Query</label>'
            f'<input id="research-query" name="q" type="search" maxlength="{MAX_QUERY}" value="{escape(query, quote=True)}" required></div>'
            '<button type="submit">Search</button></form>')
    return status, ('<p>Search the currently loaded judgment index, read its extracted text, and follow source links. '
                    'Not all courts, years or editions are covered.</p>' + form + output
                    + '<aside class="privacy-notice"><strong>Looking for an older citation?</strong> '
                    '<a href="/historical-citations">Search the historical metadata catalog</a>. A catalog match alone does not verify quoted text.</aside>')


def quick_form(citation: str = "", quote: str = "") -> str:
    return (f'<div class="workspace-tabs"><a href="/">Full brief</a><a href="{QUICK}" aria-current="page">Quick citation</a></div>'
            '<p>Check a single citation against the loaded corpus. Add the quoted words if you also want them checked, '
            'or enter only a quotation to discover possible source passages. No legal-status assessment is made.</p>'
            f'<form class="quick-form" method="post" action="{QUICK}"><label for="quick-citation">Citation or case name</label>'
            f'<input id="quick-citation" name="citation" maxlength="{MAX_QUERY}" value="{escape(citation, quote=True)}" '
            'placeholder="e.g. 2025 INSC 1113"><label for="quick-quote">Optional quotation</label>'
            f'<textarea id="quick-quote" name="quote" maxlength="{MAX_QUOTE}" rows="4" placeholder="Paste the quoted words">{escape(quote)}</textarea>'
            '<button type="submit">Check citation or quotation</button></form>'
            '<p class="hint">Quote queries are submitted in the request body and are not saved as reviews.</p>')


def _quick_layout(form: str, result: str) -> str:
    return '<div class="quick-layout"><section>' + form + '</section><section class="quick-result">' + result + '</section></div>'


def quick_result(index: ResearchIndex, citation: str, quote: str, render_report) -> tuple[int, str]:
    citation, quote = _valid(citation, MAX_QUERY), _valid(quote, MAX_QUOTE, multiline=True)
    form = quick_form(citation, quote)
    if not citation:
        if not quote:
            raise ResearchInput("Enter a citation, case name or quotation.")
        matches, limited = index.quote_discovery(quote)
        output = '<h2>Possible source passages</h2><p>Word sequence matches only; not a finding that the judgment supports a proposition or remains good law.</p>'
        for case, passage in matches:
            output += (f'<section class="quote-hit"><h3><a href="{index.url(case)}">{escape(case.name)}</a></h3>'
                       f'<blockquote>{escape(passage)}</blockquote>'
                       '<p class="hint">Extracted corpus passage, not a court pinpoint.</p></section>')
        if not matches:
            output += '<p>No matching passage was located in the searched records. This does not prove the quotation is fabricated.</p>'
        if limited:
            output += '<p class="coverage-warning">Search bounded to 50 candidate records and 35 displayed matches; other records may match. Refine the quotation.</p>'
        return 200, _quick_layout(form, output)
    parsed = single_citation(citation)
    if parsed is None:
        if quote:
            raise ResearchInput("Choose one exact citation before verifying a quotation. Use Judgment search to locate the case.")
        matches, more = index.search("name", citation)
        return 200, _quick_layout(form, '<h2>Possible case records</h2><p>Choose the correct authority. A name match is not citation verification.</p>' + index.cards(matches, more))
    if quote and len(words(quote)) < 3:
        raise ResearchInput("Enter at least three words for a quote check.")
    # Reuse the same verifier, not a new confidence algorithm. No guessed case
    # name is added to the user's input; ambiguous citations stay unresolved.
    claim = Claim(parsed, quote, [quote] if quote else [])
    matches = index.corpus.at(parsed.key)
    if quote and len(matches) == 1 and not matches[0].has_indexed_text():
        return 200, _quick_layout(form, '<p class="coverage-warning">Citation record found, but no indexed text is available for quotation checking.</p>' + index.cards(matches))
    finding = Verifier(index.corpus).check_claim(claim)
    if not quote:
        result = '<h2>Citation lookup</h2><p>Lookup only: no quoted text or proposition was checked.</p>'
    else:
        result = '<h2>Citation and quotation result</h2>'
    result += render_report(finding)
    matches = index.corpus.at(parsed.key)
    if matches:
        result += '<h3>Indexed records at this citation</h3>' + index.cards(matches[:MAX_RESULTS], len(matches)>MAX_RESULTS)
    else:
        result += '<p><a href="/historical-citations">Check the historical metadata catalog</a></p>'
    return 200, _quick_layout(form, result)
