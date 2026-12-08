"""A proposal that uses a shared candidate, through `@portrayal/kit/proposal`
called from Node as the Add a device page calls it (#1985, seam 1 of #1984).

The parts check answers a port whose standard the registry does not hold with
a shared candidate (ADR 0003): a vendor component, typed `other` and marked
"new standard needed". This follows one such answer through: the parts list,
the boxes `componentBoxes` offers for the candidate, then `lintProposal` and
`renderProposal` over the device that places it. The candidate is held to the
vendor component standard only, so the proposal is clean, and it is drawn.

The fixture is spec/tests/fixtures/proposal-shared-candidate: a made-up
`example/osfp-xd@1` cage, placed on the overlay switch in place of its fourth
SFP cage. Every test asserts the script ran and returned a result, through the
run() helpers of the parts, lint and render tests: a missing tool must not pass.
"""
import pytest

import test_parts_check_js as parts_js
import test_proposal_components_js as components_js
import test_proposal_lint_js as lint_js
import test_proposal_render_js as render_js
from test_proposal_lint_js import DEVICE_PATH, DEVICE_TEXT, ROOT, pytestmark  # noqa: F401

FIXTURE = ROOT / "spec" / "tests" / "fixtures" / "proposal-shared-candidate"
REF = "example/osfp-xd@1"
COLLAR = "#8a4fd0"              # the fixture skin's collar fill: drawn only from the skin
PARTS = """vendor: Example
model: OVERLAY-SWITCH
- port: sfp | count: 3 | rows: 1 | form: single | face: front
- port: osfp-xd | count: 1 | rows: 1 | form: single | face: front
"""
SFP_4 = "{id: port-4, ref: std/sfp@1, at: [69.5, 16.0], group: sfp-plus, rel-pos: 4}"
XD_4 = "{id: port-4, ref: example/osfp-xd@1, at: [69.5, 16.0], group: sfp-plus, rel-pos: 4}"


@pytest.fixture(scope="module")
def answer():
    return parts_js.one(PARTS)


@pytest.fixture(scope="module")
def files(answer):
    """The device with the candidate in place of its fourth cage, and the
    boxes the kit offers for the answer, filled from the fixture."""
    assert SFP_4 in DEVICE_TEXT
    out = [{"box": "device", "path": DEVICE_PATH, "text": DEVICE_TEXT.replace(SFP_4, XD_4)}]
    for pair in components_js.helper({"answer": answer}):
        for b in (pair["contract"], pair["skin"]):
            out.append({"box": b["box"], "path": b["path"],
                        "text": (FIXTURE / "components" / b["path"]).read_text()})
    return out


def test_the_parts_check_answers_the_unlisted_port_with_a_marked_candidate(answer):
    port = answer["lines"][1]
    assert (port["group"], port["ref"], port["type"]) == ("shared-candidate", REF, "other")
    assert port["marks"] == ["shared candidate", "new standard needed"]
    assert "blocked" not in answer


def test_the_candidate_is_offered_vendor_boxes_and_no_shared_one(files):
    assert [(f["box"], f["path"]) for f in files[1:]] == [
        ("component", "example/osfp-xd/v1/contract.yaml"),
        ("skin", "example/osfp-xd/v1/skins/default.svg")]


# HEAVY: one Node process boots Pyodide (about 2.5 s) and lints one proposal;
# only the browser path answers whether a candidate is held to the vendor
# component rules there.
@pytest.mark.heavy
def test_a_proposal_that_uses_a_shared_candidate_lints_clean(files):
    r = lint_js.run({"candidate": files})["candidate"]
    assert [p for p in r["problems"] if p["severity"] == "error"] == [], r["problems"]
    # nothing was refused or set aside: the candidate was written and checked as a vendor part
    assert not [p for p in r["problems"] if p["rule"] in ("shared", "library-has", "bad-path")]
    # WARNINGS ONLY, AND BOTH EXPECTED. L55: the fixture's vendor is in no registry.
    # L26: the cage's cutout is backed by no standard, which is what "new
    # standard needed" means; lint reads the files and cannot see the mark.
    on_parts = [p for p in r["problems"] if p["box"] in ("component", "skin")]
    assert sorted({(p["rule"], p["severity"]) for p in on_parts}) == [("L26", "warning"), ("L55", "warning")], \
        r["problems"]


# HEAVY: one Node process boots Pyodide and draws one proposal.
@pytest.mark.heavy
def test_a_proposal_that_uses_a_shared_candidate_is_drawn_with_the_candidate(files):
    r = render_js.run({"candidate": (files, {})})["candidate"]
    assert [p for p in r["problems"] if p["severity"] == "error"] == [], r["problems"]
    front = r["faces"]["front"]
    assert COLLAR in front and "no skin yet" not in front
    assert 'data-ref="example/osfp-xd@1"' in front or REF in front
