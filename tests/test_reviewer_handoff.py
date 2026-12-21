import shutil
import subprocess

import pytest

from claimcheck.web_assets import SCRIPT


def test_handoff_includes_pending_locations_but_no_notes_passages_or_raw_warnings():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required to execute the browser export formatter")
    code = SCRIPT.split("function reviewerHandoff", 1)[1].split("function updateSaveButton", 1)[0]
    subprocess.run([node, "-"], check=True, input="function reviewerHandoff" + code + r"""
        const assert = require('node:assert/strict');
        const finding = (raw, status) => ({claim:{citation:{raw},text:'PRIVATE PASSAGE'}, evidence:['PRIVATE EVIDENCE'], status, pdf_pages:[2,3]});
        const report = {
          findings:[finding('Pending citation','quote_mismatch'), finding('Reviewed citation','quote_mismatch'),
                    finding('Verified citation','verified'), finding('Explicitly unresolved','verified')],
          unchecked:['Unchecked reference','Corrected reference'],
          reviews:[{target:'finding', index:1, decision:'confirmed',note:'PRIVATE NOTE'},
                   {target:'finding', index:3, decision:'unresolved',note:'PRIVATE NOTE'},
                   {target:'unchecked', index:1, decision:'corrected'}],
          coverage_warnings:['PRIVATE WARNING'], pdf:{unreadable_pages:[4],unchecked_pages:[[2,5], [3]]},
          comparison:{groups:{missing:[{label:'Old citation',before:'not_found'}]}},
          doc_sha256:'PRIVATE HASH', title:'PRIVATE TITLE'
        };
        const body = reviewerHandoff(report);
        assert.match(body,/Outstanding items \(3\)/);
        assert.match(body,/Pending citation · PDF pages 2–3 · Quote mismatch · No decision/);
        assert.match(body,/Explicitly unresolved · PDF pages 2–3 · Verified by CiteNotch · Marked unresolved/);
        assert.match(body,/Unchecked reference · PDF pages 2, 5 · Not checked/);
        assert.match(body,/Not detected in this revision \(1\)/);
        assert.match(body,/Old citation · Previously: Not in this corpus/);
        assert.match(body,/No text extracted on PDF pages: 4/);
        assert.match(body,/1 coverage notice/);
        assert.match(body,/may be confidential/);
        assert.doesNotMatch(body,/PRIVATE|Reviewed citation|Verified citation|Corrected reference/);
    """, text=True)
