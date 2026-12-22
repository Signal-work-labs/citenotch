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
