# claimcheck

Claim-level verification of AI-written legal text against a source corpus, with a tamper-evident audit trail.

Most cite-checkers answer one question: *does this citation exist?* AI hallucinations have moved past that. The
harder failures are a real case with an altered quote, or a real case that does not say what the filing claims.
claimcheck checks each citation **and what is attributed to it**, and records the result in a hash-chained log.

> Status: working MVP (v0.1). Core is standard-library Python only. The bundled corpus and benchmark are
> **synthetic and fictional**; see "What this does not do yet" before relying on any number below.

## Quick start

```bash
uv sync --locked --extra dev         # install the reviewed lockfile
source .venv/bin/activate
python scripts/generate_data.py      # (re)build the synthetic corpus + benchmark
python -m claimcheck check examples/sample_filing.txt --audit audit.jsonl
python -m claimcheck bench           # score the verifier on the labelled benchmark
python -m claimcheck audit-verify audit.jsonl
python -m pytest
```

Docker: `docker compose run --rm claimcheck` runs the benchmark; `docker compose run --rm claimcheck check examples/sample_filing.txt`.
CI builds and checks the locked Docker candidate; see [release safeguards](docs/web-release.md).

## Real corpus: Indian Supreme Court, 2023-2025

```bash
python -m pip install -e .[ingest]              # pypdf, used only by this script
python scripts/ingest_insc.py 2023 2024 2025    # ~780 MB download, 2,520 of 2,533 judgments, ~100 MB in data/insc
python -m claimcheck index data/insc data/insc.db    # text stays on disk, so memory does not grow with the corpus
python -m claimcheck check brief.txt --corpus data/insc.db
```

The dataset is keyed by SCR and INSC. SCC, SCC OnLine and AIR numbers are mined from parallel citations and case names
printed in other judgments (475 numbers for 424 cases, each with its source); conflicting evidence is dropped, and a mined
number can confirm a citation but never mark one as wrong.

For the first reviewed corrections from the PDF benchmark, see the [SCC/SCR backfill](docs/scc-scr-backfill.md).
Use the [citation coverage audit](docs/coverage-audit.md) to compare local corpus snapshots and rank remaining gaps.
For already-extracted historical archive artifacts, use the [review manifest audit](docs/archive-review-manifest-audit.md)
to prioritize source verification without adding text to the index.

Source: [Indian Supreme Court Judgments](https://registry.opendata.aws/indian-supreme-court-judgments/), Dattam Labs, from
eCourts, CC-BY-4.0; changes: text extracted, headnotes and page headers removed. Judgments whose headnotes cannot be
separated are skipped. Separate and dissenting opinions are not told apart from the majority.

## Historical SCR pilot (1950s)

The opt-in importer stages English SCR archive files already downloaded to a local directory. It
does not fetch files, mine aliases, change an existing index, or claim full coverage. An archive
partition, the year printed in the SCR citation, and the judgment's decision year can differ.

```sh
python -m pip install -e ".[ingest]"
PYTHONPATH=src python scripts/ingest_historical_scr.py \
  --manifest /path/to/reviewed-source-manifest.json \
  --assets /path/to/official-archive-pairs --out /path/to/new-audit-folder
```

Each manifest row has `id`, `archive_partition`, `pdf_sha256`, and `metadata_sha256`. For example,
an ID starting with `1954_` obtained in partition 1953 uses files `1953/<id>.pdf` and `1953/<id>.json`.
The output contains an acceptance/withhold audit and a `records/` directory; treat it as a separate
candidate. Record credit to Dattam Labs/eCourts, CC BY 4.0, and verify an incremental index against
a frozen citation probe set before release. Identical cross-partition copies may be deduplicated;
conflicting source copies or citation owners are withheld. Exact SCR identity, decision date and a
safe judgment boundary are required. Scanned pages or ambiguous multi-opinion boundaries remain
unavailable for verification; do not fall back to indexing headnotes.

## Web page

```bash
python -m pip install -e ".[web]"  # PDF extraction support
python -m claimcheck.accounts --db accounts/accounts.db link you@example.com --admin    # prints a one-time link for the first administrator
python -m claimcheck.web --corpus data/insc.db --accounts accounts/accounts.db --audit audit/web.jsonl
```

Paste a brief or choose a TXT, DOCX, or text-based PDF file. DOCX notes are included. PDF extraction runs locally and
supports up to 200 pages per document. The report identifies pages with no extractable text and notes any repeated SCR page
headers excluded from the check. A finding can open the uploaded
PDF at the page containing its citation in a compatible browser viewer. Unchecked references show every page where the parser detected them, even when repeated, without treating those references as verified. Use an OCR copy for image-only PDFs.
The results show flagged findings first and can be filtered by status. Use **Remaining review** to find flagged or unchecked entries without a decision and anything marked Unresolved. Its count is reviewer progress, not a verdict: decisions do not change the automated findings, and coverage warnings remain separate. Open a finding to compare the brief excerpt and available
corpus evidence. Verified quote segments can show the original wording when the match is unique. Extracted paragraph
labels are not court pinpoints. For quotes with an ellipsis, the quoted parts must appear in order without overlapping.
Matching order does not establish that the omitted wording leaves the meaning intact. Near-match quotations show the changed
words. Unresolved citations can show possible corpus matches when the checker identifies a candidate. Record decisions and
notes on findings and unchecked references, then download a
plain-text review or JSON report. For unresolved historical INSC/SCR citations, the result also checks the
configured metadata catalog by exact number. It shows the official register locator and the exact official PDF
link when that citation/decision-date tuple is independently known; it does not verify the asserted case name,
quoted words or legal status. The automated finding remains unresolved. Source links open in a separate tab so
review decisions stay available. The same locator is saved in the report and included in text and JSON downloads.
Follow-up is bounded to 100 unresolved entries and 40 distinct numbers per brief; a missing or unavailable
catalog does not turn a citation into a negative result.
Use **Save review** to keep a private copy of the report, reviewer annotations,
and any current comparison baseline. Saved reviews can contain excerpts. The original upload is held in memory;
when you reopen a saved PDF review, its page references are shown without reopening the original file.
Search by title in **Saved reviews** or pin a reopened report as the baseline for a revised brief. In **Account**,
export or delete your saved reviews. Saved review data resides in the account database and follows its backup lifecycle.
Choose **Use as baseline** on a report, then check a revised brief in the same tab. The comparison shows findings that now
verify, new issues, findings still flagged, and issues that are no longer detected. The baseline lives in the current tab.
Still-flagged, new, and not-detected findings are shown first. Open a current finding directly from the comparison to review its evidence. A not-detected finding may reflect a removed or differently written citation. Check the revised brief before calling it fixed; decisions from the baseline are not applied to the revision.
Review reports and downloads record a corpus snapshot ID. It identifies the ordered case records, including their text and
citation aliases, not the app version or the state of the law. Comparisons warn when IDs differ or an older review has no ID.
The full download includes extracted claim text and evidence. **More actions → Download reviewer handoff** instead creates a local text work list with outstanding citation identifiers, available PDF pages, and separately listed coverage or not-detected items. It leaves out brief passages, reviewer notes, and document fingerprints. Citation and reference identifiers can still be confidential; review the file before sharing. By default accounts are by invitation: an administrator
creates one-time links (72 hours) on the Users page and sends them privately; the same links reset forgotten passwords. No email is sent.
Sessions end after 12 idle hours or 7 days. Add `--behind-proxy` only if a proxy sets `X-Forwarded-For`. Back up `accounts/`.
Sign in with Google or Microsoft (work or school accounts) as well: set `CLAIMCHECK_PUBLIC_URL` and a client id and secret
per provider (see `src/claimcheck/oauth.py`), and register `<public URL>/oauth/callback` as the redirect URI. A provider only
signs in someone whose verified address already has an account or invitation. Microsoft apps must send the optional `xms_edov`
and `email` claims. With email set (`CLAIMCHECK_SMTP_*`, `CLAIMCHECK_MAIL_FROM`, see `src/claimcheck/mail.py`), people reset forgotten passwords
themselves, and with `CLAIMCHECK_SIGNUP=open` anyone may create an account: they are emailed a link and choose their password
there, so nobody can sign up with someone else's address. Each user may attempt 20 checks per 15 minutes. PDF and DOCX extraction runs in a disposable process with a wall-clock limit and POSIX CPU and Linux address-space limits where supported. Configure an HTTPS reverse proxy with connection, request-body, and rate limits.
There is no two-factor sign-in for password accounts yet.
Serve it behind HTTPS. Briefs are not stored by the web checker. Its optional audit log records user IDs and aggregate check outcomes, not citation text or document fingerprints. Existing audit files and backups are unchanged; protect or retire them according to your retention policy. The separate CLI audit still records detailed findings.

### Optional historical judgment draft preview

The historical catalog can link to up to 14 **review-only** Supreme Court
JUDIS transcriptions from 2007–08. These drafts do not improve or
participate in quote verification. Held cases have no preview. Each draft labels
physical source pages and links back to the official PDF; rely on the source, not
the transcription, when quoting.

Locally, with the pinned official JUDIS pilot outputs and its pinned Python
dependencies already available, run:

```sh
python scripts/build_judis_preview.py /path/to/judis-2007-reviewed-results /path/to/new-preview.json
```

The command expects a new filename and checks the pilot receipt and all three
draft and page digests. To build the 14-draft edition, use the original artifact,
the pinned archive/SCI registry reconciliation, the checksummed archive TAR
cache and only the independently discovered official PDFs listed in
`scripts/review_recipes/judis-preview-expansion.json`:

```sh
python scripts/build_judis_preview_expansion.py /path/to/previous-preview.json /path/to/reconciliation.json /path/to/tar-cache /path/to/official-pdfs /path/to/new-preview.json
```

The builder checks every expected edition, reporter docket and physical page
boundary; it writes nothing if a reviewed edition is missing, changed or fails a
check. The source-page spans and cross-edition overlap are diagnostics, not quote
verification. Supply either built artifact via the web command's
`--historical-judis-preview` option, alongside `--historical-catalog`. Mount it
read-only in container installs; neither file is the quote corpus. The app
accepts only the exact built artifact. Missing or changed files do not break
catalog search or brief checking. Do not commit the artifact or source PDFs.

Administrators may use the [bounded historical source review queue](docs/historical-source-review-queue.md)
for the three pinned source packets. Two distinct accounts must independently
review the original pages. Receipts never admit judgment text; the exact
private expanded preview is a deployment prerequisite for recording reviews.
For future cases, the offline [archive source-review worklist](docs/archive-source-review-batch.md)
connects pinned audit candidates to exact official register locators and excludes
existing corpus matches; it never admits text.

## Case research and private citation shortlist

Use **Case research** to search existing indexed judgments by legal keywords,
exact word sequence, name or citation, filter by court/year, inspect
archive-linked extracted passages (not court pinpoints), and carry selected
citation numbers into brief checking. Unlinked records and historical metadata
remain explicitly limited. See [the case research workspace](docs/case-research-workspace.md)
for coverage, source and privacy limitations.

## What it checks

For every full case citation, either `Party v. Party, 123 Reporter 456 (Court Year)` or Indian (`2026 INSC 668`,
`(1973) 4 SCC 225`, `2019 SCC OnLine SC 12`, `AIR 1978 SC 597`, `[2025] 10 S.C.R. 131`, with or without a case name):

| Check | Result if it fails |
| --- | --- |
| Citation resolves to a case in the corpus | `not_found` |
| The name matches the case at that citation (or the name exists at a different citation) | `citation_mismatch` |
| Every quoted passage appears word for word in the cited case (punctuation, case, `[t]he` brackets and `...` ignored; one changed word is a mismatch) | `quote_mismatch`, with the exact word diff and the real passage |
| The non-quoted claim is supported by a passage of the cited case | `proposition_unsupported` or `needs_review` |

A citation that resolves but has no claim or quote to check is `citation_exists`, not `verified`.
If the corpus has the named case but no citation in that reporter (e.g. no SCC number), the result is `needs_review`.

Exit code is 0 only if at least one citation was found, everything verifies and no reference was left unchecked, so it can gate a CI step or a filing workflow.

## Audit trail

`--audit` appends one entry per document and per finding to a JSONL file. Each entry includes the previous
entry's hash, so editing, deleting or reordering history is detected by `audit-verify`. This proves the log was
not altered after the fact; it does not prove the events were truthful. Anchor the latest hash somewhere you
do not control if you need that.

For evaluation, see the [product benchmark](docs/product-benchmark.md) and the [development regression check](docs/dev-verifier-regression.md).

## Benchmark (real judgments, 2,125 examples)

The [product benchmark](docs/product-benchmark.md) covers the authenticated PDF and text workflow on original judgment PDFs.

`data/bench_real` is made from what later Supreme Court judgments say about earlier ones (text CC-BY-4.0, Dattam Labs/eCourts).
A correct example is never filtered by whether the checker can match it. Errors are made by rule, and 62 reversals by hand.
Half the cited cases are for tuning (`dev`), half are held out (`test`). Rebuild: `python scripts/build_real_bench.py data/insc.db data/bench_real`.

    python -m claimcheck bench --corpus data/insc.db --bench data/bench_real --tag test

| Held-out half (1,048) | n | passed | held for review | named as an error |
| --- | --- | --- | --- | --- |
| genuine quote | 132 | 83 | 20 | 29 |
| genuine claim | 79 | 38 | 32 | 9 |
| quote with one word changed | 106 | 0 | 0 | 106 |
| quote from another case | 132 | 0 | 0 | 132 |
| claim from another case (random / similar) | 79 / 67 | 0 / 3 | 6 / 21 | 73 / 43 |
| claim reversed by hand | 31 | 5 | 23 | 3 |
| wrong case name | 211 | 0 | 0 | 211 |
| invented case | 211 | 0 | 17 | 194 |

Limits: every cited case is in the corpus, so missing cases are not measured. Invented citations are easy. Labels were read by an AI
model, not by a lawyer. Genuine quotes fail mostly where the citing judge used the SCC text, whose editors make
small changes to the SCR text in the corpus.

## Benchmark (synthetic, 88 examples)

Same inputs scored with the full verifier and with an "existence-only" baseline (what a basic cite-checker does).

| Error type | claimcheck caught | existence-only caught |
| --- | --- | --- |
| fake case | 8/8 | 8/8 |
| real name, wrong citation (or reverse) | 16/16 | 8/16 |
| altered or invented quote | 16/16 | 0/16 |
| wrong or reversed holding | 16/24 | 0/24 |

**Read the last row carefully.** The 8 misses are the adversarial set: holdings reversed *without* negation
words ("owes a duty" becomes "is excused from"). The default lexical judge catches none of them, and it also
wrongly flags all 8 correct-but-paraphrased filings. That is the honest limit of a word-overlap judge, and why
the judge is pluggable. The other rows are templated by the same author as the checker, so 100% there shows the
mechanics work, not that real filings will score 100%.

## What this does not do yet

- **Real data.** The corpus is fictional. Real accuracy depends on a real corpus (open case law, or licensed data)
  and a benchmark built from real sanction orders. Building that benchmark is the next milestone.
- **Semantic judging.** Reversals without negation and heavy paraphrase need a stronger judge. Implement
  `PropositionJudge.judge(proposition, case)` (see `verify.py`). Keep it retrieval-grounded: it must only ever see
  passages of the cited case, never answer from its own memory.
- **Short forms and other authorities.** `Name (supra)` is checked against the one earlier citation it can mean. Other `supra`, `Id.`, High Court neutral citations (`2023:DHC:123`), JT, SCALE and
  similar reporters, and case names with no citation are listed as "not checked" and hold the result at `needs_review`.
  Detection is by pattern, so an unfamiliar format can still be missed. Statutes and secondary sources are not checked.
- **Absence is not proof.** `not_found` means "not in this corpus". Confirm against an authoritative source.
- **Scale.** Matching is plain Python over the cited case's text. Fine for documents, not tuned for large corpora.
- **Who is speaking.** Paragraphs recording counsel's submissions are recognised by wording and headings, and a match found
  only there is `needs_review`. This is a heuristic; it misses some. Dissents and quoted lower-court orders count as the Court.
- **No legal advice.** It checks consistency with a corpus. A human must read the authority.

## Layout

```
src/claimcheck/  extract.py (citations, quotes) · corpus.py (index, BM25) · verify.py (checks, judge interface)
                 audit.py (hash chain) · bench.py (scoring) · report.py · cli.py
scripts/generate_data.py   builds data/corpus and data/bench from fictional seeds
tests/                     29 tests
```

## Roadmap

1. Real-corpus ingestion and a benchmark from public sanction orders (labelled by error type).
2. LLM or NLI judge behind `PropositionJudge`, evaluated on the adversarial set before it is trusted.
3. Short-form citations, then statutes.
4. Word add-in and an eval API for legal-AI vendors.
5. Generalise from filings to agent actions: the same claim, evidence and audit-log model, applied to tool calls.

License: not chosen yet.

### Optional browser smoke test

This synthetic test starts a temporary local server and uses a fictional PDF to verify upload, save and reopening a review. It is not part of the default suite and never connects to a deployed instance. With the development extra installed, Node.js and npm available:

```sh
browser_tools=$(mktemp -d)
npm install --prefix "$browser_tools" --no-save playwright@1.64.1
"$browser_tools/node_modules/.bin/playwright" install chromium
NODE_PATH="$browser_tools/node_modules" python -m pytest -q tests/browser_smoke.py
```

If you already have a Playwright install, set `NODE_PATH` to that install's `node_modules`. To use installed Google Chrome instead of downloading Chromium, set `CITENOTCH_CHROMIUM_CHANNEL=chrome`. On Linux, the browser may also need Playwright's system dependencies.
