"""New vendor components in a proposal, through `@portrayal/kit/proposal`
called from Node as the Add a device page calls it (#1953, seam 1 of #1946).

A proposal may bring a vendor component the library does not have: a contract
box and, optionally, a skin box. Lint checks the contract with the component
rules; render draws it with the pasted skin, or, with none, as the contract's
outline labelled "no skin yet", while lint keeps its own L3 error for the
missing skin, as in a checkout. A file in a shared namespace (`std/`,
`common/`, `generic/`) is refused with an explanation, as a problem on its box.
A component whose ref the library already has is set aside and the library's
is used (ADR 0002), so the 3D indexes never meet a clash.

The fixture is spec/tests/fixtures/proposal-vendor-psu: the overlay switch
with both supplies swapped for a made-up `example/psu-650w@1`. Every test
asserts the script ran and returned a result, through the run() helpers of the
lint and render tests: a missing tool must not pass.
"""
import json
import subprocess

import pytest

import test_proposal_lint_js as lint_js
import test_proposal_render_js as render_js
from test_proposal_lint_js import ROOT, pytestmark, server  # noqa: F401

FIXTURE = ROOT / "spec" / "tests" / "fixtures" / "proposal-vendor-psu"
DEVICE_PATH = "devices/example/overlay-switch/device.yaml"
CONTRACT_PATH = "components/example/psu-650w/v1/contract.yaml"
SKIN_PATH = "components/example/psu-650w/v1/skins/default.svg"
HELPER_SCRIPT = ROOT / "spec" / "tests" / "js" / "proposal-components.mjs"
SKIN_LATCH = "#2f6fb2"          # the fixture skin's latch fill: drawn only from the skin
NO_SKIN = "no skin yet"


def box(b, path):
    return {"box": b, "path": path, "text": (FIXTURE / path).read_text()}


def with_skin():
    return [box("device", DEVICE_PATH), box("component", CONTRACT_PATH), box("skin", SKIN_PATH)]


def without_skin():
    return [box("device", DEVICE_PATH), box("component", CONTRACT_PATH)]


def in_shared():
    """The PSU filed as `common/psu-650w`: a shared component, which a
    proposal may never bring."""
    files = [dict(f, path=f["path"].replace("example/psu-650w", "common/psu-650w"),
                  text=f["text"].replace("example/psu-650w@1", "common/psu-650w@1"))
             for f in with_skin()]
    return files


def with_a_stray_shared_part():
    """The fixture plus a contract box filed under `common/` that the device
    does not name: refused, and the rest drawn. (A device that names a refused
    ref cannot be drawn, as with any ref that does not resolve: lint says L5.)"""
    contract = (FIXTURE / CONTRACT_PATH).read_text().replace("name: psu-650w", "name: fan-9", 1)
    return with_skin() + [{"box": "component", "path": "common/fan-9/v1/contract.yaml", "text": contract}]


LIB_REF = "ufispace/psu-132-crps-ac@1"
LIB_CONTRACT = "components/ufispace/psu-132-crps-ac/v1/contract.yaml"


def same_ref_as_library():
    """The fixture plus a contract box for a part the library already has,
    changed, so a proposal copy would differ from the library's."""
    text = (ROOT / "library" / LIB_CONTRACT).read_text().replace("version: 1.0.0", "version: 1.0.1", 1)
    skin = (ROOT / "library" / LIB_CONTRACT).with_name("skins") / "default.svg"
    return with_skin() + [
        {"box": "component", "path": LIB_CONTRACT, "text": text},
        {"box": "skin", "path": LIB_CONTRACT.replace("contract.yaml", "skins/default.svg"),
         "text": skin.read_text()}]


def errors(r):
    return [p for p in r["problems"] if p["severity"] == "error"]


# HEAVY, EVERY TEST THAT READS IT: one Node process boots Pyodide (about 2.5 s) and
# lints four proposals, 4.6 s alone and 6.0 s in a full run, paid again on each
# worker that runs one of its tests. The screening is the kit's: no lint rule or
# Python-only fixture answers what the browser path hands back.
@pytest.fixture(scope="module")
def linted():
    return lint_js.run({"skin": with_skin(), "no-skin": without_skin(),
                        "shared": in_shared(), "library-has": same_ref_as_library()})


@pytest.fixture(scope="module")
def drawn():
    return render_js.run({"skin": (with_skin(), {}), "no-skin": (without_skin(), {}),
                          "shared": (with_a_stray_shared_part(), {}), "library-has": (same_ref_as_library(), {})})


# ---- a new vendor PSU, with its skin and without ------------------------------

@pytest.mark.heavy
def test_a_new_vendor_psu_with_its_skin_lints_clean(linted):
    r = linted["skin"]
    assert errors(r) == []
    assert not [p for p in r["problems"] if p["path"] == CONTRACT_PATH and p["rule"] != "L55"], r["problems"]


@pytest.mark.heavy
def test_a_new_vendor_psu_with_no_skin_keeps_lints_l3_error_on_its_contract(linted):
    """A clean proposal means what it means in a checkout (#1946 story 36):
    the missing skin is lint's own L3, an error, the only one, on the
    contract's box at its `skins:` line, with a hint that pasting the skin
    fixes it and that the drawing shows the outline meanwhile."""
    r = linted["no-skin"]
    assert [(p["rule"], p["box"], p["path"]) for p in errors(r)] == [("L3", "component", CONTRACT_PATH)], \
        r["problems"]
    p = errors(r)[0]
    assert "default.svg" in p["message"]
    assert p["meaning"] and "paste" in p["hint"] and NO_SKIN in p["hint"]
    assert p["line"] == (FIXTURE / CONTRACT_PATH).read_text().splitlines().index("skins: [default]") + 1
    assert not [q for q in r["problems"] if q["rule"] == "no-skin"], "L3 says it; no second warning"


@pytest.mark.heavy
def test_the_contract_is_linted_with_the_component_rules(linted, tmp_path):
    """A fault in the pasted contract comes back on the contract's box: the
    rules run over it, not only over the device."""
    bad = [dict(f, text=f["text"].replace("size-confidence: {w: estimated, h: estimated}\n", ""))
           if f["box"] == "component" else f for f in without_skin()]
    r = lint_js.run({"bad": bad})["bad"]
    l97 = [p for p in r["problems"] if p["rule"] == "L97"]
    assert l97 and all((p["box"], p["path"]) == ("component", CONTRACT_PATH) for p in l97), r["problems"]


@pytest.mark.heavy
def test_a_new_vendor_psu_is_drawn_from_its_skin(drawn):
    rear = drawn["skin"]["faces"]["rear"]
    assert rear.count(SKIN_LATCH) >= 2, "both supplies drawn from the pasted skin"
    assert NO_SKIN not in rear


@pytest.mark.heavy
def test_a_new_vendor_psu_with_no_skin_is_drawn_as_its_outline_labelled_no_skin_yet(drawn):
    r = drawn["no-skin"]
    rear = r["faces"]["rear"]
    assert rear.count(NO_SKIN) == 2, "one label per supply"
    assert SKIN_LATCH not in rear
    assert r["problems"] == [], "render's problems are the kit's screening; L3 comes from lint"


# ---- a shared namespace is refused --------------------------------------------

@pytest.mark.heavy
def test_a_file_in_a_shared_namespace_is_refused_with_an_explanation(linted):
    r = linted["shared"]
    refused = [p for p in r["problems"] if p["rule"] == "shared"]
    assert sorted((p["box"], p["path"]) for p in refused) == [
        ("component", "components/common/psu-650w/v1/contract.yaml"),
        ("skin", "components/common/psu-650w/v1/skins/default.svg")]
    for p in refused:
        assert p["severity"] == "error"
        assert "common/" in p["message"] and "shared candidate" in p["message"]
        assert p["meaning"] and p["hint"]
    # refused, so not in the overlay: the device's ref to it does not resolve
    assert any(p["rule"] == "L5" and p["box"] == "device" for p in r["problems"]), r["problems"]


@pytest.mark.heavy
def test_a_refused_file_does_not_stop_the_drawing(drawn):
    r = drawn["shared"]
    assert [(p["rule"], p["path"]) for p in r["problems"]] == [("shared", "common/fan-9/v1/contract.yaml")]
    assert r["faces"]["rear"].count(SKIN_LATCH) >= 2
    assert not any("common--fan-9" in k for k in r["dist"])


# ---- the library wins over a proposal with the same ref (ADR 0002) ------------

@pytest.mark.heavy
def test_a_part_the_library_has_is_set_aside_and_the_visitor_is_told(linted):
    r = linted["library-has"]
    told = [p for p in r["problems"] if p["rule"] == "library-has"]
    assert sorted((p["box"], p["path"]) for p in told) == [
        ("component", LIB_CONTRACT), ("skin", LIB_CONTRACT.replace("contract.yaml", "skins/default.svg"))]
    assert all(p["severity"] == "warning" and LIB_REF in p["message"] for p in told)
    assert errors(r) == []


@pytest.mark.heavy
def test_the_viewer_indexes_never_meet_the_set_aside_part(drawn):
    """The proposal's own components.json holds its new part and not the one
    the library has, so the kit's layered index does not report a clash."""
    r = drawn["library-has"]
    own = json.loads(r["dist"]["components.json"])["components"]
    refs = {f"{c['ns']}/{c['name']}@{str(c['major']).lstrip('v')}" for c in own}
    assert "example/psu-650w@1" in refs
    assert LIB_REF not in refs
    assert not any(k.startswith("components/ufispace--") for k in r["dist"])


# ---- which new vendor components need a box pair ------------------------------

def helper(payload):
    p = subprocess.run(["node", str(HELPER_SCRIPT)], input=json.dumps(payload),
                       capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert p.returncode == 0, p.stderr[-3000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    return out["result"]


LIBRARY = {"components": [{"ns": "std", "name": "sfp", "major": "v1"},
                          {"ns": "cisco", "name": "nxa-pac-1100w", "major": "v1"}]}


def test_the_box_pairs_are_one_per_new_vendor_component_and_none_for_the_library():
    answer = {"format": 2, "lines": [
        {"group": "new-vendor-component", "ref": "example/psu-650w@1"},
        {"group": "in-library", "ref": "cisco/nxa-pac-1100w@1"}]}
    device = ("views:\n  rear:\n    components:\n      bays:\n"
              "        - {id: psu-1, accepts: [example/psu-650w@1, cisco/nxa-pac-1100w@1], default: example/psu-650w@1}\n"
              "        - {id: fan-1, default: example/fan-x@2}\n"
              "        - {id: p, ref: std/sfp@1}\n"
              "        - {id: q, ref: common/not-in-library@1}\n"
              "# example/in-a-comment@1 is not a ref\n")
    r = helper({"answer": answer, "files": [{"box": "device", "path": DEVICE_PATH, "text": device}],
                "library": LIBRARY})
    assert r == [
        {"ref": "example/fan-x@2", "from": ["device"],
         "contract": {"box": "component", "path": "example/fan-x/v2/contract.yaml"},
         "skin": {"box": "skin", "path": "example/fan-x/v2/skins/default.svg"}},
        {"ref": "example/psu-650w@1", "from": ["parts", "device"],
         "contract": {"box": "component", "path": "example/psu-650w/v1/contract.yaml"},
         "skin": {"box": "skin", "path": "example/psu-650w/v1/skins/default.svg"}},
    ]


def test_the_box_pairs_from_the_parts_answer_alone():
    answer = {"format": 2, "lines": [{"group": "new-vendor-component", "ref": "acme/psu-9@1"}]}
    r = helper({"answer": answer})
    assert [x["ref"] for x in r] == ["acme/psu-9@1"]


def test_a_shared_candidate_gets_a_box_pair_in_the_vendor_namespace_only():
    """ADR 0003: the candidate is a vendor component, so it has boxes; the
    shared part it stands in for never does, whatever an answer says."""
    answer = {"format": 2, "lines": [
        {"group": "shared-candidate", "ref": "acme/fan-120mm@1", "candidateFor": "common/fan-120mm"},
        {"group": "shared-candidate", "ref": None, "candidateFor": "osfp-xd"},
        {"group": "shared-candidate", "ref": "common/fan-120mm@1", "candidateFor": "common/fan-120mm"}]}
    r = helper({"answer": answer})
    assert r == [{"ref": "acme/fan-120mm@1", "from": ["parts"],
                  "contract": {"box": "component", "path": "acme/fan-120mm/v1/contract.yaml"},
                  "skin": {"box": "skin", "path": "acme/fan-120mm/v1/skins/default.svg"}}]


# ---- the presenter's fallback: the same call, pointed at a local server ------

# HEAVY: the server reads the whole library's L62 facts at start, about 8 s.
@pytest.mark.heavy
def test_the_same_calls_against_a_local_server_give_the_same_answers(linted, drawn, server):
    cases = {"skin": with_skin(), "no-skin": without_skin(), "shared": in_shared(),
             "library-has": same_ref_as_library()}
    via = lint_js.run(cases, tools={"server": server})
    for name in cases:
        assert via[name]["problems"] == linted[name]["problems"], name
    cases["shared"] = with_a_stray_shared_part()
    via = render_js.run({n: (f, {}) for n, f in cases.items()}, tools={"server": server})
    for name in cases:
        assert via[name]["faces"] == drawn[name]["faces"], name
        assert via[name]["problems"] == drawn[name]["problems"], name
        assert set(via[name]["dist"]) == set(drawn[name]["dist"]), name
