# CiteNotch evidence review workspace

Reference: [CiteNotch — Evidence Review Workspace in Google Stitch](https://stitch.withgoogle.com/projects/7048272683598968016) (private project; 9 synthetic design screens).

## Product structure

- Primary: Check a brief (upload/paste, actual results and evidence comparison); Saved reviews (private document register, resume, revision comparison, rename and delete).
- Sources & help: exact historical citation metadata lookup; coverage, supported citations, PDF/data handling; source-linked review-only draft reachable from the catalog, never part of quote verification.
- Account: existing password and saved-review data controls; Users appears only for administrators.
- Authentication: existing sign-in, invitation/reset and optional configured SSO. The fictional walkthrough remains linked from intake.

The design is a reference rather than executable generated HTML. It is implemented with the existing standard-library web server, inline CSP-hashed CSS/JS, existing routes and form controls. Counts, statuses, PDF coverage, source links and reviewer decisions are supplied by existing application logic. No fabricated source matches, new legal claims, or new verification features are introduced. On narrower screens the citation list and selected evidence stack. Filtered-out rows remain filter-hidden while selection is independent of review decisions and exports.

## Local UI fonts

The Latin variable WOFF2 files are self-hosted; other writing systems use fallback fonts. No user browser contacts Google Fonts, a CDN or Stitch. Source Sans 3 and Source Serif 4 are licensed under SIL OFL 1.1; see the adjacent licenses in `src/claimcheck/fonts`. Source URLs and SHA-256:

- Source Sans 3 v20 (400–700): https://fonts.gstatic.com/s/sourcesans3/v20/nwpStKy2OAdR1K-IwhWudF-R3w8aZejf5Hc.woff2 — `587435ca9d90732b8c1ce4958222c6ad3ade2b875500188e1d318efbcb61f4c5`
- Source Serif 4 v15 (400–700): https://fonts.gstatic.com/s/sourceserif4/v15/vEFF2_tTDB4M7-auWDN0ahZJW3IX2ih5nk3AucvUHf6kDXr4Y3qwzQ.woff2 — `8e38e3fbd74dea20aabe0831ffef04c9f30bf6fc5b99b7a2649be0dd8c6d859c`

Licenses: Google Fonts repository revision `ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9`, `ofl/sourcesans3/OFL.txt` and `ofl/sourceserif4/OFL.txt`.
