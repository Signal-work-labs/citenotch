#!/usr/bin/env bash
# Run on the deployment host, using an already-built, exact candidate image ID.
set -euo pipefail
candidate=${1:?Usage: $0 sha256:IMAGE_ID [ACTIVE_CATALOG_HOST_FILE]}
[[ $# -le 2 ]] || exit 2
active_catalog=${2:-}
[[ $candidate =~ ^sha256:[a-f0-9]{64}$ ]] || { echo 'Use the full candidate image ID, not a tag.' >&2; exit 1; }
live=claimcheck-web
index=/srv/claimcheck/data/insc.db
if [[ $(docker inspect --format '{{.State.Health.Status}} {{.Config.User}} {{.HostConfig.ReadonlyRootfs}}' "$live") != 'healthy 1001:1001 true' ]]; then
  echo 'Current container is not healthy or its runtime layout changed.' >&2
  exit 1
fi
expected=$'/srv/claimcheck/accounts /app/accounts true\n/srv/claimcheck/audit /app/audit true\n/srv/claimcheck/data/insc.db /app/data/insc.db false'
if [[ -n $active_catalog ]]; then
  [[ $active_catalog =~ ^/srv/claimcheck/catalog/historical-[a-f0-9]{64}\.catalog\.sqlite3$ \
    && -f $active_catalog && ! -L $active_catalog \
    && ! -e $active_catalog-wal && ! -L $active_catalog-wal \
    && ! -e $active_catalog-journal && ! -L $active_catalog-journal \
    && ! -e $active_catalog-shm && ! -L $active_catalog-shm ]] || {
    echo 'Existing catalog must be the explicitly approved immutable file under the catalog path.' >&2
    exit 1
  }
  expected=$(printf '%s\n%s /app/catalog/historical.catalog.sqlite3 false\n' "$expected" "$active_catalog" | LC_ALL=C sort)
  catalog_pin=${active_catalog##*/historical-}
  catalog_pin=${catalog_pin%.catalog.sqlite3}
  [[ $(sha256sum "$active_catalog" | cut -d ' ' -f1) == "$catalog_pin" ]] || {
    echo 'Active catalog bytes differ from its pinned filename.' >&2
    exit 1
  }
  catalog_inode=$(stat -c '%d:%i' "$active_catalog")
  [[ $catalog_inode != "$(stat -c '%d:%i' "$index")" \
     && $catalog_inode == "$(docker exec "$live" stat -c '%d:%i' /app/catalog/historical.catalog.sqlite3)" ]] || {
    echo 'Live metadata catalog does not match its own host inode or is aliased to the quote corpus.' >&2
    exit 1
  }
fi
actual=$(docker inspect --format '{{range .Mounts}}{{println .Source .Destination .RW}}{{end}}' "$live" | sed '/^$/d' | LC_ALL=C sort)
[[ $actual == "$expected" ]] || { echo 'Unexpected live mounts; review configuration first.' >&2; exit 1; }
current=$(docker inspect --format '{{.Image}}' "$live")
docker image inspect "$current" "$candidate" >/dev/null
[[ -f $index && ! -L $index && ! -e $index-wal && ! -e $index-journal ]] || { echo 'Corpus is not a finalized regular file.' >&2; exit 1; }
# A file bind can retain the old inode after an atomic index publication.
mounted_inode=$(docker exec "$live" stat -c '%d:%i' /app/data/insc.db)
[[ $(stat -c '%d:%i' "$index") == "$mounted_inode" ]] || { echo 'Live container is pinned to a different corpus inode.' >&2; exit 1; }
before=$(stat -c '%d:%i:%s:%y' "$index")
probe="$(dirname "$0")/probe_web_release.py"
# Disposable container: no host secrets, ports, accounts, or audit mounts.
docker run --rm -i --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
  --user 1001:1001 --memory 1g --cpus 1 --tmpfs /tmp:rw,nosuid,nodev,size=64m \
  --mount "type=bind,src=$index,dst=/app/data/insc.db,readonly" \
  --entrypoint python "$candidate" - < "$probe"
[[ $(stat -c '%d:%i:%s:%y' "$index") == "$before" && ! -e $index-wal && ! -e $index-journal ]] || { echo 'Corpus changed during preflight; rerun after publication settles.' >&2; exit 1; }
if [[ -n $active_catalog && ( $(stat -c '%d:%i' "$active_catalog") != "$catalog_inode" \
   || $(docker exec "$live" stat -c '%d:%i' /app/catalog/historical.catalog.sqlite3) != "$catalog_inode" ) ]]; then
  echo 'Catalog changed during corpus preflight.' >&2
  exit 1
fi
[[ $(docker inspect --format '{{.Image}} {{.State.Health.Status}}' "$live") == "$current healthy" ]] || { echo 'Current release changed during preflight.' >&2; exit 1; }
printf 'Candidate image: %s\nKnown healthy rollback image: %s\n' "$candidate" "$current"
