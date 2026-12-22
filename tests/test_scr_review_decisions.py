import base64
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def bundle(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    mod = importlib.import_module("record_scr_review_decisions")
    d = mod.digest
    queue = b"<offline view>"
    png = base64.b64encode(b"synthetic unit bytes").decode()
    rows = [dict(pdf_page=1, line=2, column=3, kind="reporter_citation", decision="held",
                 original_line="OCR", draft_line="reviewed", scan_index=0,
                 note=dict(index=1, reading="123 Reporter"))]
    clip = {"page": 1, "rectangle": [0.1, 0.1, 0.2, 0.2]}
    packet = mod.build_packet(dict(archive_id="x",pdf_sha256=d(b"pdf"),ocr_sha256=d(b"ocr")),
                              rows, [clip,clip], [png,png], d(b"draft"),d(queue),d(b"r"),d(b"rec"))
    raw = mod.canonical(packet)
    sha = d(raw)
    packet, entries = mod.exact_packet(raw, sha, queue)
    choices = mod.template(sha, packet, entries)
    choices["decisions"][0].update(source_print="accept_as_printed",target_identity="corroborated_only",
        reason="Not the original",target_references=[dict(
            url="https://example.org/report#page=3", locator="Third page", kind="court_corroboration")])
    return mod, raw, sha, queue, packet, entries, choices


def test_separate_decisions_require_no_automatic_promotion(bundle):
    m, _, sha, _, p, entries, choices = bundle
    result = m.record(sha, p, entries, choices)
    assert result["decisions"][0]["source_print"] == "accept_as_printed"
    assert result["decisions"][0]["target_identity"] == "corroborated_only"
    assert result["decisions"][0]["quote_status"] == "not_reviewed"
    assert not result["eligible_for_quote"] and not result["eligible_for_index"]


@pytest.mark.parametrize("bad", ["packet", "queue", "entry", "draft", "duplicate", "malicious_ref", "false_support"])
def test_reject_wrong_bindings_and_unsafe_outcomes(bundle, bad):
    m, raw, sha, html, p, entries, choices = bundle
    item = choices["decisions"][0]
    if bad == "packet":
        with pytest.raises(ValueError,match="pinned digest"):
            m.exact_packet(raw+b" ", sha, html)
        return
    if bad == "queue":
        with pytest.raises(ValueError,match="queue or provenance"):
            m.exact_packet(raw, sha, html+b"!")
        return
    if bad == "entry":
        item["queue_entry"] = 2
    elif bad == "draft":
        choices["draft_sha256"] = m.digest(b"another")
    elif bad == "duplicate":
        choices["decisions"].append(item)
    elif bad == "malicious_ref":
        item["target_references"][0]["url"] = "javascript:alert(1)"
    elif bad == "false_support":
        item["target_references"][0]["kind"] = "catalog_only"
    with pytest.raises(ValueError):
        m.record(sha,p,entries,choices)


def test_identity_accept_requires_exact_local_target_and_review_action(bundle):
    m, _, sha, _, p, entries, choices = bundle
    item = choices["decisions"][0]
    item["target_identity"] = "accept_identity_only"
    item["target_references"][0].update(kind="direct_target",artifact_sha256=m.digest(b"target"))
    with pytest.raises(ValueError,match="exact external"):
        m.record(sha,p,entries,choices,b"different")
    result = m.record(sha,p,entries,choices,b"target")
    assert result["counts_by_target_outcome"] == {"accept_identity_only":1}
    assert not result["eligible_for_quote"]
    item["source_print"] = "hold"
    with pytest.raises(ValueError):
        m.record(sha,p,entries,choices,b"target")


def test_duplicate_json_keys_refused(bundle):
    m, *_ = bundle
    with pytest.raises(ValueError,match="duplicate"):
        m.load(b'{"target_identity":"hold","target_identity":"accept_identity_only"}')
