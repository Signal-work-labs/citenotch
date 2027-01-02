# Prepare a bounded independent source-review batch

The existing archive manifest audit (#86) yields review-only extraction
candidates, not verified judgments. The private catalog and existing
verification corpus are separate. This operator command takes the audit
receipts and their independently retained pins, checks the matching catalog
and **re-reads the corresponding physical pages of the pinned official SCI
Phase II register**, then produces a short actionable worklist of judgments
with no matching citation in the existing verifier snapshot. It does not
fetch judgments, modify the database, enable a preview, create review
attestations, or admit text.

## Run offline

Use the existing locked pypdf 7.4.2 environment. Copy or create **closed**
read-only catalog and verifier SQLite snapshots (not a live database or its
WAL) and keep the receipts outside Git. The join and audit pins must be captured
from the existing trustworthy acquisition/reconciliation/audit run; do not
trust a new pin derived from an unreviewed external file. The register is the
[pinned SCI source](https://cdnbbsr.s3waas.gov.in/s3ec0490f1f4972d133619a60c30f3559e/documents/notices-circulars/27092023_103142.pdf).
The actual judgment PDFs can be independently located separately. The CLI
does not make any network requests.

```sh
PYTHONPATH=src uv run --no-sync python scripts/prepare_archive_source_batch.py \
  /private/review/worklist-001.json \
  --join /private/review/archive-register-join-v1.json --join-sha256 JOIN_PIN \
  --catalog /private/review/historical.catalog.sqlite3 --catalog-sha256 CATALOG_PIN \
  --corpus /private/review/closed-verifier.db --corpus-sha256 CORPUS_PIN \
  --register /private/review/official-annexure.pdf \
  --audit /private/review/audit-batch-001.json AUDIT_PIN \
  --audit /private/review/audit-batch-002.json SECOND_AUDIT_PIN \
  --limit 12
```

Inputs: version-1 **complete acquisition** audit batches (up to 32 receipts
with at most 64 records each), the exact pinned register join, the separate
catalog and immutable corpus snapshot, and the original 1,738-page official
register PDF. Each audit is pin-checked, must describe the same join, contain
no source approval/quote/index eligibility, and have non-overlapping
partition ranges and consistent manifest versions. Duplicate candidate
copies must agree; candidates with a held copy are withheld. We recheck
canonical archive ID, neutral citation, disposal date, complete SCR
reporter range (including supplement, volume and last printed folio) and
the unique official register locator. Register parsing uses the existing
strict layout parser, and the selected page and row digests are recorded.
Conflicting, incomplete or inaccessible locators remain held.

The batch deliberately excludes any existing exact, conflicting, or
uncertain index match, including alias claims. This is a scoped snapshot
check, not a claim that a judgment is absent from every corpus. Ordering is
smallest already-audited archive page count first, then archive ID; this
prioritizes manageable review workloads, **not legal relevance or text
accuracy**. At most 24 candidates and distinct official register pages are
read per invocation. For more batches, supply new non-overlapping audit
receipts and preserve prior outputs; this command does not track adjudication
or progress across runs. A digest mismatch refuses the run. The new
mode-0600 JSON output is created atomically without replacing an old file.
No original source snippets, case body text or private brief content is
exported.

## Review, do not promote

Each candidate remains `held_for_original_judgment_review`. The worklist
contains the exact official register page and row, SCR range, date, archived
PDF and artifact digests, verified register row and page-layout digests,
exact catalog search, and official e-SCR link. An exact JUDIS link is included
only if already present in the existing reviewed mapping. Never infer a PDF
identifier from an archive ID or a citation, and never interpret an absent
link as an absent judgment. Register physical page numbers are not
judgment pinpoints.

Use the checklist in each worklist and the existing independent
[historical source review workflow](historical-source-review-queue.md) for
pinned packets. Review the official original and archive version including
identity, exact body boundaries, punctuation, numbers, page/edition context
and applicable rights. A second genuinely independent reviewer must inspect
the same exact bytes. Any discrepancy remains held. New original judgment
packets require a separate reviewed preparation step; this worklist cannot
be mounted as the existing three-case admin preview. Only after independent
assessment and a separately approved corpus-admission proposal with
coverage and quote regression tests could reviewed text enter the verifier.
The output always has zero source-verified judgments and no eligibility.

This command is intended for the already-acquired archive audit receipts,
not another full corpus download. The list is not a court completeness
estimate or legal advice.
