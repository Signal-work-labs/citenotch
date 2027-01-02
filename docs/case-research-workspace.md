# Case research workspace

The existing judgment reader is now linked directly from the primary navigation
and the full-brief / quick-citation tabs. Search by **legal issue / keywords**,
**exact word sequence**, exact citation, case name, decision date or decision
year, with court and year filters. Results distinguish fictional samples,
archive-linked existing indexed text, unlinked index records, and exact
historical **metadata-only** matches. Missing records are not evidence that a
judgment is nonexistent. Exact historical catalog matches link only to an
independently known official PDF or official register locator; the catalog
never supplies quote evidence.

Keyword search is bounded lexical discovery, not a classifier, a legal
argument generator, a ranking of legal authority or a citator. For the issue
mode all meaningful search terms must occur in a bounded 520-character
window. Phrase mode matches a normalized consecutive word sequence; punctuation
and case are not the test for a legally exact quote. Use Quick citation for
actual quotation checks. Existing local FTS is used for safe candidate
selection, with filters applied before inspecting at most 100 candidate
records, at most 1,000,000 characters per case and 8,000,000 characters total,
then at most 35 displayed results. Source-linked results are inspected first;
other records may match. One research request at a time uses the existing
index lock, and per-account research requests are rate-limited separately.

Only an existing recognized archive source and at least one unambiguous
indexed primary citation (or a clearly fictional fixture) can supply a
research excerpt. The displayed passage is an exact substring of the
**existing indexed text** with a zero-based character range, end exclusive,
and a direct link to the exact extracted passage in its existing reader.
Neither a linked archive URL nor an extracted substring constitutes human
source review, certified edition, court page/paragraph pinpoint, holding,
legal conclusion or good-law assessment. Open the linked archived PDF and
an independently authoritative source to confirm. Cases without explicit
source linkage may appear as matching records, but their research excerpts
are withheld; use the official e-SCR search or the independently known
historical official link. No source lineage is guessed from IDs. Existing
verifier behavior, the original case reader, source-review gates and mounted
read-only corpus remain unchanged.

Use **Save citation** on an unambiguous result and your private **My citation
shortlist** keeps at most 20 citation identifiers, not search queries, quoted
passages or briefs. Remove a citation when done. **Check shortlist citations**
opens the existing brief-checking screen with only the current, still-matching
canonical citation numbers; there is no automatic check, generated claim, or
asserted quotation. Stale records are shown as unavailable and excluded from
carry. Duplicate citation numbers are deduplicated. Owner isolation is enforced
in SQLite, with session-bound anti-CSRF proof and same-origin checks. The
additive shortlist table has a foreign key to the owner's account; no external
AI model, provider, data collection or network request is introduced. Query
terms appear in the browser URL/history; users should enter short legal terms,
not private client briefs. Saved shortlist identifiers are private and the
app does not log query/brief text.

## Real public-source qualification (not legal advice)

On January 1, 2027, the existing local public index used for testing was
byte-identical to the deployed read-only corpus (478,494,720 bytes, SHA-256
`bdbe1041450f57898cca5900671431efd1f8899818571ed328a18627aa138cf3`). It held
12,566 indexed text records (Supreme Court 1952–2026), of which 281 had
recognizable archive links and unambiguous primary citations; 12,285 lacked
explicit archive linkage. The separately loaded metadata catalog contained
28,464 records and is not searched as a text corpus.

The issue search `natural justice hearing` returned 18 bounded lexical
results including five linked excerpts; `reasonable opportunity` in phrase
mode returned 20 including 13 linked excerpts. Local elapsed time was below
0.3 seconds in the initial screen; this is not a server throughput claim or a
ranking evaluation. For the first issue result, 2026 INSC 22 (Golden Food
Products India v. State of Uttar Pradesh), independently downloaded the
[official Supreme Court judgment](https://api.sci.gov.in/supremecourt/2024/33449/33449_2024_4_1502_67224_Judgement_06-Jan-2026.pdf)
(325,410 bytes, SHA-256 `2ace6e692406bc800bb054d3b4ab924d0eb65d3042a6601a9d69c8de515b161b`), checked title/neutral citation, and compared the complete 37-word indexed
excerpt at character offsets 7854–8102 (SHA-256
`5181c5f2aaa16bc0a0293acece65f765e851e6f0fc8726c3f9fbd5577c29bf4c`) against the
original physical PDF. Its normalized full word sequence was present on
physical page 8. This is one source spot-check, not independent human
verification of all passages. No official PDF or extracted text is committed,
no source status changes, no historical text admission and no court pinpoint
is inferred for general results.
