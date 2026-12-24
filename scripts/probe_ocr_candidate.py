"""Actual raster-only PDF through local OCR + authenticated HTTP checker.

Run only inside isolated OCR candidate with no network, nonroot and RAM /dev/shm.
"""
from __future__ import annotations

import io
import json
import re
import subprocess
import tempfile
import threading
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject

from claimcheck.accounts import Accounts
from claimcheck.corpus import Case, Corpus
from claimcheck.ocr import available, RAM_DIR, RENDERER
from claimcheck.web import make_server

assert available(), "OCR binaries or private tmpfs unavailable"


def raster_pdf(root: Path) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=600, height=400)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 26 Tf 30 310 Td (Fictional case citation) Tj 0 -45 Td (2025 INSC 1111) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    original = root / "original.pdf"
    with original.open("wb") as file:
        writer.write(file)
    prefix = root / "raster"
    subprocess.run([str(RENDERER), "-f", "1", "-l", "1", "-singlefile", "-scale-to", "1800", "-gray",
                    str(original), str(prefix)], check=True, timeout=10)
    pgm = prefix.with_suffix(".pgm").read_bytes()
    match = re.match(rb"P5\s+(\d+)\s+(\d+)\s+255\n", pgm)
    assert match
    width,height = map(int, match.groups())
    pixels = pgm[match.end():]
    assert len(pixels) == width*height and sum(pixel < 128 for pixel in pixels) > 100, "Fixture rendering is blank."
    image = DecodedStreamObject()
    image.set_data(pixels)
    for name, value in (("/Type",NameObject("/XObject")),("/Subtype",NameObject("/Image")),
                        ("/Width",NumberObject(width)),("/Height",NumberObject(height)),
                        ("/ColorSpace",NameObject("/DeviceGray")),("/BitsPerComponent",NumberObject(8))):
        image[NameObject(name)] = value
    scanned = PdfWriter()
    sheet = scanned.add_blank_page(width=600,height=400)
    sheet[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"):DictionaryObject({NameObject("/Scan"):scanned._add_object(image)})})
    draw = DecodedStreamObject()
    draw.set_data(b"q 600 0 0 400 0 0 cm /Scan Do Q")
    sheet[NameObject("/Contents")]=scanned._add_object(draw)
    output=io.BytesIO()
    scanned.write(output)
    return output.getvalue()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


with tempfile.TemporaryDirectory(dir=RAM_DIR) as tmp:
    root=Path(tmp)
    pdf=raster_pdf(root)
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
        assert result["report"]["worst"]=="needs_review"
        assert "OCR-transcribed" in result["html"] and "manually check" in result["html"]
        assert not list(RAM_DIR.glob("citenotch-ocr-*")), "upload RAM directory not cleaned"
        print("PASS: actual raster-only PDF OCR, page provenance, explicit human review, authentication, cleanup")
    finally:
        server.shutdown();server.server_close()
