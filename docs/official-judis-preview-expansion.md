# Bounded JUDIS preview expansion

This revision considered 19 additional public Supreme Court JUDIS PDF links
found in indexed court results. It does not assume that link IDs follow dates
or eSCR identifiers. The date-bearing reporter metadata identifies eSCR
members, not corresponding JUDIS files. This is a pilot, not a map of the
Court's historical holdings or a method for bulk acquisition.

The 11 additions (seven 2007 and four 2008) were exact catalog-only records
in the pinned local read-only quote snapshot. They add 48 physical pages. V2
retains all three rows from V1 verbatim, for 14 review-only drafts and 66
physical pages. Five-word-span overlaps with the extracted SCR are approximately
83–94% for these 11; the computed overlap is not an accuracy score and cannot
authenticate any individual quote. The builder pins original downloads and
register reconciliation, confirms reporter title/docket and normalizes
whitespace for page-level display. It does not fix case names, judicial
wording or digits. Visual spot checks on the pinned scans confirmed the
reporter docket in 2007 INSC 29 (PDF p. 3), 483 (p. 6) and 632 (p. 2),
where SCR extractors inserted marginal letters. Also inspected the official
terminal pages of 2007 INSC 34 (p. 7) and 2008 INSC 95 (p. 5); these
spot checks do not verify every line.

| Official JUDIS PDF ID | Not included |
|---|---|
| 28469 | Compound constitutional reference and outside the page budget. |
| 29007 | Matched lead docket with a separate connected-appeal caption; not accepted as a simple opinion. |
| 29130 | No unique match through the pinned archive/register reconciliation. |
| 30530, 30861, 31286 | Court orders with a different structure, not admitted as full judgment drafts. |
| 31380 | Printed report volume and catalog archive volume conflict; connected appeal also present. |
| 34667 | Appeal year in official judgment differs from matched archive metadata; digital proforma is not part of the opinion. |

The preview is disabled unless an operator explicitly supplies the separate
sidecar. It does not add cases or quotations to brief checking. Files and
publisher text remain outside Git.
