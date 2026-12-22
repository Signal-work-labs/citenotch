import hashlib
import importlib
import io
import sys
from pathlib import Path

import pytest
from pypdf import PdfWriter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
try:
    review = importlib.import_module("review_historical_pdf")
finally:
    sys.path.pop(0)


def test_geometry_hints_abstain_for_untrusted_coordinates():
    assert review.classify(732, 0, 792, False) == "page-edge"
    assert review.classify(400, 0, 792, False) == "interior"
    assert review.classify(732, 0, 792, True) == "unknown"
    assert review.classify(900, 0, 792, False) == "unknown"


def test_blank_pdf_is_only_a_review_receipt():
    pdf = PdfWriter()
    pdf.add_blank_page(612, 792)
    buf = io.BytesIO()
    pdf.write(buf)
    raw = buf.getvalue()
    receipt = review.inspect(raw, hashlib.sha256(raw).hexdigest())
    assert receipt["status"] == "manual_review_required"
    assert receipt["pages"] == [{"pdf_page": 1, "characters": 0,
                                 "folio_in_extracted_text": False, "observed_folio_positions": []}]
    with pytest.raises(ValueError):
        review.inspect(raw, "0" * 64)
