# Optional CiteNotch Word task pane

The Word concept is in the private Stitch evidence workspace. This candidate
uses the Microsoft Office Common JavaScript APIs, not the application-specific
write APIs. The add-in-only manifest requests ReadDocument, allowing selected
text and whole-document plain text; it does not request OOXML, write access,
automatic document corrections, or Microsoft Graph access.

References:
- https://learn.microsoft.com/en-us/office/dev/add-ins/develop/requesting-permissions-for-api-use-in-content-and-task-pane-add-ins
- https://learn.microsoft.com/en-us/office/dev/add-ins/develop/get-the-whole-document-from-an-add-in-for-powerpoint-or-word
- https://learn.microsoft.com/en-us/office/dev/add-ins/develop/xml-manifest-overview
- https://learn.microsoft.com/en-us/office/dev/add-ins/develop/specify-office-hosts-and-api-requirements

Disabled by default. An operator may qualify it on a real HTTPS instance
with CLAIMCHECK_ENABLE_WORD=1 and CLAIMCHECK_PUBLIC_URL set to the exact
HTTPS origin. Sign into CiteNotch, open Account > Word integration, download
and sideload the generated manifest into Word. Generate a one-use verification
code and enter it in the pane. Read selected or whole-document text; inspect
the preview, then choose Check displayed text explicitly. Results and local
human decisions can be exported as JSON; no draft edits are automatic.

The pane only loads the official Microsoft Office.js CDN and first-party
assets. Its separate CSP allows framing by Office hosts; the signed-in web
app retains its original CSP including frame-ancestors none. The API requires
the configured HTTPS Origin and a single-use, five-minute scoped code;
the token is kept in browser memory only, hashed server-side and bound to a
current session digest. Resetting a password, signing out, expiry, or issuing
another code revokes outstanding authorization. It cannot read saved reviews
or act as account authentication. The code is never put into a URL. The
check passes text through the existing verifier, uses rate limits and shared
memory bounds, logs only counts/status, and makes no new data persistence.

A mock Office runtime in the CI browser smoke verifies selection and plain
document text, explicit submission, no session cookie, token usage and result
rendering against a real synthetic CiteNotch server. The mock adapts the local
HTTP test origin to the configured HTTPS origin; separate tests prove wrong
origins are rejected. Real Word sideloading, CDN compatibility, and authorized
HTTPS runtime verification remain a release gate: Word was not installed on
the available Mac. Do not enable or advertise the integration as tested in
real Word until those checks pass. This is not an AppSource submission.
