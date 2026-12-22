"""Run inside the candidate container with only a read-only corpus and scratch state."""
import os
import sqlite3
import tempfile
import threading
import time
from pathlib import Path
from urllib.request import urlopen

from claimcheck.accounts import Accounts
from claimcheck.audit import AuditLog
from claimcheck.corpus import Corpus
from claimcheck.web import make_server


def probe(index: Path) -> None:
    if not index.is_file():
        raise ValueError("Expected a SQLite corpus file")
    if any(Path(str(index) + suffix).exists() for suffix in ("-wal", "-journal")):
        raise ValueError("Corpus must be a finalized SQLite snapshot")
    deadline = time.monotonic() + 90
    with sqlite3.connect(index.resolve().as_uri() + "?mode=ro&immutable=1", uri=True) as db:
        db.set_progress_handler(lambda: int(time.monotonic() > deadline), 10_000)
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("Corpus quick_check failed")
        # Health alone neither reads text nor invokes the SQLite search index.
        db.execute("SELECT text FROM cases LIMIT 1").fetchone()
        db.execute("SELECT rowid FROM terms WHERE terms MATCH 'court' LIMIT 1").fetchone()
    corpus = Corpus.open(index)
    if not corpus.cases or all(case.synthetic for case in corpus.cases):
        raise ValueError("Corpus has no non-demo case records")
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder)
        service = make_server(("127.0.0.1", 0), corpus, Accounts(temp / "accounts.db"), AuditLog(temp / "audit.jsonl"))
        worker = threading.Thread(target=service.serve_forever, daemon=True)
        worker.start()
        try:
            with urlopen(f"http://127.0.0.1:{service.server_port}/health", timeout=5) as response:
                if response.status != 200 or response.read() != b"ok":
                    raise ValueError("Candidate health check failed")
        finally:
            service.shutdown()
            service.server_close()
            worker.join()


if __name__ == "__main__":
    if os.getuid() == 0:
        raise SystemExit("Refusing to probe as root")
    probe(Path("/app/data/insc.db"))
    print("Candidate: SQLite integrity/schema/search and loopback health passed")
