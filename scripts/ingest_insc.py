"""Build a corpus of Indian Supreme Court judgments from the AWS open dataset (CC-BY-4.0, Dattam Labs / eCourts).

    pip install -e .[ingest]
    python scripts/ingest_insc.py 2023 2024 2025            # writes data/insc/*.json, caches archives in data/cache

Headnotes are editorial, not the Court's words, so only text after the "Judgment / Order of the Supreme Court" marker
is kept. A judgment without that marker, citation or usable text is skipped and listed, never guessed at.
"""

from __future__ import annotations

import argparse
import html
import io
import json
import logging
import re
import sys
import tarfile
import urllib.request
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date as calendar_date
from pathlib import Path

from claimcheck.corpus import ARCHIVE, Corpus, name_similarity
from claimcheck.extract import find_citations

BASE = ARCHIVE
MIN_WORDS = 100

_START = re.compile(
    r"(?im)^.*\bjudgments?\s*/\s*orders?\s+of\s+the\s+supreme\s+court.*$"
    r"|^.*\bthe\s+(?:following\s+)?(?:judgments?|orders?)\s+of\s+the\s+court\s+(?:was|were)\s+(?:delivered|passed).*$"
)
_END = re.compile(r"(?im)^\s*(?:Result of the case\s*:|[†*]?\s*Headnotes? prepared by)")
_HEADER = re.compile(
    r"^(?:[A-H]|\d{1,4}|(?:\d+\s+)?supreme court reports(?:\s+\[\d{4}\].*)?|(?:\d+\s+)?\[\d{4}\]\s+\d+\s+S\.C\.R\.(?:\s*\d+)?)$", re.I
)
_TITLE = re.compile(r"<strong>(.*?)</strong>\s*-\s*<span class='escrText'>(.*?)</span>", re.S)
_NC = re.compile(r"<span class='ncDisplay'>(.*?)</span>", re.S)
_DATE = re.compile(r"Decision Date\s*:</span>\s*<font[^>]*>\s*(\d{2})-(\d{2})-(\d{4})")


def _plain(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def parse_metadata(raw_html: str) -> dict | None:
    title, nc, date = _TITLE.search(raw_html), _NC.search(raw_html), _DATE.search(raw_html)
    if not (title and date):
        return None
    cites = [_plain(title[2])] + ([_plain(nc[1])] if nc else [])
    cites = [c for c in cites if c]
    if not cites:
        return None
    day, month, year = map(int, date.groups())
    meta = {"name": _plain(title[1]), "citations": cites, "year": year}
    try:
        meta["decision_date"] = calendar_date(year, month, day).isoformat()
    except ValueError:
        pass  # don't invent a decision date for a malformed source record
    return meta


# Running SCR folios observed in scanned archive PDFs. They emerge as
# standalone lines during extraction but can survive as words inside a
# sentence after layout joining. Require the full reporter title plus a
# printed page number or bracketed reporter year, not the title alone.
_SCR_RUNNING_FOLIO = re.compile(
    r"\b[1-9]\d{2,3}[ \t]+SUPREME[ \t]+COURT[ \t]+REPORTS[ \t]+[Il]{1,2}\d{3}[Il1]\b|"
    r"\bSUPREME\s+COURT\s+REPORTS[ \t]+"
    r"(?:[1-9]\d{1,3}\b|[\[({][ \t]*[12Il][09OG][0-9OGIl]{2}(?:[\])}J]|1(?=[ \t])))",
    re.IGNORECASE,
)


def has_scr_running_folio(body: str) -> bool:
    """Flag extracted text for review, without trying to repair or remove it."""
    return bool(_SCR_RUNNING_FOLIO.search(body))


def clean_judgment(pages: list[str], *, start_pattern: re.Pattern[str] = _START) -> str | None:
    """The Court's own text as blank-line separated paragraphs, or None if the headnote boundary is not found."""
    pages, notes = [p.partition("\f")[0] for p in pages], [p.partition("\f")[2] for p in pages]
    edge = [[ln.strip() for ln in p.splitlines() if ln.strip()] for p in pages]
    # A short line near the top or bottom of three or more pages is a running header or footer.
    seen = Counter(ln for lines in edge for ln in set(lines[:14] + lines[-3:]))
    kept = []
    for lines in edge:
        last = len(lines) - 3
        kept += [
            ln for i, ln in enumerate(lines)
            if not ((i < 14 or i >= last) and (_HEADER.match(ln) or (seen[ln] >= 3 and len(ln) < 90)))
        ]
    text = "\n".join(kept)
    start = start_pattern.search(text)
    if not start:
        return None
    body = text[start.end():]
    end = _END.search(body)
    body = body[: end.start()] if end else body
    paras: list[list[str]] = [[]]
    number = 0
    for ln in body.splitlines():
        m = re.match(r"(\d{1,3})\.\s", ln)
        if m and number < int(m[1]) <= number + 2:  # one lost number must not stop the numbering
            number = int(m[1])
            paras.append([])
        paras[-1].append(ln)
    out = [" ".join(p) for p in paras if p]
    # Small text goes last, and only from pages after the marker's: before it, small text is headnotes.
    first = next((i for i, p in enumerate(pages) if start_pattern.search(p)), len(pages))
    for note in notes[first + 1 :]:
        out += [" ".join(block.split()) for block in re.split(r"\n\s*\n", _END.split(note)[0]) if block.strip()]
    return "\n\n".join(out)


def pdf_pages(data: bytes) -> list[str]:
    """Page text with footnote numbers removed and small text (footnotes, some block quotes) moved after a form feed.

    Left in place, both would break quote matching; deleting small text would lose words of the Court.
    """
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    pages: list[list[tuple[float, str]]] = []
    for page in PdfReader(io.BytesIO(data)).pages:
        chunks: list[tuple[float, str]] = []
        page.extract_text(visitor_text=lambda t, cm, tm, fd, fs, out=chunks: out.append((fs * abs(tm[3]) * abs(cm[3]), t)))
        pages.append(chunks)
    sizes: Counter = Counter()
    for chunks in pages:
        for size, t in chunks:
            sizes[round(size, 1)] += len(t.strip())
    body = sizes.most_common(1)[0][0] if sizes else 0

    def split(chunks: list[tuple[float, str]]) -> str:
        main, small = [], []
        for size, t in chunks:
            if not t.strip():
                (small if small and main and main[-1] == "\n" else main).append(t)
            elif size >= 0.88 * body:
                main.append(t)
                if small:
                    small.append("\n\n")
            elif size < 0.62 * body:
                main.append(re.sub(r"^\s*\d{1,3}", "", t))
            else:
                small.append(t)
                main.append("\n")
        return "".join(main) + "\f" + "".join(small)

    # shortcut: size thresholds fit the 2023-2025 layout; recheck before ingesting older years
    return [split(chunks) for chunks in pages]


_ALIAS_KEY = re.compile(r"^\d{4} (?:\d+ )?(?:scc|airsc|scconlinesc) \d+$|^\d{4} .*\bscc \d+$")


def mine(text: str) -> tuple[list[tuple[str, str, str]], list[tuple[str, str]]]:
    """(alias key, parallel key, case name) triples and (alias key, case name) pairs printed in a judgment."""
    parallel, named = [], []
    cites = find_citations(text)
    for i, a in enumerate(cites):
        if _ALIAS_KEY.match(a.key) and len(a.case_name) > 8:
            named.append((a.key, a.case_name))
        for b in cites[i + 1 : i + 4]:
            if not re.fullmatch(r"[\s,:=/|()\[\]]*", text[a.end : b.start]):
                break
            for x, y in ((a, b), (b, a)):
                if _ALIAS_KEY.match(x.key) and not _ALIAS_KEY.match(y.key):
                    parallel.append((x.key, y.key, a.case_name))
    return parallel, named


def resolve_aliases(corpus: Corpus, mined: dict[str, tuple]) -> dict[str, dict[str, list[str]]]:
    """case id -> {alias key: judgments it was read in}. Any disagreement about a key drops that key."""
    by_year: dict[int, list] = {}
    for c in corpus.cases:
        by_year.setdefault(c.year, []).append(c)
    found: dict[str, dict[str, set[str]]] = {}  # alias -> case id -> source judgments
    strong: set[str] = set()
    for source, (parallel, named) in mined.items():
        for alias, key, name in parallel:
            case = corpus.lookup(key, name)
            if case is None or (len(corpus.at(key)) > 1 and not name):
                continue
            if name and name_similarity(name, case.name) < 0.6:
                found.setdefault(alias, {}).setdefault("?", set()).add(source)  # evidence against, so it counts as a conflict
                continue
            found.setdefault(alias, {}).setdefault(case.id, set()).add(source)
            strong.add(alias)
        for alias, name in named:
            year = int(alias[:4])  # reporters number a judgment in its own year or the next
            hits = [c for y in (year, year - 1) for c in by_year.get(y, []) if name_similarity(name, c.name) >= 0.8]
            if len(hits) == 1:
                found.setdefault(alias, {}).setdefault(hits[0].id, set()).add(source)
    out: dict[str, dict[str, list[str]]] = {}
    for alias, cases in found.items():
        ((case_id, sources), *others) = cases.items()
        if others or case_id == "?" or (alias not in strong and len(sources) < 2):
            continue
        out.setdefault(case_id, {})[alias] = sorted(sources)
    return out


# Narrow recovery for an observed British-spelling SCR delivery line. The
# ordinary importer is unchanged and takes precedence over this fallback.
_SCR_DELIVERY = re.compile(r"(?im)^the judgement of the court was delivered by[ \t]*$")
_SCR_BYLINE = re.compile(r"[A-Z][A-Z .'-]{2,70},[ \t]*J\.[ \t]+1\.[ \t]+[A-Z]")
_SCR_OUTCOME = re.compile(r"(?:(?:[A-Z]\.){1,4}[ \t]+)?Appeal (allowed|dismissed)\.")
_SCR_FINAL = re.compile(r"(?s)^\d{1,3}\.[ \t]+We, therefore,.*?\b(allow|dismiss) the appeal\b.*\.$")


_SCR_MARGIN_LINE = re.compile(r"(?im)^[ \t]*[a-h][ \t]*$")


def recover_scr_judgement(pages: list[str]) -> str | None:
    visible = [page.partition("\f")[0] for page in pages]
    hits = [(i, m) for i, page in enumerate(visible) for m in _SCR_DELIVERY.finditer(page)]
    if len(hits) != 1 or any(_START.search(page) for page in visible):
        return None
    first, heading = hits[0]
    if not _SCR_BYLINE.match(visible[first][heading.end():].lstrip()):
        return None
    # Layout labels can be standalone on one line and fused into the
    # judgment text elsewhere on the same scan. Detect evidence in raw
    # extraction *before* common cleanup removes standalone upper-case marks.
    # Do not try to infer which letters in running prose are real.
    if any(_SCR_MARGIN_LINE.search(page) for page in
           [visible[first][heading.end():], *visible[first + 1:]]):
        return None
    # Work from the last main-text lines; never append the PDF's unpositioned
    # small-font stream. Require two concordant signals for the disposition.
    last = [line.strip() for line in visible[-1].splitlines() if line.strip()]
    outcome = _SCR_OUTCOME.fullmatch(last[-1]) if last else None
    if not outcome:
        return None
    final = next((i for i in range(len(last) - 2, -1, -1)
                  if re.match(r"^\d{1,3}\.[ \t]", last[i])), None)
    decision = _SCR_FINAL.fullmatch(" ".join(last[final:-1])) if final is not None else None
    if not decision or decision[1] + "ed" != outcome[1]:
        return None
    if sum(bool(_SCR_OUTCOME.fullmatch(line.strip())) for page in visible[first:]
           for line in page.splitlines()) != 1:
        return None
    # The reporter outcome corroborates the boundary but is not judicial text.
    visible[-1] = visible[-1].rstrip().rsplit("\n", 1)[0]
    return clean_judgment(visible, start_pattern=_SCR_DELIVERY)


def build(job: tuple[str, bytes, str]) -> tuple[str, dict | None, str, tuple]:
    case_id, pdf, raw_html = job
    try:
        pages = pdf_pages(pdf)
        # Headnotes are fine here: a printed parallel citation is a fact, whoever set it.
        mined = mine("\n".join(pages).replace("\f", "\n"))
    except Exception as e:  # one malformed PDF must not lose the run; it is reported as skipped
        return case_id, None, f"unreadable PDF: {type(e).__name__}", ([], [])
    meta = parse_metadata(raw_html)
    if meta is None:
        return case_id, None, "no citation or date in metadata", mined
    text = clean_judgment(pages)
    if text is None and 2010 <= meta["year"] <= 2019:
        text = recover_scr_judgement(pages)
    if text is None:
        return case_id, None, "no judgment marker (headnotes cannot be separated)", mined
    if meta["year"] < 2007 and has_scr_running_folio(text):
        return case_id, None, "possible SCR running folio within judgment text", mined
    if len(text.split()) < MIN_WORDS:
        return case_id, None, "too little text", mined
    case = {"id": case_id, **meta, "court": "Supreme Court of India", "text": text, "source": BASE, "license": "CC-BY-4.0"}
    return case_id, case, "", mined


def fetch(url: str, dest: Path) -> Path:
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_suffix(".part")
        urllib.request.urlretrieve(url, part)
        part.rename(dest)
    return dest


def jobs(year: int, cache: Path):
    pdfs = fetch(f"{BASE}/data/tar/year={year}/english/english.tar", cache / f"en{year}.tar")
    metas = fetch(f"{BASE}/metadata/tar/year={year}/metadata.tar", cache / f"md{year}.tar")
    with tarfile.open(metas) as mt:
        meta = {Path(m.name).stem: json.load(mt.extractfile(m))["raw_html"] for m in mt if m.isfile() and m.name.endswith(".json")}
    with tarfile.open(pdfs) as pt:
        for m in pt:
            found = re.fullmatch(r"(\w+)_EN\.pdf", Path(m.name).name)  # \w only: the id becomes a file name
            if m.isfile() and found:
                yield found[1], pt.extractfile(m).read(), meta.get(found[1], "")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("years", type=int, nargs="+")
    ap.add_argument("--out", type=Path, default=Path("data/insc"))
    ap.add_argument("--cache", type=Path, default=Path("data/cache"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    written, skipped = 0, []
    owner: dict[str, str] = {}
    mined: dict[str, tuple] = {}
    with ProcessPoolExecutor() as pool:
        for year in args.years:
            for case_id, case, why, found in pool.map(build, jobs(year, args.cache), chunksize=8):
                mined[case_id] = found
                if case:
                    clash = [c for c in case["citations"] if c in owner]
                    for c in clash:
                        print(f"warning: {c} is claimed by {owner[c]} and {case_id}", file=sys.stderr)
                    owner.update({c: case_id for c in case["citations"]})
                    (args.out / f"{case_id}.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
                    written += 1
                else:
                    skipped.append((case_id, why))
    aliases = resolve_aliases(Corpus.from_dir(args.out), mined)
    for case_id, found in aliases.items():
        path = args.out / f"{case_id}.json"
        case = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**case, "aliases": found}, ensure_ascii=False), encoding="utf-8")
    print(f"{sum(map(len, aliases.values()))} SCC/AIR numbers found for {len(aliases)} cases")
    print(f"{written} written to {args.out}, {len(skipped)} skipped")
    for case_id, why in skipped:
        print(f"  skipped {case_id}: {why}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
