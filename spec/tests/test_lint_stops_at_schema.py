"""A file that fails its schema gets its schema errors and no rule after them.

The rules read the shape the schema promises. Handed `gaps:` as sentences, or
a `size-confidence` that is one word, they crashed, and the crash took every
finding of the run with it: on /add the page said "The check could not run"
over a traceback. Found in the first Copilot round trip (#1952) and #1977.
"""
import tempfile
from pathlib import Path

import pytest

from portrayal import proposal

ROOT = Path(__file__).resolve().parents[2]

DEVICE = """\
format: 1
kind: device
name: acme-ex-1
version: 0.1.0
maturity: draft
profile: switch
manufacturer: Acme
model: EX-1
chassis: {width: 440, height: 44, depth: 300, ru: 1}
views:
  front: {size: {w: 440, h: 44}, empty: nothing on it in the datasheet photo}
gaps:
  - The PSU part numbers are not in the datasheet.
"""

CONTRACT = """\
format: 1
kind: component
name: widget
version: 1.0.0
class: psu
size: {w: 54, h: 38}
size-confidence: estimated
"""


def lint(files):
    with tempfile.TemporaryDirectory(prefix="schema-stop-") as tmp:
        return proposal.lint_files(files, [str(ROOT / "library")], str(ROOT / "spec" / "schemas"),
                                   Path(tmp) / "proposal")


@pytest.mark.parametrize("box,path,text,where", [
    ("device", "acme/ex-1/device.yaml", DEVICE, "gaps/0"),
    ("component", "acme/widget/v1/contract.yaml", CONTRACT, "size-confidence"),
], ids=["device-gaps", "component-size-confidence"])
def test_a_schema_failure_is_reported_not_crashed_on(box, path, text, where):
    result = lint([{"box": box, "path": path, "text": text}])
    l1 = [p for p in result["problems"] if p["rule"] == "L1"]
    assert any(where in p["message"] for p in l1), result["problems"]
