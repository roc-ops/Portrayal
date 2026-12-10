"""The source underlay in the kit (#1987, moved here by #1993, spec #1984).

A face-on figure from the sources is scaled to millimetres on features of known
size, proved on a second known size, and laid under the model. The Add a device
page and the checkout's local review page use this one copy
(`kit/proposal-underlay.js`, exported from `@portrayal/kit/proposal`). The
tests are Node's own, driving the underlay by its calls.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent / "js" / "proposal-underlay.test.mjs"


def test_the_underlay_scales_proves_measures_and_places_a_figure():
    if shutil.which("node") is None:
        pytest.skip("node not installed")
    p = subprocess.run(["node", "--test", "--test-reporter=tap", str(SCRIPT)], capture_output=True, text=True,
                       cwd=str(SCRIPT.parent), timeout=300)
    assert p.returncode == 0, p.stdout[-4000:] + p.stderr[-2000:]
    # the file ran and held its tests: a script that loaded nothing also exits 0
    assert int(re.search(r"^# pass (\d+)", p.stdout, re.M).group(1)) >= 15, p.stdout[-2000:]
