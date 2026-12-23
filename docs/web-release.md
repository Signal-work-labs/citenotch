# Reviewed CiteNotch web release

This is a **preflight and rollback runbook**, not a deployment command. It does not modify the running service, publish an index, or wire itself into any server updater.

Production builds `claimcheck:local` from source via the host-only `/srv/claimcheck/compose.server.yml`. Keep that configuration, the existing read-only `data/insc.db` bind, and both writable `accounts` and `audit` binds. Do not use the development Compose file on that host.

1. During a reviewed release window, verify the running service health and separately verify the public `/health` route. Stop if any downloader/publisher is about to replace the index; do not trigger, pause or overwrite it from this workflow. Build the approved commit from a new clean checkout of the exact SHA, without copying the server's local data or secrets. Build/tag separately from `claimcheck:local`, and record the full candidate image ID from `docker image inspect`. Do not use a mutable tag as evidence of the tested image.
2. From that reviewed checkout run `bash scripts/preflight-web-release.sh sha256:<full-candidate-ID>` on the deployment host. It checks the current healthy container and mount layout, then starts an isolated non-root candidate with only the index mounted read-only. SQLite integrity, schema/search and loopback health must pass. It reports the exact existing rollback image ID. This does **not** check external auth or test against production account records.
3. Before changing the live container, retain the reported old image under a protected local rollback tag and save it to protected backup storage (`docker image save`); verify the tag resolves to the reported ID. Preserve the current host Compose/env configuration without printing secrets. Take and verify a private consistent account SQLite backup (SQLite online backup or quiesced snapshot) plus a consistent copy of the audit directory, including required key files. Keep permissions restrictive and rehearse restoring copies to a disposable instance. The old audit-only backup is **not** an account backup. Leave the corpus in place; if corpus publication is a separate release, retain its prior immutable snapshot separately.
4. Only after explicit deployment approval, use an operator-reviewed Compose override selecting the exact tested image (local protected tag verified against ID or registry digest). Recreate **web only** with `--no-build --pull never --no-deps`; do not restart unrelated apps or enable CLI. Preserve the binds and compare the resulting image ID against preflight. Verify container health and public health; perform an approved synthetic sign-in/review smoke. If the approved process cannot prevent a concurrent legacy updater from replacing the candidate, stop and synchronize that process first.
5. On failed release health, select the preserved old image in the same override and recreate **web only** with the same no-build/no-pull settings, preserving the binds. Verify the old ID and both health checks. Never restore database/audit snapshots over newer live data as part of a code rollback. If a release changes persistent schema or produces incompatible writes, stop and use a separately approved restore/reconciliation plan.

Do not run this check while index publication is changing the selected file. A different file/inode or journal after the probe invalidates the result. The read-only quick check can do disk I/O; use an approved preflight window.

## Optional historical citation catalog adoption

This is a separate, approved **operator change**, not a corpus update. Merging
the gate does not enable it. Never mount it over `/app/data/insc.db`, put the
catalog under a writable account/audit path, or use it for quote verification.
The current production command does not pass the catalog option.

1. Validate the source and immutable staged artifact **before** a release
   window. Start with the locally built `historical.catalog.sqlite3` and its
   `summary.json`, and independently record trusted SHA-256 values for both
   plus the official manifest and archive reconciliation. This pilot expects
   28,464 entries. Retain the exact two artifact files and hashes; don't
   substitute a later rebuild just because the count matches.
2. Verify the existing known-good runtime and backup/restore per the
   runbook above. From the reviewed checkout run the original corpus check
   and the read-only synthetic check against the same exact candidate ID.
   The second runs UID/GID 1001:1001 without external networking or
   production account/corpus/audit mounts. It checks both artifact hashes,
   schema, integrity, measured dates/rows, source receipts, known matches,
   the sign-in gate and an authenticated search. Test from the existing
   account-free copies only:

   ```sh
   bash scripts/preflight-web-release.sh "$CANDIDATE_SHA"
   bash scripts/preflight-historical-catalog-image.sh "$CANDIDATE_SHA" \
     "$CATALOG" "$SUMMARY" "$CATALOG_SHA" "$SUMMARY_SHA" \
     "$MANIFEST_SHA" "$RECONCILIATION_SHA" 28464
   ```

   The catalog and summary must be regular finalized files; the check
   rejects incorrect bytes, a wrong SQLite type, extra tables, sidecars,
   missing evidence or mismatched coverage. The preflight receipt is not
   authorization to activate.
3. **Only after specific approval to enable in production:** copy the
   byte-pinned catalog to a separate root-owned directory
   `/srv/claimcheck/catalog/` as `historical-<full-catalog-SHA>.catalog.sqlite3`;
   use a new filename, not an in-place update. Make it readable but not
   writable by UID 1001. Keep the summary next to the release evidence
   outside the app. Recompute destination hashes and rerun the check with
   the staged copy and approved image. Check the catalog's host inode is
   distinct from the existing corpus; never copy or inspect accounts simply
   to validate the catalog.
4. Use the existing coordinated release/lock procedure. If the host-only
   controller may recreate `web` without these reviewed arguments or
   mounts, stop and coordinate the change; do not pause other apps or
   activate conflicting deployments. Back up the original server Compose
   privately. The only additive Compose changes are one **read-only** file
   bind and appending the flag to the existing `claimcheck.web` command:

   ```text
   /srv/claimcheck/catalog/historical-<sha>.catalog.sqlite3:/app/catalog/historical.catalog.sqlite3:ro
   --historical-catalog /app/catalog/historical.catalog.sqlite3
   ```

   Preserve the existing command, image/runtime options and all three current
   binds. Compare rendered service config without exporting environment
   values or credentials. Recreate **web only**, `--no-build --pull never
   --no-deps`, from the exact approved image; never use the development
   Compose file on the server.
5. Verify the image and exact four mount identities/modes, unchanged corpus
   inode, same account/audit mount identities, local/public health and a
   signed-out redirect to the sign-in page. Verify the two known citations
   and the metadata-only notice through an authorized signed-in smoke. Use a
   disposable synthetic account only if its production creation is separately
   approved; otherwise an authorized operator can perform the signed-in check
   from their session. Signed-out health alone is not release proof.
6. **Disable/rollback:** restore the backup Compose or remove only the flag
   and fourth bind, using the known-good previous image if needed. Recreate
   only `web` and verify the existing three mounts, health, catalog
   unavailable state and original brief-checking path. Do not restore or
   overwrite live account/audit/corpus files for catalog rollback. Retain
   both immutable catalog and receipt for investigation. After adoption,
   future corpus preflight uses the exact active host catalog as its
   optional second argument, and the catalog image preflight still runs
   separately. Unknown extra mounts remain a hard stop.

The host-only controller and underlying Compose are not versioned or changed
by this PR. Read-only staging and local image checks do not rehearse that
operator handoff or verify production sign-in.

### Dependency gate

The checked-in `uv.lock` is used by both CI and the Docker build (web extra).
When a dependency changes, update its manifest and lock together with `uv lock`
and run `uv sync --locked --extra dev && uv run --no-sync python -m pytest -q`.
Dependabot proposes weekly uv, Docker and Actions version updates for review;
it does not merge or deploy them. Security-update availability additionally
depends on repository-level GitHub settings (unchanged here).

CI audits the actual locked web and test environments with pip-audit, then builds the
candidate Docker image on ARM64 (the production architecture), checks its synthetic benchmark/import as a non-root
user, and fails for high or critical known image vulnerabilities using Trivy.
It also runs weekly to detect advisories published after the last merge.
Unfixed advisories may block CI; don't suppress them to pass a release.
A successful CI run is not proof that production runs that exact image, nor a
substitute for the host-side release preflight above.

The ARM64 candidate uses official CPython 3.13.18 on Alpine 3.25 (digest
pinned): runtime dependencies remain the same pure-Python lock. The image
requires patched Alpine 3.25 signed packages (BusyBox, busybox-binsh and
ssl_client at least 1.38.0-r12; sqlite-libs at least 3.54.1-r1), since the base
digest predates those fixes. The build logs their actual versions and scans
the resulting candidate; rebuilding may receive later vendor patches. SQLite/FTS5,
TLS roots, account/session and the bounded PDF subprocess are exercised by
`scripts/probe_candidate_runtime.py` in the final non-root image, with only
temporary synthetic data. The production preflight must still check the real
read-only corpus, catalog, and deployment binds before any release.

The final image removes the complete unused pip/ensurepip distribution and
bundled code; dependency installation happens only in the builder. CI confirms
neither module is importable. This is not an advisory exception or a scanner
metadata deletion. Trivy continues to block all high/critical matches,
including unfixed operating-system vulnerabilities. Do not merge if the
replacement vendor base has any such findings.
