"""Where a proposal's files may go (review of #1975).

Every box path is checked before anything is written: it may not climb out of
the proposal root (`..`), be absolute, carry a backslash or a drive letter, or
be anything but normalised, and it must sit where its box kind belongs: a
device or layout under `devices/<vendor>/<model>/`, a component or skin under
`components/<ns>/<name>/v<N>/`. A bad path is a `bad-path` error on its box
and the file is not written. A shared namespace (`std/`, `common/`,
`generic/`) is refused whichever box brings it.

`proposal.write` is the one place a set is written out, for lint, render, the
expansion and the presenter's server alike, so these tests call it directly:
no Pyodide and no lint, milliseconds each. The browser and server paths are
covered by the tests that call `lintProposal` (test_proposal_lint_js.py).
"""
from pathlib import Path

import pytest

from portrayal import proposal

ROOT = Path(__file__).resolve().parents[2]
LIBRARY = ROOT / "library"
DEVICE = "name: x\nmaturity: draft\n"
CONTRACT = "name: newpart\nkind: component\n"


def written(tmp_path, files):
    """Write `files` under tmp_path/sandbox/proposal; returns (placed, every
    file that appeared anywhere under tmp_path)."""
    root = tmp_path / "sandbox" / "proposal"
    placed = proposal.write(files, root, [LIBRARY])
    return placed, sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file())


def bad_paths(placed):
    return [(p["box"], p["path"], p["severity"]) for p in placed.notes if p["rule"] == "bad-path"]


# Each is refused as `bad-path`, and nothing is written anywhere.
BAD = {
    # the reviewer's repro: climbs out of the root
    "climbs out": ("device", "devices/x/../../../escaped.txt"),
    "climbs out, no prefix": ("device", "x/../../escaped/device.yaml"),
    "absolute": ("device", "/etc/portrayal/device.yaml"),
    "absolute devices": ("device", "/devices/acme/m1/device.yaml"),
    "backslash": ("device", "devices\\acme\\m1\\device.yaml"),
    "drive letter": ("device", "C:/acme/m1/device.yaml"),
    "dot segment": ("device", "devices/acme/./m1/device.yaml"),
    "empty segment": ("device", "devices/acme//m1/device.yaml"),
    "device too deep": ("device", "devices/acme/m1/extra/device.yaml"),
    "device too shallow": ("device", "devices/acme/device.yaml"),
    "device not yaml": ("device", "devices/acme/m1/run.sh"),
    "layout among components": ("layout", "components/acme/m1/v1/layout.yaml"),
    # the reviewer's second repro: a device box filed as a shared contract
    "device as a shared contract": ("device", "components/std/other/v1/contract.yaml"),
    "component among devices": ("component", "devices/acme/m1/contract.yaml"),
    "component with no major": ("component", "components/acme/psu/contract.yaml"),
    # the reviewer's first repro for the shared namespace: climbs into std/
    "component climbs into std": ("component", "components/acme/foo/v1/../../../std/newpart/v1/contract.yaml"),
    "skin climbs out": ("skin", "acme/psu/v1/skins/../../../../../x.svg"),
    # each box takes its own file name (second re-review of #1975)
    "device box as layout.yaml": ("device", "acme/m1/layout.yaml"),
    "layout box as device.yaml": ("layout", "acme/m1/device.yaml"),
    "component box, other yaml": ("component", "acme/psu/v1/other.yaml"),
    "not a string": ("device", None),
    "nul byte": ("device", "devices/acme/m1\x00/device.yaml"),
}


@pytest.mark.parametrize("box,path", BAD.values(), ids=BAD.keys())
def test_a_bad_path_is_an_error_on_its_box_and_nothing_is_written(tmp_path, box, path):
    placed, files = written(tmp_path, [{"box": box, "path": path, "text": DEVICE}])
    assert files == []
    assert dict(placed) == {}
    assert bad_paths(placed) == [(box, path, "error")]
    p = placed.notes[0]
    assert p["meaning"] and p["hint"] and p["message"]
    assert p["line"] is None


SKIN = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 54 38"><rect width="54" height="38"/></svg>\n'


GOOD = {
    "device, no prefix": ("device", "acme/m1/device.yaml", "devices/acme/m1/device.yaml"),
    "device, prefixed": ("device", "devices/acme/m1/device.yaml", "devices/acme/m1/device.yaml"),
    "layout": ("layout", "acme/m1/layout.yaml", "devices/acme/m1/layout.yaml"),
    "contract": ("component", "acme/psu-9/v1/contract.yaml", "components/acme/psu-9/v1/contract.yaml"),
    "skin": ("skin", "components/acme/psu-9/v1/skins/default.svg", "components/acme/psu-9/v1/skins/default.svg"),
}


@pytest.mark.parametrize("box,path,rel", GOOD.values(), ids=GOOD.keys())
def test_a_good_path_is_written_where_its_box_belongs(tmp_path, box, path, rel):
    # a skin box gets an SVG: the skin screen (proposal_svg) refuses anything else
    text = SKIN if box == "skin" else CONTRACT
    placed, files = written(tmp_path, [{"box": box, "path": path, "text": text}])
    assert files == [f"sandbox/proposal/{rel}"]
    assert list(placed) == [rel]
    assert placed.notes == []


def test_one_bad_path_does_not_stop_the_rest(tmp_path):
    placed, files = written(tmp_path, [
        {"box": "device", "path": "devices/x/../../../escaped.txt", "text": DEVICE},
        {"box": "device", "path": "acme/m1/device.yaml", "text": DEVICE}])
    assert files == ["sandbox/proposal/devices/acme/m1/device.yaml"]
    assert [p["rule"] for p in placed.notes] == ["bad-path"]


@pytest.mark.parametrize("box,path", [("component", "components/std/newpart/v1/contract.yaml"),
                                      ("skin", "generic/newpart/v1/skins/default.svg"),
                                      ("component", "common/newpart/v1/contract.yaml")])
def test_a_shared_namespace_is_refused_and_not_written(tmp_path, box, path):
    placed, files = written(tmp_path, [{"box": box, "path": path, "text": CONTRACT}])
    assert files == []
    assert [(p["rule"], p["box"], p["path"]) for p in placed.notes] == [("shared", box, path)]
