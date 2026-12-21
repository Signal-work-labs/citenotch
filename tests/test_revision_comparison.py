"""Exercise browser comparison matching without a browser dependency."""
import shutil
import subprocess

import pytest

from claimcheck.web_assets import SCRIPT


def test_comparison_preserves_duplicate_occurrence_targets_and_missing_has_no_target():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required to execute the browser comparison function")
    code = SCRIPT.split("function groupUnmatched", 1)[1].split("function describeChange", 1)[0]
    subprocess.run([node, "-"], check=True, input="function groupUnmatched" + code + """
        const assert = require('node:assert/strict');
        const flagged = (wording, key = 'same') => ({key, wording, label: key, status: 'quote_mismatch'});
        const previous = [flagged('first'), flagged('second'), flagged('removed', 'gone')];
        const current = [flagged('second'), flagged('first'), flagged('new', 'added')];
        const groups = compareVersions(previous, current);
        assert.deepEqual(groups.persistent.map(row => row.current_index), [1, 0]);
        assert.equal(groups.added[0].current_index, 2);
        assert.equal(groups.missing[0].label, 'gone');
        assert.equal('current_index' in groups.missing[0], false);
    """, text=True)
