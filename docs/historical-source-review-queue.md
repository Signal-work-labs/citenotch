# Historical judgment source review queue

CiteNotch now has a role-restricted queue for the three original public source
identities in [the reproduced JUDIS source review packet](judis-source-review-packet.md).
It is separate from private brief reviews and the quote-verification corpus.
Neither the queue nor its receipt routes import, modify, or admit judgment
text. No court text or PDF is shipped with this feature.

## Operator readiness (required for actual review)

The existing `--historical-catalog` and new, separate `--source-review-preview` options
must point at the exact private read-only artifacts; the queue checks each
catalog identity and all pinned preview bytes, official download/payload
hashes, retained body hash and individual page hashes before showing a form
or accepting a receipt. The prior expanded preview is required (SHA-256
`bb35c1e4ecdace02bbabad1d8c5815afec75de2410b398cd0888752895d6398a`,
194,906 bytes); the historical catalog used in the pilot is pinned at
`9caba4d350f0acf35ea5ec24de33db1c16b79d3c510779e4cad200d2166f8108`.
The expanded preview contains review-only text, not independent human
verification. Keep the original artifact in private storage, out of Git, and
never mount it as a text corpus. No right to republish it is asserted.

The deployment may be running the catalog without the optional admin preview. In
that case the queue is still visible to administrators, displays the official
source links and readiness/held states, but cannot accept review receipts.
This is intentional. Before a separately approved private preview enablement,
run the read-only readiness command from the exact candidate checkout:

```sh
PYTHONPATH=src uv run --no-sync python scripts/preflight_source_review_queue.py \
  /path/to/historical.catalog.sqlite3 /path/to/judis-preview-v2.json
```

The report contains only citation locators, exact packet digests and readiness
counts, not text. It exits nonzero if any packet is unavailable. A count of
3/3 means all three may be inspected, not that anyone has verified them. Use
`--source-review-preview` only with the matching artifact,
mounted read-only and with unchanged authentication; run the preflight again
inside the candidate environment. This does not enable the separate general
member `--historical-judis-preview` route: keep that option disabled unless
separately approved. Admin-only draft rendering and receipts remain role gated.
Do not transfer, mount, enable or publish
without the operator's separate approval. No automatic changes to Compose,
production volumes or deployment are included in this PR.

## Independent review workflow

1. Sign in as an administrator. Open **Sources & help → Judgment source
   review**, or use **Open independent source review** on the exact historical
   citation result. Members do not receive these links or have queue access.
2. Open the original official PDF and the pinned review-only draft in separate
   tabs. Recalculate/confirm the official response and payload hashes using the
   offline source-review packet; never attest to a changed or unconfirmed download.
   Compare each retained physical page, full words, punctuation, digits, units,
   beginning/end, context and edition. The printed SCR folios and original
   JUDIS physical pages are not interchangeable.
3. Mark only pages that were actually inspected and match. Check the source and
   independence attestations. If uncertainty, inaccessible source, text order,
   or rights questions remain, select **Hold for further review** and the
   appropriate reason. A known extraction discrepancy (2007 INSC 483 page 2)
   cannot be marked matching; the packet stays held until a new explicitly
   reviewed packet exists.
4. Record an immutable receipt and download your own JSON evidence. A second
   **distinct active administrator account** must repeat the work independently;
   the other account's outcome and checklist are not shown while someone is
   reviewing. Distinct accounts alone do not establish distinct human reviewers;
   the operator must ensure they are genuinely independent. A third account
   cannot overwrite the first two receipts. Receipts contain structured
   checklist fields, timestamps, own internal account ID and source hashes only,
   not user briefs, source excerpts or arbitrary reviewer text.
5. Even two matching receipts are merely a **separate admission assessment
   required** state. The coordinator must independently inspect both receipts
   and original sources, adjudicate disagreements/edition rights, and prepare a
   separately reviewed corpus-admission proposal with before/after coverage
   and quotation regression evidence. The queue has no admit-text endpoint,
   status bit or corpus writer. A discrepancy or hold requires a new reviewed
   packet version, never erasing the earlier review or overriding a checkbox.

The new private table is additive in the existing account SQLite database,
uses a transaction for the two-account cap, and preserves receipts with a
foreign-key restriction. It does not touch saved reviews or the read-only
corpus. Receipt exports are owner-scoped; aggregate outcomes are visible
only after an account records its own independent receipt. The queue uses
session-bound CSRF proof, existing same-origin checks and current admin status
both at request entry and within the recording transaction. No network
requests are made by the server for judgment sources.
