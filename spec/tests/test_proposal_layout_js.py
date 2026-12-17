"""`expandLayout`, and `lintProposal` given a layout box, from
`@portrayal/kit/proposal`, called from Node as the Add a device page calls them
(#1950, seam 1 of #1946).

A visitor may paste a `layout.yaml` into the device box rather than a
`device.yaml`. The kit expands it with the library's own expand.py, in the same
Pyodide that lints, and the result must be the device.yaml the library's
expansion tool writes, byte for byte. Lint then runs on what the layout became,
and its findings point back at the layout.

The Pyodide and the bundle are those of test_proposal_lint_js.py: a missing
Pyodide fails, never passes, and every test asserts the script ran.
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_proposal_lint_js import BUNDLE, SKIPPED, pyodide_dir, server  # noqa: F401 (a fixture)

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "spec" / "tests" / "js" / "proposal-layout.mjs"
FIXTURE = ROOT / "spec" / "tests" / "fixtures" / "proposal-layout"
LAYOUT_PATH = "devices/example/layout-switch/layout.yaml"
DEVICE_PATH = "devices/example/layout-switch/device.yaml"
LAYOUT_TEXT = (FIXTURE / LAYOUT_PATH).read_text()

pytestmark = [
    pytest.mark.skipif(shutil.which("node") is None, reason="node not installed"),
    pytest.mark.skipif(not (BUNDLE / "tools.zip").is_file(), reason="library/dist not built"),
]


def run(cases, **options):
    """Every case through one Node process, in order. Returns {name: result}."""
    options.setdefault("pyodideUrl", (pyodide_dir() / "pyodide.mjs").as_uri())
    options.setdefault("bundleUrl", BUNDLE.as_uri() + "/")
    p = subprocess.run(["node", str(SCRIPT)], input=json.dumps({"options": options, "cases": cases}),
                       capture_output=True, text=True, cwd=ROOT, timeout=900)
    assert p.returncode == 0, p.stderr[-3000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    for name, r in out["results"].items():
        assert "error" not in r, f"{name}: {r['error']}"
    return out["results"]


def layout(text=LAYOUT_TEXT):
    return [{"box": "layout", "path": LAYOUT_PATH, "text": text}]


def expand_cli(tmp_path, text=LAYOUT_TEXT):
    """What the library's expansion tool writes for `text`."""
    lp = tmp_path / "layout.yaml"
    lp.write_text(text)
    r = subprocess.run([sys.executable, str(ROOT / "spec" / "tools" / "portrayal" / "expand.py"),
                        "--library", str(ROOT / "library"), "--schemas", str(ROOT / "spec" / "schemas"),
                        str(lp)], capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return (tmp_path / "device.yaml").read_text()


def line_of(text, needle):
    i = text.index(needle)
    return text.count("\n", 0, i) + 1


# HEAVY: a Node process boots Pyodide (about 2.5 s) beside expand.py over the
# library, about 6 s. Only the browser path answers byte equality with the tool.
@pytest.mark.heavy
def test_a_layout_with_a_ganged_block_expands_to_what_the_expansion_tool_writes(tmp_path):
    expected = expand_cli(tmp_path)
    # the block is there, so this is not two empty files agreeing
    assert expected.count("ref: common/rj45-ganged-eth@1, id: port-") == 24
    r = run({"expand": {"call": "expandLayout", "files": layout()}})["expand"]
    assert r["problems"] == []
    [dev] = r["devices"]
    assert dev["box"] == "device"
    assert dev["path"] == DEVICE_PATH
    assert dev["layout"] == LAYOUT_PATH
    assert dev["text"] == expected
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["library"]["date"])


# ---- lintProposal given a layout box -----------------------------------------

BAD_BLOCK_REF = LAYOUT_TEXT.replace("ref: common/rj45-ganged-eth@1", "ref: common/no-such-jack@1", 1)
BAD_LONGHAND_REF = LAYOUT_TEXT.replace("ref: std/rj45@2,", "ref: std/no-such-part@7,", 1)
NO_COUNT = LAYOUT_TEXT.replace("          count: 24\n", "", 1)


# HEAVY, EVERY TEST THAT READS IT: one Node process boots Pyodide (about 2.5 s) and
# lints four layouts, 5.0 s alone and 6.4 s in a full run, paid again on each
# worker that runs one of its tests. The layout box is the kit's: no lint rule
# or Python-only fixture answers what the browser path hands back.
@pytest.fixture(scope="module")
def linted():
    return run({name: {"call": "lintProposal", "files": layout(text)} for name, text in {
        "clean": LAYOUT_TEXT, "block-ref": BAD_BLOCK_REF, "longhand-ref": BAD_LONGHAND_REF,
        "no-count": NO_COUNT}.items()})


@pytest.mark.heavy
def test_a_layout_lints_as_the_device_it_becomes(linted):
    r = linted["clean"]
    assert [p for p in r["problems"] if p["severity"] == "error"] == [], r["problems"]
    assert [s["rule"] for s in r["skipped"]] == SKIPPED
    assert r["maturity"] == "modelled"
    # it was linted, not passed over: a warning on a placement the block made
    # would say so, and the clean fixture is a real device under lint
    assert all(p["box"] == "layout" for p in r["problems"]), r["problems"]


@pytest.mark.heavy
def test_a_finding_on_a_placement_a_block_made_points_at_the_block(linted):
    l5 = [p for p in linted["block-ref"]["problems"] if p["rule"] == "L5"]
    assert l5, linted["block-ref"]["problems"]
    for p in l5:
        assert p["box"] == "layout"
        assert p["path"] == LAYOUT_PATH
        assert p["line"] == line_of(BAD_BLOCK_REF, "- id: rj45")
        assert p["expanded"]["path"] == DEVICE_PATH
        assert isinstance(p["expanded"]["line"], int)


@pytest.mark.heavy
def test_one_bad_ref_in_a_24_port_block_is_one_problem_with_a_count(linted, tmp_path):
    """Every port the block made has the bad ref, so lint says it 24 times, all
    on the block's line: the page shows one row, counted, with every expanded
    place still there."""
    l5 = [p for p in linted["block-ref"]["problems"] if p["rule"] == "L5"]
    assert len(l5) == 1, l5
    [p] = l5
    assert p["count"] == 24
    assert len(p["expandedAll"]) == 24
    assert p["expandedAll"][0] == {**p["expanded"], "message": p["message"]}
    expanded = expand_cli(tmp_path, BAD_BLOCK_REF)
    assert sorted(e["line"] for e in p["expandedAll"]) == sorted(
        line_of(expanded, f"id: port-{n},") for n in range(1, 25))
    assert {e["message"] for e in p["expandedAll"]} == {
        f"unresolvable ref common/no-such-jack@1 (port-{n})" for n in range(1, 25)}


@pytest.mark.heavy
def test_findings_on_a_longhand_placement_are_not_folded(linted):
    """A finding that came from no block, or names nothing a block made, keeps
    its own row, with count 1."""
    for p in linted["longhand-ref"]["problems"]:
        if p["rule"] == "L5":
            assert p["count"] == 1 and len(p["expandedAll"]) == 1


@pytest.mark.heavy
def test_a_finding_on_a_longhand_placement_points_at_its_own_line(linted):
    l5 = [p for p in linted["longhand-ref"]["problems"] if p["rule"] == "L5"]
    assert l5, linted["longhand-ref"]["problems"]
    assert l5[0]["box"] == "layout"
    assert l5[0]["line"] == line_of(BAD_LONGHAND_REF, "std/no-such-part@7")


@pytest.mark.heavy
def test_a_layout_that_does_not_expand_is_an_error_against_the_layout_box(linted, tmp_path):
    errs = [p for p in linted["no-count"]["problems"] if p["rule"] == "expand"]
    assert len(errs) == 1, linted["no-count"]["problems"]
    p = errs[0]
    assert p["severity"] == "error"
    assert p["box"] == "layout"
    assert p["path"] == LAYOUT_PATH
    assert p["line"] == line_of(NO_COUNT, "- id: rj45")
    assert "count" in p["message"]
    assert p["meaning"] and p["hint"]
    # and expandLayout says the same, with no device
    r = run({"x": {"call": "expandLayout", "files": layout(NO_COUNT)}})["x"]
    assert r["devices"] == []
    assert [q["rule"] for q in r["problems"]] == ["expand"]


@pytest.mark.heavy
def test_a_finding_that_names_an_id_points_at_that_id_in_both_files(linted):
    """L39 says `port mgmt has no cutout`: the id is a bare word, and both the
    layout's longhand line and the expanded line hold it."""
    l39 = [p for p in linted["clean"]["problems"] if p["rule"] == "L39" and "port mgmt" in p["message"]]
    assert l39, linted["clean"]["problems"]
    assert l39[0]["line"] == line_of(LAYOUT_TEXT, "{id: mgmt,")
    assert isinstance(l39[0]["expanded"]["line"], int)


@pytest.mark.heavy
def test_the_expanded_line_of_a_block_placement_is_its_own(linted, tmp_path):
    expanded = expand_cli(tmp_path, BAD_BLOCK_REF)
    [p] = [q for q in linted["block-ref"]["problems"] if q["rule"] == "L5"]
    e = next(e for e in p["expandedAll"] if "(port-7)" in e["message"])
    assert e["line"] == line_of(expanded, "id: port-7,")


# ---- the presenter's fallback: the same calls, pointed at a local server -----

# HEAVY: the server reads the whole library's L62 facts at start, about 8 s.
@pytest.mark.heavy
def test_the_same_calls_against_a_local_server_return_the_same_results(linted, server, tmp_path):
    via = run({"expand": {"call": "expandLayout", "files": layout()},
               "block-ref": {"call": "lintProposal", "files": layout(BAD_BLOCK_REF)},
               "no-count": {"call": "lintProposal", "files": layout(NO_COUNT)}},
              tools={"server": server})
    assert [d["text"] for d in via["expand"]["devices"]] == [expand_cli(tmp_path)]
    for name in ("block-ref", "no-count"):
        assert via[name]["problems"] == linted[name]["problems"], name
        assert via[name]["skipped"] == linted[name]["skipped"]


# HEAVY: its own Node process boots Pyodide, about 5 s. The proposal's part is
# read only on the browser path's sparse library.
@pytest.mark.heavy
def test_a_block_of_a_new_vendor_component_expands_against_the_proposal(tmp_path):
    """The block's part is in the proposal, not the library: expansion reads its
    contract from the proposal's component box, so the cutouts it punches have
    the part's aperture, as they would once the part is in the library."""
    src = ROOT / "library" / "components" / "common" / "rj45-ganged-eth" / "v1" / "contract.yaml"
    contract = src.read_text().replace("name: rj45-ganged-eth", "name: big-jack", 1)
    text = LAYOUT_TEXT.replace("ref: common/rj45-ganged-eth@1", "ref: example/big-jack@1", 1)
    comp = [{"box": "component", "path": "components/example/big-jack/v1/contract.yaml", "text": contract}]
    r = run({"x": {"call": "expandLayout", "files": layout(text) + comp}})["x"]
    assert r["problems"] == []
    [dev] = r["devices"]
    # what the expansion tool writes with the part in the library
    lib = tmp_path / "lib"
    for ns in (ROOT / "library" / "components").iterdir():
        (lib / "components").mkdir(parents=True, exist_ok=True)
        (lib / "components" / ns.name).symlink_to(ns, target_is_directory=True)
    (lib / "components" / "example" / "big-jack" / "v1").mkdir(parents=True)
    (lib / "components" / "example" / "big-jack" / "v1" / "contract.yaml").write_text(contract)
    lp = tmp_path / "layout.yaml"
    lp.write_text(text)
    p = subprocess.run([sys.executable, str(ROOT / "spec" / "tools" / "portrayal" / "expand.py"),
                        "--library", str(lib), "--schemas", str(ROOT / "spec" / "schemas"), str(lp)],
                       capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert p.returncode == 0, p.stdout + p.stderr
    expected = (tmp_path / "device.yaml").read_text()
    assert expected.count("size: [12.7, 11.0], shape: rect}") == 24
    assert dev["text"] == expected


def test_a_layout_that_is_not_yaml_is_an_error_on_its_line():
    text = LAYOUT_TEXT.replace("          count: 24\n", "          count: [24\n", 1)
    r = run({"expand": {"call": "expandLayout", "files": layout(text)},
             "lint": {"call": "lintProposal", "files": layout(text)}})
    for name in ("expand", "lint"):
        errs = [p for p in r[name]["problems"] if p["rule"] == "expand"]
        assert len(errs) == 1, (name, r[name]["problems"])
        assert errs[0]["box"] == "layout"
        assert errs[0]["line"] is not None and errs[0]["line"] >= line_of(text, "count: [24")
    assert r["expand"]["devices"] == []
