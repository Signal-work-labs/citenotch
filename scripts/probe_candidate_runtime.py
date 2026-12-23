"""Offline candidate-image compatibility smoke with entirely fictional data."""
from __future__ import annotations

import io
import json
import sqlite3
import ssl
import tempfile
import threading
from http.client import HTTPConnection
from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from claimcheck.accounts import Accounts
from claimcheck.corpus import Case, Corpus
from claimcheck.web import COOKIE, make_server


def make_pdf(text: str) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=600, height=800)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
    })
    content = DecodedStreamObject()
    content.set_data(f"BT /F1 10 Tf 24 720 Td ({text}) Tj ET".encode("ascii"))
    page[NameObject("/Contents")] = content
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def probe() -> None:
    assert ssl.create_default_context().get_ca_certs(), "No trusted certificate roots"
    case = Case("fictional", "Hartwell v. Orrin Logistics", ["412 synthrep 118"],
                "Fictional court", 2004,
                "The owner must inspect the loading dock for hidden hazards before work begins.",
                synthetic=True)
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder)
        path = temp / "corpus.db"
        Corpus([case]).write_db(path)
        with sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True) as db:
            assert db.execute("PRAGMA quick_check").fetchall() == [("ok",)]
            assert db.execute("SELECT count(*) FROM terms WHERE terms MATCH 'owner'").fetchone() == (1,)
        accounts = Accounts(temp / "accounts.db")
        email, password = "smoke@example.invalid", "fictional password only"
        accounts.use_link(accounts.make_link(email, admin=True), password)
        signed_in = accounts.sign_in(email, password, "127.0.0.1")
        assert signed_in is not None
        _, token = signed_in
        server = make_server(("127.0.0.1", 0), Corpus.open(path), accounts)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=15)
            try:
                conn.request("GET", "/health")
                response = conn.getresponse()
                assert response.status == 200 and response.read() == b"ok"
                # Runs the real bounded PDF subprocess and checks the read-only FTS5
                # corpus through the authenticated HTTP endpoint.
                text = case.text + " Hartwell v. Orrin Logistics, 412 Synth. Rep. 118."
                conn.request("POST", "/check", make_pdf(text),
                             {"Accept": "application/json", "Cookie": f"{COOKIE}={token}"})
                response = conn.getresponse()
                payload = response.read()
                assert response.status == 200, payload
                report = json.loads(payload)["report"]
                assert report["pdf"]["pages"] == 1 and not report["pdf"]["unreadable_pages"]
                assert report["findings"] and report["findings"][0]["status"] == "verified", report
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=5)
    print(f"Candidate compatibility: TLS roots, SQLite {sqlite3.sqlite_version} FTS5, account/HTTP and PDF worker passed.")


if __name__ == "__main__":
    probe()
