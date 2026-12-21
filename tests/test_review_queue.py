import shutil
import subprocess

import pytest

from claimcheck.web_assets import SCRIPT


def test_pending_queue_tracks_decision_without_changing_automated_state():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required to execute the browser queue rule")
    code = SCRIPT.split("function reviewPending", 1)[1].split("function updateReviewProgress", 1)[0]
    subprocess.run([node, "-"], check=True, input="function reviewPending" + code + """
        const assert = require('node:assert/strict');
        for (const category of ['flag', 'review', 'unchecked']) {
          assert.equal(reviewPending(category, ''), true);
          assert.equal(reviewPending(category, 'unresolved'), true);
          assert.equal(reviewPending(category, 'confirmed'), false);
          assert.equal(reviewPending(category, 'corrected'), false);
        }
        assert.equal(reviewPending('ok', ''), false);
        assert.equal(reviewPending('ok', 'unresolved'), true);
    """, text=True)
