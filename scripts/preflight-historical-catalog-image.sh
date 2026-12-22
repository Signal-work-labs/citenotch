#!/usr/bin/env bash
# Isolated candidate check only. Does not modify server configuration or recreate a service.
set -euo pipefail
if [[ $# != 8 ]]; then
  echo 'Usage: preflight-historical-catalog-image.sh IMAGE_ID CATALOG SUMMARY CATALOG_SHA SUMMARY_SHA MANIFEST_SHA RECONCILIATION_SHA ROWS' >&2
  exit 2
fi
image=$1; catalog=$2; summary=$3
[[ $image =~ ^sha256:[a-f0-9]{64}$ ]] || { echo 'Use full local image ID.' >&2; exit 2; }
[[ $(docker image inspect --format '{{.Id}}' "$image") == "$image" ]] || exit 2
canonical_file() {
  local input=$1
  [[ -f $input && ! -L $input && $input != *','* && $input != *$'\n'* ]] || return 2
  printf '%s/%s\n' "$(cd -- "$(dirname -- "$input")" && pwd -P)" "$(basename -- "$input")"
}
catalog=$(canonical_file "$catalog")
summary=$(canonical_file "$summary")
[[ $catalog == *.catalog.sqlite3 && $catalog != "$summary" ]] || exit 2
for part in "$catalog"-wal "$catalog"-journal "$catalog"-shm; do
  [[ ! -e $part && ! -L $part ]] || { echo 'Catalog source has SQLite sidecars.' >&2; exit 2; }
done
probe="$(dirname "$0")/preflight_historical_catalog_release.py"
docker run --pull never --rm -i --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
  --user 1001:1001 --memory 384m --cpus 1 --tmpfs /tmp:rw,nosuid,nodev,noexec,size=32m \
  --mount "type=bind,src=$catalog,dst=/app/catalog/historical.catalog.sqlite3,readonly" \
  --mount "type=bind,src=$summary,dst=/app/catalog/summary.json,readonly" \
  --entrypoint python "$image" - /app/catalog/historical.catalog.sqlite3 /app/catalog/summary.json \
  --catalog-sha "$4" --summary-sha "$5" --manifest-sha "$6" --reconciliation-sha "$7" --rows "$8" < "$probe"
