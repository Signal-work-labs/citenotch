# Archive review manifest audit

The historical acquisition and raw-text extraction workflows produce
checksummed source inventories and review-only, per-PDF page artifacts. Use this
audit to triage those **already-extracted** artifacts without rescanning raw
TARs or PDFs, querying the web, or opening an index. It does not certify court
coverage, judgment boundaries, citations, or quotation accuracy.

## Run on a completed review partition

Install the existing locked ingest (or dev) extra. Use the scratch archive
root, not the production corpus. Select a year for which both acquisition
inventories and the review partition receipt are complete. The archive/join
files and review artifacts remain outside Git. Supply the SHA-256 pinned
independently by the existing reconciliation run (do not derive a new trusted
pin from an untrusted join):

```sh
PYTHONPATH=src python scripts/audit_archive_review.py \
  ARCHIVE_ROOT /path/to/new-review-receipt.json \
  --join-sha256 PINNED_JOIN_SHA256 --year 1952 --limit 32
```

It reads the pinned official-register join, acquisition progress, TAR
**receipt JSONs**, English and metadata inventory JSONs, paired-ID manifests
for every verified pair, and the selected review partition manifest. It
recomputes the manifest relationships and exact member multiset; it does not
independently rehash the original TAR/PDF data. Each invocation checks at most
64 compressed page artifacts (each bounded to 8 MiB compressed and decompressed,
40 pages and one million text characters). Manifest reads are bounded to
128 MiB in total, including 48 MiB for the pinned join. No source bytes or
extracted judgment text are written into the audit receipt. The only output
file is a newly named JSON receipt; existing files are not overwritten.

The receipt records input manifest digests, the stable manifest-set digest, and
the decompressed artifact JSON digest for every readable selected artifact. For
the next batch, use the returned `next_offset` and **the same**
`manifest_set_sha256`, and select a new output path:

```sh
PYTHONPATH=src python scripts/audit_archive_review.py \
  ARCHIVE_ROOT /path/to/new-review-receipt-2.json \
  --join-sha256 PINNED_JOIN_SHA256 --year 1952 --limit 32 \
  --offset NEXT_OFFSET --expect-manifest-set-sha256 PREVIOUS_MANIFEST_SET_SHA256
```

A changed input manifest set refuses the resume; start a new audit rather than
combining stale receipts. A null next offset means only that the last **batch**
for this partition has been visited. Retain all batch receipts if building a
partition-level review queue. The partition inventory counts summarize source
members/IDs, and batch status/flag counts refer only to selected review
records. No aggregate is a Supreme Court completeness or accuracy estimate.

## Read the queue

- `held_for_review` means at least one known blocker. This may be an existing
  extractor reason (timeout, OCR needed, oversized PDF, etc.), a disagreement
  between verified PDF or metadata copies, missing metadata/official identity,
  duplicate IDs, inconsistent review/join identity, archive SCR reporter
  year/supplement/volume/first-page vs the joined SCR fields, an invalid
  archive page range, or a missing/invalid artifact, page hash, physical
  sequence, or text count. Structural manifest inconsistencies and unexpected
  source verification/eligibility claims refuse the run before publishing.
- `raw_review_candidate` means those particular checks found no flag. Text
  quality hints (blank pages, approximate word count, replacement characters,
  reporter folios, judgment heading hits and the existing strict 1950s
  historical-body rule) help prioritize manual triage. The extraction lacks
  the visitor-coordinate/footnote evidence of the dedicated PDF reviewer, so
  even a positive historical boundary hint is not evidence of a complete
  judgment or reliable wording.
- An INSC/disposal-date/SCR join is identity evidence only. The official row
  page is a physical **register** locator, not a judgment pinpoint. The
  archive ID's terminal reporter page is not independently authenticated by
  the join, and comparing reporter span to physical PDF-page count is only a
  diagnostic. Post-2013 cases are outside the Phase II annexure scope and
  remain held, not absent from the court record.

Every record explicitly has `human_source_review: not_performed`,
`source_verified: false`, and `eligible_for_quote_or_index: false`. The audit
has no promotion, indexing, or quotation path. A future separately reviewed
source-evidence workflow must compare original judgment pages and precise
body boundaries, validate exact identity and pinpoint/wording evidence, and
pass the existing corpus admission/coverage gates before any candidate can
enter the verifier.

Synthetic tests exercise positive and negative manifests, duplicate editions,
identity and page-hash conflicts, held artifacts, invalid promotion claims,
and source-pinned resumability. Do not commit real receipt outputs or court
text artifacts.
