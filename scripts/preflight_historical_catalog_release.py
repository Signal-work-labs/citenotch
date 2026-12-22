"""Verify an exact staged historical catalog and smoke-test an isolated local app."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from http.cookies import SimpleCookie
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from claimcheck.accounts import Accounts
from claimcheck.corpus import Case, Corpus
from claimcheck.historical_catalog import catalog_summary, lookup, open_catalog
from claimcheck.historical_web import SCI_REGISTER
from claimcheck.web import COOKIE, make_server

MAX_CATALOG = 32 * 1024**2
MAX_SUMMARY = 100_000
HEX = re.compile(r"[0-9a-f]{64}")
ANNEXURE_SHA = "70ec8d62e1d6e7cd26cab7295fc4310b9aa55c61fcda8bb5f3ff5e97f7b29030"
COLUMNS = ("neutral", "decision_date", "decision_year", "reporter_year", "supplement",
           "volume", "first_page", "last_page", "register_page", "register_ordinal",
           "archive_id", "archive_copies")


def snapshot(path, limit):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= limit:
        raise ValueError("staged file must be regular, nonempty and within its size limit")
    with path.open("rb") as stream:
        stat = os.fstat(stream.fileno())
        content = stream.read(limit + 1)
    if len(content) != stat.st_size or len(content) > limit:
        raise ValueError("staged file changed during reading")
    return content, (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def no_sidecars(path):
    if any(os.path.lexists(str(path) + ending) for ending in ("-wal", "-journal", "-shm")):
        raise ValueError("catalog must be an immutable SQLite snapshot without sidecars")


def preflight(catalog, summary, *, catalog_sha, summary_sha, manifest_sha, reconciliation_sha, rows):
    if not all(HEX.fullmatch(value) for value in (catalog_sha, summary_sha, manifest_sha, reconciliation_sha)):
        raise ValueError("use full trusted SHA-256 values")
    if not 1 <= rows <= 30_000:
        raise ValueError("invalid expected row count")
    no_sidecars(catalog)
    artifact, identity = snapshot(catalog, MAX_CATALOG)
    report, report_identity = snapshot(summary, MAX_SUMMARY)
    if (sha(artifact), sha(report)) != (catalog_sha, summary_sha):
        raise ValueError("catalog or summary digest mismatch")
    release = json.loads(report)
    if not isinstance(release, dict) or release.get("catalog_bytes") != len(artifact):
        raise ValueError("release summary does not describe catalog bytes")
    with open_catalog(catalog) as db:
        deadline = time.monotonic() + 20
        db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        schema = {(r[0], r[1]) for r in db.execute(
            "SELECT name,type FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
        if schema != {("catalog_meta", "table"), ("citations", "table"), ("dates", "index"), ("years", "index")}:
            raise ValueError("not the expected metadata-only SQLite schema")
        if tuple(r[1] for r in db.execute("PRAGMA table_info(citations)")) != COLUMNS:
            raise ValueError("unexpected citation fields")
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("catalog SQLite quick_check failed")
        stored = catalog_summary(db)
        if {k: v for k, v in release.items() if k != "catalog_bytes"} != stored:
            raise ValueError("external summary does not match catalog metadata")
        prov = stored["provenance"]
        if (prov["annexure_url"] != SCI_REGISTER or prov["annexure_sha256"] != ANNEXURE_SHA
                or prov["manifest_sha256"] != manifest_sha or prov["reconciliation_sha256"] != reconciliation_sha
                or stored["eligible_for_quote_or_text_verification"] is not False):
            raise ValueError("catalog source provenance or metadata-only guard mismatch")
        partitions = prov["metadata_tar_receipts"]
        if ([p["partition"] for p in partitions] != list(range(1952, 2027)) or any(
                not HEX.fullmatch(p["sha256"]) or type(p["members"]) is not int or p["members"] < 1
                for p in partitions)):
            raise ValueError("archive receipt coverage mismatch")
        measured = db.execute("SELECT count(*),min(decision_date),max(decision_date) FROM citations").fetchone()
        expected = rows, stored["first_decision_date"], stored["last_decision_date"]
        per_year = {str(y): n for y, n in db.execute(
            "SELECT decision_year,count(*) FROM citations GROUP BY decision_year")}
        if (tuple(measured) != expected or stored["catalog_entries"] != rows or stored["official_matched"] != rows
                or per_year != stored["by_decision_year"]):
            raise ValueError("catalog row count, date range or year inventory mismatch")
        samples = {}
        for neutral, scr in (("1952 INSC 13", "[1952] 1 SCR 513"), ("2013 INSC 1", "[2013] 1 SCR 1")):
            hit = lookup(db, "neutral", neutral, limit=2, offset=0)
            if hit["matching"] != 1 or hit["rows"][0]["scr"] != scr:
                raise ValueError("known anchored citation missing or different")
            samples[neutral] = scr
    smoke(catalog, rows)
    no_sidecars(catalog)
    after, after_identity = snapshot(catalog, MAX_CATALOG)
    after_summary, after_report_identity = snapshot(summary, MAX_SUMMARY)
    if (after_identity, after_report_identity, sha(after), sha(after_summary)) != (
            identity, report_identity, catalog_sha, summary_sha):
        raise ValueError("catalog or summary changed during preflight")
    return {"status": "candidate_preflight_only", "catalog_sha256": catalog_sha,
            "summary_sha256": summary_sha, "manifest_sha256": manifest_sha,
            "reconciliation_sha256": reconciliation_sha, "catalog_entries": rows,
            "decision_dates": [measured[1], measured[2]], "sample_citations": samples,
            "synthetic_signed_in_and_signed_out_probe": "passed",
            "eligible_for_quote_or_text_verification": False}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def smoke(catalog, rows):
    # Synthetic accounts and a fictional corpus live only in a private scratch
    # directory, never beside or mounted from the production application.
    route = "/historical-citations"
    with TemporaryDirectory() as temp:
        accounts = Accounts(Path(temp) / "accounts.db")
        email, secret = "catalog-probe@example.test", "synthetic preview only"
        accounts.use_link(accounts.make_link(email), secret)
        corpus = Corpus([Case("fictional", "Synthetic verifier control", ["2025 INSC 15"], "SC", 2025,
                              "This fabricated control is not a judgment.", synthetic=True)])
        server = make_server(("127.0.0.1", 0), corpus, accounts, historical_catalog=catalog)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        root = f"http://127.0.0.1:{server.server_port}"
        opener = build_opener(NoRedirect())
        def get(path, cookie="", data=None):
            req = Request(root + path, headers={"Cookie": cookie}, data=data)
            try:
                with opener.open(req, timeout=5) as resp:
                    return resp.status, resp.read(80_000).decode("utf-8"), resp.headers
            except HTTPError as err:
                with err:
                    return err.code, err.read(80_000).decode("utf-8"), err.headers
        try:
            code, body, _ = get("/health")
            if (code, body) != (200, "ok"):
                raise ValueError("candidate loopback health failed")
            code, body, headers = get(route)
            if code != 303 or headers.get("Location") != "/login" or body:
                raise ValueError("candidate exposed catalog before sign-in")
            code, _, headers = get("/login", data=b"email=catalog-probe%40example.test&password=synthetic+preview+only")
            token = SimpleCookie(headers.get("Set-Cookie", "")).get(COOKIE)
            if code != 303 or token is None:
                raise ValueError("candidate synthetic login failed")
            cookie = f"{COOKIE}={token.value}"
            code, body, _ = get(route + "?kind=neutral&q=1952+INSC+13", cookie)
            if (code != 200 or f"{rows:,} matches" not in body or "[1952] 1 SCR 513" not in body
                    or "cannot verify quotes" not in body or "fabricated control" in body):
                raise ValueError("candidate catalog search or scope guard failed")
            code, body, _ = get("/", cookie)
            if code != 200 or "Check citations in a brief" not in body:
                raise ValueError("candidate brief page failed independently of catalog")
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=5)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("catalog", type=Path)
    cli.add_argument("summary", type=Path)
    for field in ("catalog", "summary", "manifest", "reconciliation"):
        cli.add_argument(f"--{field}-sha", required=True)
    cli.add_argument("--rows", type=int, required=True)
    args = cli.parse_args()
    try:
        result = preflight(**vars(args))
    except (OSError, TypeError, ValueError, KeyError, sqlite3.Error) as exc:
        cli.exit(2, f"Catalog preflight held: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
