# Additional CiteNotch workflows

The six additional concept screens are in the private Stitch project
https://stitch.withgoogle.com/projects/7048272683598968016.

This change implements:
- Quick citation / optional quote check using the existing verifier, with a
  separate bounded reverse quote search. An exact word sequence is discovery,
  not a decision about legal applicability. Missing records and ambiguous
  citations remain unresolved. No quote text is logged or stored as a review.
- Judgment search (exact supported citation, case-name substring, decision date
  or year) over the loaded corpus. Extracted reading parts are not court
  pinpoints; the historical metadata lookup remains separate.
- Later citation mentions: unique directly indexed neutral citation only,
  bounded to 40 later candidate records and 20 displayed matches. Raw
  source excerpts are unclassified; the authority status is **unknown**.
  Validated treatment labels require an independently validated graph.
- Table of authorities, including unchecked entries, actual report findings,
  independent review decisions, source PDF links and PDF/text locations. The
  browser generates DOCX locally and prints/saves PDF via the browser print
  dialog. The corpus/document identities and coverage warnings are carried
  into exports. Different claimed names sharing a citation remain separate.
  No new runtime dependencies and no outgoing network calls.

The OCR and Word task-pane designs are planned separate changes. OCR needs a
separately scanned, resource-bounded local renderer/OCR candidate and explicit
OCR provenance. Word needs a secure HTTPS add-in integration with a scoped,
short-lived authorization path, not embedding the signed-in app or weakening
its content security policy. The validated treatment graph also remains a
separate qualification task. Do not market these as deployed features yet.
