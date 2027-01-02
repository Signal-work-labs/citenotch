"""Hash-bound, reviewer-supplied citation relationships; never a good-law verdict."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .corpus import Case, Corpus, name_similarity
from .extract import find_citations

TREATMENTS = {"followed", "distinguished", "overruled", "referred"}
MAX_BYTES = 2_000_000
MAX_EDGES = 500
KEY = re.compile(r"\d{4} insc \d+")
SHA = re.compile(r"[0-9a-f]{64}")
OFFICIAL_HOSTS = {"api.sci.gov.in", "www.sci.gov.in", "sci.gov.in", "scr.sci.gov.in"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("Duplicate treatment artifact field.")
        value[key] = item
    return value


def normalized(text: str) -> str:
    return " ".join(text.split())


def source_case(corpus: Corpus, key: str) -> Case:
    if not isinstance(key,str) or not KEY.fullmatch(key):
        raise ValueError("An exact directly indexed neutral citation is required.")
    candidates = corpus.at(key)
    if len(candidates) != 1 or key not in candidates[0].citations:
        raise ValueError("Ambiguous or alias-only citation.")
    return candidates[0]


def later(citing: Case, cited: Case) -> bool:
    if citing.decision_date and cited.decision_date:
        try:
            return date.fromisoformat(citing.decision_date) > date.fromisoformat(cited.decision_date)
        except ValueError:
            return False
    return citing.year > cited.year


def official_pdf(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        return (parsed.scheme == "https" and parsed.netloc in OFFICIAL_HOSTS and
                parsed.path.lower().endswith(".pdf") and not parsed.query and not parsed.fragment)
    except (ValueError, TypeError):
        return False


@dataclass(frozen=True)
class Edge:
    cited: str
    citing: str
    treatment: str
    excerpt: str
    cited_text_sha256: str
    citing_text_sha256: str
    official_pdf_url: str
    official_pdf_sha256: str
    pdf_page: int
    reviewed_at: str
    reviewer_ref: str


class ReviewedGraph:
    def __init__(self, edges=(), scope="none"):
        self.scope = scope
        self.by_target: dict[str,list[Edge]] = {}
        for edge in edges:
            self.by_target.setdefault(edge.cited, []).append(edge)

    @classmethod
    def load(cls, corpus: Corpus, path: Path, digest: str) -> "ReviewedGraph":
        if not isinstance(digest,str) or not SHA.fullmatch(digest):
            raise ValueError("Pinned treatment SHA-256 required.")
        with path.open("rb") as stream:
            raw=stream.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES or sha(raw)!=digest:
            raise ValueError("Treatment artifact differs from the pinned bytes.")
        try:
            value=json.loads(raw, object_pairs_hook=unique_object)
        except RecursionError as exc:
            raise ValueError("Treatment artifact nesting exceeds validation limits.") from exc
        if (not isinstance(value,dict) or set(value)!={"version","scope","corpus_sha256","edges"}
                or type(value["version"]) is not int or value["version"]!=1):
            raise ValueError("Invalid treatment artifact schema.")
        scope=value["scope"]
        if scope not in ("court","fictional") or value["corpus_sha256"]!=corpus.snapshot_sha256:
            raise ValueError("Treatment corpus snapshot differs.")
        if not isinstance(value["edges"],list) or not 1<=len(value["edges"])<=MAX_EDGES:
            raise ValueError("Treatment edge count outside bounds.")
        approved=[]
        seen=set()
        for row in value["edges"]:
            if not isinstance(row,dict) or set(row)!=set(Edge.__dataclass_fields__):
                raise ValueError("Invalid reviewed edge fields.")
            edge=Edge(**row)
            if any(not isinstance(getattr(edge,key),str) for key in Edge.__dataclass_fields__ if key!="pdf_page"):
                raise ValueError("Invalid edge value.")
            if edge.treatment not in TREATMENTS or not (8<=len(edge.reviewer_ref)<=100) or not re.fullmatch(r"[A-Za-z0-9._:/-]+",edge.reviewer_ref):
                raise ValueError("Reviewer reference and explicit treatment required.")
            stamp=datetime.fromisoformat(edge.reviewed_at.replace("Z","+00:00"))
            if stamp.tzinfo is None or stamp>datetime.now(timezone.utc):
                raise ValueError("Review timestamp must be in the past and include timezone.")
            if type(edge.pdf_page)!=int or not 1<=edge.pdf_page<=200 or not SHA.fullmatch(edge.official_pdf_sha256):
                raise ValueError("Original PDF hash and page required.")
            if scope=="court" and not official_pdf(edge.official_pdf_url):
                raise ValueError("Require an official Supreme Court PDF URL.")
            if scope=="fictional" and edge.official_pdf_url:
                raise ValueError("Fictional examples cannot assert an official PDF.")
            cited,citing=source_case(corpus,edge.cited),source_case(corpus,edge.citing)
            try:
                if cited is citing or not later(citing,cited):
                    raise ValueError("Citing judgment must be demonstrably later.")
                if scope=="court" and (cited.synthetic or citing.synthetic or
                        cited.court!="Supreme Court of India" or citing.court!="Supreme Court of India"):
                    raise ValueError("Reviewed court graph accepts only actual Supreme Court records.")
                if scope=="fictional" and not (cited.synthetic and citing.synthetic):
                    raise ValueError("Fictional edges require fictional records.")
                if (sha(cited.text.encode())!=edge.cited_text_sha256 or
                        sha(citing.text.encode())!=edge.citing_text_sha256):
                    raise ValueError("Judgment text differs from reviewed version.")
                excerpt=normalized(edge.excerpt)
                if not 20<=len(excerpt)<=1400 or normalized(citing.text).count(excerpt)!=1:
                    raise ValueError("Reviewed excerpt must occur once in the citing record.")
                cites=[c for c in find_citations(edge.excerpt) if c.key==edge.cited]
                if not cites or any(c.case_name and not cited.matches_published_name(c.key,c.case_name)
                                    and name_similarity(c.case_name,cited.name)<.8 for c in cites):
                    raise ValueError("Reviewed excerpt does not identify the cited authority.")
                relation=(edge.cited,edge.citing)
                if relation in seen:
                    raise ValueError("Duplicate or conflicting treatment edge.")
                seen.add(relation)
                approved.append(edge)
            finally:
                cited.clear_caches();citing.clear_caches()
        return cls(approved,scope)

    def for_case(self, case: Case) -> list[Edge]:
        return [edge for key in case.citations for edge in self.by_target.get(key,[])]


def verify_original_pages(graph: ReviewedGraph, pdf_dir: Path) -> int:
    """Offline gate: bytes match recorded digest and reviewed text occurs on that original page.

    Exact normalized whitespace match only. OCR-only originals remain withheld.
    A reviewer still determines the relationship, not this lexical gate.
    """
    from pypdf import PdfReader
    verified=0
    for edges in graph.by_target.values():
        for edge in edges:
            path=pdf_dir/(edge.official_pdf_sha256+".pdf")
            with path.open("rb") as stream:
                raw=stream.read(20_000_001)
            if len(raw)>20_000_000 or sha(raw)!=edge.official_pdf_sha256:
                raise ValueError("Original PDF differs from the reviewed bytes or exceeds limit.")
            import io
            with PdfReader(io.BytesIO(raw),strict=True) as reader:
                if reader.is_encrypted or not edge.pdf_page<=len(reader.pages)<=200:
                    raise ValueError("Original PDF not readable within limits.")
                page=reader.pages[edge.pdf_page-1]
                contents=page.get_contents()
                if contents is not None and len(contents.get_data())>2_000_000:
                    raise ValueError("Original PDF page too complex for safe validation.")
                if normalized(page.extract_text()).count(normalized(edge.excerpt))!=1:
                    raise ValueError("Excerpt not uniquely found on the designated original PDF page.")
            verified+=1
    return verified


def candidate_edges(corpus: Corpus, target_key: str) -> dict:
    """Bounded review queue. Blank fields intentionally fail the loading gate."""
    cited=source_case(corpus,target_key)
    scope="fictional" if cited.synthetic else "court"
    if scope=="court" and cited.court!="Supreme Court of India":
        raise ValueError("Review queue currently supports Supreme Court records.")
    candidates=sorted((case for case in corpus._containing(target_key.split())
                       if case is not cited and case.synthetic==cited.synthetic and later(case,cited)
                       and (case.synthetic or case.court=="Supreme Court of India")),
                      key=lambda case:(case.year,case.decision_date,case.name),reverse=True)
    edges=[]
    try:
        target_hash=sha(cited.text.encode())
        for case in candidates[:40]:
            try:
                if len(case.text)>1_000_000:
                    continue
                keys=[key for key in case.citations if KEY.fullmatch(key) and corpus.at(key)==[case]]
                if len(keys)!=1:
                    continue
                for cite in find_citations(case.text):
                    if cite.key!=target_key or (cite.case_name and not cited.matches_published_name(cite.key,cite.case_name)
                                                and name_similarity(cite.case_name,cited.name)<.8):
                        continue
                    excerpt=case.text[max(0,cite.start-100):cite.end+180]
                    if normalized(case.text).count(normalized(excerpt))!=1:
                        continue
                    edges.append(dict(cited=target_key,citing=keys[0],treatment="",excerpt=excerpt,
                                      cited_text_sha256=target_hash,citing_text_sha256=sha(case.text.encode()),
                                      official_pdf_url="",official_pdf_sha256="",pdf_page=0,reviewed_at="",reviewer_ref=""))
                    break
                if len(edges)>=20:
                    break
            finally:
                case.clear_caches()
    finally:
        cited.clear_caches()
    return {"version":1,"scope":scope,"corpus_sha256":corpus.snapshot_sha256,"edges":edges}
