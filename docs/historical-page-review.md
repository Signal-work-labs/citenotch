# Historical PDF review pilot

Run `PYTHONPATH=src python scripts/review_historical_pdf.py PATH --sha256 PINNED_DIGEST`
with the pinned ingest dependency installed. Use an individual verified local
archive member and compare the numbered pages to the source PDF. The output is
an inspection receipt only; it contains no judgment text and is not a corpus
manifest. Recording stdout one file per source digest makes repeated batch
runs independently resumable. Each input is capped at 8 MiB and 40 PDF pages.

An edge position is an approximate visitor-coordinate hint. A missing position
may mean that separate extraction fragments contain only parts of the header.
Neither a missing flag nor an edge hit establishes genuine judgment boundaries.
Review page text against the original, including beginning and end. Never use
the receipt to drop words or admit a record without separate verification.

An offline five-document sample (67 pages) flagged 25 pages from four older
documents. Only four edge and two interior position hints appeared; the modern
2025 control had no flags. Coordinate-based removal would therefore be unsafe.

## Independent citation identity pilot

`python scripts/probe_official_citation_identity.py '1953 INSC 16' '[1953] 1 SCR 1144' 1953-02-27`
cross-checks three manually reviewed rows from the official SCI Phase II
annexure. The receipt cites the annexure page and row numbers, and hashes the
canonical JSON transcription of those rows, not the entire annexure PDF.
Run this check alongside the separate page receipt. A positive match confirms
only the three fields in the reviewed row, not the PDF body or any quote.
Absence means only that neither identifier occurs in these three rows.

To scale, pin a separately obtained copy of the official annexure by digest;
extract a bounded set of pages with physical page numbers and original row
numbers; verify multi-line parsing with manual double-entry for a stratified
sample, including same-day decisions and shared endpoint page numbers.
Publish a versioned manifest with source and row digests, and refuse duplicate
or incomplete keys. Keep identity review and successful body verification as
independent, non-substitutable checks. Do not use unverified bulk extraction
to admit cases or infer official court-wide coverage.

## Run the full Phase II manifest

With the optional ingest requirements, run
`python scripts/build_official_annexure_manifest.py ANNEXURE.pdf NEW-MANIFEST.json`.
The tool accepts only the exact pinned official PDF and pypdf 7.4.1. Keep both
files outside Git. It records physical PDF page, printed ordinal, INSC year
and serial, disposal date and SCR start/end pages for complete rows. It does
not infer missing SCR values. Version 2 reconstructs only one explicitly aligned
regular range on adjacent lines of the same page, with a numbered final line
and no evidence that the preceding line belongs to another row. Ambiguity,
duplicates, page errors, and missing observed ordinals are recorded for review.

The pinned 1,738-page file (two front-matter pages) yielded 20,467 full-field
candidates and 8,084 withheld rows. The 28,551 printed ordinals were all
observed; that is extraction evidence for this snapshot, not national court
coverage. The manifest does not authenticate judgment PDFs or wording and is
not an input to the corpus importer.

Version 2 produced 20,926 candidates, including 459 newly reconstructed rows.
All 20,467 existing records remained unchanged. 7,624 supplemental rows and
one invalid field combination remain withheld. Reconstructed records include
the extraction line numbers and digest of both unmodified source lines; preserve
the pinned PDF for independent verification. Next, verify supplemental notation
separately and run an offline exact archive-to-register join, retaining conflict
and absence reports without treating matches as text verification.

Version 3 retains the literal `scr_supplement_marker: "SUPP."` alongside
`scr_volume`. A supplement cannot be treated as the regular volume with the
same number. The aligned continuation check accepts both observed split
shapes. The pinned replay recovered 7,623 supplemental rows and retained every
one of the 20,926 previous candidate objects unchanged, with no page errors.
Two rows remain held: 1972 INSC 93 has a reversed printed range; 2003 INSC 519
uses an unsupported supplemental layout. An archive join must compare full
citation identity, including the supplement marker, and independently check
judgment text before any admission.

## Offline archive-to-register reconciliation

Run `PYTHONPATH=src python scripts/reconcile_official_archive.py BULK_CACHE VERSION_3_MANIFEST NEW_REPORT --manifest-sha256 PINNED_MANIFEST_DIGEST`.
Keep reports and source assets outside Git. The extractor checks all 75 metadata
TAR checksums and member counts against their receipts. It does not open the
judgment PDFs. A matched identity requires the exact INSC number, disposal
date and SCR first-page citation, with supplement volumes kept separate.
Cross-partition copies must have identical parsed fields (including the
archive party string), and no other archive ID may claim the neutral citation.
Party and case-number equality against the *official* source is not checked:
those fields are not present in the v3 manifest.

The pinned run checks 43,501 members: 28,464 distinct archive IDs match, two
refer to still-withheld official rows, 138 do not yield comparable archive
metadata, 9,690 are outside the date scope, and 52 have post-2013 archive
year disagreements that are not evaluated as register conflicts. One
nonstandard metadata filename is explicitly reported, not interpreted.
85 complete official rows have no neutral claim in recognized archive
metadata; 82 are from 1950–51, before the first cached partition. The remaining
three are from 1961, 1994 and 1997. This is a comparison of specified sources,
not evidence that the remaining court judgments do not exist.

Next, take only independently reviewed identity matches and verify printed
judgment boundaries and quotation text. Keep this transport report out of the
production corpus; no status in it authorizes admission.

## Candidate body receipt

Run `PYTHONPATH=src python scripts/review_archive_candidates.py JOIN BULK_CACHE NEW_RECEIPT --join-sha256 PIN --id ARCHIVE_ID`.
Repeat `--id` for up to 24 explicit records. Group by partition and use one
new output per batch; existing receipts are not overwritten. Work is limited
to 8 GiB total TAR bytes per batch, 8 MiB and 40 pages for each selected PDF.
TARs are streamed without extraction onto disk. The tool verifies each TAR
receipt and requires the same PDF member bytes across all metadata-observed
partitions. Output contains provenance, PDF and body digests, and a held
reason or mechanically-clean status, never body text. Human source review
cannot be granted by this tool.

All 29 tried real PDFs/identity controls stayed held. The detailed reason is
available per case: ambiguous or inconsistent delivered-judgment heading,
terminal disposition not established, detected reporter folio, or no exact
identity match. A synthetic clean control exercises the pass path; no real
source in this sample could defensibly pass. Next, use source-page review to
establish the precise heading/end conventions in one historical band at a
time; do not broaden acceptance based on rough positional OCR alone.

## One visually adjudicated body recovery: Godavari Parulekar

Use `swift scripts/recover_godavari_review.swift SCR_PDF` on macOS with
PDFKit and Vision. The script accepts only the pinned six-page Dattam SCR
edition of [1953] 1 SCR 210 / 1952 INSC 63 (archive partition 1953). The
[official JUDIS copy](https://api.sci.gov.in/jonew/judis/1093.pdf) corroborates
where the disposition ends but is a different edition, not an input.

The reviewed body rectangles are PDF pages 2–6. Page 1 is a headnote/jurisdiction
page; the part of page 6 following the actual disposition contains a reporter's
summary, agent information and the start of a different case. The old scan's
running headers, marginalia and separate footnotes are not included; inline
footnote marks can still be misread. Vision revision 3 returned 164 lines and
1,409 whitespace-delimited tokens on the observed Mac. Consecutive runs
produced the same SHA-256 for the local OCR. The alternate JUDIS edition and
two unrelated 1952 SCR PDFs were refused as expected.

The tool outputs only receipts by default. To inspect the extracted text,
use `--local-ocr NEW_TEXT_FILE` and keep that file outside Git. The output
retains the engine's wording and line breaks without rewriting them. Real
word-level OCR errors remain, so no output is quote-ready, human-certified,
or suitable for corpus admission. Do not reuse coordinates on another
edition. Before any admission, review each page word-for-word against its
source and record a separate independent verification.

## Compare the two Godavari editions without correcting either

With the existing pinned OCR text and receipt and the pinned JUDIS PDF:
`python scripts/compare_godavari_editions.py OCR_TEXT OCR_RECEIPT JUDIS_PDF NEW_DOCKET`.
Keep the docket outside Git: the individual entries contain small source text
segments. The comparator checks the source digests and bounds JUDIS independently
from page 2's judgment opening to page 4's operative dismissal. It preserves
separate coordinates: SCR region OCR line numbers and JUDIS extraction line
numbers are not printed line numbers. Low global similarity causes refusal;
local spans without surrounding anchors are explicitly marked uncertain.

The source-pinned run aligned 1,684 SCR tokens and 1,719 JUDIS tokens at
93.21% token similarity. There were 623 spacing or linebreak differences,
39 substitutions/segmentation differences, 30 punctuation differences, and 17
spans present in only one edition. Of these 709 entries, 39 were marked
uncertain. Spacing dominates because the two editions wrap lines differently;
these entries are not 709 substantive differences.

A six-entry visual spot check against the scan found three SCR OCR errors,
two secondary-edition transcriptions that disagreed with the SCR print, and
one layout-only span containing footnotes and an inserted reporter page
number. Keep reviewer decisions separately keyed by docket and discrepancy
SHA-256, with the actual inspected source page. The docket never chooses a
corrected string, fills in a review decision, or authorizes quotation.

## Apply the eight scan-confirmed Godavari edits

Run `python scripts/apply_godavari_scan_review.py OCR_TEXT OCR_RECEIPT DOCKET NEW_DRAFT`.
Save the draft outside Git; it contains the review-only text. It pins the input
OCR and requires each reviewed token to occur exactly once on its expected OCR
line, with the exact column and matching discrepancy in the source-pinned docket.
It records the prior and replacement tokens, scan region and links to the
discrepancy and docket digests. It never takes replacement wording from JUDIS.
A stale or ambiguous edit aborts the whole draft; existing output is not overwritten.

Eight edits were visually verified against SCR PDF pages 2–5. They include
printed word spelling/segmentation and correcting OCR readings of a fraction
and year. The other 701 docket entries are untouched (mostly spacing); even
an edited discrepancy can contain more than one issue. The result must not
be treated as a complete independent review or cited as verified wording.

### Two additional 1952 scan layouts (review only)

On a Mac with Swift, PDFKit and Vision:

```sh
swift scripts/recover_reviewed_scr_pilot.swift [--local-directory existing-dir] scr-1952-513.pdf scr-1952-674.pdf
```

Replace the bracketed argument with an existing local directory option or omit it.
Inputs are local PDF files only. There is no network access, fuzzy match,
automatic correction or importer integration. The command emits one JSON receipt
per batch (up to 12 input paths) to stdout and exits 2 if any input is held;
successful and held entries remain individually visible. Optional OCR drafts
are not sent to stdout, and the operation refuses to overwrite existing
drafts. Use a new Git-ignored folder for each run where drafts are needed.

| Edition | Identity in SCI Phase II register | Visually bounded printed body | Review draft on Mac |
|---|---|---|---|
| [1952] 1 SCR 513 | 1952 INSC 13; annexure physical page 10, row 120 | Physical pages 2–6; starts with Mukherjea J., ends before editor's repeated result | 202 OCR lines, 1,760 whitespace-delimited tokens |
| [1952] 1 SCR 674 | 1952 INSC 36; annexure physical page 11, row 143 | Physical pages 3–9; starts with Bose J. after dated delivery label, ends before reporter metadata | 266 OCR lines, 2,302 whitespace-delimited tokens |

The inputs are members of the [Supreme Court open-data archive](https://github.com/vanga/indian-supreme-court-judgments/blob/main/opendata/docs/dataset.md), 1952 partition, English PDF TAR.
The [official annexure](https://cdnbbsr.s3waas.gov.in/s3ec0490f1f4972d133619a60c30f3559e/documents/notices-circulars/27092023_103142.pdf)
confirms identity, not text. Physical PDF pages and top-left crop fractions are
recorded per source, with separate source, whole-draft and per-page SHA-256
digests and Vision/OS version. Marginal captions, folios, headnotes, separate
footnotes and the reporter's closing notation are outside the chosen body
regions. The result is deliberately **not** a complete transcription of the
edition or a verified text: for example, the first line of physical page 4
of 1952 INSC 36 prints `No. IV of 1950`; this run rendered that reference
as `No. 1V ot 10`. No correction was applied. Exact word, punctuation and
number checks against the scans (and independent review) are required before
any quotation or index admission. Other editions remain held; these crops
must not be extrapolated to them.

### Replay explicit high-risk scan decisions

```sh
python3 scripts/apply_scr_numeric_review.py SOURCE.pdf ORIGINAL.ocr.txt \
  RECEIPT.json scripts/review_recipes/1952_1_674_682.json NEW-LOCAL-DRAFT.json
```

Choose the recipe matching the archived PDF and exact OCR bytes; the other
included recipe is `1952_1_513_518.json`. Results and raw inputs are local
only and should remain outside Git. The replay checks original PDF and OCR
hashes, each receipt page digest, explicit 1-based OCR locations and
non-overlapping expected spans, and the enclosing source-image rectangle.
It never changes the inputs, overwrites an output, or promotes a candidate.
The receipt's OCR rectangles and each explicit review rectangle use top-left
physical page fractions. An alternate OCR run with different bytes needs
a fresh review. A region is the area a reviewer inspected, not an automatically
verified visual assertion.

Across the two 1952 editions, 18 targeted spans were checked against the printed
page: 12 confirmed unchanged, four corrected (the 1950 Act identifier and
three inline footnote markers), and two reporter citations held because a
separate printed footnote was outside the extracted judgment body. The set
checks selected dates, statutes, numerical counts and Roman numerals, but
does not measure recall or assess all numeric values/fractions. Footnote
content and all other phrases remain unverified; not quote-ready.

### Open the offline evidence queue

Using the same source PDF, original OCR, batch receipt and review recipe:

```sh
python3 scripts/build_scr_review_queue.py SOURCE.pdf ORIGINAL.ocr.txt \
  RECEIPT.json scripts/review_recipes/1952_1_674_682.json NEW-LOCAL-QUEUE.html
```

Open the generated HTML directly in a browser. Nothing needs to be served:
the page has no scripts or network resources, and scan PNG clips are embedded.
Keep the queue in a Git-ignored directory. macOS Swift/PDFKit verifies the scan
bytes again immediately before rasterization. Python first replays the
validated review and checks OCR hashes and coordinates; a mismatched input or
unavailable clip produces no report. Existing output is never overwritten.
Original OCR and the reviewed draft line appear together beside each scan
region (stacked on narrow screens), with physical page/rectangle and a clip
digest. The queue is read-only; it does not record new decisions.

In both pilot editions the image of the held item's linked reporter footnote
is separate from judgment text. The scans read `(1928) 55 I A. 96` in
1952 INSC 13 (PDF p. 5) and `(1910) I.L.R. 37 Cal. 259` in 1952 INSC 36
(PDF p. 8), with spacing normalized for display. These are provisional
transcriptions of the notes in the scanned editions, not independent
verification of the cited cases or quote-ready text. Both holds remain;
the other 16 decisions are unchanged.

### Record explicit review decisions

1. Build the offline queue with `--packet-output NEW-PACKET.json`. Keep the
   HTML and packet together and record the packet's SHA-256 separately
   (`shasum -a 256 NEW-PACKET.json`).
2. Open the HTML and visually review the numbered queue entries. Create an
   editable draft with
   `python3 scripts/record_scr_review_decisions.py NEW-PACKET.json QUEUE.html BLANK-DECISIONS.json --packet-sha256 PINNED_DIGEST`.
   It lists linked footnote entries, with neither outcome prefilled. Edit
   a local copy to enter `source_print` (`accept_as_printed` or `hold`),
   `target_identity`, reason, and external reference details. An operator
   may omit entries they have not reviewed yet.
3. Run the same command with a new output filename and
   `--decisions REVIEWED-DECISIONS.json`. The recorder rejects a changed
   queue, draft or evidence binding and never overwrites output. It is an
   integrity check, not a signature or proof of who conducted the review.
   Keep all artifacts local and out of Git.

A later judgment or catalog can corroborate a footnote, but cannot certify
the target's original content. Use `corroborated_only` for that result.
`accept_identity_only` requires an explicit operator decision and the
direct target document's exact local bytes via `--target-artifact`; the
operator is responsible for establishing authenticity. Neither outcome
verifies a proposition or quote. No decisions promote the judgment into
the search or citation corpus.

In the pilot, both source readings were accepted as printed; neither target
identity was accepted from an original target page:

- **Abdur Rahim v. Barkat Ali, printed (1928) 55 I A. 96.** An
  [Orissa High Court-hosted copy of the citing 1952 judgment](https://www.orissahighcourt.nic.in/uploads/vernacular_judgements/sc_judgements/Civil%20Appeal_99_1951_e.pdf#page=5)
  corroborates the source-print reading.
  [A later Supreme Court judgment](https://api.sci.gov.in/jonew/judis/541.pdf#page=2)
  names the target and cites 55 I.A. 96 with year 1927.
  [BAILII's Privy Council index](https://www.bailii.org/uk/cases/UKPC/1927/)
  lists the matching parties in [1927] UKPC 113, decided 2 December 1927. Keep
  that decision date separate from the 1928 label printed in the citing SCR;
  don't silently normalize the inconsistent dates. The target PDF was not
  accessible in this check.
- **Padmabati Dasi v. Rasik Lal Dhar, printed (1910) I.L.R. 37 Cal. 259.**
  [Amar Singh, Supreme Court Reports, para. 15](https://cdnbbsr.s3waas.gov.in/s3ec0490f1f4972d133619a60c30f3559e/documents/supremecourtreport/2011_v6_pii.pdf)
  and [an Allahabad High Court judgment, PDF p. 8](https://elegalix.allahabadhighcourt.in/elegalix/WebDownloadOriginalHCJudgmentDocument.do?translatedJudgmentID=21379#page=8)
  independently name the case and reporter citation. The
  [digitized Bengal Secretariat volume record](https://granthsanjeevani.com/jspui/handle/123456789/165417)
  establishes the edition, but opening its page viewer required sign-in. Page
  259 itself was not inspected.

Thus two explicit source-print acceptances, two identity corroborations only,
zero directly verified targets, and zero verified propositions or quotes.

### Search the separate offline historical citation catalog

A catalog can answer whether a particular citation, date, or decision year has an
exact match between the pinned SCI Phase II annexure and the open-archive
metadata. It does **not** verify or contain judgment text, quotes, titles, or
parties. It is not wired into the running app, its search database, or the
production deployment. Do not put the catalog file in the judgment index's
mount or enable quote lookups against it.

Build one new local catalog from the existing archive metadata TARs and the
trusted, digest-pinned outputs of the official manifest and reconciliation
steps. Use the project's normal Python environment (including its ingestion
dependencies) for the build. Keep outputs in a Git-ignored directory:

```sh
PYTHONPATH=src python scripts/historical_citation_catalog.py build \
  /path/to/metadata-cache/bulk manifest-v3.json archive-register-join-v1.json \
  historical.catalog.sqlite3 --manifest-sha256 PINNED_MANIFEST_SHA \
  --reconciliation-sha256 PINNED_RECONCILIATION_SHA
python scripts/historical_citation_catalog.py search historical.catalog.sqlite3 --neutral '1952 INSC 13'
python scripts/historical_citation_catalog.py search historical.catalog.sqlite3 --scr '[1952] 1 SCR 674'
python scripts/historical_citation_catalog.py search historical.catalog.sqlite3 --date 1952-03-07
python scripts/historical_citation_catalog.py search historical.catalog.sqlite3 --year 1965 --limit 10
python scripts/historical_citation_catalog.py summary historical.catalog.sqlite3
```

The build checks both input digests, replays all 75 metadata TAR receipts and
compares the complete reconciliation before writing anything. Results are
unique by neutral and exact SCR citation (regular and supplemental volumes
stay distinct). Each includes the official PDF page/row and archival
partition/member hash provenance. Output is a new file only; search opens it
read-only. Date and year filters use **decision**, not reporter, dates.
An empty result says there is no admitted match here, not that no case exists.

The full local pilot built **28,464 entries** across 63 represented decision
years (23 February 1951 to 17 December 2013), **10,969,088 bytes**. Year checks:
1952 (81), 1965 (309), 1995 (914), and 2013 (849), each with actual lookups.
Of the manifest's 28,549 parsed rows, 85 have no admitted archived match,
and two additional official rows remained held by its parser. The
reconciliation's 38,346 recognized archive IDs include 9,882 excluded:
9,690 outside the register years, 52 outside-scope conflicts, and 140
unknown archive/official metadata; one further unsupported archive metadata
member was not a recognized ID. These are different denominators, not
additional missing judgments to sum. This is neither court-wide completeness
nor a finding that the archived PDFs are quote-ready.

### Enable the optional signed-in catalog page locally

Start the existing server with a separate published catalog file:

```sh
python -m claimcheck.web --corpus path/to/judgment-corpus \
  --accounts path/to/accounts.db \
  --historical-catalog path/to/historical.catalog.sqlite3
```

After signing in, choose **Historical citations** in the main navigation.
Search by exact neutral citation, ordinary or supplemental SCR citation,
decision date, or decision year. Results show archival metadata and link to the
official *register* page (not a judgment text PDF), with at most 15 results
on one page. The view uses a separately configured read-only file; request
parameters cannot select a database. If the option is omitted, the page
explains that the catalog has not been enabled. If the configured catalog is
missing, corrupt or the wrong SQLite type, the catalog page is unavailable;
the application and brief checking still work. No quote-verification or
deployment settings change.

### Read text availability separately from citation metadata

In historical search, **Judgment text indexed** means one non-fictional
record in the existing brief-checking index shares the exact primary neutral
citation and primary SCR citation, or a matching dated, pinned archive
identity. Any contradictory recorded date, year, citation, or archive
identity suppresses the label. Older text-index rows can lack dates;
matching two primary citations can still establish linkage. A secondary or
ambiguous citation on its own never establishes text coverage. Status is
recomputed for visible rows and page counts are explicitly page-only. This
does not change the quote-verification rules or certify any quotation.

Direct judgment PDFs are linked only after checking the exact registered
citation and decision date against the original publication. This pilot
links the official SCI JUDIS copies for 1952 INSC 13, 36 and 63. The fixed
register page remains available for all rows; a verified document link can
exist even when no judgment text is indexed locally.

Read-only comparison with the 12,566-case deployed-equivalent snapshot
found **3,064** indexed matches and **25,400** catalog-only entries among
28,464 records; no conflicting or unconfirmed entries were observed in
that specific snapshot. In 1952, 2 of 81 catalog rows had indexed text;
2010 had 853 of 895, and 2013 had 817 of 849. These are overlap counts
for the two selected databases, not legal coverage or completeness.

### Batch pilot for missing text in 2007–2009

```sh
PYTHONPATH=src python scripts/pilot_missing_judgments.py \
  historical.catalog.sqlite3 APPROVED-QUOTE-SNAPSHOT.db archive-register-join-v1.json \
  /path/to/archive/bulk NEW-LOCAL-REVIEW-DIRECTORY \
  --catalog-sha256 CATALOG_PIN --quote-index-sha256 QUOTE_PIN --join-sha256 JOIN_PIN
```

This deliberately bounded test chooses 12 cases (10–16 configurable) per
decision year at evenly spaced positions across all exact catalog-only
matches sorted by date and neutral citation. It reads existing PDF TARs
only, validates those TAR receipts, retains only exact catalog/reconciliation
identities, holds inconsistent duplicate PDF copies, and caps individual
PDFs at 40 pages. There is no output index or data deployment.

The embedded text layer is not guaranteed to be born digital: some pages
are visibly scanned and contain OCR errors. A candidate needs independent
printed date and SCR identity, a unique complete court-delivery line with
judicial byline, an unambiguous final-page reporter disposition, and bounded
source pages with no recognized page or inline artifacts. Either an exact
initial SCR line or a standalone initial folio supported by a later exact
running reporter header is required. Uncertain pages remain held. When
both end boundaries are known, surviving pages may be written as individual
review-only fragments, with their page numbers, hashes and original layout
line ranges in the receipt; they are never assembled into a complete opinion.

The 36-PDF pilot used a pool of 1,320 (2007), 1,506 (2008) and 1,313 (2009)
eligible records. It recovered 7 partial pages from 5 different records;
31 produced no draft, and **zero complete judgments** passed. The largest
blockers were 13 ambiguous printed SCR identities and 8 unproven terminal
dispositions. In 2007 INSC 56, source-image inspection confirmed the
printed court-delivery line (physical p. 3), the body continuing under the
folio (p. 4) and the separately printed reporter outcome (p. 5). Only p. 4
survived the mechanical checks; p. 3 was withheld for residual embedded-text
artifacts and p. 5 for an uncertain continuation caption. Selected dates were spot-checked, not all words,
and neither a fragment nor the complete PDF has been approved for quotation.

### Try an independently published SCI JUDIS edition

This offline five-case follow-up starts with the exact 36-case pilot
receipt. Find possible editions by searching the exact party names,
decision date, and appeal number on the Supreme Court site, and check the
first page, not just a result title. Do not enumerate JUDIS document IDs.
Save only the five source responses below, as `<id>.pdf` in a private local
cache (the original fetched bytes, without altering their transport
wrapper). Search found official documents for five **2007** cases; no
2008–09 alternate was confirmed in this bounded check.

| Exact catalog identity | Official SCI PDF | Result |
|---|---|---|
| 2007 INSC 166 | [28670](https://api.sci.gov.in/jonew/judis/28670.pdf) | 9-page bounded review draft |
| 2007 INSC 386 | [28804](https://api.sci.gov.in/jonew/judis/28804.pdf) | 5-page bounded review draft |
| 2007 INSC 607 | [29048](https://api.sci.gov.in/jonew/judis/29048.pdf) | Compound appeal caption held |
| 2007 INSC 717 | [29159](https://api.sci.gov.in/jonew/judis/29159.pdf) | Case-type conflict held |
| 2007 INSC 937 | [29538](https://api.sci.gov.in/jonew/judis/29538.pdf) | 4-page bounded review draft |

```sh
PYTHONPATH=src python scripts/review_official_judis_pilot.py \
  SCR-PILOT-RECEIPT.json /path/to/archive/bulk /path/to/judis-cache \
  NEW-LOCAL-REVIEW-DIRECTORY --pilot-sha256 PINNED_SCR_PILOT_RECEIPT
```

The offline command rechecks TAR and SCR-member hashes, pins both raw SCI
responses and their PDF payloads, compares the SCR docket and parties with
the dated SCI heading, and checks consecutive page counters, unique body
start and independently pinned terminal phrasing. These official responses
include a four-byte byte-count prefix; both lengths and both hashes are
recorded. For INSC 386, direct scan review confirms Civil Appeal 1813 of
2007 on SCR physical p. 3 despite the embedded OCR reading it as
`l 813`. For INSC 717, SCR p. 2 really prints *Civil Appeal* under a
criminal jurisdiction caption while JUDIS lists *criminal*. We retain
the conflict rather than correct it silently. The opening and closing
of the alternate INSC 386 edition were also spot-checked against
the rendered official PDF (physical pp. 1 and 5).

Three alternate drafts across 18 physical pages were retained (8,035
whitespace-delimited words total); two were held. The overlap report
counts shared five-token spans against the unverified SCR extraction,
not an accuracy percentage: the two editions can differ, and text and
numbers can be misrendered. No quote, legal proposition, or corpus
admission has been verified. Nothing is fetched by the offline tool,
and no source PDFs or extracted judgment text belong in Git.

## Direct source identity and independent extraction packet

The [bounded source-review packet](judis-source-review-packet.md) independently
rechecks three exact catalog-only JUDIS identities and the corresponding
printed SCR scans. It exposes only their original official source locators,
compares page text using a second PDF extractor, and retains all judgments
as held for independent human review. No text is admitted.
