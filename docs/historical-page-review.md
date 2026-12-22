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
