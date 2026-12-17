"""A rule's crash on a file that failed its schema is swallowed; the schema
errors are the finding. The rules still run on such a file (L106 explains a
bare `on:` better than the schema does), but one that crashes no longer takes
every finding of the run with it: on /add the page said "The check could not
run" over a traceback. Found in the first proposal round trip (#1952) and
#1977. A crash on a file that PASSED its schema is a lint bug and still raises.
"""
import importlib
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

from portrayal import proposal

lint_module = importlib.import_module("portrayal.lint")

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


def test_a_crash_on_a_schema_valid_file_still_raises(tmp_path, monkeypatch):
    """The swallow is for schema-rejected files only. Without this, turning
    the `raise` into a `pass` would pass every other test and hide real lint
    bugs on the library."""
    lib = tmp_path / "library"
    shutil.copytree(ROOT / "library" / "devices" / "juniper" / "ex2300-24t", lib / "devices" / "juniper" / "ex2300-24t")

    def boom(*_a, **_k):
        raise RuntimeError("planted rule crash")

    monkeypatch.setattr(lint_module, "lint_device_gap_scope", boom)
    monkeypatch.setattr(sys, "argv", ["lint.py", "--schemas", str(ROOT / "spec" / "schemas"),
                                      "--library", str(lib)])
    lint_module.reset_caches()
    try:
        with pytest.raises(RuntimeError, match="planted rule crash"):
            lint_module.main()
    finally:
        lint_module.reset_caches()
