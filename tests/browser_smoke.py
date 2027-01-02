"""Opt-in browser smoke: python -m pytest -q tests/browser_smoke.py."""

import os
import subprocess
from zipfile import ZipFile
from xml.etree import ElementTree

from pypdf import PdfReader
from pathlib import Path

from claimcheck import Corpus
from claimcheck.corpus import Case
from test_pdf import make_pdf
from test_web import PASSWORD, Site
from test_historical_web import catalog
from test_source_review_queue import source_fixture
from test_case_research import case_site


from test_word_addin import word_site


def test_saved_pdf_review_in_browser(tmp_path, catalog):
    pdf = tmp_path / "fictional.pdf"
    pdf.write_bytes(make_pdf("Fictional outline.", "", "Alder v. Birch, 1952 INSC 13."))
    site = Site(tmp_path, Corpus([Case("fictional", "Fictional Alder v. Cedar", ["2025 insc 1111"],
                                      "Fictional court", 2025, "The fictional record contains evidence for this test.",
                                      synthetic=True, decision_date="2025-01-01")]), historical_catalog=catalog)
    try:
        subprocess.run(
            ["node", str(Path(__file__).with_suffix(".cjs")), site.url, str(pdf)],
            check=True,
            timeout=45,
            env={**os.environ, "CITENOTCH_SMOKE_PASSWORD": PASSWORD},
        )
        docx = tmp_path / "authorities.docx"
        with ZipFile(docx) as archive:
            assert archive.testzip() is None
            assert set(archive.namelist()) == {"[Content_Types].xml", "_rels/.rels", "word/document.xml"}
            xml = archive.read("word/document.xml")
            ElementTree.fromstring(xml)
            assert b"Alder v. Birch" in xml and b"Unresolved" in xml
            assert b"PDF page 3" in xml
        printed = " ".join(page.extract_text() or "" for page in PdfReader(tmp_path / "authorities.pdf").pages)
        assert "Table of authorities" in printed and "Alder v. Birch" in printed
    finally:
        site.server.shutdown()
        site.server.server_close()


# A second synthetic workspace uses only fictional preview text, exact-packet
# test pins and two independently authenticated local administrator accounts.

def test_independent_historical_source_review_in_browser(source_fixture):
    site, _, _, _ = source_fixture
    subprocess.run(["node", str(Path(__file__).with_name("source_review_browser.cjs")), site.url],
                   check=True, timeout=45,
                   env={**os.environ, "CITENOTCH_SMOKE_PASSWORD": PASSWORD})


def test_private_case_research_browser(case_site):
    site, _, _, _, _ = case_site
    subprocess.run(["node", str(Path(__file__).with_name("case_research_browser.cjs")), site.url],
                   check=True, timeout=45,
                   env={**os.environ, "CITENOTCH_SMOKE_PASSWORD": PASSWORD})


def test_word_pane_with_mock_office(word_site):
    site, _ = word_site
    subprocess.run(
        ["node", str(Path(__file__).with_name("word_browser_smoke.cjs")), site.url],
        check=True, timeout=45, env={**os.environ, "CITENOTCH_SMOKE_PASSWORD": PASSWORD},
    )
