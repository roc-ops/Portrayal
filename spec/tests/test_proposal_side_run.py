"""A part the library lacks is built in a side run (#1997, spec #1984).

A vendor component the library does not hold, and a shared candidate
(ADR 0003), is built inside a device build through stages of its own, each
with a stage review. The run opens from the components stage, and when its
last stage is approved the work is back there and the part is placed.

The tests drive the kit's staged build from outside, as
test_proposal_stages.py does, with the same scripted steps. No model is
involved.
"""
import pytest

from portrayal import proposal_prompts, proposal_stages

from test_proposal_stages import CLEAN, EARS, GUIDE, SILKED, SOURCE, SOURCES, call, definitions, needs_node, run


# ---- the definitions ----------------------------------------------------------

def test_the_side_run_is_defined_once_with_its_own_stages_each_with_tools_checks_and_a_review():
    doc = definitions()
    (side,) = doc["side-runs"]
    assert side["id"] == "component" and side["title"] and side["opens"] == "build_component"
    assert [s["id"] for s in side["stages"]] == ["part-body", "part-face"]
    guide = GUIDE.read_text()
    for s, heading in zip(side["stages"], ["The part's body", "The part's face"]):
        assert s["title"] and s["produces"] and s["tools"] and s["checks"] and s["review"]["shows"], s["id"]
        # the instructions are the guide's section, never a second copy
        assert s["guide"] == heading and s["instructions"] == proposal_prompts.section(guide, heading).strip()
        assert len(s["instructions"]) > 400 and s["instructions"][:200] not in SOURCE.read_text()
        for t in s["tools"]:
            assert t["name"] and t["description"] and t["inputSchema"]["type"] == "object", t
        for c in s["checks"]:
            assert c["id"] and c["says"] and len([k for k in proposal_stages.KINDS if c.get(k)]) == 1, c
    # the tool that opens the run belongs to a stage of the device, and to one only
    holders = [s["id"] for s in doc["stages"] if any(t["name"] == "build_component" for t in s["tools"])]
    assert holders == ["components"]
    # a stage of the run owns files of the part, where a stage of the device owns keys of device.yaml
    assert [s["output"] for s in side["stages"]] == [["contract.yaml"], ["skins/default.svg"]]
    # a tool is still defined once across the device's stages and the run's
    names = [t["name"] for s in [*doc["stages"], *side["stages"]] for t in s["tools"]]
    once = [n for n in names if n not in ("underlay_measure", "underlay_status", "drop_component")]
    assert len(once) == len(set(once))
    # the whole-file hand-in is gone: a shared candidate is built in the side run too
    assert "add_candidate" not in names


# ---- the side run, driven as an agent and a person drive it ---------------------

PSU = "example/psu-9@1"
CANDIDATE = "example/osfp-xd@1"
LIST = """vendor: Example
model: SW-48
- port: sfp | count: 2 | rows: 1 | form: single | face: front
- part: example/psu-9 | count: 1 | face: front
- port: osfp-xd | count: 1 | rows: 1 | form: single | face: front
"""
SFP_SIZE = {"size": {"w": 13.75, "h": 9.4}}
BODY = {"class": "psu", "w": 14, "h": 10, "d": 180, "kind": "module", "description": "Example 150 W AC power supply.",
        "source": "datasheet page 7, figure 4: the supply is 14 x 10 mm on its face", "confidence": "drawing"}
APPROVE = [{"do": "submit"}, {"do": "verdict", "approved": True}]


@pytest.fixture(scope="module")
def answer():
    """What the parts check answers the list: the kit's own check over the
    parts fixture library, which a host hands back to a staged build."""
    import test_parts_check_js
    a = test_parts_check_js.one(LIST)
    assert [(l["group"], l["ref"]) for l in a["lines"]] == [
        ("in-library", "std/sfp@1"), ("new-vendor-component", PSU), ("shared-candidate", CANDIDATE)]
    return a


def side_run(steps, answer, lint=None, **more):
    """A session from the components stage on, the parts check already run.
    `lint` scripts the checks from there; the stages before are scripted clean."""
    more.setdefault("host", {"known": None, "parts": answer, "component": SFP_SIZE})
    before = SILKED + [call("check_parts", list=LIST)]
    return run(before + steps, lint=None if lint is None else [CLEAN, CLEAN, CLEAN, CLEAN, *lint], **more)[len(before):]


@needs_node
def test_the_parts_check_reports_a_new_vendor_component_and_the_side_run_starts_from_there(answer):
    early, stranger, library, started, stage, tools, waits, stages, runs = side_run([
        call("set_part_body", **BODY), call("build_component", ref="example/psu-8@1"),
        call("build_component", ref="std/sfp@1"), call("build_component", ref=PSU),
        {"do": "stage"}, {"do": "tools"}, call("set_group", id="psu", term="PSU", role="service"),
        {"do": "stages"}, {"do": "runs"}], answer, lint=[])
    # a tool of the run is refused until a run is open, and says how one opens
    assert early == {"ok": False, "refused": "set_part_body belongs to the part-body stage of a side run, which builds a part "
                                             "the library lacks. Start one with build_component, in the components stage."}
    assert stranger == {"ok": False, "refused":
                        "build_component: the parts check did not answer example/psu-8@1 as a part the library lacks. "
                        "The parts it answered so are: example/psu-9@1, example/osfp-xd@1."}
    assert library["refused"].startswith("build_component: the parts check did not answer std/sfp@1 as a part the library lacks.")
    assert started == {"ok": True, "result": {
        "part": PSU, "group": "new-vendor-component", "run": "component", "stage": "part-body",
        "files": ["example/psu-9/v1/contract.yaml", "example/psu-9/v1/skins/default.svg"],
        "say": "The side run for example/psu-9@1 is open, at the part-body stage. The components stage waits until the "
               "part's last stage is approved."}}
    # the open stage is the run's first, with its own instructions and tools
    assert (stage["id"], stage["state"], stage["part"], stage["run"]) == ("part-body", "open", PSU, "component")
    assert "The body is the contract" in stage["instructions"]
    assert [t["name"] for t in tools] == ["set_part_body", "set_part_element", "remove_part_elements", "drop_component"]
    # the stage that opened the run waits: its tools are refused with a sentence
    assert waits == {"ok": False, "refused": "set_group belongs to the components stage, which waits while the part "
                                             "example/psu-9@1 is built. It opens again once the part's stages are approved."}
    assert [(s["id"], s["state"]) for s in stages][-2:] == [("silkscreen", "approved"), ("components", "paused")]
    assert runs == [{"part": PSU, "run": "component", "group": "new-vendor-component", "for": None, "marks": [],
                     "state": "open", "files": ["example/psu-9/v1/contract.yaml", "example/psu-9/v1/skins/default.svg"],
                     "stages": [{"id": "part-body", "title": "The part's body", "state": "open"},
                                {"id": "part-face", "title": "The part's face", "state": "waiting"}]}]


OPENING = {"id": "opening", "x": 1, "y": 1, "w": 12, "h": 8, "class": "cutout"}
GRILLE = {"id": "grille", "shape": "rect", "x": 1.5, "y": 1.5, "w": 6, "h": 7, "rx": 0.5, "fill": "#2a2d31"}
LABEL = {"id": "ok", "text": "AC OK", "x": 11, "y": 4, "size": 1.2}
BODIED = [call("build_component", ref=PSU), call("set_part_body", **BODY)]
FACED = [call("draw_part_shape", **GRILLE), call("print_part_text", **LABEL)]
# the whole run for the supply, from its first call to its last approval
PSU_BUILT = [*BODIED, *APPROVE, *FACED, *APPROVE]


def problem(rule, severity, message, path):
    return {"box": "component", "path": path, "line": None, "severity": severity, "rule": rule,
            "meaning": "what the rule holds", "hint": "what to do", "message": message}


@needs_node
def test_the_side_run_has_its_own_stage_reviews_first_the_body_then_the_face(answer):
    (_, unstated, body, element, passed, review, waiting, approved, stage, early, undrawn, shape, text,
     faced, face_review, done, back, runs) = side_run([
         call("build_component", ref=PSU), {"do": "submit"}, call("set_part_body", **BODY),
         call("set_part_element", **OPENING), {"do": "submit"}, {"do": "review"},
         call("set_part_element", **OPENING), {"do": "verdict", "approved": True}, {"do": "stage"},
         call("set_part_body", **BODY), {"do": "submit"}, call("draw_part_shape", **GRILLE),
         call("print_part_text", **LABEL), {"do": "submit"}, {"do": "review"},
         {"do": "verdict", "approved": True}, {"do": "stage"}, {"do": "runs"}], answer, lint=[CLEAN, CLEAN, CLEAN])
    # the body's review does not open until the part states what it is
    assert unstated["passed"] is False and unstated["review"] is None
    assert [(f["check"], f["message"]) for f in unstated["failures"]] == [
        ("part-stated", "The part example/psu-9@1 has no body yet: state its class, its size and the source of the size "
                        "with set_part_body.")]
    assert body["result"]["box"] == {"x": 0, "y": 0, "w": 14, "h": 10}
    assert element["result"]["element"] == {"id": "opening", "at": [1, 1], "size": [12, 8], "class": "cutout"}
    # the review is the part's own: it names the part, and shows the bare body and its figures
    assert passed["passed"] is True
    assert (review["stage"], review["part"], review["run"]) == ("part-body", PSU, "component")
    assert [s["id"] for s in review["shows"]] == ["part-outline", "part-figures"]
    assert waiting == {"ok": False, "refused": "The part-body stage is waiting for its stage review. Wait for the verdict "
                                               "before changing it."}
    # an approval opens the part's next stage and protects the one approved
    assert approved == {"ok": True, "approved": True, "next": "part-face"}
    assert (stage["id"], stage["part"]) == ("part-face", PSU)
    assert early == {"ok": False, "refused": "set_part_body belongs to the part-body stage, which is approved and "
                                             "protected, so it cannot be changed."}
    # a face with nothing drawn on it is not a finished face
    assert [f["check"] for f in undrawn["failures"]] == ["part-drawn"]
    assert shape["result"]["box"] == {"x": 1.5, "y": 1.5, "w": 6, "h": 7}
    assert text["result"]["count"] == 2
    assert faced["passed"] is True and [s["id"] for s in face_review["shows"]] == ["part-drawing", "part-shapes"]
    # the last approval ends the run: the part is built and the components stage is open again
    assert done == {"ok": True, "approved": True, "next": "components", "built": {"part": PSU, "run": "component"}}
    assert (back["id"], back["state"], back.get("part")) == ("components", "open", None)
    assert [(r["part"], r["state"], [s["state"] for s in r["stages"]]) for r in runs] == [(PSU, "built", ["approved", "approved"])]


@needs_node
def test_the_built_part_is_placed_passes_the_parts_check_and_travels_with_the_proposal(answer):
    import yaml
    steps = side_run([
        call("place_component", id="p3", ref=PSU, x=74.5, y=12.2), {"do": "submit"},
        *BODIED, call("set_part_element", **OPENING), *APPROVE, *FACED, *APPROVE,
        {"do": "files"}, call("build_component", ref=PSU), call("place_component", id="p3", ref=PSU, x=74.5, y=12.2),
        call("place_component", id="p3", ref=PSU), {"do": "submit"}, {"do": "replay"}],
        answer, lint=[CLEAN, CLEAN, CLEAN, CLEAN])
    unbuilt, (files, again, placed, centred, passed, replayed) = steps[1], steps[-6:]
    # placed before it is built, the part holds the components stage back, and the failure says what to do
    assert [(f["check"], f["message"]) for f in unbuilt["failures"]] == [
        ("components-parts-checked", "p3 places the new vendor component example/psu-9@1, which is not built yet: "
                                     "build it in its side run, which build_component starts.")]
    # the part travels with the proposal as a vendor component: a contract box and a skin box
    assert [(f["box"], f["path"]) for f in files] == [
        ("device", "example/sw-48/device.yaml"), ("component", "example/psu-9/v1/contract.yaml"),
        ("skin", "example/psu-9/v1/skins/default.svg")]
    contract = yaml.safe_load(files[1]["text"])
    assert contract == {
        "format": 1, "kind": "module", "name": "psu-9", "version": "1.0.0", "class": "psu", "profile": "networking",
        "description": "Example 150 W AC power supply.", "size": {"w": 14, "h": 10, "d": 180},
        "size-confidence": {"w": "drawing", "h": "drawing", "d": "drawing"},
        "provenance": {"size": "drawing - datasheet page 7, figure 4: the supply is 14 x 10 mm on its face"},
        "elements": {"opening": {"at": [1, 1], "size": [12, 8], "class": "cutout"}}, "skins": ["default"]}
    skin = files[2]["text"]
    assert skin.startswith('<svg xmlns="http://www.w3.org/2000/svg" width="14mm" height="10mm" viewBox="0 0 14 10">')
    # the plate, each element under its id, the shapes in order, and the printing in its own group
    assert [line.strip().split(" ")[1] for line in skin.splitlines()[1:4]] == ['id="body"', 'id="opening"', 'id="grille"']
    assert '<g id="silkscreen">' in skin and ">AC OK</text>" in skin
    # a built part is not built twice by a tool: only the person reopens a stage of it
    assert again == {"ok": False, "refused": "build_component: example/psu-9@1 is built, and its stages are approved. "
                                             "Place it with place_component. Only the person reopens a stage of a part."}
    assert placed["result"]["component"] == {"ref": PSU, "id": "p3", "at": [74.5, 12.2]}
    # with no `x` and `y` it is centred by the opening it draws, as a library cage is: 12 x 8 at 1, 1 in a 14.25 x 10.4 hole at 74.5, 12
    assert centred["result"]["component"]["at"] == [74.625, 12.2]
    assert passed["passed"] is True and passed["review"]["stage"] == "components"
    # the record holds every call of the run, so it replays with no host and no lint into the same proposal
    assert replayed["files"][1:] == files[1:] and replayed["stage"]["id"] == "components"
    assert replayed["stage"]["state"] == "review"


TOLD = ("A shared candidate is a part the library does not hold yet, built here for this device and marked for a "
        "maintainer. It may be redrawn after the proposal is submitted, when the shared part is written and swapped in.")
CAGE = {"class": "port", "w": 14.5, "h": 10, "description": "Example OSFP-XD cage cutout.",
        "source": "no document states it: the size of the cage it replaces", "confidence": "estimated"}
HOLE = {"id": "opening", "x": 0, "y": 0, "w": 14.5, "h": 10, "class": "cutout"}
COLLAR = {"id": "collar", "shape": "path", "x": 0, "y": 0, "fill": "none", "stroke": "#8a4fd0", "width": 0.7,
          "path": "M 0.4 0.4 h 13.7 v 9.2 h -13.7 z"}


@needs_node
def test_a_shared_candidate_is_built_in_the_same_side_run_and_keeps_its_marks(answer):
    l26 = "1 of 1 element(s) declaring class: cutout (opening) are backed by nothing"
    at = "example/osfp-xd/v1/contract.yaml"
    started, _, _, marked, _, _, _, _, placed, passed, review, candidates, pointable = side_run([
        call("build_component", ref=CANDIDATE), call("set_part_body", **CAGE), call("set_part_element", **HOLE),
        {"do": "submit"}, {"do": "verdict", "approved": True}, call("draw_part_shape", **COLLAR), *APPROVE,
        call("place_component", id="p3", ref=CANDIDATE), {"do": "submit"}, {"do": "review"}, {"do": "candidates"},
        {"do": "pointable"}], answer,
        # lint reads files and cannot see the mark: it warns that the opening is backed by no standard, every time
        lint=[[problem("L26", "warning", l26, at)]] * 3)
    # the run is the one a vendor component gets; the answer carries the candidate's marks and what the person is told
    assert started["result"] == {
        "part": CANDIDATE, "group": "shared-candidate", "for": "osfp-xd", "marks": ["shared candidate", "new standard needed"],
        "run": "component", "stage": "part-body",
        "files": ["example/osfp-xd/v1/contract.yaml", "example/osfp-xd/v1/skins/default.svg"],
        "say": "The side run for example/osfp-xd@1 is open, at the part-body stage. The components stage waits until the "
               "part's last stage is approved. " + TOLD + " Tell the person this once."}
    # the part is marked "new standard needed", so the stage excuses that warning on its files
    assert marked["passed"] is True and marked["failures"] == []
    assert placed["result"]["component"] == {"ref": CANDIDATE, "id": "p3", "at": [74.375, 12.2]}
    assert passed["passed"] is True
    # the components review lists the candidate with its marks, and says once what one is
    assert review["notices"] == [{"id": "shared-candidate", "says": TOLD}]
    assert review["candidates"] == candidates == [{"ref": CANDIDATE, "for": "osfp-xd", "newStandard": True,
                                                   "marks": ["shared candidate", "new standard needed"], "built": True}]
    assert pointable[-1]["says"] == "the part p3, example/osfp-xd@1, a shared candidate, at 74.375, 12.2"
    assert pointable[-1]["box"] == {"x": 74.375, "y": 12.2, "w": 14.5, "h": 10}


@needs_node
def test_a_stage_of_the_run_reads_lint_on_the_parts_own_files_and_excuses_only_a_marked_part(answer):
    l26 = "1 of 1 element(s) declaring class: cutout (opening) are backed by nothing"
    own, others = side_run([
        *BODIED, call("set_part_element", **OPENING), {"do": "submit"}, {"do": "submit"}], answer,
        lint=[[problem("L26", "warning", l26, "example/psu-9/v1/contract.yaml")],
              # a finding on the device, or on another part, is not this part's to answer
              [problem("L26", "warning", l26, "example/osfp-xd/v1/contract.yaml"),
               {**problem("L1", "error", "views: not of the schema", "example/sw-48/device.yaml"), "box": "device"}]])[-2:]
    # the supply is no shared candidate: an opening backed by no standard holds its body back
    assert [(f["check"], f["rule"], f["severity"]) for f in own["failures"]] == [("part-backed", "L26", "warning")]
    assert others["passed"] is True


@needs_node
def test_the_librarys_own_lint_passes_the_contract_and_skin_the_tools_write_and_the_device_that_places_the_part(answer):
    # nothing is scripted: every check of the run's two stages, and of the components stage after it, is the library's lint
    before = SOURCES + [call(), *APPROVE, call("set_ears", **EARS), *APPROVE,
                        call("add_cutout_row", prefix="p", count=3, x=46, y=12, w=14.5, h=10, pitch=16), *APPROVE,
                        call("add_legend_row", prefix="n", owner="p", count=3, x=53.25, y=26, pitch=16, size=2), *APPROVE,
                        call("check_parts", list=LIST)]
    steps = run(before + [
        call("build_component", ref=PSU), call("set_part_body", **{**BODY, "w": 14.5}),
        call("set_part_element", **{**OPENING, "w": 12.5}), {"do": "submit"},
        call("set_part_element", id="opening", x=1, y=1, w=12.5, h=8), {"do": "submit"}, {"do": "verdict", "approved": True},
        *FACED, {"do": "submit"}, {"do": "verdict", "approved": True},
        call("set_group", id="sfp-plus", term="Port", role="traffic", attrs={"media": "sfp-plus", "speed": "10g"}),
        call("fill_cutouts", ids=["p1", "p2"], ref="std/sfp@1", group="sfp-plus"),
        call("set_group", id="psu", term="PSU", role="service"),
        call("place_component", id="p3", ref=PSU, group="psu", number=1), {"do": "submit"}],
        host={"known": None, "parts": answer, "component": {"size": {"w": 14.5, "h": 10}}})[len(before):]
    cutout, body, face, placed, whole = steps[3], steps[5], steps[9], steps[14], steps[15]
    # a vendor part that is no shared candidate is held to a standard for an opening a plug goes into (L26)
    assert [(f["check"], f["rule"]) for f in cutout["failures"]] == [("part-backed", "L26")]
    assert body["passed"] is True and body["failures"] == []
    assert face["passed"] is True and face["failures"] == []
    assert placed["result"]["component"]["at"] == [78, 12]
    assert whole["passed"] is True and whole["failures"] == [], whole["failures"]
