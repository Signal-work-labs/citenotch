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
