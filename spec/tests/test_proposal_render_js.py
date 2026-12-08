"""`renderProposal` from `@portrayal/kit/proposal`, called from Node as the Add
a device page calls it (#1949, seam 1 of #1946).

The kit draws a proposal with the library's own renderer in Pyodide, over the
browser bundle the build publishes in library/dist/proposal, and returns an SVG
for every face of the chosen configuration, each carrying the PROPOSAL band,
plus the files the kit's 3D viewer reads, the configurations, and the faces a
draft proposal is missing.

Pyodide is installed as test_proposal_lint_js.py installs it, and every test
asserts the script ran and returned a result: a missing tool must not pass.
"""
import json
import re
import subprocess
import xml.etree.ElementTree as ET

import pytest

from test_proposal_lint_js import (BUNDLE, DEVICE_PATH, DEVICE_TEXT, ROOT, file_set, pyodide_dir,  # noqa: F401
                                   pytestmark, seeded_proposal, server)

SCRIPT = ROOT / "spec" / "tests" / "js" / "proposal-render.mjs"
DIST_SCRIPT = ROOT / "spec" / "tests" / "js" / "proposal-render-dist.mjs"
SIX = ["front", "rear", "top", "bottom", "left", "right"]
LAYOUT_PATH = "devices/example/layout-switch/layout.yaml"
LAYOUT_TEXT = (ROOT / "spec" / "tests" / "fixtures" / "proposal-layout" / LAYOUT_PATH).read_text()
BAND = "PROPOSAL, not reviewed"


def run(cases, errors=(), **options):
    """Every case, {name: (files, case options)}, through one Node process.
    A case named in `errors` must throw; every other must not."""
    options.setdefault("pyodideUrl", (pyodide_dir() / "pyodide.mjs").as_uri())
    options.setdefault("bundleUrl", BUNDLE.as_uri() + "/")
    payload = {"options": options,
               "cases": {n: {"files": f, "options": o} for n, (f, o) in cases.items()}}
    p = subprocess.run(["node", str(SCRIPT)], input=json.dumps(payload),
                       capture_output=True, text=True, cwd=ROOT, timeout=900)
    assert p.returncode == 0, p.stderr[-3000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    for name, r in out["results"].items():
        if name in errors:
            assert "error" in r, f"{name} did not throw"
            continue
        assert "error" not in r, f"{name}: {r['error']}"
        assert isinstance(r.get("faces"), dict), (name, r)
    return out["results"]


def device(text=DEVICE_TEXT):
    return [{"box": "device", "path": DEVICE_PATH, "text": text}]


# The fixture with a second configuration: the second supply slot left empty,
# so its rear differs from the base's and its front does not.
TWO_CONFIGS = DEVICE_TEXT + """  one-psu:
    kind: base
    description: one supply, the second slot empty
    bays: {psu-2: null}
"""


def front_and_rear_only(text=DEVICE_TEXT):
    """The fixture cut back to the front and rear: a proposal that reaches only
    `draft`, because six faces describe one box and four are not drawn."""
    head, views = text.split("\nviews:\n", 1)
    views, tail = views.split("\n  top:\n", 1)
    return f"{head}\nviews:\n{views}\nconfigurations:\n{tail.split('configurations:', 1)[1]}"


BROKEN = DEVICE_TEXT.replace("views:", "views: [unclosed\n  - : :", 1)


# HEAVY, EVERY TEST THAT READS IT: one Node process boots Pyodide (about 2.5 s)
# and draws seven proposals, about 6 s in all, paid again on each worker that
# runs one of its tests. Only the browser path answers what renderProposal
# hands back; the server parity test reuses it.
@pytest.fixture(scope="module")
def results():
    return run({"default": (device(), {}),
                "two": (device(TWO_CONFIGS), {}),
                "one-psu": (device(TWO_CONFIGS), {"config": "one-psu"}),
                "no-such": (device(TWO_CONFIGS), {"config": "no-such"}),
                "draft": (device(front_and_rear_only()), {}),
                "layout": ([{"box": "layout", "path": LAYOUT_PATH, "text": LAYOUT_TEXT}], {}),
                "broken-yaml": (device(BROKEN), {}),
                "bare": (device(), {"without": ["silkscreen"]}),
                "no-such-layer": (device(), {"without": ["paint"]})},
               errors=("no-such", "broken-yaml", "no-such-layer"))


@pytest.mark.heavy
def test_every_face_of_the_configuration_is_drawn_and_banded(results):
    r = results["default"]
    assert sorted(r["faces"]) == sorted(SIX)
    for face, svg in r["faces"].items():
        assert svg.lstrip().startswith(("<?xml", "<svg")), face
        assert BAND in svg, face


@pytest.mark.heavy
def test_silkscreen_is_left_out_when_asked_and_a_layer_there_is_not_is_an_error(results):
    # a stage review compares the bare panel with the figure (#1993, #1995)
    printed = 'data-class="silkscreen"'
    assert printed in results["default"]["faces"]["front"]
    bare = results["bare"]
    assert printed not in bare["faces"]["front"] and BAND in bare["faces"]["front"]
    # the viewer's files are drawn the same way, and nothing else of the answer moves
    assert not [rel for rel, text in bare["dist"].items() if rel.endswith(".svg") and printed in text]
    assert bare["configs"] == results["default"]["configs"] and bare["missing"] == results["default"]["missing"]
    assert "no layer 'paint' to leave out; the layers are silkscreen" in results["no-such-layer"]["error"]


SVG = "{http://www.w3.org/2000/svg}"


def viewbox(root):
    return [float(v) for v in root.get("viewBox").split()]


@pytest.mark.heavy
def test_the_band_is_svg_text_in_a_strip_above_the_face_covering_none_of_it(results):
    """The library's front of this fixture is 440 x 43.6 at the origin (its
    device.yaml says so). The band is a strip above it: the drawing's own box
    is still all there, and the band's text is a <text> a downloaded file
    keeps, not a raster or a comment."""
    root = ET.fromstring(results["default"]["faces"]["front"].encode())
    x, y, w, h = viewbox(root)
    assert (x, w) == (0, 440.0)
    assert y < 0 and abs((y + h) - 43.6) < 1e-6, (y, h)
    band = root.find(f"{SVG}g[@id='proposal-band']")
    assert band is not None
    rect = band.find(f"{SVG}rect")
    assert float(rect.get("y")) == y and float(rect.get("y")) + float(rect.get("height")) <= 0
    assert "".join(band.find(f"{SVG}text").itertext()) == BAND


@pytest.mark.heavy
def test_the_configurations_are_listed_and_the_chosen_one_is_drawn(results):
    two, one = results["two"], results["one-psu"]
    assert [c["name"] for c in two["configs"]] == ["base", "one-psu"]
    assert [c["default"] for c in two["configs"]] == [True, False]
    assert two["config"] == "base" and one["config"] == "one-psu"
    # the empty slot shows on the rear only; the front is the same drawing
    assert one["faces"]["front"] == two["faces"]["front"]
    assert one["faces"]["rear"] != two["faces"]["rear"]
    assert one["faces"]["rear"].count("psu-550w") < two["faces"]["rear"].count("psu-550w")


@pytest.mark.heavy
def test_an_unknown_configuration_is_an_error_that_names_the_ones_there_are(results):
    err = results["no-such"]["error"]
    assert "no-such" in err and "base" in err and "one-psu" in err


@pytest.mark.heavy
def test_a_device_that_does_not_parse_is_an_error_naming_its_line_not_a_crash(results):
    err = results["broken-yaml"]["error"]
    assert "does not parse" in err and "line 101" in err, err
    assert "ValueError: renderProposal: the device box does not parse" in err, err


@pytest.mark.heavy
def test_a_six_face_proposal_misses_no_face(results):
    assert results["default"]["missing"] == []


@pytest.mark.heavy
def test_a_draft_proposal_is_still_drawn_and_names_the_faces_it_is_missing(results):
    r = results["draft"]
    assert sorted(r["faces"]) == ["front", "rear"]
    assert all(BAND in svg for svg in r["faces"].values())
    assert r["missing"] == ["top", "bottom", "left", "right"]


@pytest.mark.heavy
def test_a_layout_box_is_drawn_as_the_device_it_expands_to(results):
    """The #1950 fixture's front is one block of 24 ganged RJ45s (`count: 24`
    in its layout.yaml): the drawing has all 24, port-1 to port-24."""
    r = results["layout"]
    assert r["device"] == "layout-switch"
    assert sorted(r["faces"]) == sorted(SIX)
    ports = {int(n) for n in re.findall(r'data-path="port-(\d+)"', r["faces"]["front"])}
    assert ports == set(range(1, 25))
    assert BAND in r["faces"]["front"]


# ---- the 3D viewer's source data ----------------------------------------------

# HEAVY: its own Node process boots Pyodide and draws, about 6 s. The viewer's
# reads through proposalDist are only on the browser path.
@pytest.mark.heavy
def test_the_viewer_reads_the_proposal_build_over_the_library(tmp_path):
    """What viewer3d.js reads before it builds a scene, read through
    `proposalDist` with dist.js's own `faceFile` and `readIndex`: the device's
    configs.json and its faces come from the proposal's build, marked as a
    proposal; the proposal's own part joins the library's components.json; a
    library part's skin is the library's. The proposal is the lint tests'
    seeded one, which brings a vendor component, example/led-blob@1."""
    files = file_set(seeded_proposal(tmp_path))
    payload = {"files": files,
               "options": {"pyodideUrl": (pyodide_dir() / "pyodide.mjs").as_uri(),
                           "bundleUrl": BUNDLE.as_uri() + "/"},
               "library": {"components": [{"ns": "common", "name": "led-dot", "major": "v1"}]}}
    p = subprocess.run(["node", str(DIST_SCRIPT)], input=json.dumps(payload),
                       capture_output=True, text=True, cwd=ROOT, timeout=900)
    assert p.returncode == 0, p.stderr[-3000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    assert out["indexDevice"] == out["device"] == "overlay-switch"
    assert sorted(out["faces"]) == sorted(SIX)
    for view, f in out["faces"].items():
        assert f["fromProposal"], view
        assert 'data-proposal="not reviewed"' in f["text"], view
    assert "example/led-blob@1" in out["components"]
    assert "common/led-dot@1" in out["components"]
    assert out["librarySkin"] == "https://library.test/dist/components/common--led-dot--v1--default.svg"
    assert any(s.startswith("components/example--led-blob--v1--") for s in out["proposalSkins"])


# ---- the presenter's fallback: the same call, pointed at a local server ------

# HEAVY: the server reads the whole library's L62 facts at start, about 8 s.
@pytest.mark.heavy
def test_the_same_call_against_a_local_server_draws_the_same_faces(results, server):
    via = run({"two": (device(TWO_CONFIGS), {}),
               "one-psu": (device(TWO_CONFIGS), {"config": "one-psu"}),
               "draft": (device(front_and_rear_only()), {}),
               "bare": (device(), {"without": ["silkscreen"]})}, tools={"server": server})
    for name in ("two", "one-psu", "draft", "bare"):
        assert via[name]["faces"] == results[name]["faces"], name
        for key in ("device", "config", "configs", "missing"):
            assert via[name][key] == results[name][key], (name, key)
        assert set(via[name]["dist"]) == set(results[name]["dist"]), name
