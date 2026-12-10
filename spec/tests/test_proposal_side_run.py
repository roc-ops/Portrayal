"""A part the library lacks is built in a side run (#1997, spec #1984).

A vendor component the library does not hold, and a shared candidate
(ADR 0003), is built inside a device build through stages of its own, each
with a stage review. The run opens from the components stage, and when its
last stage is approved the work is back there and the part is placed.

The tests drive the kit's staged build from outside, as
test_proposal_stages.py does, with the same scripted steps. No model is
involved.
"""
import json
import re

import pytest
import yaml

from portrayal import proposal_prompts, proposal_stages

from test_proposal_stages import CANDIDATE_AT, CLEAN, EARS, PANEL, SKILL, command, needs_build, started, GUIDE, SILKED, SOURCE, SOURCES, call, definitions, needs_node, run


# ---- the definitions ----------------------------------------------------------

def by_id(stages, sid):
    """The stage with this id: a stage is looked up by name, so one added before it moves no assertion."""
    (found,) = [s for s in stages if s["id"] == sid]
    return found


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
    # the tool that opens the run belongs to the device's stages, never to a stage of a run: the front's
    # components stage defines it, and the rear's offers it again (#1996), so a part is built for either face
    holders = [s["id"] for s in doc["stages"] if any(t["name"] == "build_component" for t in s["tools"])]
    assert holders == ["components", "rear-components"]
    assert not any(t["name"] == "build_component" for s in side["stages"] for t in s["tools"])
    # a stage of the run owns files of the part, where a stage of the device owns keys of device.yaml
    assert [s["output"] for s in side["stages"]] == [["contract.yaml"], ["skins/default.svg"]]
    # a tool is still defined once across the device's stages and the run's. The loader is asked, not the
    # file: a stage that offers a tool again (`same:`, #1996) is handed the one definition, whole
    offered = [t for s in [*doc["stages"], *side["stages"]] for t in s["tools"]]
    by_name = {}
    for t in offered:
        by_name.setdefault(t["name"], []).append(t)
    assert len(by_name) > 40 and len(offered) > len(by_name)          # some tool really is offered twice
    assert [n for n, defs in sorted(by_name.items()) if any(d != defs[0] for d in defs)] == []
    # and a second definition of a name is refused by the loader, in a side run as in the device's stages
    raw = yaml.safe_load(SOURCE.read_text())
    raw["side-runs"][0]["stages"][1]["tools"].append(dict(raw["side-runs"][0]["stages"][0]["tools"][0]))
    with pytest.raises(ValueError, match="defined twice"):
        proposal_stages.stages(yaml.safe_dump(raw), guide)
    # the whole-file hand-in is gone: a shared candidate is built in the side run too
    assert "add_candidate" not in by_name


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
    assert [(s["id"], s["state"]) for s in stages][4:6] == [("silkscreen", "approved"), ("components", "paused")]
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


@pytest.mark.heavy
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


@needs_node
def test_a_part_started_by_mistake_is_dropped_and_nothing_of_it_stays(answer):
    dropped, stage, files, runs, placed = side_run([
        *BODIED, call("drop_component", reason="the supply is in the library under another name"),
        {"do": "stage"}, {"do": "files"}, {"do": "runs"}, call("set_group", id="psu", term="PSU", role="service")],
        answer, lint=[])[-5:]
    assert dropped == {"ok": True, "result": {
        "dropped": PSU, "reason": "the supply is in the library under another name", "stage": "components",
        "say": "Nothing of example/psu-9@1 stays in the proposal, and the components stage is open again. A part placed "
               "under that ref has to be removed, or built after all."}}
    assert stage["id"] == "components" and [f["box"] for f in files] == ["device"] and runs == []
    assert placed["ok"] is True


@needs_node
def test_reopening_a_stage_of_the_device_leaves_a_part_half_built_and_the_run_is_gone_back_into(answer):
    steps = side_run([
        *BODIED, {"do": "reopen", "stage": "silkscreen"}, {"do": "stage"}, {"do": "runs"},
        *APPROVE, call("build_component", ref=PSU), {"do": "files"}, {"do": "replay"}], answer, lint=[CLEAN])
    reopened, stage, runs, back, resumed, files, replayed = steps[2], steps[3], steps[4], steps[6], steps[7], steps[8], steps[9]
    # the person reopened the silkscreen while the supply was being built: the run is left as it stands
    assert reopened == {"ok": True, "reopened": "silkscreen", "closed": None, "kept": [], "left": PSU}
    assert stage["id"] == "silkscreen" and [(r["part"], r["state"]) for r in runs] == [(PSU, "left")]
    assert back["next"] == "components"
    # and the same tool goes back into it, with what was stated kept
    assert resumed["result"]["stage"] == "part-body" and "Example 150 W AC power supply." in files[1]["text"]
    assert replayed["files"] == files and replayed["stage"]["id"] == "part-body"


@needs_node
def test_only_the_person_reopens_a_stage_of_a_built_part_and_the_stage_after_it_is_checked_again(answer):
    l3 = problem("L3", "error", "skin lacks contracted element ids: ['lamp']", "example/psu-9/v1/skins/default.svg")
    steps = side_run([
        *PSU_BUILT, {"do": "reopen", "stage": "part-body", "part": "example/psu-8@1"},
        {"do": "reopen", "stage": "part-body", "part": PSU}, {"do": "stage"},
        call("set_part_body", **{**BODY, "w": 16}), {"do": "submit"}, {"do": "verdict", "approved": True},
        {"do": "stage"}, *APPROVE, {"do": "stages"}, {"do": "replay"}], answer,
        # the body, the face, then the reopened body with the face after it, then the face again
        lint=[CLEAN, CLEAN, [l3], CLEAN])[len(PSU_BUILT):]
    stranger, reopened, stage, _, again, verdict, face, _, done, stages, replayed = steps
    assert stranger == {"ok": False, "refused": "The part-body stage of example/psu-8@1 is not approved, so there is nothing to reopen."}
    assert reopened == {"ok": True, "reopened": "part-body", "part": PSU, "closed": None, "kept": ["part-face"]}
    assert (stage["id"], stage["part"]) == ("part-body", PSU)
    # the face was kept, and its checks ran again on the wider body: here they fail, so the face comes back
    assert again["passed"] is True and [(l["stage"], l["passed"]) for l in again["review"]["later"]] == [("part-face", False)]
    assert verdict == {"ok": True, "approved": True, "next": "part-face", "returned": ["part-face"]}
    assert face["id"] == "part-face"
    assert done["built"] == {"part": PSU, "run": "component"} and by_id(stages, "components") == {"id": "components", "title": "The components", "state": "open"}
    assert replayed["stage"]["id"] == "components" and 'viewBox="0 0 16 10"' in replayed["files"][2]["text"]


@needs_node
def test_a_stage_of_a_part_is_reopened_only_while_the_stage_that_places_parts_is_open(answer):
    closed, first, opened = side_run([
        *PSU_BUILT, *APPROVE, {"do": "reopen", "stage": "part-face", "part": PSU},
        {"do": "reopen", "stage": "components"}, {"do": "reopen", "stage": "part-face"}], answer,
        lint=[CLEAN, CLEAN, CLEAN])[-3:]
    assert closed == {"ok": False, "refused": "A part is changed while the components stage is open, and it is not. "
                                              "Reopen the components stage first."}
    assert first["ok"] is True
    # with one part built, the stage's id is enough to say which
    assert opened == {"ok": True, "reopened": "part-face", "part": PSU, "closed": None, "kept": []}


@needs_node
def test_a_parts_files_written_by_hand_are_submitted_in_place_of_the_tools_and_an_approved_one_is_protected(answer):
    contract, skin = (CANDIDATE_AT / "contract.yaml").read_text(), (CANDIDATE_AT / "skins" / "default.svg").read_text()
    start = side_run([call("build_component", ref=CANDIDATE), {"do": "files"}], answer, lint=[])
    device = start[1][0]

    def hand(contract=contract, skin=skin):
        return [device, {"box": "component", "path": "components/example/osfp-xd/v1/contract.yaml", "text": contract},
                {"box": "skin", "path": "components/example/osfp-xd/v1/skins/default.svg", "text": skin}]
    body, _, tool, changed, face, done, files, placed = side_run([
        call("build_component", ref=CANDIDATE), {"do": "submit", "files": hand()},
        {"do": "verdict", "approved": True}, call("draw_part_shape", **COLLAR), {"do": "submit", "files": hand(contract=contract.replace("14.5", "15.5"))},
        {"do": "submit", "files": hand()}, {"do": "verdict", "approved": True}, {"do": "files"},
        call("place_component", id="p3", ref=CANDIDATE, x=74.5, y=12.2)], answer, lint=[CLEAN, CLEAN, CLEAN])[1:]
    # the skill wrote both files: the body's checks read them, and the review opens
    assert body["passed"] is True and body["review"]["part"] == CANDIDATE
    assert tool == {"ok": False, "refused":
                    "draw_part_shape: example/osfp-xd/v1/contract.yaml was edited by hand, and this tool would write the part's "
                    "files again from the tools' own figures and lose that edit. Make this change in the file, and submit the file."}
    # the approved body is protected in the file too: a later stage is not submitted over a changed contract
    assert [(f["check"], f["stage"], f["part"], f["message"]) for f in changed["failures"]] == [
        ("approved-output", "part-body", CANDIDATE, "The part-body stage of example/osfp-xd@1 is approved and its contract.yaml "
                                                    "changed. The person reopens the part-body stage of the part to change it.")]
    assert face["passed"] is True and done["built"] == {"part": CANDIDATE, "run": "component"}
    # the device was handed in as the tools wrote it, so it is still theirs to write
    assert [(f["box"], f["path"]) for f in files] == [
        ("device", "example/sw-48/device.yaml"), ("component", "example/osfp-xd/v1/contract.yaml"),
        ("skin", "example/osfp-xd/v1/skins/default.svg")]
    assert files[1]["text"] == contract and files[2]["text"] == skin
    assert placed["ok"] is True


@needs_node
def test_a_review_of_the_run_shows_the_part_alone_at_its_size_and_lists_what_it_states(answer):
    body, face = side_run([
        *BODIED, call("set_part_element", **OPENING), {"do": "submit"}, {"do": "shown"}, {"do": "verdict", "approved": True},
        *FACED, {"do": "submit"}, {"do": "shown"}], answer, lint=[CLEAN, CLEAN])[4::5]
    assert (body["stage"], body["part"]) == ("part-body", PSU)
    outline, figures = body["shows"]
    # the bare body: the plate and each element, in the part's own millimetres
    assert outline["id"] == "part-outline" and outline["figure"] == "none"
    assert outline["picture"].startswith('<svg xmlns="http://www.w3.org/2000/svg" class="stage-picture part-picture" data-frame="mm" viewBox="0 0 14 10">')
    assert 'id="body"' in outline["picture"] and 'id="opening"' in outline["picture"] and "grille" not in outline["picture"]
    assert figures["figures"] == [
        {"name": "Part", "value": "example/psu-9@1, a module that seats in a bay"},
        {"name": "Class", "value": "psu"},
        {"name": "Size", "value": "14 x 10 mm, 180 mm deep"},
        {"name": "Source", "value": "datasheet page 7, figure 4: the supply is 14 x 10 mm on its face (drawing)"},
        {"name": "Element opening", "value": "cutout, 12 x 8 mm, at 1, 1 mm"}]
    drawing, shapes = face["shows"]
    assert drawing["id"] == "part-drawing" and 'id="grille"' in drawing["picture"] and ">AC OK</text>" in drawing["picture"]
    assert shapes["figures"] == [
        {"name": "Shapes and texts", "value": "2"},
        {"name": "grille", "value": "rect, 6 x 7 mm, at 1.5, 1.5 mm, filled #2a2d31"},
        {"name": "ok", "value": '"AC OK", 1.2 mm type, at 11, 4 mm'}]


# ---- the same side run from the skill (ADR 0004) ----------------------------------

@pytest.mark.heavy
@needs_node
@needs_build
def test_the_command_builds_a_part_in_its_side_run_by_tool_and_by_hand_and_writes_each_review_page(tmp_path):
    # nothing is scripted: the parts check reads this checkout's published index, and every check is the library's lint
    rec = ("--record", tmp_path / "record.json")
    library = tmp_path / "library"
    started(rec)

    def tool(name, **args):
        return command("call", *rec, name, json.dumps(args))

    def approve(**more):
        assert command("submit", *rec, *more.get("args", ()))["passed"] is True
        return command("verdict", *rec, "approve")
    for name, args in [("set_panel", PANEL), ("set_ears", EARS)]:
        assert tool(name, **args)["ok"] is True
        approve()
    assert tool("add_cutout_row", prefix="p", count=2, x=46, y=12, w=14.5, h=10, pitch=16)["ok"] is True
    approve()
    assert tool("add_legend_row", prefix="n", owner="p", count=2, x=53.25, y=26, pitch=16, size=2)["ok"] is True
    assert approve()["next"] == "components"
    parts = tool("check_parts", list="vendor: Example\nmodel: SW-48\n- part: example/psu-9 | count: 1 | face: front\n"
                                     "- port: osfp-xd | count: 1 | form: single | face: front\n")["result"]
    assert [(l["group"], l["ref"]) for l in parts["lines"]] == [("new-vendor-component", PSU), ("shared-candidate", CANDIDATE)]

    # the supply, by the run's tools: each stage ends in a review page of the part alone
    assert tool("build_component", ref=PSU)["result"]["stage"] == "part-body"
    status = command("status", *rec)
    assert status["stage"]["id"] == "part-body" and by_id(status["stages"], "components")["state"] == "paused"
    assert [(r["part"], r["state"]) for r in status["runs"]] == [(PSU, "open")]
    assert tool("set_part_body", **{**BODY, "w": 14.5})["ok"] is True
    assert command("submit", *rec)["passed"] is True
    page = tmp_path / "review.html"
    shown = command("review", *rec, "--out", page)
    assert shown["part"] == PSU and [s["id"] for s in shown["shows"]] == ["part-outline", "part-figures"]
    html = page.read_text()
    assert "<h1>Stage review: The part&#39;s body</h1>" in html or "<h1>Stage review: The part's body</h1>" in html
    assert f'data-part="{PSU}"' in html and 'class="stage-picture part-picture"' in html
    assert "<th>Size</th><td>14.5 x 10 mm, 180 mm deep</td>" in html
    assert command("verdict", *rec, "approve")["next"] == "part-face"
    assert tool("draw_part_shape", **GRILLE)["ok"] is True
    assert approve() == {"ok": True, "approved": True, "next": "components", "built": {"part": PSU, "run": "component"}}

    # the candidate, by hand: the skill writes the two files where `status` lists them, and submits the folder
    assert tool("build_component", ref=CANDIDATE)["result"]["marks"] == ["shared candidate", "new standard needed"]
    command("files", *rec, "--out", library)
    (run,) = [r for r in command("status", *rec)["runs"] if r["part"] == CANDIDATE]
    for path, source in zip(run["files"], [CANDIDATE_AT / "contract.yaml", CANDIDATE_AT / "skins" / "default.svg"]):
        (library / "components" / path).parent.mkdir(parents=True, exist_ok=True)
        (library / "components" / path).write_text(source.read_text())
    assert approve(args=("--from", library))["next"] == "part-face"
    assert approve(args=("--from", library))["built"] == {"part": CANDIDATE, "run": "component"}

    # back in the components stage both parts are placed, and the proposal passes the parts check and lint
    assert tool("set_group", id="psu", term="PSU", role="service")["ok"] is True
    assert tool("place_component", id="p1", ref=PSU, group="psu", number=1)["result"]["component"]["at"] == [46, 12]
    assert tool("set_group", id="osfp-xd", term="Port", role="traffic", attrs={"media": "osfp-xd", "speed": "100g"})["ok"] is True
    assert tool("place_component", id="p2", ref=CANDIDATE, x=62, y=12, group="osfp-xd", number=1)["ok"] is True
    passed = command("submit", *rec)
    assert passed["passed"] is True and passed["failures"] == [], passed["failures"]
    files = command("files", *rec)["files"]
    assert sorted(f["path"] for f in files) == [
        "example/osfp-xd/v1/contract.yaml", "example/osfp-xd/v1/skins/default.svg",
        "example/psu-9/v1/contract.yaml", "example/psu-9/v1/skins/default.svg", "example/sw-48/device.yaml"]
    # a stage of a built part is reopened by its id and the part's ref
    assert command("verdict", *rec, "notes", "the supply is too narrow")["approved"] is False
    assert command("reopen", *rec, "part-body", "--part", PSU) == {
        "ok": True, "reopened": "part-body", "part": PSU, "closed": None, "kept": ["part-face"]}


def test_the_skill_sends_a_part_the_library_lacks_through_its_side_run_and_holds_none_of_its_instructions():
    skill = SKILL.read_text()
    flat = " ".join(skill.split())
    assert "A component the library lacks is built in a side run" in flat
    assert "--part <ref>" in skill and "on the person's word only" in flat
    # what a stage of the run asks is read from the definitions, never written into the skill
    (side,) = definitions()["side-runs"]
    for stage in side["stages"]:
        lines = [line.strip() for line in stage["instructions"].splitlines() if len(line.strip()) >= 40]
        assert len(lines) > 8, stage["id"]
        assert [line for line in lines if line in skill] == [], stage["id"]
        for told in [stage["produces"], *(c["says"] for c in stage["checks"]), *(t["description"] for t in stage["tools"])]:
            assert " ".join(told.split()) not in flat, told
        for name in (t["name"] for t in stage["tools"]):
            assert not re.search(rf"\b{name}\b", skill), name


# ---- a part built for the rear (#1996 meets #1997) --------------------------------
# The supply a vendor makes is the usual part the library lacks, and it sits in a
# bay on the rear. The rear's components stage opens the same side run.

@needs_node
def test_a_supply_the_library_lacks_is_built_in_a_side_run_from_the_rear_and_seated_in_a_bay(answer):
    from test_proposal_stages import REAR_METAL
    before = SILKED + APPROVE + REAR_METAL + [call("check_parts", list=LIST)]
    bay = {"id": "psu-1", "x": 366.6, "y": 2, "w": 14, "h": 10, "accepts": [PSU], "default": PSU}
    stage, seated, unbuilt, started, waits, stages, *_, done, back, passed, files, runs = run(before + [
        {"do": "stage"}, call("set_bay", **bay), {"do": "submit"}, PSU_BUILT[0],
        call("set_bay", **bay), {"do": "stages"}, *PSU_BUILT[1:], {"do": "stage"}, {"do": "submit"},
        {"do": "files"}, {"do": "runs"}],
        lint=[CLEAN] * 12, host={"known": None, "parts": answer, "component": SFP_SIZE})[len(before):]
    assert stage["id"] == "rear-components" and "build_component" in [t["name"] for t in stage["tools"]]
    assert seated["result"]["face"] == "rear"
    # a bay that takes a part the library lacks waits for the part, as a placement does
    assert [(f["check"], f["message"]) for f in unbuilt["failures"]] == [
        ("rear-components-parts-checked", "psu-1 takes the new vendor component example/psu-9@1, which is not built yet: "
                                          "build it in its side run, which build_component starts.")]
    assert started["result"]["say"] == ("The side run for example/psu-9@1 is open, at the part-body stage. The "
                                        "rear-components stage waits until the part's last stage is approved.")
    assert waits == {"ok": False, "refused": "set_bay belongs to the rear-components stage, which waits while the part "
                                             "example/psu-9@1 is built. It opens again once the part's stages are approved."}
    assert [(s["id"], s["state"]) for s in stages][5:10] == [
        ("components", "approved"), ("rear-panel", "approved"), ("rear-cutouts", "approved"),
        ("rear-silkscreen", "approved"), ("rear-components", "paused")]
    # the run ends back in the rear's stage, with the part built and the bay holding it
    assert done == {"ok": True, "approved": True, "next": "rear-components", "built": {"part": PSU, "run": "component"}}
    assert (back["id"], back["face"], back["state"]) == ("rear-components", "rear", "open")
    assert passed["passed"] is True and passed["review"]["face"] == "rear"
    assert [f["path"] for f in files] == ["example/sw-48/device.yaml", "example/psu-9/v1/contract.yaml",
                                          "example/psu-9/v1/skins/default.svg"]
    assert "  rear:\n" in files[0]["text"] and "accepts: [example/psu-9@1]" in files[0]["text"]
    assert [(r["part"], r["state"]) for r in runs] == [(PSU, "built")]
