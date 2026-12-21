"""Opt-in browser smoke: python -m pytest -q tests/browser_smoke.py."""

import os
import subprocess
from pathlib import Path

from claimcheck import Corpus
from test_pdf import make_pdf
from test_web import PASSWORD, Site


def test_saved_pdf_review_in_browser(tmp_path):
    pdf = tmp_path / "fictional.pdf"
    pdf.write_bytes(make_pdf("Fictional outline.", "", "Alder v. Birch, 2025 INSC 9999."))
    site = Site(tmp_path, Corpus([]))
    try:
        subprocess.run(
            ["node", str(Path(__file__).with_suffix(".cjs")), site.url, str(pdf)],
            check=True,
            timeout=45,
            env={**os.environ, "CITENOTCH_SMOKE_PASSWORD": PASSWORD},
        )
    finally:
        site.server.shutdown()
        site.server.server_close()
