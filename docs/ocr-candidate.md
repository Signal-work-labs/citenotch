# Optional local PDF OCR candidate

This is a separate, fail-closed build target, not a change to the default
production image. It adds exact signed Alpine packages Poppler utilities
25.12.0-r1 and Tesseract/English data 5.5.5-r0. The default image continues
to serve text-based PDF uploads without OCR. CI builds, runs and scans the
OCR candidate on ARM64 with the same high/critical vulnerability threshold.

An enabled installation requires Linux, a real tmpfs mounted at /dev/shm,
and the installed renderer and OCR binary paths. The enable flag is
CLAIMCHECK_ENABLE_OCR=1 (set on the optional image). The authenticated user
must explicitly choose OCR for that PDF. It never runs for pasted text.

Only pages with no extractable text are eligible (up to four attempts per
PDF). Each is rendered to at most 1800 pixels in the longest dimension,
English recognition is bounded to six seconds per subprocess, and the
existing single-worker memory/CPU limits remain in effect. Parent process
group timeout is 55 seconds and the parent cleans its private temporary RAM
directory even after a timeout. No uploaded file is written to persistent
storage; failed or unattempted pages remain unreadable. The scan does not
guarantee that handwritten, multilingual, mixed text/image, or complex
scans are accurately transcribed.

Every OCR-transcribed page is identified in the report, with a coverage
warning, original PDF page link and manual review obligation. Individual
citation status compares the recognized text against the corpus, not the
original image. OCR coverage warnings prevent an all-verified report status.
No legal status conclusion is supplied.

The CI probe uses the 26 KiB checked-in fictional raster-only PDF (synthetic rendered text embedded as an image, hash pinned; no text layer) and the actual
authenticated HTTP upload endpoint, proving no-ocr rejection, explicit
recognition, citation extraction, page provenance and RAM cleanup. Do not
enable this image on production until its exact ARM64 build, actual OCR
probe and strict security scan pass independently.
