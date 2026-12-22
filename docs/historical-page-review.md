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
