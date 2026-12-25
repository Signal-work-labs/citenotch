"""Actual raster-only PDF through local OCR + authenticated HTTP checker.

Run only inside isolated OCR candidate with no network, nonroot and RAM /dev/shm.
"""
from __future__ import annotations

import io
import hashlib
import json
import tempfile
import threading
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path

from pypdf import PdfReader

from claimcheck.accounts import Accounts
from claimcheck.corpus import Case, Corpus
from claimcheck.ocr import available, RAM_DIR
from claimcheck.web import make_server

assert available(), "OCR binaries or private tmpfs unavailable"


def raster_pdf() -> bytes:
    # Pre-rendered fictional text, embedded JPEG; no dependency on fonts in
    # the minimal OCR image. Verify exact fixture bytes and absent text layer.
    data = (Path(__file__).resolve().parents[1] / "examples/ocr-fictional-scan.pdf").read_bytes()
    assert hashlib.sha256(data).hexdigest() == "d6384114641ecf891815880d770f806bf371c972bacd1f9d1362509c7998a5e0"
    with PdfReader(io.BytesIO(data), strict=True) as reader:
        assert len(reader.pages) == 1
        assert not reader.pages[0].extract_text().strip()
        assert len(reader.pages[0]["/Resources"]["/XObject"]) == 1
    return data


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


with tempfile.TemporaryDirectory(dir=RAM_DIR) as tmp:
    root=Path(tmp)
    pdf=raster_pdf()
    assert len(pdf)<5_000_000
    accounts=Accounts(root/"accounts.db")
    accounts.use_link(accounts.make_link("ocr@example.test"),"a synthetic password")
    corpus=Corpus([Case("fictional","Fictional example",["2025 insc 1111"],"Fictional court",2025,
                        "Synthetic case text.",synthetic=True)])
    server=make_server(("127.0.0.1",0),corpus,accounts)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    url=f"http://127.0.0.1:{server.server_port}"
    opener=urllib.request.build_opener(NoRedirect)
    def call(path, data, headers=None):
        request=urllib.request.Request(url+path,data=data,headers=headers or {})
        try:
            with opener.open(request,timeout=70) as response:
                return response.status,response.read(),response.headers
        except urllib.error.HTTPError as exc:
            return exc.code,exc.read(),exc.headers
    try:
        status,_,headers=call("/login",urllib.parse.urlencode({"email":"ocr@example.test","password":"a synthetic password"}).encode())
        assert status == 303
        cookie=headers["Set-Cookie"].split(";")[0]
        status,body,_=call("/",None,{"Cookie":cookie})
        assert status==200 and b'id="use-ocr"' in body
        status,body,_=call("/check",pdf,{"Cookie":cookie,"Accept":"application/json"})
        assert status==400 and b"No text" in body
        status,body,_=call("/check",pdf,{"Cookie":cookie,"Accept":"application/json","X-CiteNotch-OCR":"1"})
        assert status==200, (status,body[:200])
        result=json.loads(body)
        assert result["report"]["pdf"]["ocr_pages"]==[1] and result["report"]["pdf"]["unreadable_pages"]==[]
        assert any(f["citation_key"]=="2025 insc 1111" for f in result["report"]["findings"])
        # The OCR coverage warning must prevent an all-verified result.
        # The automated verifier can independently find a more severe problem
        # than needs_review in the recognized fictional brief.
        assert result["report"]["worst"] in {"needs_review", "proposition_unsupported", "quote_mismatch",
                                               "citation_mismatch", "not_found"}, result["report"]["worst"]
        assert any("OCR transcribed PDF pages 1" in warning for warning in result["report"]["coverage_warnings"])
        print("OCR-extracted citation present; overall report status:", result["report"]["worst"])
        assert "OCR-transcribed" in result["html"] and "manually check" in result["html"]
        assert not list(RAM_DIR.glob("citenotch-ocr-*")), "upload RAM directory not cleaned"
        print("PASS: actual raster-only PDF OCR, page provenance, explicit human review, authentication, cleanup")
    finally:
        server.shutdown();server.server_close()
