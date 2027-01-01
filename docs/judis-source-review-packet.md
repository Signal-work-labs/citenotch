# Source-review packet for three missing historical decisions

This pilot is about **finding the original source and qualifying draft text**,
not admitting cases, certifying quotes, or determining legal authority. It
does not need access to private briefs, a production database, online AI, or
any new package dependency. Keep all PDFs, PNGs, extracted text and generated
receipts outside Git. The only shipped data are fixed public citation locators.

## Source identities and review scope

The selected three had **no primary or alias citation match** in the
12,566-record live text index on 1 January 2027. The separate 28,464-record
historical catalog identified these exact records. Fresh independent HTTPS
requests to the existing, previously discovered SCI JUDIS URLs all returned
HTTP 200 and the exact original pinned response hashes.

| Neutral / SCR | Official JUDIS | Register physical page / row | SCR physical docket page / printed folio | Official pages |
|---|---|---|---|---|
| 2007 INSC 29 / [2007] 1 SCR 774–783 | [31199](https://api.sci.gov.in/jonew/judis/31199.pdf) | 1320 / 21218 | 3 / 776 | 5 |
| 2007 INSC 483 / [2007] 5 SCR 832–849 | [28922](https://api.sci.gov.in/jonew/judis/28922.pdf) | 1346 / 21672 | 6 / 837 | 9 |
| 2007 INSC 632 / [2007] 7 SCR 275–280 | [29082](https://api.sci.gov.in/jonew/judis/29082.pdf) | 1355 / 21821 | 2 / 276 | 4 |

Assisted visual spot-checks inspected the exact rows of the
[official Phase II register](https://cdnbbsr.s3waas.gov.in/s3ec0490f1f4972d133619a60c30f3559e/documents/notices-circulars/27092023_103142.pdf)
and the original rendered official JUDIS first/last pages and archive SCR
first/docket/last pages. Dates, parties, printed appeal classifications and
docket number/year, SCR first and last folios, court name and terminal body
boundaries correspond. The 483 case's given name differs by one letter between
the printed register/SCR and the JUDIS caption; its docket, date, matching
parties and terminal text establish linkage without silently rewriting a name.
The SCR contains headnotes, reporter folios, and other material not present in
the JUDIS version; the page numbers are **not interchangeable**. This is not
independent human line-by-line review.

The app can link these three exact metadata identities to their original
official JUDIS PDFs. A conflicting citation, date, archive identity, register
row or folio suppresses the new link. Existing verified text outcomes and
coverage rules do not change. The official source is public to access; the
archive is attributed to Dattam Labs/eCourts under CC BY 4.0.
No right to republish the JUDIS edition is asserted and no court text is
published or added to the index by this pilot.

## Reproduce the offline receipt on macOS

Use the checked-out lockfile's pypdf 7.4.2 and installed macOS Swift/PDFKit:

```sh
uv sync --locked --extra dev
PYTHONPATH=src uv run --no-sync python scripts/prepare_judis_source_review.py \
  historical.catalog.sqlite3 judis-preview-v2.json annexure.pdf \
  /path/to/fresh-official-responses /path/to/exact-scr-members \
  /path/outside/repo/new-source-review-receipt.json
```

The inputs are the exact previously pinned catalog, expanded preview and
official register. Store original response bytes as the three JUDIS IDs
followed by `.pdf` and the matching SCR member bytes as their archive IDs
followed by `.pdf` in the respective directories. The script itself makes
**no network requests**. It rechecks all source pins, uniquely reproduces the
complete register row including case number and title, verifies official PDF
wrapper and complete physical page sequence, and reproduces the prior page
drafts (including every body hash, beginning and end). It separately checks
the exact SCR body-file digest and the previously reviewed title/docket anchors
and physical page count. It invokes a second local parser, macOS PDFKit, from
the same pinned PDF bytes, comparing each full physical page after whitespace
normalization only; punctuation, digits, order and capitalization are not
normalized. It returns only hashes, locators and held reasons to a newly named
mode-0600 receipt outside the repository. It never changes an index.

## Result and required independent review

All three document identities reconciled. Locked pypdf 7.4.2 reproduced
all 18 preview pages with exactly matched per-page body digests. Independent
PDFKit extraction agreed on **17/18 physical pages** after whitespace-only
normalization: 5/5 for 29, 8/9 for 483 and 4/4 for 632. **483 page 2 remains
held**: the source has measurement fragments at the end of separate visual
lines; pypdf and PDFKit put four such fragments in different positions.
The rendered page confirms unusual unit glyphs and fragmented line layout,
so neither parser may silently resolve them. Passing cross-parser alignment
does not authenticate the underlying characters, distinguish quotations from
the Court's own reasoning, or establish identical wording in the SCR edition.

**Zero judgments/pages have been independently approved for quote or index
admission.** All rows explicitly retain `source_verified: false`,
`human_source_review: not_performed` and `eligible_for_quote_or_index: false`.
A separate human review must compare each retained word, punctuation, numeric
unit, substantive quotation/context and beginning/end against the original
rendered official page, then independently adjudicate discrepancies, edition
choice and rights. Review two separate copies before a separately reviewed
corpus-admission proposal and before/after coverage regression. Do not
substitute this packet, source links or parser consensus for that review.
