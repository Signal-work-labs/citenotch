# Reviewed authority relationships

CiteNotch exposes bounded unclassified citation mentions by default. A
matching citation is not a conclusion that the later court followed,
distinguished or overruled the earlier judgment. No complete good-law
determination is made by this feature.

An optional operator-mounted reviewed graph makes explicit, edge-specific
human review decisions available without changing the quotation verifier.
The graph is tied to the exact loaded corpus snapshot, both judgment text
hashes, unique direct neutral citations, demonstrably later decision date
(or year), an exact contiguous source excerpt and independent review
reference/time. Duplicate/conflicting edges, ambiguous citation mappings,
stale text or snapshots, unsupported labels and missing source proof are
rejected. Runtime only accepts a separately pinned manifest SHA-256.

## Build and review a queue

From a read-only, authorized public Supreme Court corpus:

```sh
python scripts/build_treatment_candidates.py --corpus /path/to/corpus.db \
  --citation '2023 insc 202' > review-candidates.json
```

This bounded query samples up to 40 later candidates, emits at most 20
unclassified exact references and leaves treatment, reviewer, original-PDF
hash/page and review time empty. It **cannot** be mounted as reviewed.
A qualified reviewer must read the original judgment and relevant legal
context, confirm the specific relationship (followed, distinguished,
overruled, referred), select a uniquely matching excerpt containing the
cited authority, and fill the official Supreme Court PDF link/hash/page,
reviewer reference, and timezone-bearing past review timestamp. Do not
use an AI-generated or unvalidated label in place of this review.

Save each original PDF by SHA-256 as `<hash>.pdf` in a private review
directory. Require the offline gate before mounting:

```sh
python scripts/validate_treatment_graph.py --corpus /path/to/corpus.db \
  --artifact reviewed.json --sha256 '<exact manifest digest>' --pdf-dir /path/to/pdfs
```

The validator verifies exact original PDF hashes, page ranges and uniquely
matching normalized-whitespace excerpts on those pages. It deliberately
holds OCR-only and cross-page evidence; textual match is not independent
legal judgment. The operator is responsible for the reviewer and provenance
assertion. Runtime cannot verify human reviewer identity itself.

Configure CLAIMCHECK_TREATMENT_PATH and CLAIMCHECK_TREATMENT_SHA256 only
after the offline gate and external human review; mount the artifact
read-only. The application displays reviewer-supplied relationships and
their source links, but still leaves overall authority status unknown.
Invalid or missing artifacts fail closed without impairing brief verification.

No reviewed real entries are shipped or mounted. Synthetic test review
records are labeled fictional. A local read-only pilot over 2,530 public
indexed records sampled 50 direct neutral citations; one unclassified
candidate for 2023 INSC 202 was emitted, ready for manual source review.
This is not a completed citator or a representative coverage estimate.
