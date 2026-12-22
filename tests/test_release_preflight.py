import runpy
import sqlite3
from pathlib import Path

import pytest

from claimcheck.corpus import Case, Corpus

probe = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/probe_web_release.py"))["probe"]


def corpus_at(path, *, demo=False):
    Corpus([Case("fixture", "Alder v. Birch", ["2025 insc 9999"], "Fixture court", 2025,
                 "The court record is a fictional test fixture.", synthetic=demo)]).write_db(path)


def test_probe_keeps_valid_index_bytes_and_leaves_no_sidecars(tmp_path):
    path = tmp_path / "index.db"
    corpus_at(path)
    original = path.read_bytes()
    probe(path)
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("problem", ["missing", "corrupt", "demo", "no_search", "wal"])
def test_probe_fails_closed(tmp_path, problem):
    path = tmp_path / "index.db"
    if problem == "corrupt":
        path.write_bytes(b"not sqlite")
    elif problem in {"demo", "no_search", "wal"}:
        corpus_at(path, demo=problem == "demo")
        if problem == "no_search":
            with sqlite3.connect(path) as db:
                db.execute("DROP TABLE terms")
        elif problem == "wal":
            path.with_suffix(".db-wal").touch()
    with pytest.raises((ValueError, sqlite3.DatabaseError)):
        probe(path)
