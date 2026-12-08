"""The staged build of a proposal (#1986, seam 1 of spec #1984).

A device is added in build stages, each ending in a stage review. The stages
are defined once, in `spec/schemas/build-stages.yaml`, with their instructions
quoted from the modelling guide by heading (`proposal_stages.py`). The kit's
`createStagedBuild` (`@portrayal/kit/proposal`) holds a proposal being built,
and `spec/tools/stage.mjs` runs the same module from a checkout.

These tests drive the module the way an agent and a person do: a scripted list
of tool calls, submissions and verdicts, in Node, with no model. The checks run
the library's own lint from this checkout (`python3 -m portrayal.proposal`),
so no build is needed. Every Node test asserts the script ran.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from portrayal import proposal_prompts, proposal_stages

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "spec" / "schemas" / "build-stages.yaml"
GUIDE = ROOT / "docs" / "modelling-a-device.md"


def definitions():
    return proposal_stages.stages(SOURCE.read_text(), GUIDE.read_text())


# ---- the definitions ----------------------------------------------------------

def test_every_stage_is_defined_with_what_it_produces_its_instructions_tools_checks_and_review():
    doc = definitions()
    assert [s["id"] for s in doc["stages"]] == [
        "sources", "panel", "ears", "cutouts", "silkscreen", "components",
        "rear-panel", "rear-cutouts", "rear-silkscreen", "rear-components", "faces", "audit"]
    assert [s["face"] for s in doc["stages"]] == ["front"] * 6 + ["rear"] * 4 + ["all"] * 2
    for s in doc["stages"]:
        assert s["title"] and s["produces"] and s["instructions"].strip(), s["id"]
        assert s["tools"] and s["checks"] and s["review"]["shows"], s["id"]
        for t in s["tools"]:
            assert t["name"] and t["description"] and t["inputSchema"]["type"] == "object", t
        for c in s["checks"]:
            kinds = [k for k in proposal_stages.KINDS if c.get(k)]
            assert c["id"] and c["says"] and len(kinds) == 1, c
    assert doc["attempts"] == 3


def test_the_silkscreen_and_components_stages_are_the_guides_sections_and_each_owns_its_part_of_the_face():
    silk, parts = definitions()["stages"][4:6]
    guide = GUIDE.read_text()
    assert silk["instructions"] == proposal_prompts.section(guide, "Stage 3: the silkscreen").strip()
    assert parts["instructions"] == proposal_prompts.section(guide, "Stage 4: the components").strip()
    assert "Label what the panel labels" in silk["instructions"] and "Reuse before building" in parts["instructions"]
    assert "Label what the panel labels" not in SOURCE.read_text()
    assert [t["name"] for t in silk["tools"]] == [
        "set_legend", "add_legend_row", "set_mark", "move_legends", "remove_legends",
        "underlay_measure", "underlay_status"]
    assert [t["name"] for t in parts["tools"]] == [
        "check_parts", "build_component", "set_group", "place_component", "fill_cutouts", "set_bay", "move_components",
        "remove_components", "underlay_measure", "underlay_status"]
    assert silk["output"] == ["views.front.silkscreen"]
    assert parts["output"] == ["views.front.components"]
    assert [s["id"] for s in silk["review"]["shows"]] == ["legends-over-underlay", "legends-list"]
    assert [s["id"] for s in parts["review"]["shows"]] == ["components-over-underlay", "components-list"]


def test_the_sources_stage_is_the_guides_section_on_sources_and_owns_the_facts_and_the_underlay():
    sources = definitions()["stages"][0]
    assert sources["instructions"] == proposal_prompts.section(
        GUIDE.read_text(), "Before you draw anything: sort the sources").strip()
    names = [t["name"] for t in sources["tools"]]
    assert names == ["list_sources", "read_page", "look_at_page", "set_device", "set_fact", "set_gap",
                     "cite_document", "choose_figure", "no_figure", "underlay_set_scale", "underlay_measure",
                     "underlay_orthographic", "underlay_set_origin", "underlay_shift", "underlay_rescale",
                     "underlay_status"]
    tools = {t["name"]: t["inputSchema"] for t in sources["tools"]}
    # a fact is never stated without the document and the page it was read on
    for name in ("set_device", "set_fact", "choose_figure"):
        assert {"document", "page"} <= set(tools[name]["required"]), name
    assert [c["id"] for c in sources["checks"]] == ["facts-stated", "fixed-device", "figure-settled"]
    assert [s["id"] for s in sources["review"]["shows"]] == ["facts-table", "figure-alignment"]


def test_measuring_is_a_tool_of_every_stage_that_draws_and_is_defined_once():
    sources, panel, _, cutouts, silk, parts, *rear = definitions()["stages"][:10]
    by_name = {t["name"]: t for t in sources["tools"]}
    assert [t["name"] for t in panel["tools"]] == ["set_panel", "underlay_measure", "underlay_status"]
    assert panel["tools"][1:] == [by_name["underlay_measure"], by_name["underlay_status"]]
    for later in (cutouts, silk, parts, *rear[1:]):
        assert later["tools"][-2:] == panel["tools"][1:], later["id"]
    # the definition names the tool again, it does not describe it again
    assert SOURCE.read_text().count("name: underlay_measure") == 1
    assert "- same: underlay_measure" in SOURCE.read_text()


def test_the_panel_instructions_are_the_guides_panel_section_and_not_a_second_copy():
    panel = definitions()["stages"][1]
    assert panel["instructions"] == proposal_prompts.section(GUIDE.read_text(), "Stage 1: the panel").strip()
    # the section is really there, so this is not two empty strings agreeing
    assert "The rack face is not the chassis" in panel["instructions"]
    # and the source names the heading, it does not carry the text
    assert "The rack face is not the chassis" not in SOURCE.read_text()
    assert "guide: 'Stage 1: the panel'" in SOURCE.read_text()


def test_a_guide_that_loses_the_section_stops_the_build():
    with pytest.raises(ValueError, match="Stage 1: the panel"):
        proposal_stages.stages(SOURCE.read_text(), "# Modelling a device\n\n"
                               "## Before you draw anything: sort the sources\n\n## Stage 2: the cutouts\n")


@pytest.mark.parametrize("drop", ["produces", "output", "instructions", "tools", "checks", "review"])
def test_a_stage_missing_a_part_of_its_definition_is_refused(drop):
    import yaml
    doc = yaml.safe_load(SOURCE.read_text())
    del doc["stages"][1][drop]
    with pytest.raises(ValueError, match=f"panel.*{drop}"):
        proposal_stages.stages(yaml.safe_dump(doc), GUIDE.read_text())


def test_a_tool_is_defined_in_one_stage_and_a_check_is_of_one_kind():
    import yaml
    doc = yaml.safe_load(SOURCE.read_text())
    doc["stages"][1]["tools"].append({"same": "set_bezel"})
    with pytest.raises(ValueError, match="`same: set_bezel` names no tool an earlier stage defines"):
        proposal_stages.stages(yaml.safe_dump(doc), GUIDE.read_text())
    doc["stages"][1]["tools"][-1] = dict(doc["stages"][0]["tools"][0])
    with pytest.raises(ValueError, match="list_sources is defined twice"):
        proposal_stages.stages(yaml.safe_dump(doc), GUIDE.read_text())
    doc["stages"][1]["tools"].pop()
    doc["stages"][1]["checks"][0]["facts"] = ["width"]
    with pytest.raises(ValueError, match="a check needs id, says and one of lint, facts, device, figure, ears"):
        proposal_stages.stages(yaml.safe_dump(doc), GUIDE.read_text())
    del doc["stages"][1]["checks"][0]["facts"]
    doc["stages"][1]["checks"][0]["severity"] = "warning"
    with pytest.raises(ValueError, match="`severity: error` goes on a lint check, and is the only severity"):
        proposal_stages.stages(yaml.safe_dump(doc), GUIDE.read_text())


def test_a_stage_says_which_keys_of_the_device_are_its_output_and_they_are_read_from_a_file():
    doc = definitions()
    assert doc["stages"][1]["output"] == [
        "chassis.width", "chassis.height", "chassis.depth", "chassis.ru", "chassis.mount", "views.front.size"]
    text = ("name: sw-48\nchassis:\n  width: 440\n  height: 43.6\n  depth: 300\n  ru: 1\n"
            "views:\n  front:\n    size: {w: 440, h: 43.6}\n    silkscreen: []\n")
    files = [{"box": "device", "path": "example/sw-48/device.yaml", "text": text}]
    assert proposal_stages.outputs(files, doc) == {
        "sources": {"name": "sw-48", "manufacturer": None, "model": None, "profile": None},
        "panel": {"chassis.width": 440, "chassis.height": 43.6, "chassis.depth": 300, "chassis.ru": 1,
                  "chassis.mount": None, "views.front.size": {"w": 440, "h": 43.6}},
        "ears": {"chassis.ears": None, "chassis.kits": None},
        "cutouts": {"views.front.panel.cutouts": None},
        "silkscreen": {"views.front.silkscreen": []},
        "components": {"views.front.components": None},
        "rear-panel": {"views.rear.size": None}, "rear-cutouts": {"views.rear.panel.cutouts": None},
        "rear-silkscreen": {"views.rear.silkscreen": None},
        # the groups are the device's, and the rear adds its own: the last stage that writes them owns them
        "rear-components": {"groups": None, "views.rear.components": None},
        "faces": {"views.top": None, "views.bottom": None, "views.left": None, "views.right": None},
        "audit": {"maturity": None, "gaps": None}}
    # a file that does not parse has no output to protect or compare; lint's L0 says why
    files[0]["text"] = "chassis: [unclosed\n"
    nothing = {s["id"]: None for s in doc["stages"]}
    assert len(nothing) == 12
    assert proposal_stages.outputs(files, doc) == nothing
    assert proposal_stages.outputs([], doc) == nothing


# ---- the staged build, driven with scripted calls ------------------------------

SCRIPT = ROOT / "spec" / "tests" / "js" / "proposal-stages.mjs"
COMMAND = ROOT / "spec" / "tools" / "stage.mjs"
DEVICE = {"vendor": "example", "name": "sw-48", "manufacturer": "Example", "model": "SW-48"}
SHEET = "sw-48-datasheet.pdf"
SET_DEVICE = {**DEVICE, "form": "fixed", "document": SHEET, "page": 1}
FACTS = {"part-numbers": "SW-48-AC, SW-48-DC", "width": "440 mm", "height": "43.6 mm", "depth": "300 mm",
         "rack-units": "1", "power": "150 W maximum", "airflow": "front to back"}
PANEL = {"width": 440, "height": 43.6, "depth": 300, "ru": 1,
         "source": "datasheet page 3, the dimensions row: 440 x 43.6 x 300 mm"}
NO_RU = {k: v for k, v in PANEL.items() if k != "ru"}

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def call(tool="set_panel", **args):
    return {"do": "call", "tool": tool, "args": args or (PANEL if tool == "set_panel" else {})}


def fact(name, value=None, page=3, **more):
    return call("set_fact", fact=name, value=value or FACTS[name], document=SHEET, page=page, **more)


STATED = [call("set_device", **SET_DEVICE), *(fact(name) for name in FACTS)]
# the sources stage, from its first call to its approval, with no figure to align
SOURCES = [*STATED, call("no_figure", reason="the datasheet has only a three-quarter photograph"),
           {"do": "submit"}, {"do": "verdict", "approved": True}]

CLEAN = []
L125 = [{"box": "device", "path": "example/sw-48/device.yaml", "line": None, "severity": "warning", "rule": "L125",
         "meaning": "a device says how it is installed", "hint": "give a rack device its `ru`",
         "message": "a rack device states `ru`."},
        # a rule the panel stage does not list, which must not fail it
        {"box": "device", "path": "example/sw-48/device.yaml", "line": None, "severity": "warning", "rule": "L45",
         "meaning": "a face draws something", "hint": "draw it", "message": "front: the face declares a size and nothing else"}]


def run(steps, doc=None, lint=None, outputs=False, host=None):
    """One scripted session in Node. Returns what each step returned, in order.
    `lint` scripts what each successive check is told (a list of problem lists);
    left out, the checks run the library's lint on this checkout. `host` scripts
    what the page or the checkout answers the tools that ask it."""
    case = {"steps": steps}
    if lint is not None:
        case["lint"] = lint
    if outputs:
        case["outputs"] = True
    if host is not None:
        case["host"] = host
    payload = {"stages": doc or definitions(), "cases": {"case": case}}
    p = subprocess.run(["node", str(SCRIPT)], input=json.dumps(payload),
                       capture_output=True, text=True, cwd=ROOT, timeout=300)
    assert p.returncode == 0, p.stderr[-3000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    r = out["results"]["case"]
    assert "error" not in r, r["error"]
    assert len(r["steps"]) == len(steps)
    for s in r["steps"]:
        assert not (isinstance(s, dict) and "threw" in s), s
    return r["steps"]


def panel_run(steps, **more):
    """The same, in the panel stage: the sources stage is run to its approval
    first, and what its steps returned is left out."""
    more.setdefault("host", {"known": None})
    return run(SOURCES + steps, **more)[len(SOURCES):]


# ---- the sources and facts stage (#1992) ---------------------------------------

@needs_node
def test_the_first_stage_is_the_sources_and_the_device_is_named_by_a_tool_not_given_at_the_start():
    stage, early, before, named, after, files = run([
        {"do": "stage"}, call(), {"do": "sources"}, call("set_device", **SET_DEVICE), {"do": "sources"}, {"do": "files"}],
        host={"known": None})
    assert stage["id"] == "sources" and stage["state"] == "open"
    assert early == {"ok": False, "refused":
                     "set_panel belongs to the panel stage, which is not open yet. "
                     "It opens once the sources stage is approved."}
    assert before["device"] is None
    assert named == {"ok": True, "result": {
        "device": {**DEVICE, "profile": "networking"}, "form": "fixed", "inLibrary": None}}
    assert after["device"] == {**DEVICE, "profile": "networking", "form": "fixed",
                               "source": {"document": SHEET, "page": 1}}
    assert files == []            # nothing is drawn in this stage


@needs_node
def test_a_fact_carries_its_document_and_page_and_what_was_not_found_is_a_gap_never_a_guess():
    unsourced, stated, gap, held, short, found, full = run([
        call("set_fact", fact="power", value="150 W"),
        fact("power", where="Table 2, the Power row"),
        call("set_gap", fact="airflow", note="the datasheet and the install guide state no direction"),
        {"do": "sources"},
        {"do": "submit"},
        fact("airflow"),
        {"do": "sources"}])
    assert unsourced == {"ok": False, "refused":
                         "set_fact: `document` is required: The document it was read from."}
    assert stated == {"ok": True, "result": {"fact": {
        "fact": "power", "value": "150 W maximum", "document": SHEET, "page": 3, "where": "Table 2, the Power row"}}}
    assert gap["result"] == {"gap": {"fact": "airflow", "note": "the datasheet and the install guide state no direction"}}
    assert held["facts"] == [stated["result"]["fact"]]
    assert held["gaps"] == [gap["result"]["gap"]]
    # the stage does not go to review while a fact is neither stated nor a gap
    assert short["passed"] is False and short["review"] is None
    missing = [f["message"] for f in short["failures"] if f["check"] == "facts-stated"]
    assert missing[0] == ("`part-numbers` is neither stated nor listed as a gap. State it with set_fact and its "
                          "document and page, or list it with set_gap.")
    assert len(missing) == 5 and not any("power" in m or "airflow" in m for m in missing)
    # a fact found later takes the gap away
    assert found["ok"] is True
    assert full["gaps"] == [] and [f["fact"] for f in full["facts"]] == ["power", "airflow"]


@needs_node
def test_a_device_the_library_already_holds_is_told_to_the_person_who_may_carry_on():
    # ADR 0002: the library wins over a proposal, so the person is told and chooses
    named, asked, held, *_, submitted, approved, stage = run([
        call("set_device", **SET_DEVICE), {"do": "asked"}, {"do": "sources"},
        *(fact(name) for name in FACTS), call("no_figure", reason="none"), {"do": "submit"},
        {"do": "verdict", "approved": True}, {"do": "stage"}],
        host={"known": {"ref": "example/sw-48"}})
    assert asked == [["known", DEVICE]]
    assert named["result"]["inLibrary"] == {"ref": "example/sw-48"}
    told = ("Example SW-48 is already in the library, as example/sw-48. The work can carry on, and the library's "
            "device is then used in place of this one.")
    assert named["result"]["say"] == told + " Tell the person now, before anything is drawn. They choose at this stage's review."
    # the page reads the same sentence, to tell the person itself; it is not a stop
    assert held["notices"] == [{"id": "in-library", "says": told}] and held["stops"] == []
    # the review opens with the notice in it, and an approval is the person's choice to carry on
    assert submitted["passed"] is True and submitted["failures"] == []
    assert submitted["review"]["notices"] == [{"id": "in-library", "says": told}]
    assert approved["approved"] is True and stage["id"] == "panel"


@needs_node
def test_a_modular_chassis_stops_the_work_and_a_fixed_device_does_not():
    modular, held, *_, stopped, fixed, clear, passed = run([
        call("set_device", **{**SET_DEVICE, "form": "modular"}), {"do": "sources"},
        *(fact(name) for name in FACTS), call("no_figure", reason="none"), {"do": "submit"},
        call("set_device", **SET_DEVICE), {"do": "sources"}, {"do": "submit"}],
        host={"known": None})
    told = "Example SW-48 is a modular chassis. Add a device builds fixed devices only for now."
    assert held["stops"] == [{"id": "modular", "says": told}] and held["notices"] == []
    assert modular["result"]["say"] == told + " Tell the person now, before anything is drawn, and do not go on."
    assert [f["check"] for f in stopped["failures"]] == ["fixed-device"]
    assert "say" not in fixed["result"] and clear["stops"] == []
    assert passed["passed"] is True and passed["review"]["stage"] == "sources"


@needs_node
def test_a_stage_is_not_submitted_before_the_device_is_named():
    (failed,) = run([{"do": "submit"}])
    by_check = {f["check"]: f["message"] for f in failed["failures"]}
    assert by_check["fixed-device"] == "The device is not named yet: call set_device."
    assert by_check["figure-settled"] == ("No figure is chosen for the front face. Choose one with choose_figure, "
                                          "or say there is none with no_figure.")


# A figure 5000 x 1000 px at 10 px to the millimetre: the 440 x 43.6 mm face
# is the box from (300, 200) to (4700, 636).
FIGURE = {"width": 5000, "height": 1000, "dpi": 600}
CHOOSE = {"document": SHEET, "page": 2, "figure": "Figure 1, front view", "view": "face-on"}
SCALE = {"fit": [{"a": {"x": 300, "y": 200}, "b": {"x": 4700, "y": 200}, "mm": 440}],
         "proof": {"a": {"x": 300, "y": 200}, "b": {"x": 300, "y": 636}, "mm": 43.6}}
FACE_ON = {"box": [300, 200, 4700, 636], "width": 440, "height": 43.6}
ALIGN = [call("choose_figure", **CHOOSE), call("underlay_set_scale", **SCALE),
         call("underlay_orthographic", **FACE_ON), call("underlay_set_origin", x=300, y=200)]


@needs_node
def test_the_agent_chooses_the_figure_and_aligns_it_with_tools_the_stage_owns_and_records():
    early, chosen, asked, unscaled, scaled, short, face_on, placed, measured, held, passed, record = run([
        call("underlay_measure", a={"x": 0, "y": 0}, b={"x": 10, "y": 0}),
        ALIGN[0], {"do": "asked"},
        call("underlay_measure", a={"x": 0, "y": 0}, b={"x": 10, "y": 0}),
        ALIGN[1], {"do": "submit"}, ALIGN[2], ALIGN[3],
        call("underlay_measure", a={"x": 300, "y": 200}, b={"x": 1300, "y": 200}),
        {"do": "sources"}, {"do": "submit"}, {"do": "record"}],
        host={"figure": FIGURE})
    assert early == {"ok": False, "refused":
                     "underlay_measure: no figure is chosen for the front face. Choose one with choose_figure first."}
    assert asked == [["figure", {"document": SHEET, "page": 2}]]
    assert chosen == {"ok": True, "result": {"figure": {**CHOOSE, **FIGURE}, "face": "front", "use": "unsettled"}}
    assert unscaled["ok"] is False and "no scale is set" in unscaled["refused"]
    assert scaled["result"]["ok"] is True and scaled["result"]["pxPerMm"] == 10
    # scaled and proved is not yet aligned: the face-on check and the corner are still owed
    lacks = [f["message"] for f in short["failures"] if f["check"] == "figure-settled"]
    assert lacks == ["The figure has not been checked to be face-on: call underlay_orthographic with the panel's "
                     "outline in the figure and the face's stated width and height."]
    assert face_on["result"]["verdict"] == "measure"
    assert placed["result"]["placement"] == {"x": -30, "y": -20, "width": 500, "height": 100, "mmPerPx": 0.1}
    assert measured == {"ok": True, "result": {"ok": True, "mm": 100, "dx": 100, "dy": 0}}
    assert held["figure"]["use"] == "measure" and held["unchecked"] is None
    assert held["figure"]["status"]["placement"] == placed["result"]["placement"]
    assert not [f for f in passed["failures"] if f["check"] == "figure-settled"]
    # every underlay call is in the action record, with what the page answered about the figure
    calls = [(a["tool"], a["ok"]) for a in record["actions"] if a["type"] == "call"]
    assert calls == [("underlay_measure", False), ("choose_figure", True), ("underlay_measure", False),
                     ("underlay_set_scale", True), ("underlay_orthographic", True), ("underlay_set_origin", True),
                     ("underlay_measure", True)]
    assert record["actions"][1]["host"] == {"figure": FIGURE}
    assert all(a["stage"] == "sources" for a in record["actions"])


@needs_node
def test_an_angled_figure_is_marked_for_counting_only_and_is_never_measured():
    angled, scale, status, held, *_, passed = run([
        call("choose_figure", **{**CHOOSE, "view": "angled"}), call("underlay_set_scale", **SCALE),
        call("underlay_status"), {"do": "sources"}, *STATED, {"do": "submit"}],
        host={"figure": FIGURE, "known": None})
    mark = ("Not checked against a drawing: the figure is angled, and it is seen from an angle, so it is used to "
            "count and order ports only and is never measured.")
    assert angled["result"]["use"] == "count" and angled["result"]["say"] == mark
    assert scale["ok"] is False and scale["refused"].startswith("underlay_set_scale: this figure cannot be scaled or measured")
    assert status["result"]["use"] == "count" and status["result"]["measurable"] is False
    assert held["unchecked"] == mark
    assert passed["passed"] is True          # the work goes on, with the face marked


@needs_node
def test_a_figure_the_face_on_check_fails_is_marked_for_counting_only():
    # the outline is 10% too tall for a 440 x 43.6 mm face, so the two axes disagree
    *_, verdict, measure, held = run([
        ALIGN[0], ALIGN[1], call("underlay_orthographic", **{**FACE_ON, "box": [300, 200, 4700, 680]}),
        call("underlay_measure", a={"x": 300, "y": 200}, b={"x": 1300, "y": 200}), {"do": "sources"}],
        host={"figure": FIGURE})
    assert verdict["result"]["verdict"] == "count"
    assert measure["ok"] is False and "can only be counted on" in measure["refused"]
    assert held["figure"]["use"] == "count"
    assert held["unchecked"].startswith("Not checked against a drawing: the figure failed the face-on check (not orthographic")


@needs_node
def test_with_no_face_on_figure_the_work_goes_on_and_the_face_is_marked_not_checked_against_a_drawing():
    *_, none, held, submitted = run([
        *STATED, call("no_figure", reason="the datasheet has only a three-quarter photograph"),
        {"do": "sources"}, {"do": "submit"}], host={"known": None})
    mark = "Not checked against a drawing: there is no face-on figure (the datasheet has only a three-quarter photograph)."
    assert none["result"] == {"figure": None, "face": "front", "unchecked": mark}
    assert held["figure"] is None and held["unchecked"] == mark
    assert submitted["passed"] is True and submitted["review"]["stage"] == "sources"


@needs_node
def test_the_agent_reads_a_page_through_the_host_and_the_record_keeps_no_page_text_or_picture():
    page = {"document": SHEET, "page": 3, "text": "Dimensions (W x H x D): 440 x 43.6 x 300 mm"}
    look = {"document": SHEET, "page": 2, "width": 5000, "height": 1000, "reduction": 4,
            "image": {"mediaType": "image/png", "data": "iVBORw0KGgo="}}
    listed, read, seen, asked, record = run([
        call("list_sources"), call("read_page", document=SHEET, page=3),
        call("look_at_page", document=SHEET, page=2, box=[0, 0, 5000, 1000]), {"do": "asked"}, {"do": "record"}],
        host={"list": [{"document": SHEET, "kind": "pdf", "pages": 4}], "text": page, "look": look})
    assert listed == {"ok": True, "result": [{"document": SHEET, "kind": "pdf", "pages": 4}]}
    assert read == {"ok": True, "result": page}
    assert seen == {"ok": True, "result": look}
    assert asked[1:] == [["text", {"document": SHEET, "page": 3}],
                         ["look", {"document": SHEET, "page": 2, "box": [0, 0, 5000, 1000]}]]
    kept = [a["result"] for a in record["actions"]]
    assert kept == [{"kept": False},
                    {"document": SHEET, "page": 3, "characters": 43, "kept": False},
                    {"document": SHEET, "page": 2, "width": 5000, "height": 1000, "reduction": 4, "kept": False}]
    assert "440 x 43.6" not in json.dumps(record) and "iVBOR" not in json.dumps(record)


@needs_node
def test_where_the_documents_are_not_held_the_reading_tools_say_so_and_the_stage_still_runs():
    # a checkout: the skill reads the documents itself, and names the library's answer by its own means
    read, device, *_, passed = run([
        call("read_page", document=SHEET, page=3), *STATED, call("no_figure", reason="none"), {"do": "submit"}],
        host={"known": None})
    assert read == {"ok": False, "refused":
                    "read_page: the documents are not held here. Read the page with your own tools."}
    assert device["ok"] is True and passed["passed"] is True


@needs_node
def test_once_the_sources_are_approved_the_alignment_is_protected_and_measuring_is_still_a_tool():
    *_, tools, measured, status, moved, renamed = run([
        *STATED, *ALIGN, {"do": "submit"}, {"do": "verdict", "approved": True},
        {"do": "tools"}, call("underlay_measure", a={"x": 300, "y": 200}, b={"x": 300, "y": 636}),
        call("underlay_status"), call("underlay_shift", dx=2), call("set_device", **SET_DEVICE)],
        host={"known": None, "figure": FIGURE})
    assert [t["name"] for t in tools] == ["set_panel", "underlay_measure", "underlay_status"]
    assert measured["result"]["mm"] == 43.6
    assert status["result"]["use"] == "measure"
    assert moved == {"ok": False, "refused":
                     "underlay_shift belongs to the sources stage, which is approved and protected, so it cannot be changed."}
    assert renamed["ok"] is False and "approved and protected" in renamed["refused"]


@needs_node
def test_the_open_stage_gives_its_tools_and_a_call_writes_the_panel_into_the_proposal():
    stage, tools, before, made, files = panel_run([
        {"do": "stage"}, {"do": "tools"}, {"do": "files"}, call(), {"do": "files"}])
    panel = definitions()["stages"][1]
    assert stage["id"] == "panel" and stage["state"] == "open"
    assert stage["instructions"] == panel["instructions"]
    assert tools == panel["tools"]
    assert before == []
    assert made == {"ok": True, "result": {
        "chassis": {"width": 440, "height": 43.6, "depth": 300, "ru": 1, "mount": "rack"},
        "front": {"w": 440, "h": 43.6}}}
    assert [(f["box"], f["path"]) for f in files] == [("device", "example/sw-48/device.yaml")]
    import yaml
    dev = yaml.safe_load(files[0]["text"])
    # the airflow the sources stage read is the chassis's own word (#1998)
    assert dev["chassis"] == {"width": 440, "height": 43.6, "depth": 300, "ru": 1, "airflow": "front-to-back"}
    assert dev["views"] == {"front": {"size": {"w": 440, "h": 43.6}}}
    assert (dev["name"], dev["manufacturer"], dev["model"], dev["maturity"]) == ("sw-48", "Example", "SW-48", "draft")
    assert dev["provenance"]["chassis"] == {"confidence": "datasheet", "note": PANEL["source"]}


@needs_node
def test_a_tool_is_refused_with_a_sentence_when_it_is_unknown_or_its_arguments_are_wrong():
    unknown, negative, missing, extra, inherited, files = panel_run([
        call("add_cutout", x=1), call(**{**PANEL, "width": -5}),
        call(width=440, height=43.6, depth=300), call(**{**PANEL, "colour": "red"}),
        call("constructor", x=1), {"do": "files"}])
    assert inherited["ok"] is False and inherited["refused"].startswith("There is no tool named constructor")
    assert unknown == {"ok": False, "refused":
                       "There is no tool named add_cutout. The open stage is the panel stage; its tools are: set_panel, underlay_measure, underlay_status."}
    assert negative == {"ok": False, "refused": "set_panel: `width` must be more than 0, got -5."}
    assert missing["ok"] is False and missing["refused"].startswith("set_panel: `source` is required")
    assert extra["ok"] is False and "there is no `colour`" in extra["refused"]
    assert files == []          # a refused call changes nothing


@needs_node
def test_a_review_opens_when_the_checks_pass_and_an_approval_closes_and_protects_the_stage():
    _, submitted, review, tools, waiting, approved, stage, late, files = panel_run([
        call(), {"do": "submit"}, {"do": "review"}, {"do": "tools"}, call(**{**PANEL, "width": 441}),
        {"do": "verdict", "approved": True}, {"do": "stage"}, call(**{**PANEL, "width": 442}), {"do": "files"}],
        lint=[CLEAN])
    shows = definitions()["stages"][1]["review"]["shows"]
    assert submitted == {"ok": True, "passed": True, "failures": [],
                         "review": {"stage": "panel", "face": "front", "passed": True, "failures": [], "shows": shows, "attempts": 0}}
    assert review == submitted["review"]
    assert tools == []
    assert waiting == {"ok": False, "refused":
                       "The panel stage is waiting for its stage review. Wait for the verdict before changing it."}
    assert approved == {"ok": True, "approved": True, "next": "ears"}
    assert stage["id"] == "ears"
    assert late == {"ok": False, "refused":
                    "set_panel belongs to the panel stage, which is approved and protected, so it cannot be changed."}
    assert "width: 440\n" in files[0]["text"]       # neither refused call moved the panel


@pytest.mark.heavy
@needs_node
def test_a_review_does_not_open_while_a_check_fails_and_the_failures_say_which_rule():
    # the library's own lint, on this checkout: a rack device with no `ru` is L125
    _, failed, review, verdict, stage, _, passed = panel_run([
        call(**NO_RU), {"do": "submit"}, {"do": "review"}, {"do": "verdict", "approved": True}, {"do": "stage"},
        call(), {"do": "submit"}])
    assert failed["ok"] is True and failed["passed"] is False
    assert failed["review"] is None and failed["attemptsLeft"] == 2
    assert [(f["check"], f["rule"]) for f in failed["failures"]] == [("panel-lint", "L125")]
    assert "a rack device states `ru`" in failed["failures"][0]["message"]
    assert review is None
    assert verdict == {"ok": False, "refused": "No stage review is open, so there is nothing to give a verdict on."}
    assert stage["state"] == "open" and stage["attempts"] == 1
    assert passed["passed"] is True and passed["review"]["stage"] == "panel"


@needs_node
def test_submitting_before_anything_is_built_fails_and_names_the_tools():
    (failed,) = panel_run([{"do": "submit"}])
    assert failed["passed"] is False and failed["review"] is None
    assert failed["failures"][0]["message"] == (
        "Nothing has been built in the panel stage yet. Its tools are: set_panel, underlay_measure, underlay_status.")


@needs_node
def test_after_the_attempt_limit_the_review_opens_with_the_failures_listed_and_cannot_be_approved():
    _, one, two, three, review, approve, notes, stage = panel_run([
        call(**NO_RU), {"do": "submit"}, {"do": "submit"}, {"do": "submit"}, {"do": "review"},
        {"do": "verdict", "approved": True}, {"do": "verdict", "notes": "it is a 1U switch"}, {"do": "stage"}],
        lint=[L125, L125, L125])
    assert (one["attemptsLeft"], two["attemptsLeft"]) == (2, 1)
    assert one["review"] is None and two["review"] is None
    assert three["passed"] is False and "attemptsLeft" not in three
    assert review == three["review"]
    assert review["passed"] is False and review["attempts"] == 3
    assert [f["rule"] for f in review["failures"]] == ["L125"]
    assert approve == {"ok": False, "refused":
                       "The panel stage cannot be approved while its checks fail. Say what to change instead."}
    assert notes == {"ok": True, "approved": False, "notes": "it is a 1U switch", "stage": "panel"}
    assert stage["state"] == "open" and stage["attempts"] == 0


@needs_node
def test_a_verdict_with_notes_keeps_the_stage_open_for_another_call():
    _, _, noted, tools, moved, again, approved = panel_run([
        call(), {"do": "submit"}, {"do": "verdict", "notes": "about 2 mm too wide"}, {"do": "tools"},
        call(**{**PANEL, "width": 438}), {"do": "submit"}, {"do": "verdict", "approved": True}],
        lint=[CLEAN, CLEAN])
    assert noted["ok"] is True and noted["approved"] is False
    assert [t["name"] for t in tools] == ["set_panel", "underlay_measure", "underlay_status"]
    assert moved["result"]["front"] == {"w": 438, "h": 43.6}
    assert again["passed"] is True and approved["approved"] is True


@needs_node
def test_the_action_record_lists_calls_and_verdicts_and_replaying_it_gives_the_same_proposal():
    steps = [call(**NO_RU), call("add_cutout", x=1), {"do": "submit"}, call(), {"do": "submit"},
             {"do": "verdict", "notes": "about 2 mm too wide"}, call(**{**PANEL, "width": 438}),
             {"do": "submit"}, {"do": "verdict", "approved": True}]
    # three checks are scripted, so the replay is shown to ask lint nothing
    *_, files, record, replayed = panel_run(steps + [{"do": "files"}, {"do": "record"}, {"do": "replay"}],
                                      lint=[L125, CLEAN, CLEAN])
    assert record["format"] == 3
    assert record["device"] == {**DEVICE, "profile": "networking"}
    before = record["actions"][:len(SOURCES)]
    assert {a["stage"] for a in before} == {"sources"} and before[-1]["type"] == "verdict"
    actions = record["actions"][len(SOURCES):]
    assert [(a["stage"], a["type"]) for a in actions] == [
        ("panel", "call"), ("panel", "call"), ("panel", "submit"), ("panel", "call"), ("panel", "submit"),
        ("panel", "verdict"), ("panel", "call"), ("panel", "submit"), ("panel", "verdict")]
    first, refused, failed = actions[:3]
    assert (first["tool"], first["args"], first["ok"]) == ("set_panel", NO_RU, True)
    assert refused["ok"] is False and refused["refused"].startswith("There is no tool named add_cutout")
    assert failed["passed"] is False and failed["review"] is False and failed["failures"][0]["rule"] == "L125"
    assert actions[5] == {"stage": "panel", "type": "verdict", "approved": False, "notes": "about 2 mm too wide"}
    assert record["actions"][-1] == {"stage": "panel", "type": "verdict", "approved": True}
    # the proposal the replay builds is the one the session built, and it is a real one
    assert "width: 438\n" in files[0]["text"]
    assert replayed["files"] == files and replayed["record"] == record and replayed["stage"]["id"] == "ears"


@needs_node
def test_a_record_whose_call_no_longer_answers_as_recorded_does_not_replay():
    _, record = panel_run([call(), {"do": "record"}], lint=[])
    assert record["actions"][-1]["tool"] == "set_panel"
    record["actions"][-1]["result"]["front"]["w"] = 999
    p = subprocess.run(["node", str(SCRIPT)], capture_output=True, text=True, cwd=ROOT, timeout=300,
                       input=json.dumps({"stages": definitions(), "cases": {"case": {
                           "steps": [{"do": "replay", "record": record}]}}}))
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    (step,) = out["results"]["case"]["steps"]
    assert "action 12 of 12 does not replay: set_panel now answers" in step["threw"]


@needs_node
def test_a_definition_that_names_a_tool_the_kit_does_not_have_is_refused():
    doc = definitions()
    doc["stages"][1]["tools"][0]["name"] = "set_bezel"
    p = subprocess.run(["node", str(SCRIPT)], capture_output=True, text=True, cwd=ROOT, timeout=300,
                       input=json.dumps({"stages": doc, "cases": {"case": {"steps": []}}}))
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    assert "stage panel names the tool set_bezel, which this kit does not have" in out["results"]["case"]["error"]


@needs_node
def test_a_record_replays_the_device_the_facts_and_the_alignment_and_asks_the_host_nothing():
    steps = [call("read_page", document=SHEET, page=3), *STATED, *ALIGN, {"do": "submit"},
             {"do": "verdict", "approved": True}, call(), {"do": "sources"}, {"do": "files"}, {"do": "record"}]
    *_, held, files, record = run(steps, lint=[], host={
        "known": None, "figure": FIGURE, "text": {"document": SHEET, "page": 3, "text": "440 mm"}})
    # the driver replays with no host at all, so what the page once answered comes from the record
    (replayed,) = run([{"do": "replay", "record": record}])
    assert replayed["record"] == record and replayed["files"] == files
    assert replayed["stage"]["id"] == "panel"
    assert held["figure"]["use"] == "measure" and held["figure"]["status"]["pxPerMm"] == 10
    assert 'manufacturer: "Example"' in files[0]["text"] and "name: sw-48\n" in files[0]["text"]
    # a record from before the device was named by a tool says so
    old = {"format": 1, "device": DEVICE, "actions": []}
    p = subprocess.run(["node", str(SCRIPT)], capture_output=True, text=True, cwd=ROOT, timeout=300,
                       input=json.dumps({"stages": definitions(), "cases": {"case": {
                           "steps": [{"do": "replay", "record": old}]}}}))
    (step,) = json.loads(p.stdout.strip().splitlines()[-1])["results"]["case"]["steps"]
    assert "not an action record of format 3 (it is format 1" in step["threw"]


@needs_node
def test_a_record_in_an_earlier_format_is_refused_in_words_and_never_replays_into_another_proposal():
    # the record's shape changed while the stages were built: a call made then answers differently now, and since
    # #1998 the same calls write the facts into the file. So a record says its format, and an old one is refused.
    *_, record = run([*STATED, {"do": "record"}], host={"known": None})
    assert record["format"] == 3
    p = subprocess.run(["node", str(SCRIPT)], capture_output=True, text=True, cwd=ROOT, timeout=300,
                       input=json.dumps({"stages": definitions(), "cases": {"case": {"steps": [
                           {"do": "replay", "record": {**record, "format": 2}},
                           {"do": "replay", "record": {**record, "format": 4}},
                           {"do": "replay", "record": {"actions": []}}]}}}))
    old, new, none = json.loads(p.stdout.strip().splitlines()[-1])["results"]["case"]["steps"]
    assert (
        "replayRecord: not an action record of format 3 (it is format 2, which an earlier version of the staged build "
        "wrote: replayed now it would not rebuild the same proposal, so it is not replayed. Build the device again, "
        "or replay it with the version that made it)") in old["threw"]
    assert (
        "replayRecord: not an action record of format 3 (it is format 4, which a later version of the staged build "
        "wrote: update this one to replay it)") in new["threw"]
    assert "replayRecord: not an action record of format 3\n" in none["threw"]


# ---- what the documents said reaches the device file (#1998) ----------------------
# The facts, the gaps and where each was read are held by the sources stage. A
# clean proposal carries them in device.yaml, wherever the device format has a
# place for them, so a maintainer who takes the zip is handed the file and not
# a record to copy out of.

GUIDE_DOC = "sw-48-install-guide.pdf"


@pytest.mark.heavy
@needs_node
def test_the_facts_the_gaps_and_where_each_was_read_are_written_into_the_device_file():
    steps = [call("set_device", **SET_DEVICE),
             *(fact(name) for name in FACTS if name != "airflow"),
             fact("weight", "6.2 kg (13.7 lb)", page=4, where="Table 3, the Weight row"),
             call("set_gap", fact="airflow", note="The datasheet and the install guide state no direction."),
             call("cite_document", document=SHEET, kind="datasheet", title="SW-48 Series Data Sheet",
                  link="https://example.com/sw-48-datasheet.pdf"),
             call("cite_document", document=GUIDE_DOC, title="SW-48 Hardware Installation Guide"),
             call("no_figure", reason="the datasheet has only a three-quarter photograph"),
             {"do": "submit"}, {"do": "verdict", "approved": True}, call(), {"do": "submit"}, {"do": "files"}, {"do": "lint"}]
    *_, cited, guide, _, _, _, _, submitted, files, lint = run(steps, host={"known": None})
    # nothing the facts added is an error to the library's lint, of any rule: a clean proposal has to carry them
    assert [(x["rule"], x["message"]) for x in lint["problems"] if x["severity"] == "error"] == []
    assert cited == {"ok": True, "result": {"document": SHEET, "kind": "datasheet", "title": "SW-48 Series Data Sheet",
                                            "link": "https://example.com/sw-48-datasheet.pdf"}}
    assert guide["result"] == {"document": GUIDE_DOC, "kind": "guide", "title": "SW-48 Hardware Installation Guide"}
    # the library's own lint reads the file with the facts in it, and the panel still goes to review
    assert submitted["passed"] is True, submitted["failures"]
    import yaml
    device = yaml.safe_load(files[0]["text"])
    # each part number is a key, as the format keeps them, and says where it was read
    assert device["part-numbers"] == {"SW-48-AC": f"{SHEET}, page 3", "SW-48-DC": f"{SHEET}, page 3"}
    assert device["datasheet"] == {"title": "SW-48 Series Data Sheet", "url": "https://example.com/sw-48-datasheet.pdf"}
    assert device["references"] == [{"title": "SW-48 Hardware Installation Guide"}]
    # a weight in kilograms is the chassis's own figure; the power is kept as the document states it
    assert device["chassis"]["weight-kg"] == 6.2
    assert device["attrs"] == {"power": {"power-note": "150 W maximum"}}
    # every fact as stated, with its document and page, is the provenance of the facts
    assert device["provenance"]["facts"] == {"confidence": "datasheet", "note": (
        f"Part numbers: SW-48-AC, SW-48-DC ({SHEET}, page 3). Width: 440 mm ({SHEET}, page 3). "
        f"Height: 43.6 mm ({SHEET}, page 3). Depth: 300 mm ({SHEET}, page 3). Rack units: 1 ({SHEET}, page 3). "
        f"Power: 150 W maximum ({SHEET}, page 3). Weight: 6.2 kg (13.7 lb) ({SHEET}, page 4, Table 3, the Weight row).")}
    # a fact no document states is a gap of the device, never a guess
    assert device["gaps"] == [{"what": "airflow", "reason": "vendor-silent",
                               "note": "The datasheet and the install guide state no direction.",
                               "wanted": "A document that states the airflow."}]
    # and a face built with no figure says so in the file a maintainer reads
    assert device["provenance"]["front-face"] == {"note": (
        "Not checked against a drawing: there is no face-on figure (the datasheet has only a three-quarter photograph).")}


@needs_node
def test_every_document_the_build_cites_is_listed_by_its_title_and_a_made_up_link_is_refused():
    bad, _, _, _, held = run([
        call("cite_document", document=SHEET, title="SW-48 Series Data Sheet", link="the vendor's site"),
        call("set_device", **SET_DEVICE), fact("power", page=3),
        call("cite_document", document=GUIDE_DOC, title="SW-48 Hardware Installation Guide", kind="guide",
             link="https://example.com/guide.pdf"),
        {"do": "sources"}], host={"known": None})
    assert bad == {"ok": False, "refused":
                   "cite_document: `link` is the web address the document was obtained from, got \"the vendor's site\". "
                   "Leave it out when the person gave none."}
    # a document nobody gave a title is cited by the name the person's file has
    assert held["documents"] == [
        {"document": SHEET, "kind": "guide", "title": SHEET},
        {"document": GUIDE_DOC, "kind": "guide", "title": "SW-48 Hardware Installation Guide",
         "link": "https://example.com/guide.pdf"}]


# ---- the ears and the kits (#1994) ----------------------------------------------

# the panel stage, from its first call to its approval; one check of scripted lint
PANELLED = SOURCES + [call(), {"do": "submit"}, {"do": "verdict", "approved": True}]
POSITIONS = [{"name": "flush", "at": 0, "default": True},
             {"name": "mid", "label": "mid-mount", "racks": ["2-post"]}]
EARS = {"ears": "separate", "positions": POSITIONS, "h": 40, "y": 1.8,
        "source": "install guide page 12, Figure 4: the brackets as shipped"}
KIT = {"ref": "cisco/nxk-acc-kit-1ru@1", "supply": "optional"}


def ears_run(steps, **more):
    """The same, in the ears stage: the sources and the panel are approved first."""
    more.setdefault("host", {"known": None})
    return run(PANELLED + steps, **more)[len(PANELLED):]


@needs_node
def test_the_ears_stage_states_built_in_or_separate_ears_with_their_positions_and_lists_the_kits():
    stage, unstated, built_in, ears, kit, twice, files, passed = ears_run([
        {"do": "stage"}, {"do": "submit"},
        call("set_ears", ears="built-in", source="the photograph on page 1"),
        call("set_ears", **EARS), call("add_kit", **KIT), call("add_kit", **KIT),
        {"do": "files"}, {"do": "submit"}], lint=[CLEAN, CLEAN, CLEAN])
    assert stage["id"] == "ears" and stage["title"] == "The ears and the kits"
    assert unstated["passed"] is False and unstated["review"] is None
    assert [(f["check"], f["message"]) for f in unstated["failures"]] == [
        ("ears-stated", "Whether the ears are built into the face or separate is not stated: call set_ears.")]
    # ears built into the face are the ends of a plate as wide as the rack
    assert built_in == {"ok": False, "refused":
                        "set_ears: ears built into the face are the ends of a plate 480 mm wide or more, and this "
                        "chassis is 440 mm wide. Say `separate` for ears that are not part of the face."}
    assert ears == {"ok": True, "result": {"ears": "separate", "span": {"h": 40, "y": 1.8}, "positions": POSITIONS}}
    assert kit == {"ok": True, "result": {"kits": [KIT]}}
    assert twice == {"ok": False, "refused":
                     "add_kit: cisco/nxk-acc-kit-1ru@1 is listed already. A kit is listed once."}
    import yaml
    dev = yaml.safe_load(files[0]["text"])
    assert dev["chassis"]["ears"] == {"h": 40, "y": 1.8, "positions": POSITIONS}
    assert dev["chassis"]["kits"] == [KIT]
    assert dev["provenance"]["ears"] == {"note": "Separate ears. " + EARS["source"]}
    assert dev["chassis"]["width"] == 440 and dev["views"] == {"front": {"size": {"w": 440, "h": 43.6}}}
    assert passed["passed"] is True and passed["review"]["stage"] == "ears"


# ---- the cutouts (#1994) --------------------------------------------------------

EARED = PANELLED + [call("set_ears", **EARS), {"do": "submit"}, {"do": "verdict", "approved": True}]
CUT = {"id": "sys", "x": 9.5, "y": 31.5, "w": 3, "h": 3, "shape": "circle"}
ROW = {"prefix": "p", "count": 3, "x": 46, "y": 12, "w": 14.25, "h": 10.4, "pitch": 14.25}


def cutouts_run(steps, lint=None, **more):
    """The same, in the cutouts stage. `lint` scripts the checks of this stage
    only: the two stages before it are given a clean one each."""
    more.setdefault("host", {"known": None})
    return run(EARED + steps, lint=None if lint is None else [CLEAN, CLEAN, *lint], **more)[len(EARED):]


@needs_node
def test_each_cutout_is_added_by_a_tool_alone_or_as_a_row_on_a_pitch_and_can_be_moved_and_removed():
    stage, one, row, again, moved, lost, gone, files = cutouts_run([
        {"do": "stage"}, call("set_cutout", **CUT), call("add_cutout_row", **ROW),
        call("set_cutout", **{**CUT, "y": 30}), call("move_cutouts", ids=["p1", "p2", "p3"], dx=2),
        call("move_cutouts", ids=["p9"], dx=1), call("remove_cutouts", ids=["p3"]), {"do": "files"}], lint=[])
    assert stage["id"] == "cutouts"
    assert [t["name"] for t in stage["tools"]] == [
        "set_cutout", "add_cutout_row", "move_cutouts", "remove_cutouts", "no_cutouts", "underlay_measure",
        "underlay_status"]
    # every answer says where the opening is, in the face's millimetres, for the page to outline
    assert one == {"ok": True, "result": {
        "cutout": {"id": "sys", "at": [9.5, 31.5], "size": [3, 3], "shape": "circle"},
        "face": "front", "box": {"x": 9.5, "y": 31.5, "w": 3, "h": 3}, "count": 1}}
    assert row == {"ok": True, "result": {
        "ids": ["p1", "p2", "p3"], "face": "front", "box": {"x": 46, "y": 12, "w": 42.75, "h": 10.4}, "count": 4}}
    assert again["result"]["cutout"]["at"] == [9.5, 30] and again["result"]["count"] == 4     # the same id is replaced
    assert moved == {"ok": True, "result": {
        "ids": ["p1", "p2", "p3"], "face": "front", "box": {"x": 48, "y": 12, "w": 42.75, "h": 10.4}, "count": 4}}
    assert lost == {"ok": False, "refused": "move_cutouts: there is no cutout p9. The cutouts are: sys, p1, p2, p3."}
    assert gone["result"] == {"ids": ["p3"], "face": "front", "count": 3}
    import yaml
    dev = yaml.safe_load(files[0]["text"])
    assert dev["views"]["front"] == {"size": {"w": 440, "h": 43.6}, "panel": {"cutouts": [
        {"id": "sys", "at": [9.5, 30], "size": [3, 3], "shape": "circle"},
        {"id": "p1", "at": [48, 12], "size": [14.25, 10.4], "shape": "rect"},
        {"id": "p2", "at": [62.25, 12], "size": [14.25, 10.4], "shape": "rect"}]}}
    assert dev["chassis"]["ears"]["positions"] == POSITIONS          # the stages before it are still in the file


def problem(rule, severity, message):
    return {"box": "device", "path": "example/sw-48/device.yaml", "line": None, "severity": severity, "rule": rule,
            "meaning": "", "hint": "", "message": message}


@needs_node
def test_the_cutouts_go_to_review_only_when_none_overlap_and_all_lie_on_the_face():
    empty = problem("L39", "warning", "front: cutout p1 has nothing in it.")       # the components stage fills it
    overlap = problem("L39", "error", "front: cutouts p1 and p2 overlap by 2.00 x 10.40 mm.")
    off = problem("L150", "error", "front: cutout p3 lies outside the face in height")
    _, both, unfilled = cutouts_run([call("add_cutout_row", **ROW), {"do": "submit"}, {"do": "submit"}],
                                    lint=[[empty, overlap, off], [empty]])
    assert both["passed"] is False and both["review"] is None
    assert [(f["check"], f["rule"], f["severity"]) for f in both["failures"]] == [
        ("cutouts-apart", "L39", "error"), ("cutouts-on-face", "L150", "error")]
    # an opening nothing fills yet is what this stage makes, so that warning does not hold it back
    assert unfilled["passed"] is True and unfilled["review"]["stage"] == "cutouts"
    assert [s["id"] for s in unfilled["review"]["shows"]] == ["cutouts-over-underlay", "cutouts-count"]


@needs_node
def test_a_face_with_no_opening_is_not_approved_by_default_it_has_to_be_said_with_the_reason():
    # the stage used to pass with nothing built: a face left empty by mistake went to review as done (#1995)
    empty, said, files, stated, cut = cutouts_run([
        {"do": "submit"}, call("no_cutouts", reason="the front is a blank bezel; every port is on the rear, page 4"),
        {"do": "files"}, {"do": "submit"}, {"do": "verdict", "notes": "there is a console port on the front"},
        ], lint=[CLEAN, CLEAN])
    assert empty["passed"] is False and empty["review"] is None
    assert [(f["check"], f["message"]) for f in empty["failures"]] == [
        ("cutouts-stated", "The front face has no opening yet. Add each one with set_cutout or add_cutout_row, or, "
                           "for a face with no opening in its metal, say so with no_cutouts and the reason.")]
    assert said == {"ok": True, "result": {"cutouts": "none", "face": "front",
                                           "reason": "the front is a blank bezel; every port is on the rear, page 4", "count": 0}}
    import yaml
    dev = yaml.safe_load(files[0]["text"])
    assert dev["provenance"]["cutouts"] == {
        "note": "No opening in the front face. the front is a blank bezel; every port is on the rear, page 4"}
    assert "panel" not in dev["views"]["front"]
    assert stated["passed"] is True and stated["review"]["stage"] == "cutouts"
    assert cut["approved"] is False


@needs_node
def test_saying_a_face_has_no_opening_is_refused_while_it_has_one_and_an_opening_takes_the_statement_back():
    said, cut, files, refused = cutouts_run([
        call("no_cutouts", reason="a blank bezel"), call("set_cutout", **CUT), {"do": "files"},
        call("no_cutouts", reason="a blank bezel")], lint=[])
    assert said["ok"] is True and cut["result"]["count"] == 1
    assert "provenance:\n  chassis:" in files[0]["text"] and "cutouts:\n    note" not in files[0]["text"]
    assert refused == {"ok": False, "refused":
                       "no_cutouts: the front face has 1 opening: sys. Remove them with remove_cutouts first, if the face has none."}


@pytest.mark.heavy
@needs_node
def test_the_librarys_own_lint_finds_an_overlap_an_opening_off_the_face_and_a_kit_the_library_lacks():
    # no lint is scripted: every check here is the library's lint on this checkout
    steps = [*PANELLED, call("set_ears", **EARS), call("add_kit", ref="acme/rack-kit@1", supply="in-box"), {"do": "submit"},
             call("remove_kit", ref="acme/rack-kit@1"), call("add_kit", **KIT), {"do": "submit"},
             {"do": "verdict", "approved": True},
             call("add_cutout_row", **{**ROW, "pitch": 12.25}), call("set_cutout", **{**CUT, "x": 438.5}), {"do": "submit"},
             call("add_cutout_row", **ROW), call("set_cutout", **CUT), {"do": "submit"}]
    out = run(steps, host={"known": None})
    no_kit, listed, overlapped, clean = out[len(PANELLED) + 2], out[len(PANELLED) + 5], out[-4], out[-1]
    assert [(f["check"], f["rule"]) for f in no_kit["failures"]] == [("ears-lint", "L161")]
    assert "acme/rack-kit@1, which is not in the library" in no_kit["failures"][0]["message"]
    assert listed["passed"] is True and listed["review"]["stage"] == "ears"
    found = sorted((f["check"], f["rule"]) for f in overlapped["failures"])
    assert found[:2] == [("cutouts-apart", "L39"), ("cutouts-apart", "L39")], overlapped["failures"]
    assert set(found[2:]) == {("cutouts-on-face", "L150")}
    assert any("cutout sys" in f["message"] for f in overlapped["failures"] if f["rule"] == "L150")
    assert "cutouts p1 and p2 overlap by 2.00 x 10.40 mm" in " ".join(f["message"] for f in overlapped["failures"])
    assert clean["passed"] is True and clean["failures"] == []


# ---- the silkscreen (#1995) ------------------------------------------------------

CUT_OUT = EARED + [call("add_cutout_row", **ROW), call("set_cutout", **CUT), {"do": "submit"},
                   {"do": "verdict", "approved": True}]
LEGEND = {"id": "sys-label", "text": "SYS", "x": 11, "y": 29.5, "for": "sys", "size": 2, "anchor": "middle"}
NUMBERS = {"prefix": "n", "owner": "p", "count": 3, "x": 53.1, "y": 26, "pitch": 14.25, "size": 2}
LEADER = {"id": "leader", "path": "M 60 27 H 75", "x": 60, "y": 27, "for": ["p1", "p2"], "width": 0.2}


def silk_run(steps, lint=None, **more):
    """The same, in the silkscreen stage, over a face with the openings p1 to
    p3 and sys. `lint` scripts the checks of this stage only."""
    more.setdefault("host", {"known": None})
    return run(CUT_OUT + steps, lint=None if lint is None else [CLEAN, CLEAN, CLEAN, *lint], **more)[len(CUT_OUT):]


@needs_node
def test_each_legend_and_mark_is_printed_by_a_tool_alone_or_as_a_row_and_can_be_moved_and_removed():
    stage, one, row, mark, again, moved, lost, gone, files = silk_run([
        {"do": "stage"}, call("set_legend", **LEGEND), call("add_legend_row", **NUMBERS), call("set_mark", **LEADER),
        call("set_legend", **{**LEGEND, "text": "SYST"}), call("move_legends", ids=["n1", "n2", "n3"], dy=0.5),
        call("move_legends", ids=["n9"], dx=1), call("remove_legends", ids=["leader", "n3"]), {"do": "files"}], lint=[])
    assert stage["id"] == "silkscreen" and stage["title"] == "The silkscreen"
    assert one["ok"] is True and one["result"]["face"] == "front" and one["result"]["count"] == 1
    assert one["result"]["legend"] == {"id": "sys-label", "at": [11, 29.5], "text": "SYS", "font-size": 2,
                                       "anchor": "middle", "for": "sys"}
    # where the ink lies, in the face's millimetres, for the page to outline: three letters of 2 mm type
    # centred on x = 11, capitals 0.72 em above the baseline and 0.1 em below, as lint measures a mark
    assert one["result"]["box"] == {"x": 9.2, "y": 28.06, "w": 3.6, "h": 1.64}
    assert row["result"]["ids"] == ["n1", "n2", "n3"] and row["result"]["count"] == 4
    assert mark["result"]["mark"] == {"id": "leader", "at": [60, 27], "path": "M 60 27 H 75", "stroke-width": 0.2,
                                      "for": ["p1", "p2"]}
    assert again["result"]["legend"]["text"] == "SYST" and again["result"]["count"] == 5     # the same id is replaced
    assert moved["result"]["ids"] == ["n1", "n2", "n3"]
    assert lost == {"ok": False, "refused":
                    "move_legends: there is no legend or mark n9. The printing is: sys-label, n1, n2, n3, leader."}
    assert gone["result"] == {"ids": ["n3", "leader"], "face": "front", "count": 3}
    import yaml
    dev = yaml.safe_load(files[0]["text"])
    assert dev["views"]["front"]["silkscreen"] == [
        {"id": "sys-label", "at": [11, 29.5], "text": "SYST", "font-size": 2, "anchor": "middle", "for": "sys"},
        # a number is centred on its anchor point, which is what the renderer does with no `anchor`
        {"id": "n1", "at": [53.1, 26.5], "text": "1", "font-size": 2, "for": "p1"},
        {"id": "n2", "at": [67.35, 26.5], "text": "2", "font-size": 2, "for": "p2"}]
    assert len(dev["views"]["front"]["panel"]["cutouts"]) == 4          # the stages before it are still in the file
    # the face is written in manufacturing order: the metal, then the printing
    assert list(dev["views"]["front"]) == ["size", "panel", "silkscreen"]


@needs_node
def test_the_silkscreen_goes_to_review_only_when_every_mark_has_an_opening_to_belong_to_and_none_is_on_a_hole():
    on_hole = problem("L39", "error", "front: silkscreen '1' is printed inside cutout p1. There is no metal there to print on")
    # nothing is placed yet, so lint cannot find the part a legend is for; the components stage asks that
    unplaced = problem("L14", "error", "front: silkscreen 'SYS' is for 'sys', which is not a placement or bay in this view")
    empty = problem("L39", "warning", "front: cutout p1 has nothing in it.")
    orphan, fixed, held, passed = silk_run([
        call("set_legend", **{**LEGEND, "for": ["sys", "alarm"]}), {"do": "submit"},
        call("set_legend", **LEGEND), {"do": "submit"}, {"do": "submit"}],
        lint=[[unplaced, empty], [on_hole, unplaced, empty], [unplaced, empty]])[1:]
    assert orphan["passed"] is False and orphan["review"] is None
    assert [(f["check"], f["message"]) for f in orphan["failures"]] == [
        ("silkscreen-owned", "Legend sys-label is for alarm, and the front face has no opening of that name. "
                             "Its openings are: p1, p2, p3, sys.")]
    assert fixed["ok"] is True
    assert [(f["check"], f["rule"], f["severity"]) for f in held["failures"]] == [("silkscreen-on-metal", "L39", "error")]
    assert passed["passed"] is True and passed["review"]["stage"] == "silkscreen"
    assert [s["id"] for s in passed["review"]["shows"]] == ["legends-over-underlay", "legends-list"]


@pytest.mark.heavy
@needs_node
def test_the_librarys_own_lint_finds_a_legend_printed_on_an_opening_and_passes_one_beside_it():
    # no lint is scripted: every check here is the library's lint on this checkout
    _, on_hole, moved, clean, noted, _, chassis = run([
        *CUT_OUT, call("set_legend", id="n1", text="1", x=53.1, y=20, **{"for": "p1"}), {"do": "submit"},
        call("move_legends", ids=["n1"], dy=6), {"do": "submit"}, {"do": "verdict", "notes": "the model name is missing"},
        call("set_legend", id="model", text="SW-48", x=420, y=8, **{"for": "chassis"}), {"do": "submit"}],
        host={"known": None})[len(CUT_OUT):]
    assert [(f["check"], f["rule"]) for f in on_hole["failures"]] == [("silkscreen-on-metal", "L39")]
    assert "silkscreen '1' is printed inside cutout p1" in on_hole["failures"][0]["message"]
    assert moved["result"]["ids"] == ["n1"]
    # beside its port the legend passes, though nothing is placed there yet for lint to find
    assert clean["passed"] is True and clean["failures"] == [] and noted["approved"] is False
    assert chassis["passed"] is True and chassis["failures"] == []


# ---- the components (#1995) -------------------------------------------------------

SILKED = CUT_OUT + [call("set_legend", **LEGEND), {"do": "submit"}, {"do": "verdict", "approved": True}]
PARTS_LIST = """vendor: Example
model: SW-48
- port: sfp | count: 3 | rows: 1 | form: single | face: front
- port: osfp-xd | count: 1 | rows: 1 | form: single | face: front
"""
CANDIDATE = "example/osfp-xd@1"
CANDIDATE_AT = ROOT / "spec" / "tests" / "fixtures" / "proposal-shared-candidate" / "components" / "example" / "osfp-xd" / "v1"
SFP_SIZE = {"size": {"w": 13.75, "h": 9.4}}
GROUP = {"id": "sfp", "term": "Port", "role": "traffic", "attrs": {"media": "sfp-plus", "speed": "10g"}}


@pytest.fixture(scope="module")
def parts_answer():
    """What the parts check answers the list, from the kit's own check over the
    parts fixture library: the host of a staged build hands this back."""
    import test_parts_check_js
    return test_parts_check_js.one(PARTS_LIST)


def parts_run(steps, answer, lint=None, **more):
    """The same, in the components stage. `lint` scripts the checks of this
    stage only; the host answers the parts check with `answer`."""
    more.setdefault("host", {"known": None, "parts": answer, "component": SFP_SIZE})
    return run(SILKED + steps, lint=None if lint is None else [CLEAN, CLEAN, CLEAN, CLEAN, *lint], **more)[len(SILKED):]


@needs_node
def test_parts_come_from_the_library_through_the_parts_check_and_are_centred_in_their_openings(parts_answer):
    stage, early, checked, stray, group, filled, moved, gone, asked, files = parts_run([
        {"do": "stage"}, call("fill_cutouts", ids=["p1", "p2", "p3"], ref="std/sfp@1"),
        call("check_parts", list=PARTS_LIST), call("place_component", id="sys", ref="std/led-round@1"),
        call("set_group", **GROUP), call("fill_cutouts", ids=["p1", "p2", "p3"], ref="std/sfp@1", group="sfp"),
        call("move_components", ids=["p3"], dx=0.1), call("remove_components", ids=["p2"]),
        {"do": "asked"}, {"do": "files"}], parts_answer, lint=[])
    assert stage["id"] == "components" and stage["title"] == "The components"
    assert early == {"ok": False, "refused":
                     "fill_cutouts: the parts check has not run. Call check_parts with the parts list of this face first."}
    # the answer is the kit's parts answer, as the host gave it
    assert [(l["group"], l["ref"]) for l in checked["result"]["lines"]] == [
        ("in-library", "std/sfp@1"), ("shared-candidate", CANDIDATE)]
    assert stray["ok"] is False and stray["refused"].startswith(
        "place_component: the parts check did not answer std/led-round@1. Add its line to the parts list and call "
        "check_parts again; the refs it answered are: std/sfp@1, example/osfp-xd@1")
    assert group["result"]["group"] == {"id": "sfp", "term": "Port", "role": "traffic", "index-origin": 1,
                                        "attrs": {"media": "sfp-plus", "speed": "10g"}}
    # a 13.75 x 9.4 part centred in a 14.25 x 10.4 opening at 46, 12: a quarter and a half millimetre in
    assert filled == {"ok": True, "result": {
        "ids": ["p1", "p2", "p3"], "ref": "std/sfp@1", "face": "front",
        "box": {"x": 46.25, "y": 12.5, "w": 42.25, "h": 9.4}, "count": 3}}
    assert moved["result"]["box"] == {"x": 74.85, "y": 12.5, "w": 13.75, "h": 9.4}
    assert gone["result"] == {"ids": ["p2"], "face": "front", "count": 2}
    # the page or the checkout was asked for the parts answer once, and for the size of the part
    assert asked[1:] == [["parts", {"list": PARTS_LIST}], ["component", {"ref": "std/sfp@1"}]]
    import yaml
    dev = yaml.safe_load(files[0]["text"])
    assert dev["groups"] == {"sfp": {"term": "Port", "role": "traffic", "index-origin": 1,
                                     "attrs": {"media": "sfp-plus", "speed": "10g"}}}
    assert dev["views"]["front"]["components"] == {"placements": [
        {"ref": "std/sfp@1", "id": "p1", "at": [46.25, 12.5], "group": "sfp", "rel-pos": 1},
        {"ref": "std/sfp@1", "id": "p3", "at": [74.85, 12.5], "group": "sfp", "rel-pos": 3}]}
    assert list(dev["views"]["front"]) == ["size", "panel", "silkscreen", "components"]
    assert list(dev).index("groups") < list(dev).index("views")


# A part the library lacks, a shared candidate among them, is built in a side
# run: spec/tests/test_proposal_side_run.py (#1997).


@needs_node
def test_the_components_go_to_review_only_when_every_part_has_an_opening_and_no_opening_is_left_empty(parts_answer):
    unfilled = problem("L39", "warning", "front: cutout sys has nothing in it. A hole in the metal means something goes through it")
    no_cutout = problem("L39", "warning", "front: port extra has no cutout, on a panel that declares them. Either punch it or say why")
    far = problem("L14", "error", "front: silkscreen 'SYS' at (11, 29.5) is for sys but sits well outside")
    both, legend, clean = parts_run([
        call("check_parts", list=PARTS_LIST), call("fill_cutouts", ids=["p1", "p2", "p3"], ref="std/sfp@1"),
        {"do": "submit"}, {"do": "submit"}, {"do": "submit"}], parts_answer,
        lint=[[unfilled, no_cutout], [far], CLEAN])[2:]
    # what the cutouts stage let through as a warning holds this stage back: it is this stage's to fill
    assert both["passed"] is False and both["review"] is None
    assert [(f["check"], f["rule"], f["severity"]) for f in both["failures"]] == [
        ("components-in-cutouts", "L39", "warning"), ("components-in-cutouts", "L39", "warning")]
    # and a legend is held to the part it names once the parts are there
    assert [(f["check"], f["rule"]) for f in legend["failures"]] == [("components-by-their-legends", "L14")]
    assert clean["passed"] is True and [s["id"] for s in clean["review"]["shows"]] == [
        "components-over-underlay", "components-list"]


@needs_node
def test_everything_on_the_face_can_be_pointed_at_by_its_name_and_its_box(parts_answer):
    # the person clicks a part to say "this one" (spec story 33): the page needs each thing's box, and the
    # agent needs its name and the tool-made figures it already knows it by
    steps = [{"do": "pointable"}, call("check_parts", list=PARTS_LIST),
             call("fill_cutouts", ids=["p1", "p2"], ref="std/sfp@1"),
             call("place_component", id="p3", ref=CANDIDATE, x=74.5, y=12.2), {"do": "pointable"}]
    before, _, _, _, after = parts_run(steps, parts_answer, lint=[])
    assert before == [
        {"kind": "cutout", "id": "p1", "face": "front", "box": {"x": 46, "y": 12, "w": 14.25, "h": 10.4},
         "says": "the opening p1, 14.25 x 10.4 mm at 46, 12"},
        {"kind": "cutout", "id": "p2", "face": "front", "box": {"x": 60.25, "y": 12, "w": 14.25, "h": 10.4},
         "says": "the opening p2, 14.25 x 10.4 mm at 60.25, 12"},
        {"kind": "cutout", "id": "p3", "face": "front", "box": {"x": 74.5, "y": 12, "w": 14.25, "h": 10.4},
         "says": "the opening p3, 14.25 x 10.4 mm at 74.5, 12"},
        {"kind": "cutout", "id": "sys", "face": "front", "box": {"x": 9.5, "y": 31.5, "w": 3, "h": 3},
         "says": "the opening sys, 3 x 3 mm at 9.5, 31.5"},
        {"kind": "legend", "id": "sys-label", "face": "front", "box": {"x": 9.2, "y": 28.06, "w": 3.6, "h": 1.64},
         "says": 'the legend sys-label, "SYS", at 11, 29.5'}]
    # a part is over its opening, so a click lands on the part: it comes last, and is drawn on top
    assert [(x["kind"], x["id"]) for x in after] == [
        ("cutout", "p1"), ("cutout", "p2"), ("cutout", "p3"), ("cutout", "sys"), ("legend", "sys-label"),
        ("component", "p1"), ("component", "p2"), ("component", "p3")]
    assert after[5] == {"kind": "component", "id": "p1", "face": "front", "box": {"x": 46.25, "y": 12.5, "w": 13.75, "h": 9.4},
                        "says": "the part p1, std/sfp@1, at 46.25, 12.5"}
    assert after[7]["says"] == "the part p3, example/osfp-xd@1, a shared candidate, at 74.5, 12.2"
    # where nobody can say a part's size, it is pointed at by the opening it is in
    unsized = parts_run([steps[1], steps[3], steps[4]], parts_answer, lint=[], host={"known": None, "parts": parts_answer})[-1]
    assert unsized[-1]["id"] == "p3" and unsized[-1]["box"] == {"x": 74.5, "y": 12, "w": 14.25, "h": 10.4}


# ---- reopening an approved stage (#1994) ----------------------------------------
# Only the person reopens a stage: it is theirs to give, as a verdict is.

@needs_node
def test_an_approved_stage_can_be_reopened_and_its_tools_work_again():
    # at the panel review the person sees that the figure lies 2 mm too far right under the model
    *_, later, unknown, reopened, stage, review, shifted, panel, stages, record = run([
        *STATED, *ALIGN, {"do": "submit"}, {"do": "verdict", "approved": True}, call(), {"do": "submit"},
        {"do": "reopen", "stage": "cutouts"}, {"do": "reopen", "stage": "bezel"}, {"do": "reopen", "stage": "sources"},
        {"do": "stage"}, {"do": "review"}, call("underlay_shift", dx=-2), call(), {"do": "stages"}, {"do": "record"}],
        lint=[CLEAN], host={"known": None, "figure": FIGURE})
    assert later == {"ok": False, "refused": "The cutouts stage is not approved, so there is nothing to reopen."}
    assert unknown == {"ok": False, "refused":
                       "There is no stage named bezel. The stages are: sources, panel, ears, cutouts, silkscreen, "
                       "components, rear-panel, rear-cutouts, rear-silkscreen, rear-components, faces, audit."}
    # the panel's review was waiting: it is closed, and the panel is submitted again later
    assert reopened == {"ok": True, "reopened": "sources", "closed": "panel", "kept": []}
    assert stage["id"] == "sources" and stage["state"] == "open" and review is None
    assert shifted["result"]["placement"]["x"] == -32          # the alignment can be corrected after its approval
    assert panel == {"ok": False, "refused":
                     "set_panel belongs to the panel stage, which is not open yet. "
                     "It opens once the sources stage is approved."}
    assert [(s["id"], s["state"]) for s in stages] == [
        ("sources", "open"), ("panel", "waiting"), ("ears", "waiting"), ("cutouts", "waiting"),
        ("silkscreen", "waiting"), ("components", "waiting"), ("rear-panel", "waiting"), ("rear-cutouts", "waiting"),
        ("rear-silkscreen", "waiting"), ("rear-components", "waiting"), ("faces", "waiting"), ("audit", "waiting")]
    assert stages[0]["title"] == "The sources and the facts"
    assert {"stage": "panel", "type": "reopen", "reopened": "sources"} in record["actions"]


# every stage approved, with a row of three openings whose last ends at x = 88.75. Nothing is printed on the
# face and nothing placed; with lint scripted, those two stages have nothing to fail.
APPROVE = [{"do": "submit"}, {"do": "verdict", "approved": True}]
BUILT = EARED + [call("add_cutout_row", **ROW), *APPROVE, *APPROVE, *APPROVE]


@needs_node
def test_reopening_keeps_the_later_stages_checks_them_again_and_returns_only_the_ones_that_fail():
    off = problem("L150", "error", "front: cutout p3 lies outside the face (74.5 to 88.75 on a 80 wide face)")
    (done, reopened, kept, narrow, submitted, approved, stages, early, fixed, again, cut, parts, last, end, record,
     replayed) = run([
        *BUILT, {"do": "stage"}, {"do": "reopen", "stage": "panel"}, {"do": "stages"},
        call(**{**PANEL, "width": 80}), {"do": "submit"}, {"do": "verdict", "approved": True}, {"do": "stages"},
        call("add_kit", **KIT), call("remove_cutouts", ids=["p3"]), {"do": "submit"},
        {"do": "verdict", "approved": True}, {"do": "submit"}, {"do": "verdict", "approved": True},
        {"do": "stage"}, {"do": "record"}, {"do": "replay"}],
        # one lint for each submission, however many stages it is read for
        lint=[CLEAN, CLEAN, CLEAN, CLEAN, CLEAN, [off], CLEAN, CLEAN], host={"known": None})[len(BUILT):]
    assert done["id"] == "rear-panel"       # the front is finished, and the rear has not begun
    assert reopened == {"ok": True, "reopened": "panel", "closed": None,
                        "kept": ["ears", "cutouts", "silkscreen", "components"]}
    assert [(s["id"], s["state"]) for s in kept][:6] == [
        ("sources", "approved"), ("panel", "open"), ("ears", "approved"), ("cutouts", "approved"),
        ("silkscreen", "approved"), ("components", "approved")]
    assert narrow["ok"] is True
    # the panel passes its own checks; the review says what approving it will send back. An opening off the
    # face fails the cutouts, and the components too, whose parts have to lie on the face as well.
    assert submitted["passed"] is True and submitted["failures"] == []
    later = submitted["review"]["later"]
    assert [(x["stage"], x["passed"]) for x in later] == [
        ("ears", True), ("cutouts", False), ("silkscreen", True), ("components", False)]
    assert [(f["check"], f["rule"], f["message"]) for f in later[1]["failures"]] == [
        ("cutouts-on-face", "L150", off["message"])]
    assert approved == {"ok": True, "approved": True, "next": "cutouts", "returned": ["cutouts", "components"]}
    assert [(s["id"], s["state"]) for s in stages][:6] == [
        ("sources", "approved"), ("panel", "approved"), ("ears", "approved"), ("cutouts", "open"),
        ("silkscreen", "approved"), ("components", "waiting")]
    # the ears were kept and passed, so they stay protected; the cutouts are open with what they held
    assert early["ok"] is False and "approved and protected" in early["refused"]
    assert fixed["result"] == {"ids": ["p3"], "face": "front", "count": 2}
    # the silkscreen is still approved after the cutouts, so it is checked again with them
    assert again["passed"] is True and again["review"]["later"] == [{"stage": "silkscreen", "passed": True, "failures": []}]
    assert cut == {"ok": True, "approved": True, "next": "components"}
    assert parts["passed"] is True and "later" not in parts["review"]
    assert last == {"ok": True, "approved": True, "next": "rear-panel"} and end["id"] == "rear-panel"
    # the record holds the reopening and what the later stages answered, so it replays with no lint
    kinds = [(a["stage"], a["type"]) for a in record["actions"][len(BUILT):]]
    assert kinds == [("rear-panel", "reopen"), ("panel", "call"), ("panel", "submit"), ("panel", "verdict"),
                     ("cutouts", "call"), ("cutouts", "call"), ("cutouts", "submit"), ("cutouts", "verdict"),
                     ("components", "submit"), ("components", "verdict")]
    assert record["actions"][len(BUILT) + 2]["later"] == later
    assert record["actions"][len(BUILT) + 3] == {"stage": "panel", "type": "verdict", "approved": True,
                                                 "returned": ["cutouts", "components"]}
    assert replayed == {"files": replayed["files"], "record": record, "stage": end}
    assert "width: 80\n" in replayed["files"][0]["text"] and "p3" not in replayed["files"][0]["text"]


@pytest.mark.heavy
@needs_node
def test_a_reopened_stage_may_change_its_output_and_the_stages_kept_after_it_stay_protected():
    *_, files = run([*BUILT, {"do": "files"}], lint=[CLEAN] * 5, outputs=True, host={"known": None})
    text = files[0]["text"]
    *_, open_again, moved, submitted, _, pinned, back = run([
        *BUILT, {"do": "reopen", "stage": "panel"}, call(**{**PANEL, "depth": 310}),
        {"do": "check"}, {"do": "check", "files": edited(text, "at: [46, 12]", "at: [47, 12]")},
        {"do": "submit"}, {"do": "verdict", "approved": True}, {"do": "check"},
        {"do": "check", "files": edited(text, "depth: 300\n", "depth: 300.5\n")}],
        lint=[CLEAN] * 6, outputs=True, host={"known": None})
    # the panel is open, so its depth may move; the cutouts after it are still pinned
    assert open_again == {"ok": True, "passed": True, "failures": [], "approved": ["sources", "ears", "cutouts", "silkscreen", "components"]}
    assert [(f["stage"], f["message"][:60]) for f in moved["failures"]] == [
        ("cutouts", "The cutouts stage is approved and its views.front.panel.cuto")]
    assert submitted["review"]["output"]["chassis.depth"] == 310
    # approved again, it is pinned at what its new review showed
    assert pinned["passed"] is True and pinned["approved"] == ["sources", "panel", "ears", "cutouts", "silkscreen", "components"]
    assert [f["message"] for f in back["failures"]] == [
        "The panel stage is approved and its chassis.depth changed from 310 to 300.5. Reopen the panel stage to change it."]


# ---- the rear face (#1996) ------------------------------------------------------
# The rear is built through the same stages as the front, after it, with a
# figure and a source underlay of its own. A stage says which face it builds;
# the tools are the front's, and write the face of the open stage.
REAR = {"document": SHEET, "page": 4, "figure": "Figure 2, rear view", "view": "face-on"}
REAR_ALIGN = [call("choose_figure", **REAR), *ALIGN[1:]]
HOST = {"known": None, "figure": FIGURE}


def rear_run(steps, lint=None, **more):
    """The same, once the front face is approved: the six stages of BUILT are
    run first (five scripted lints), and what they returned is left out."""
    more.setdefault("host", HOST)
    return run(BUILT + steps, lint=[CLEAN] * 5 + (lint or []), **more)[len(BUILT):]


@needs_node
def test_the_rear_face_starts_only_after_the_front_is_approved_and_has_a_figure_of_its_own():
    early, approved = run([*BUILT[:-2], call("choose_figure", **REAR), *APPROVE], lint=[CLEAN] * 5, host=HOST)[-3::2]
    # the front's figure is the sources stage's, and the rear's is chosen in a stage that has not opened
    assert early == {"ok": False, "refused":
                     "choose_figure belongs to the sources stage, which is approved and protected, so it cannot be changed."}
    assert approved == {"ok": True, "approved": True, "next": "rear-panel"}
    stage, front, chosen, *_, measured, held, submitted, _, cut, files, late = rear_run([
        {"do": "stage"}, call("set_cutout", **CUT), *REAR_ALIGN,
        call("underlay_measure", a={"x": 300, "y": 200}, b={"x": 1300, "y": 200}), {"do": "sources"},
        *APPROVE, call("set_cutout", id="gnd", x=3, y=30, w=7, h=7), {"do": "files"},
        call("underlay_shift", dx=1)], lint=[CLEAN])
    assert stage["id"] == "rear-panel" and stage["face"] == "rear" and stage["state"] == "open"
    assert front == {"ok": False, "refused":
                     "set_cutout belongs to the rear-cutouts stage, which is not open yet. "
                     "It opens once the rear-panel stage is approved."}
    assert chosen["result"] == {"figure": {**REAR, **FIGURE}, "face": "rear", "use": "unsettled"}
    assert measured["result"]["mm"] == 100
    # the front's figure is as the sources stage left it, and the rear has its own
    assert held["noFigure"] == "the datasheet has only a three-quarter photograph" and held["figure"] is None
    assert held["faces"]["rear"]["figure"]["figure"] == "Figure 2, rear view"
    assert held["faces"]["rear"]["figure"]["use"] == "measure" and held["faces"]["rear"]["unchecked"] is None
    assert held["faces"]["front"]["unchecked"] == held["unchecked"]
    assert submitted["passed"] is True and submitted["review"]["face"] == "rear"
    # the cutout tool is the front's, and in a rear stage it writes the rear face
    assert cut["result"] == {"cutout": {"id": "gnd", "at": [3, 30], "size": [7, 7], "shape": "rect"},
                             "face": "rear", "box": {"x": 3, "y": 30, "w": 7, "h": 7}, "count": 1}
    text = files[0]["text"]
    assert ("  rear:\n    size: {w: 440, h: 43.6}\n    panel:\n      cutouts:\n"
            "      - {id: gnd, at: [3, 30], size: [7, 7], shape: rect}\n") in text
    assert text.count("id: gnd") == 1 and text.index("  front:") < text.index("id: p1") < text.index("  rear:")
    # the rear's alignment is protected once its stage is approved, as the front's is
    assert late == {"ok": False, "refused":
                    "underlay_shift belongs to the rear-panel stage, which is approved and protected, so it cannot be changed."}



PSU, FAN = "common/psu-ac-650@3", "common/fan-module@1"
REAR_PARTS = "vendor: Example\nmodel: SW-48\n- part: common/psu-ac-650 | count: 2 | face: rear\n- part: common/fan-module | count: 4 | face: rear\n"
# what the parts check answers that list: the kit reads the format and each line's ref
REAR_ANSWER = {"format": 2, "lines": [{"group": "in-library", "ref": PSU}, {"group": "in-library", "ref": FAN}],
               "sharedCandidates": [], "newStandards": []}
PSU_BAY = {"id": "psu-1", "x": 366.6, "y": 2, "w": 54, "h": 40, "accepts": [PSU], "default": PSU, "group": "psus", "number": 1}
# the rear up to its components: no figure of it, no opening in its metal, nothing printed on it
REAR_METAL = [call("no_figure", reason="the datasheet shows the rear only in a photograph"), *APPROVE,
              call("no_cutouts", reason="the rear is two supply slots and four fan slots, install guide figure 6"), *APPROVE,
              *APPROVE]


def rear_parts_run(steps, lint=None, **more):
    more.setdefault("host", {"known": None, "parts": REAR_ANSWER})
    return rear_run(REAR_METAL + steps, lint=[CLEAN] * 3 + (lint or []), **more)[len(REAR_METAL):]


@needs_node
def test_a_supply_or_fan_slot_is_a_bay_filled_from_the_library_with_the_module_it_ships_with():
    stage, early, _, stray, wrong, psu, fan, moved, pointable, files, gone = rear_parts_run([
        {"do": "stage"}, call("set_bay", **PSU_BAY), call("check_parts", list=REAR_PARTS),
        call("set_bay", **{**PSU_BAY, "accepts": [PSU, "common/psu-dc-650@2"]}),
        call("set_bay", **{**PSU_BAY, "default": FAN}),
        call("set_bay", **PSU_BAY),
        call("set_bay", id="fan-1", x=314.1, y=2, w=48.6, h=40, accepts=[FAN], default=FAN, group="fans", number=1),
        call("move_components", ids=["fan-1"], dx=-0.1), {"do": "pointable"}, {"do": "files"},
        call("remove_components", ids=["fan-1"])])
    assert stage["id"] == "rear-components" and stage["face"] == "rear"
    assert "set_bay" in [t["name"] for t in stage["tools"]]
    assert early == {"ok": False, "refused":
                     "set_bay: the parts check has not run. Call check_parts with the parts list of this face first."}
    # a module comes from the library through the parts check, as a placed part does
    assert stray["refused"].startswith("set_bay: the parts check did not answer common/psu-dc-650@2.")
    assert wrong == {"ok": False, "refused":
                     "set_bay: `default` is the module the slot ships with, one of `accepts`: common/psu-ac-650@3. "
                     'Got "common/fan-module@1".'}
    bay = {"id": "psu-1", "at": [366.6, 2], "size": {"w": 54, "h": 40}, "accepts": [PSU], "group": "psus",
           "rel-pos": 1, "default": PSU}
    assert psu == {"ok": True, "result": {"bay": bay, "face": "rear", "box": {"x": 366.6, "y": 2, "w": 54, "h": 40},
                                          "count": 1}}
    assert fan["result"]["count"] == 2
    assert moved["result"] == {"ids": ["fan-1"], "face": "rear", "box": {"x": 314, "y": 2, "w": 48.6, "h": 40}, "count": 2}
    assert pointable[-2:] == [
        {"kind": "bay", "id": "psu-1", "face": "rear", "box": {"x": 366.6, "y": 2, "w": 54, "h": 40},
         "says": "the bay psu-1, 54 x 40 mm at 366.6, 2, with common/psu-ac-650@3 in it"},
        {"kind": "bay", "id": "fan-1", "face": "rear", "box": {"x": 314, "y": 2, "w": 48.6, "h": 40},
         "says": "the bay fan-1, 48.6 x 40 mm at 314, 2, with common/fan-module@1 in it"}]
    assert [x["face"] for x in pointable[:-2]] == ["front"] * 3
    import yaml
    dev = yaml.safe_load(files[0]["text"])
    assert dev["views"]["rear"] == {"size": {"w": 440, "h": 43.6}, "components": {"bays": [
        bay, {"id": "fan-1", "at": [314, 2], "size": {"w": 48.6, "h": 40}, "accepts": [FAN], "group": "fans",
              "rel-pos": 1, "default": FAN}]}}
    # the rear says why it has no opening, under a key of its own, and the front is as it was approved
    assert dev["provenance"]["rear-cutouts"]["note"] == (
        "No opening in the rear face. the rear is two supply slots and four fan slots, install guide figure 6")
    assert "components" not in dev["views"]["front"] and len(dev["views"]["front"]["panel"]["cutouts"]) == 3
    assert gone["result"] == {"ids": ["fan-1"], "face": "rear", "count": 1}


@needs_node
def test_the_rear_adds_groups_of_its_own_and_never_rewrites_one_the_front_made():
    host = {"known": None, "parts": ANSWER, "component": SFP_SIZE}
    steps = FRONT_PORTS + REAR_METAL + [call("set_group", id="psus", term="PSU", role="service"),
                                        call("set_group", **{**GROUP, "term": "Slot"}), {"do": "files"}]
    own, front, files = run(steps, lint=[CLEAN] * 8, host=host)[-3:]
    assert own["ok"] is True
    assert front == {"ok": False, "refused":
                     "set_group: the group sfp was made for the front face, which is approved. Parts of the rear face "
                     "may join it as it is; a group of their own takes another id."}
    import yaml
    assert list(yaml.safe_load(files[0]["text"])["groups"]) == ["sfp", "psus"]



# ---- the other four faces, and a face no document shows (#1996) ------------------
REAR_DONE = REAR_METAL + APPROVE
SEARCHED = "No top view in the datasheet or the install guide; every figure caption on pages 1 to 12 was read."
NO_REAR = {"face": "rear", "reason": "needs-photo", "note": "The datasheet and the install guide show the front only.",
           "wanted": "A face-on photograph or drawing of the rear."}


def faces_run(steps, lint=None, **more):
    return rear_run(REAR_DONE + steps, lint=[CLEAN] * 4 + (lint or []), **more)[len(REAR_DONE):]


@needs_node
def test_the_other_four_faces_are_stated_in_one_stage_each_sized_from_the_chassis_or_left_out_with_what_is_missing():
    stage, early, short, rear, top, left, right, bottom, files, passed, approved = faces_run([
        {"do": "stage"}, {"do": "submit"}, call("state_face", face="top", empty="nothing"),
        call("leave_face_out", **NO_REAR), call("state_face", face="top", empty=SEARCHED),
        call("state_face", face="left", empty=SEARCHED.replace("top", "side")),
        call("state_face", face="right", empty=SEARCHED.replace("top", "side")),
        call("leave_face_out", face="bottom", reason="vendor-silent", note="No document shows the underside.",
             wanted="A photograph of the underside with its labels."),
        {"do": "files"}, *APPROVE], lint=[CLEAN, CLEAN])
    assert stage["id"] == "faces" and stage["face"] == "all" and stage["title"] == "The other four faces"
    assert [t["name"] for t in stage["tools"]][:2] == ["state_face", "leave_face_out"]
    assert [f["message"] for f in early["failures"]] == [
        f"The {face} face is neither stated nor left out. State it with state_face, or leave it out with "
        "leave_face_out and what is missing." for face in ("top", "bottom", "left", "right")]
    # the sentence is a claim about a search, so a word does not make it
    assert short == {"ok": False, "refused": "state_face: `empty` must be 40 characters or more, got 7."}
    assert rear == {"ok": False, "refused":
                    "leave_face_out: this stage states the top, bottom, left and right faces. The rear face is "
                    "left out in the stage that chooses its figure."}
    assert top["result"] == {"face": "top", "size": {"w": 440, "h": 300}, "empty": SEARCHED}
    assert left["result"]["size"] == right["result"]["size"] == {"w": 300, "h": 43.6}
    assert bottom["result"] == {"face": "bottom", "leftOut": {
        "what": "bottom-face", "scope": ["bottom"], "reason": "vendor-silent",
        "note": "No document shows the underside.", "wanted": "A photograph of the underside with its labels."},
        "say": "The bottom face is left out, so the proposal can only be finished at maturity `draft`."}
    import yaml
    dev = yaml.safe_load(files[0]["text"])
    assert list(dev["views"]) == ["front", "rear", "top", "left", "right"]
    assert dev["views"]["top"] == {"size": {"w": 440, "h": 300}, "empty": SEARCHED}
    assert dev["gaps"] == [bottom["result"]["leftOut"]]
    assert passed["passed"] is True and [s["id"] for s in passed["review"]["shows"]] == ["faces-list"]
    assert approved["next"] == "audit"


@needs_node
def test_a_rear_no_document_shows_is_left_out_and_its_stages_are_passed_over():
    left, files, held, _, approved, stages, stage, late, back = rear_run([
        call("leave_face_out", **NO_REAR), {"do": "files"}, {"do": "sources"}, *APPROVE, {"do": "stages"},
        {"do": "stage"}, call("set_cutout", id="gnd", x=3, y=30, w=7, h=7), {"do": "reopen", "stage": "rear-panel"}],
        lint=[CLEAN])
    assert left["result"]["say"] == "The rear face is left out, so the proposal can only be finished at maturity `draft`."
    assert "  rear:" not in files[0]["text"]
    assert "gaps:\n- {what: rear-face, scope: [rear], reason: needs-photo, note: " in files[0]["text"]
    assert held["faces"]["rear"] == {"figure": None, "noFigure": None, "unchecked": None, "leftOut": left["result"]["leftOut"]}
    # with no rear to build, the stages that build it are passed over, and the four other faces come next
    assert approved == {"ok": True, "approved": True, "next": "faces"}
    assert [(s["id"], s["state"]) for s in stages][6:] == [
        ("rear-panel", "approved"), ("rear-cutouts", "left-out"), ("rear-silkscreen", "left-out"),
        ("rear-components", "left-out"), ("faces", "open"), ("audit", "waiting")]
    assert stage["id"] == "faces"
    assert late == {"ok": False, "refused":
                    "set_cutout belongs to the rear-cutouts stage, which is left out: no document shows the rear face."}
    # found a rear view after all: the person reopens the stage, and a figure takes the statement back
    assert back == {"ok": True, "reopened": "rear-panel", "closed": None, "kept": []}
    chosen, stages = rear_run([call("leave_face_out", **NO_REAR), *APPROVE, {"do": "reopen", "stage": "rear-panel"},
                               call("choose_figure", **REAR), {"do": "stages"}], lint=[CLEAN])[-2:]
    assert chosen["ok"] is True
    assert [(s["id"], s["state"]) for s in stages][6:8] == [("rear-panel", "open"), ("rear-cutouts", "waiting")]



# ---- the audit (#1996) -----------------------------------------------------------
SFP = "std/sfp@1"
ANSWER = {**REAR_ANSWER, "lines": [{"group": "in-library", "ref": SFP}, *REAR_ANSWER["lines"]]}
STATE = [call("state_face", face=face, empty=SEARCHED.replace("top", face)) for face in ("top", "bottom", "left", "right")]
# the front with three ports in a group, the rear with a supply in a bay, and the four other faces stated
FRONT_PORTS = SILKED + [call("check_parts", list=PARTS_LIST), call("set_group", **GROUP),
                        call("fill_cutouts", ids=["p1", "p2", "p3"], ref=SFP, group="sfp"), *APPROVE]
WHOLE = FRONT_PORTS + REAR_METAL + [call("check_parts", list=REAR_PARTS), call("set_bay", **PSU_BAY), *APPROVE,
                                    *STATE, *APPROVE]
CITE = {"face": "front", "ids": ["p1", "p2", "p3"], "document": SHEET, "page": 2, "where": "Figure 1, callouts 1 to 3"}


def audit_run(steps, lint=None, before=WHOLE, **more):
    more.setdefault("host", {"known": None, "parts": ANSWER, "component": SFP_SIZE})
    n = sum(1 for s in before if s == {"do": "submit"}) - 1          # the sources stage asks no lint
    return run(before + steps, lint=[CLEAN] * n + (lint or []), **more)[len(before):]


@needs_node
def test_the_audit_names_every_port_beside_its_source_and_a_build_that_passes_it_is_a_clean_proposal():
    error = problem("L5", "error", "unresolvable ref std/sfp@1 (p1)")
    warning = problem("L40", "warning", "port group sfp (sfp-plus) does not say which optics run in it")
    (stage, ports, early, stray, cited, some, done, files, dirty, passed, finished, approved, end) = audit_run([
        {"do": "stage"}, {"do": "ports"}, {"do": "submit"},
        call("cite_ports", **{**CITE, "ids": ["p1", "psu-1"]}), call("cite_ports", **CITE), {"do": "ports"},
        call("finish_proposal", maturity="modelled"), {"do": "files"}, {"do": "submit"}, {"do": "submit"},
        {"do": "finished"}, {"do": "verdict", "approved": True}, {"do": "stage"}],
        lint=[[warning], [error, warning], [warning]])
    assert stage["id"] == "audit" and [t["name"] for t in stage["tools"]][:2] == ["cite_ports", "finish_proposal"]
    # a port is a part in a group that carries traffic or manages the unit; a supply in a bay is not one
    assert ports == [{"face": "front", "id": f"p{n}", "name": f"Port {n}", "group": "sfp", "ref": SFP, "source": None}
                     for n in (1, 2, 3)]
    assert [(f["check"], f["message"]) for f in early["failures"]] == [
        ("audit-ports-cited", "3 ports of the front face are not named beside a source: p1, p2, p3. Cite each with "
                              "cite_ports and the document and page that shows it."),
        ("audit-clean", "The proposal does not say how it is finished: call finish_proposal.")]
    assert stray == {"ok": False, "refused":
                     "cite_ports: psu-1 is not a port of the front face. Its ports are: p1, p2, p3."}
    assert cited["result"] == {"face": "front", "ids": ["p1", "p2", "p3"],
                               "source": {"document": SHEET, "page": 2, "where": "Figure 1, callouts 1 to 3"}, "left": 0}
    assert [p["source"] for p in some] == [cited["result"]["source"]] * 3
    assert done["result"] == {"maturity": "modelled", "missing": [], "unchecked": [
        {"face": "front", "says": "Not checked against a drawing: there is no face-on figure (the datasheet has only a "
                                   "three-quarter photograph)."},
        {"face": "rear", "says": "Not checked against a drawing: there is no face-on figure (the datasheet shows the "
                                  "rear only in a photograph)."}]}
    assert "\nmaturity: modelled\n" in files[0]["text"]
    # a clean proposal lints with no error at maturity modelled; a warning does not stop it, an error of any rule does
    assert [(f["check"], f["rule"], f["severity"]) for f in dirty["failures"]] == [("audit-clean", "L5", "error")]
    assert passed["passed"] is True
    assert [s["id"] for s in passed["review"]["shows"]] == [
        "ports-by-name", "faces-beside-sources", "device-3d", "proposal-state"]
    assert passed["review"]["ports"] == some
    assert finished == {**done["result"], "clean": True, "faces": {
        "front": "built", "rear": "built", "top": "stated", "bottom": "stated", "left": "stated", "right": "stated"}}
    assert passed["review"]["finished"] == {**finished, "clean": True}
    assert approved == {"ok": True, "approved": True, "next": None} and end is None


@needs_node
def test_with_a_face_left_out_the_proposal_is_finished_as_a_draft_that_says_what_is_missing():
    front_only = FRONT_PORTS + [call("leave_face_out", **NO_REAR), *APPROVE, *STATE, *APPROVE]
    modelled, vague, draft, files, passed, finished = audit_run([
        call("finish_proposal", maturity="modelled"), call("cite_ports", **CITE),
        call("finish_proposal", maturity="draft"), {"do": "files"}, {"do": "submit"}, {"do": "finished"}],
        lint=[CLEAN], before=front_only)
    assert modelled == {"ok": False, "refused":
                        "finish_proposal: the rear face is left out, so the proposal is not `modelled`. Finish it as `draft`."}
    assert vague["ok"] is True
    assert draft["result"]["maturity"] == "draft"
    assert draft["result"]["missing"] == [
        "The rear face is left out: The datasheet and the install guide show the front only. Wanted: A face-on "
        "photograph or drawing of the rear."]
    assert "\nmaturity: draft\n" in files[0]["text"] and "what: rear-face" in files[0]["text"]
    assert passed["passed"] is True
    assert finished["clean"] is False and finished["faces"]["rear"] == "left-out"
    # a draft with every face there has to say what else is missing
    (unsaid, said) = audit_run([call("finish_proposal", maturity="draft"),
                                call("finish_proposal", maturity="draft", missing="The lamp colours are not documented.")])
    assert unsaid == {"ok": False, "refused":
                      "finish_proposal: no face is left out, so a `draft` says what is missing: give `missing`. "
                      "With nothing missing, finish it as `modelled`."}
    assert said["result"]["missing"] == ["The lamp colours are not documented."]



# ---- a file edited by hand (#1993) ---------------------------------------------
# The procedure does not fix how an edit is made (ADR 0004): the page calls
# tools, the skill may edit device.yaml. The edited file goes in with `submit`.

def edited(text_from, old="width: 440\n", new="width: 438\n"):
    assert old in text_from
    return [{"box": "device", "path": "example/sw-48/device.yaml", "text": text_from.replace(old, new)}]


@needs_node
def test_a_file_edited_by_hand_is_submitted_in_place_of_what_the_tools_wrote_and_replays():
    _, (written,) = panel_run([call(), {"do": "files"}], lint=[])
    mine = edited(written["text"])
    _, submitted, files, record, replayed = panel_run([
        call(), {"do": "submit", "files": mine}, {"do": "files"}, {"do": "record"}, {"do": "replay"}], lint=[CLEAN])
    assert submitted["passed"] is True and submitted["review"]["stage"] == "panel"
    assert files == mine
    assert [a["type"] for a in record["actions"][len(SOURCES):]] == ["call", "edit", "submit"]
    assert record["actions"][len(SOURCES) + 1] == {"stage": "panel", "type": "edit", "files": mine}
    assert replayed == {"files": mine, "record": record, "stage": replayed["stage"]}
    assert replayed["stage"]["state"] == "review"


@needs_node
def test_a_hand_edit_that_is_not_this_builds_device_is_refused_and_changes_nothing():
    other = [{"box": "device", "path": "example/other/device.yaml", "text": "name: other\n"}]
    _, wrong, shape, files, record = panel_run([
        call(), {"do": "submit", "files": other}, {"do": "submit", "files": [{"path": "x"}]},
        {"do": "files"}, {"do": "record"}], lint=[])
    assert wrong == {"ok": False, "refused":
                     "A hand edit hands in this build's one device, a device box at example/sw-48/device.yaml."}
    assert shape == {"ok": False, "refused": "The files of a hand edit are a list of {box, path, text}."}
    assert "width: 440\n" in files[0]["text"]
    assert [a["type"] for a in record["actions"][len(SOURCES):]] == ["call"]


# ---- an approved stage is protected from a hand edit (#1993) --------------------

APPROVED = [call(), {"do": "submit"}, {"do": "verdict", "approved": True}]


@needs_node
def test_a_check_fails_when_an_approved_stages_output_changed_and_says_what_moved():
    *_, files = panel_run(APPROVED + [{"do": "files"}], lint=[CLEAN], outputs=True)
    text = files[0]["text"]
    note = edited(text, "confidence: datasheet", "confidence: drawing")      # not the panel's output
    *_, same, moved, elsewhere, record = panel_run(APPROVED + [
        {"do": "check"}, {"do": "check", "files": edited(text)}, {"do": "check", "files": note}, {"do": "record"}],
        lint=[CLEAN], outputs=True)
    assert same == {"ok": True, "passed": True, "failures": [], "approved": ["sources", "panel"]}
    assert moved["ok"] is True and moved["passed"] is False and moved["approved"] == ["sources", "panel"]
    assert [f["message"] for f in moved["failures"]] == [
        "The panel stage is approved and its chassis.width changed from 440 to 438. "
        "Reopen the panel stage to change it."]
    assert moved["failures"][0]["check"] == "approved-output" and moved["failures"][0]["stage"] == "panel"
    assert elsewhere["passed"] is True
    # a check is a question; it is not part of how the proposal was built
    assert [a["type"] for a in record["actions"][len(SOURCES):]] == ["call", "submit", "verdict"]
    assert record["actions"][len(SOURCES) + 1]["output"]["chassis.width"] == 440
    # the sources stage pinned the device's name before a file was drawn
    assert record["actions"][len(SOURCES) - 2]["output"] == {
        "name": "sw-48", "manufacturer": "Example", "model": "SW-48", "profile": "networking"}


@needs_node
def test_a_stage_is_not_submitted_over_a_changed_output_of_an_approved_stage():
    _, (written,) = panel_run([call(), {"do": "files"}], lint=[])
    renamed = edited(written["text"], 'model: "SW-48"', 'model: "SW-48X"')
    _, failed, review = panel_run([call(), {"do": "submit", "files": renamed}, {"do": "review"}],
                                  lint=[CLEAN], outputs=True)
    assert failed["passed"] is False and review is None
    assert [(f["check"], f["stage"], f["message"]) for f in failed["failures"]] == [
        ("approved-output", "sources",
         'The sources stage is approved and its model changed from "SW-48" to "SW-48X". '
         "Reopen the sources stage to change it.")]


@needs_node
def test_a_tool_that_writes_no_file_leaves_a_hand_edit_in_place():
    _, (written,) = panel_run([call(), {"do": "files"}], lint=[])
    mine = edited(written["text"])
    *_, status, files = run([
        *STATED, *ALIGN, {"do": "submit"}, {"do": "verdict", "approved": True}, call(),
        {"do": "submit", "files": mine}, {"do": "verdict", "notes": "check the depth"},
        call("underlay_status"), {"do": "files"}], lint=[CLEAN], host={"known": None, "figure": FIGURE})
    assert status["ok"] is True
    assert files == mine


@needs_node
def test_a_tool_that_would_write_the_file_again_is_refused_after_a_hand_edit_so_the_edit_is_never_lost():
    _, (written,) = panel_run([call(), {"do": "files"}], lint=[])
    mine = edited(written["text"])
    *_, refused, measured, files, record, replayed = panel_run([
        call(), {"do": "submit", "files": mine}, {"do": "verdict", "notes": "the depth is 310"},
        call(**{**PANEL, "depth": 310}), call("underlay_status"), {"do": "files"}, {"do": "record"}, {"do": "replay"}],
        lint=[CLEAN])
    assert refused == {"ok": False, "refused":
                       "set_panel: device.yaml was edited by hand, and this tool would write the whole file again "
                       "from the tools' own figures and lose that edit. Make this change in the file, and submit the file."}
    assert measured["ok"] is False and "no figure is chosen" in measured["refused"]     # a tool that writes nothing still runs
    assert files == mine
    assert replayed["files"] == mine and replayed["record"] == record
    # a file handed in exactly as the tools wrote it is no edit, and the tools go on working
    *_, moved, files = panel_run([
        call(), {"do": "submit", "files": [written]}, {"do": "verdict", "notes": "about 2 mm too wide"},
        call(**{**PANEL, "width": 438}), {"do": "files"}], lint=[CLEAN])
    assert moved["ok"] is True and "width: 438\n" in files[0]["text"]


# ---- the checkout command ------------------------------------------------------

def command(*args, ok=True, status=0):
    p = subprocess.run(["node", str(COMMAND), *map(str, args)], capture_output=True, text=True, cwd=ROOT, timeout=300)
    if not ok:
        assert p.returncode == 2, p.stdout
        return p.stderr
    assert p.returncode == status, p.stderr[-3000:]
    return json.loads(p.stdout)


def started(rec):
    """A build begun by the command and taken through the sources stage to its approval."""
    stage = command("start", *rec)["stage"]
    for step in STATED + [SOURCES[len(STATED)]]:
        assert command("call", *rec, step["tool"], json.dumps(step["args"]))["ok"] is True, step
    assert command("submit", *rec)["passed"] is True
    assert command("verdict", *rec, "approve") == {"ok": True, "approved": True, "next": "panel"}
    return stage


@pytest.mark.heavy
@needs_node
def test_the_checkout_command_and_the_module_read_the_same_definition(tmp_path):
    # what the build ships to the page, and what the module makes of it
    shipped = proposal_stages.build(tmp_path)
    assert json.loads((tmp_path / "proposal" / "stages.json").read_text()) == shipped
    (in_module,) = run([{"do": "stage"}], doc={"bundleUrl": (tmp_path / "proposal").as_uri() + "/"})
    assert in_module["instructions"] == shipped["stages"][0]["instructions"]
    # what the command reads in a checkout, and what it tells the skill
    assert command("definition") == shipped
    first = started(("--record", tmp_path / "record.json"))
    assert first == in_module
    assert first["instructions"] == shipped["stages"][0]["instructions"] != ""


@pytest.mark.heavy
@needs_node
def test_the_checkout_command_runs_both_stages_to_an_approval_and_writes_the_proposal(tmp_path):
    record = tmp_path / "record.json"
    rec = ("--record", record)
    started(rec)
    assert "already holds a build" in command("start", *rec, ok=False)
    assert command("files", *rec)["files"] == []          # the sources stage draws nothing
    made = command("call", *rec, "set_panel", json.dumps(PANEL))
    assert made["result"]["front"] == {"w": 440, "h": 43.6}
    submitted = command("submit", *rec)           # the library's own lint, on this checkout
    assert submitted["passed"] is True and submitted["review"]["stage"] == "panel"
    status = command("status", *rec)              # a new process finds the review still waiting
    assert status["stage"]["state"] == "review" and status["review"] == submitted["review"]
    assert command("verdict", *rec, "notes", "about 2 mm too wide")["approved"] is False
    command("call", *rec, "set_panel", json.dumps({**PANEL, "width": 438}))
    assert command("submit", *rec)["passed"] is True
    assert command("verdict", *rec, "approve") == {"ok": True, "approved": True, "next": "ears"}
    late = command("call", *rec, "set_panel", json.dumps(PANEL))
    assert late["ok"] is False and "approved and protected" in late["refused"]
    out = tmp_path / "library"
    files = command("files", *rec, "--out", out)["files"]
    written = out / "devices" / "example" / "sw-48" / "device.yaml"
    assert written.read_text() == files[0]["text"]
    assert "width: 438\n" in written.read_text()
    kinds = [a["type"] for a in json.loads(record.read_text())["actions"][len(SOURCES):]]
    assert kinds == ["call", "submit", "verdict", "call", "submit", "verdict", "call"]


@pytest.mark.heavy
@needs_node
def test_a_maintainer_replays_the_record_a_proposal_came_with_and_is_told_whether_it_rebuilds_that_proposal(tmp_path):
    # the page's zip, unzipped: the action record beside the proposal's files, laid out as the library lays them out
    record = tmp_path / "work.json"
    rec = ("--record", record)
    started(rec)
    command("call", *rec, "set_panel", json.dumps(PANEL))
    zipped = tmp_path / "unzipped"
    command("files", *rec, "--out", zipped)
    shutil.copy(record, zipped / "record.json")
    device = zipped / "devices" / "example" / "sw-48" / "device.yaml"
    was = record.read_text()
    out = command("replay", "--record", zipped / "record.json", "--proposal", zipped, "--out", tmp_path / "library")
    assert out["same"] is True and out["differs"] == []
    assert out["files"] == ["devices/example/sw-48/device.yaml"]
    assert out["stage"] == "panel" and out["finished"]["maturity"] is None
    assert "Submit" in out["next"]
    # the replay writes the proposal where the checkout builds it, and changes nothing in the record
    assert (tmp_path / "library" / "devices" / "example" / "sw-48" / "device.yaml").read_text() == device.read_text()
    assert (zipped / "record.json").read_text() == was
    # a file that is not what the record builds is named, and the command exits 1
    device.write_text(device.read_text().replace("width: 440\n", "width: 441\n"))
    (zipped / "components" / "example" / "psu" / "v1").mkdir(parents=True)
    (zipped / "components" / "example" / "psu" / "v1" / "contract.yaml").write_text("format: 1\n")
    out = command("replay", "--record", zipped / "record.json", "--proposal", zipped, status=1)
    assert out["same"] is False
    assert out["differs"] == [
        {"path": "devices/example/sw-48/device.yaml", "why": "the record builds a different file"},
        {"path": "components/example/psu/v1/contract.yaml", "why": "the record does not build this file"}]
    assert "Do not take" in out["next"]
    # a record an earlier version wrote is refused in words
    old = json.loads(was)
    (zipped / "record.json").write_text(json.dumps({**old, "format": 2}))
    said = command("replay", "--record", zipped / "record.json", "--proposal", zipped, ok=False)
    assert "not an action record of format 3 (it is format 2, which an earlier version" in said


@needs_node
def test_the_checkout_command_says_what_it_needs():
    assert "give --record" in command("status", ok=False)
    assert "no command" in command("approve", "--record", "nowhere.json", ok=False)


@pytest.mark.heavy
@needs_node
def test_the_skill_edits_the_file_submits_it_waits_for_the_verdict_and_an_approved_panel_is_protected(tmp_path):
    rec = ("--record", tmp_path / "record.json")
    lib = tmp_path / "library"
    device = lib / "devices" / "example" / "sw-48" / "device.yaml"
    command("start", *rec)
    assert "the device is not named yet" in command("submit", *rec, "--from", lib, ok=False)
    (tmp_path / "record.json").unlink()
    started(rec)
    command("call", *rec, "set_panel", json.dumps(PANEL))
    command("files", *rec, "--out", lib)
    # the skill edits the file it was given, and hands the folder back
    device.write_text(device.read_text().replace("width: 440\n", "width: 438\n"))
    submitted = command("submit", *rec, "--from", lib)
    assert submitted["passed"] is True and submitted["review"]["output"]["chassis.width"] == 438
    # it does not continue until a verdict is given: a second submission and a tool are both refused
    assert "waiting for its stage review" in command("submit", *rec, "--from", lib)["refused"]
    assert "Wait for the verdict" in command("call", *rec, "set_panel", json.dumps(PANEL))["refused"]
    # notes send it back into the same stage, with the edited file still the proposal
    assert command("verdict", *rec, "notes", "the depth is 310")["stage"] == "panel"
    assert command("status", *rec)["stage"]["state"] == "open"
    device.write_text(device.read_text().replace("depth: 300\n", "depth: 310\n"))
    assert command("submit", *rec, "--from", lib)["passed"] is True
    assert command("verdict", *rec, "approve")["approved"] is True
    assert command("files", *rec)["files"][0]["text"] == device.read_text()
    # approved: the file as it stands passes, and a change to the panel fails the check
    assert command("check", *rec, "--from", lib) == {
        "ok": True, "passed": True, "failures": [], "approved": ["sources", "panel"]}
    device.write_text(device.read_text().replace("depth: 310\n", "depth: 320\n"))
    failed = command("check", *rec, "--from", lib, status=1)
    assert failed["passed"] is False
    assert [f["message"] for f in failed["failures"]] == [
        "The panel stage is approved and its chassis.depth changed from 310 to 320. Reopen the panel stage to change it."]
    # and so does a change to what the sources stage named, which is approved too
    device.write_text(device.read_text().replace("depth: 320\n", "depth: 310\n").replace('model: "SW-48"', 'model: "SW-48X"'))
    assert [f["stage"] for f in command("check", *rec, "--from", lib, status=1)["failures"]] == ["sources"]
    assert "give --from" in command("check", *rec, ok=False)
    assert "no device.yaml" in command("check", *rec, "--from", tmp_path / "nowhere", ok=False)


@pytest.mark.heavy
@needs_node
def test_the_command_reopens_a_stage_and_the_approved_outputs_are_checked_with_no_record_and_no_node(tmp_path):
    import sys
    rec = ("--record", tmp_path / "record.json")
    lib = tmp_path / "library"
    device = lib / "devices" / "example" / "sw-48" / "device.yaml"
    started(rec)
    for tool, args in [("set_panel", PANEL), ("set_ears", EARS), ("add_cutout_row", ROW)]:
        assert command("call", *rec, tool, json.dumps(args))["ok"] is True
        assert command("submit", *rec)["passed"] is True
        assert command("verdict", *rec, "approve")["approved"] is True
    status = command("status", *rec)
    assert status["stage"]["id"] == "silkscreen"
    assert [s["state"] for s in status["stages"]] == ["approved"] * 4 + ["open"] + ["waiting"] * 7
    command("files", *rec, "--out", lib)

    # what each approved stage's review showed, as a file a check can read anywhere
    pins = tmp_path / "pins.json"
    written = command("pins", *rec, "--out", pins)
    assert written == json.loads(pins.read_text())
    assert written["format"] == 1 and written["device"] == "example/sw-48"
    assert list(written["approved"]) == ["sources", "panel", "ears", "cutouts"]
    assert written["approved"]["panel"]["chassis.depth"] == 300
    assert str(tmp_path) not in pins.read_text()            # nothing of this machine is in it

    def check():
        p = subprocess.run([sys.executable, "-m", "portrayal.proposal_stages", "--check", str(pins), "--library", str(lib)],
                           capture_output=True, text=True, cwd=ROOT, env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "spec" / "tools")})
        return p.returncode, json.loads(p.stdout)
    assert check() == (0, {"ok": True, "passed": True, "failures": [], "approved": ["sources", "panel", "ears", "cutouts"]})
    device.write_text(device.read_text().replace("depth: 300\n", "depth: 320\n"))
    code, failed = check()
    assert code == 1 and failed["passed"] is False
    assert failed["failures"] == command("check", *rec, "--from", lib, status=1)["failures"]     # the kit's own answer
    assert [f["message"] for f in failed["failures"]] == [
        "The panel stage is approved and its chassis.depth changed from 300 to 320. Reopen the panel stage to change it."]

    # the person reopens the panel: the edited depth is submitted, and the stages after it are kept
    assert command("reopen", *rec, "panel") == {"ok": True, "reopened": "panel", "closed": None, "kept": ["ears", "cutouts"]}
    assert command("status", *rec)["stage"]["id"] == "panel"
    submitted = command("submit", *rec, "--from", lib)
    assert submitted["passed"] is True
    assert [(x["stage"], x["passed"]) for x in submitted["review"]["later"]] == [("ears", True), ("cutouts", True)]
    page = tmp_path / "review.html"
    command("review", *rec, "--out", page)
    assert ("The stages after this one were kept, and their checks were run again: the ears stage passes, "
            "the cutouts stage passes.") in page.read_text()
    assert command("verdict", *rec, "approve") == {"ok": True, "approved": True, "next": "silkscreen"}
    assert command("check", *rec, "--from", lib)["passed"] is True
    assert command("reopen", *rec, "bezel")["refused"].startswith("There is no stage named bezel.")
    assert "give the stage to reopen" in command("reopen", *rec, ok=False)


DIST = ROOT / "library" / "dist"
needs_build = pytest.mark.skipif(not (DIST / "components.json").is_file(), reason="library/dist not built")


@pytest.mark.heavy
@needs_node
@needs_build
def test_the_command_runs_the_silkscreen_and_the_components_with_the_librarys_parts_check_and_lint(tmp_path):
    # nothing is scripted: the parts check reads this checkout's published index, the sizes come from the
    # contracts, and every check is the library's lint
    rec = ("--record", tmp_path / "record.json")
    started(rec)

    def call(tool, **args):
        return command("call", *rec, tool, json.dumps(args))

    def approve():
        assert command("submit", *rec)["passed"] is True
        return command("verdict", *rec, "approve")
    for tool, args in [("set_panel", PANEL), ("set_ears", EARS)]:
        assert call(tool, **args)["ok"] is True
        approve()
    assert call("add_cutout_row", prefix="p", count=3, x=46, y=12, w=14.5, h=10, pitch=16)["ok"] is True
    assert approve()["next"] == "silkscreen"
    assert call("add_legend_row", prefix="n", owner="p", count=3, x=53.25, y=26, pitch=16, size=2)["ok"] is True
    assert approve()["next"] == "components"

    parts = call("check_parts", list="vendor: Example\nmodel: SW-48\n- port: sfp | count: 2 | form: single | face: front\n"
                                     "- port: osfp-xd | count: 1 | form: single | face: front\n")["result"]
    assert [(l["group"], l["ref"]) for l in parts["lines"]] == [("in-library", "std/sfp@1"), ("shared-candidate", CANDIDATE)]
    assert parts["say"].endswith("Tell the person this once.")
    # a library part is centred in its opening from the size its contract states
    assert call("fill_cutouts", ids=["p1", "p2"], ref="std/sfp@1")["result"]["box"] == {"x": 46, "y": 12, "w": 30.5, "h": 10}
    empty = command("submit", *rec)
    found = sorted({(f["check"], f["rule"]) for f in empty["failures"]})
    # the third opening is empty, its legend names a part that is not there, and the cages state no media
    assert found == [("components-by-their-legends", "L14"), ("components-grouped", "L18"),
                     ("components-in-cutouts", "L39")], empty["failures"]
    assert "cutout p3 has nothing in it" in " ".join(f["message"] for f in empty["failures"])

    assert call("set_group", id="sfp-plus", term="Port", role="traffic", attrs={"media": "sfp-plus", "speed": "10g"})["ok"] is True
    assert call("fill_cutouts", ids=["p1", "p2"], ref="std/sfp@1", group="sfp-plus")["ok"] is True
    assert call("place_component", id="p3", ref=CANDIDATE, x=78, y=12)["ok"] is True
    unbuilt = command("submit", *rec)
    assert ("components-parts-checked", None) in {(f["check"], f["rule"]) for f in unbuilt["failures"]}
    # the candidate is built in its side run (#1997), here by hand: the two files are written where the run
    # lists them, and each of its stages is submitted from the folder and approved
    built = call("build_component", ref=CANDIDATE)
    assert built["result"]["marks"] == ["shared candidate", "new standard needed"]
    command("files", *rec, "--out", tmp_path / "library")
    for path, source in zip(built["result"]["files"], [CANDIDATE_AT / "contract.yaml", CANDIDATE_AT / "skins" / "default.svg"]):
        (tmp_path / "library" / "components" / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "library" / "components" / path).write_text(source.read_text())
    for _ in ("part-body", "part-face"):
        assert command("submit", *rec, "--from", tmp_path / "library")["passed"] is True
        command("verdict", *rec, "approve")
    assert command("status", *rec)["stage"]["id"] == "components"

    # the candidate's opening is backed by no standard, and lint says so (L26); the stage excuses the marked part
    files = command("files", *rec, "--out", tmp_path / "library")["files"]
    assert (tmp_path / "library" / "components" / "example" / "osfp-xd" / "v1" / "contract.yaml").is_file()
    lint = subprocess.run([__import__("sys").executable, "-m", "portrayal.proposal", "--library", "library", "--schemas", "spec/schemas"],
                          input=json.dumps(files), capture_output=True, text=True, cwd=ROOT,
                          env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "spec" / "tools")})
    assert ("L26", "example/osfp-xd/v1/contract.yaml") in {(x["rule"], x["path"]) for x in json.loads(lint.stdout)["problems"]}
    passed = command("submit", *rec)
    assert passed["passed"] is True and passed["failures"] == []
    assert [n["id"] for n in passed["review"]["notices"]] == ["shared-candidate"]

    # the review page is the page's review: the parts in a table, the candidate with its marks, and what the person is told
    page = tmp_path / "review.html"
    shown = command("review", *rec, "--out", page)
    assert [s["id"] for s in shown["shows"]] == ["components-over-underlay", "components-list"]
    html = page.read_text()
    assert "<th>p1</th><td>std/sfp@1, Port 1 of sfp-plus, at 46, 12 mm</td>" in html
    assert "<th>Shared candidate</th><td>example/osfp-xd@1, in place of osfp-xd: shared candidate, new standard needed</td>" in html
    assert 'data-notice="shared-candidate">A shared candidate is a part the library does not hold yet' in html
    assert 'data-class="silkscreen"' in html            # the printing is drawn in this review
    assert command("verdict", *rec, "approve") == {"ok": True, "approved": True, "next": "rear-panel"}
    # and the record replays: the next call starts from it, with the front finished and the rear opening
    assert command("status", *rec)["stage"]["id"] == "rear-panel"


@pytest.mark.heavy
@needs_node
@needs_build
def test_the_command_builds_both_faces_states_the_other_four_and_the_audit_ends_in_a_clean_proposal(tmp_path):
    # nothing is scripted: every check is the library's lint, the parts check reads this checkout's index, and
    # the audit's review is drawn by the library's renderer. A build that passes the audit is a clean proposal:
    # it lints with no error at maturity modelled, has all six faces, and its drawing builds the 3D object's source
    rec = ("--record", tmp_path / "record.json")
    started(rec)

    def call(tool, **args):
        r = command("call", *rec, tool, json.dumps(args))
        assert r["ok"] is True, r
        return r["result"]

    def approve():
        r = command("submit", *rec)
        assert r["passed"] is True, [(f["check"], f["rule"], f["message"]) for f in r["failures"]]
        return command("verdict", *rec, "approve")["next"]
    call("set_panel", **PANEL)
    approve()
    call("set_ears", **EARS)
    approve()
    call("add_cutout_row", prefix="p", count=3, x=46, y=12, w=14.5, h=10, pitch=16)
    approve()
    call("add_legend_row", prefix="n", owner="p", count=3, x=53.25, y=26, pitch=16, size=2)
    approve()
    call("check_parts", list="vendor: Example\nmodel: SW-48\n- port: sfp | count: 3 | form: single | face: front\n")
    call("set_group", id="sfp-plus", term="Port", role="traffic", attrs={"media": "sfp-plus", "speed": "10g"})
    call("fill_cutouts", ids=["p1", "p2", "p3"], ref="std/sfp@1", group="sfp-plus")
    assert approve() == "rear-panel"

    # the rear: no figure of it, no opening in its metal, a legend for its one supply slot, and the slot as a bay
    figure = tmp_path / "rear.png"
    __import__("test_proposal_review").png(figure, 4700, 700)
    chosen = command("call", *rec, "--figure", figure, "choose_figure", json.dumps(REAR))["result"]
    assert chosen["face"] == "rear" and chosen["figure"]["file"] == str(figure)
    call("underlay_set_scale", fit=[{"a": {"x": 100, "y": 50}, "b": {"x": 4500, "y": 50}, "mm": 440}],
         proof={"a": {"x": 100, "y": 50}, "b": {"x": 100, "y": 486}, "mm": 43.6})
    call("underlay_orthographic", box=[100, 50, 4500, 486], width=440, height=43.6)
    call("underlay_set_origin", x=100, y=50)
    assert approve() == "rear-cutouts"
    call("no_cutouts", reason="The rear is one supply slot and a blank plate, install guide figure 6.")
    assert approve() == "rear-silkscreen"
    call("set_legend", id="psu-label", text="PSU 1", x=393.6, y=1.8, size=1.6, **{"for": "psu-1"})
    assert approve() == "rear-components"
    parts = call("check_parts", list="vendor: Example\nmodel: SW-48\n- part: common/psu-ac-650 | count: 1 | face: rear\n")
    assert [(l["group"], l["ref"]) for l in parts["lines"]] == [("in-library", PSU)]
    call("set_group", id="psus", term="PSU", role="service")
    call("set_bay", **{**PSU_BAY, "y": 2.6})
    assert approve() == "faces"
    for face in ("top", "bottom", "left", "right"):
        call("state_face", face=face, empty=SEARCHED.replace("top", face))
    assert approve() == "audit"

    assert call("cite_ports", face="front", ids=["p1", "p2", "p3"], document=SHEET, page=2, where="Figure 1")["left"] == 0
    assert call("finish_proposal", maturity="modelled")["maturity"] == "modelled"
    passed = command("submit", *rec)
    assert passed["passed"] is True, [(f["check"], f["rule"], f["message"]) for f in passed["failures"]]
    status = command("status", *rec)
    assert status["finished"]["clean"] is True and set(status["finished"]["faces"].values()) == {"built", "stated"}
    assert status["finished"]["unchecked"] == [{"face": "front", "says": "Not checked against a drawing: there is no "
                                                "face-on figure (the datasheet has only a three-quarter photograph)."}]

    # the proposal the audit passed: lint finds no error in it at maturity modelled, and it says modelled itself
    files = command("files", *rec, "--out", tmp_path / "library")["files"]
    import yaml
    dev = yaml.safe_load(files[0]["text"])
    assert dev["maturity"] == "modelled" and list(dev["views"]) == ["front", "rear", "top", "bottom", "left", "right"]
    lint = subprocess.run([__import__("sys").executable, "-m", "portrayal.proposal", "--library", "library", "--schemas", "spec/schemas"],
                          input=json.dumps(files), capture_output=True, text=True, cwd=ROOT,
                          env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "spec" / "tools")})
    assert [x for x in json.loads(lint.stdout)["problems"] if x["severity"] == "error"] == []

    # the audit's review page: every port by name beside its source, each face beside its source, and the 3D
    page = tmp_path / "audit.html"
    shown = command("review", *rec, "--out", page)
    assert [s["id"] for s in shown["shows"]] == ["ports-by-name", "faces-beside-sources", "device-3d", "proposal-state"]
    assert not any(s.get("undrawn") for s in shown["shows"])
    html = page.read_text()
    assert '<table data-ports="3">' in html
    assert f"<tr><th>Port 1</th><td>p1</td><td>front</td><td>std/sfp@1</td><td>{SHEET}, page 2, Figure 1</td></tr>" in html
    # the rear is beside its figure over the same millimetres; the front has none and says so
    assert '<div class="pair" data-face="rear" data-figure="matched">' in html and figure.as_uri() in html
    assert '<div class="pair" data-face="front" data-figure="none">' in html
    assert "<th>Finished as</th><td>modelled: a clean proposal</td>" in html
    # all six faces are drawn, which is what the 3D object is built from
    assert "The 3D object needs all six faces" not in html and "data-three" in html
    assert command("verdict", *rec, "approve") == {"ok": True, "approved": True, "next": None}
    assert command("status", *rec)["stage"] is None



# ---- the published index says which opening a part composes (#1996) ---------------

@pytest.mark.heavy
def test_the_published_index_says_which_opening_a_part_composes_so_a_page_centres_it_as_the_checkout_does():
    # a cage under a lamp band is centred by the opening it composes, not by its footprint (L39). The checkout
    # reads that from the contracts; a page reads components.json, so the index has to say it too
    import onebuild
    index = json.loads((onebuild.components_index() / "components.json").read_text())["components"]
    by_ref = {f"{c['ns']}/{c['name']}@{c['major'][1:]}": c for c in index}
    cage = proposal_stages.component("common/qsfp28-cage@3", ROOT / "library")
    assert cage["opening"] == {"at": [0.25, 4.2], "size": [18.5, 9.58]}
    assert by_ref["common/qsfp28-cage@3"]["opening"] == cage["opening"]
    # a part that is its own opening publishes none, and the checkout answers none
    assert "opening" not in by_ref["std/sfp@1"] and "opening" not in proposal_stages.component("std/sfp@1", ROOT / "library")
    # every part the index gives an opening is one the checkout gives the same
    with_opening = [r for r, c in by_ref.items() if "opening" in c]
    assert len(with_opening) > 5
    for r in with_opening[:25]:
        assert proposal_stages.component(r, ROOT / "library")["opening"] == by_ref[r]["opening"], r



# ---- the modelling skill follows the same procedure (#1993, ADR 0004) -----------

SKILL = ROOT / ".claude" / "skills" / "portrayal-model-device" / "SKILL.md"


def test_the_skill_runs_the_stage_command_stops_at_a_review_and_holds_no_stage_instructions_of_its_own():
    skill = SKILL.read_text()
    flat = " ".join(skill.split())
    for verb in ("start", "status", "call", "submit", "review", "verdict", "check", "reopen", "pins"):
        assert f"stage.mjs {verb}" in skill, verb
    # a stage is reopened only on the person's word, and the check runs with no record
    assert "only the person reopens a stage" in flat.lower()
    assert "proposal_stages --check" in skill
    # the device is named by the first stage's tool, never on the command line
    assert "--vendor" not in skill and "--underlay" not in skill and "stage.mjs underlay" not in skill
    assert "--figure <page.png> choose_figure" in skill
    # the skill stops at a stage review and waits for the verdict in the chat
    assert "stop and wait for the answer in the chat" in flat.lower()
    assert "notes send you back into the same stage" in flat.lower()
    # what a stage asks is read from the definitions, never written into the skill
    for stage in definitions()["stages"]:
        sentences = [line.strip() for line in stage["instructions"].splitlines() if len(line.strip()) >= 40]
        assert len(sentences) > 10, stage["id"]          # the section is really there to compare
        assert [line for line in sentences if line in skill] == [], stage["id"]
        for told in [stage["produces"], *(c["says"] for c in stage["checks"]), *(t["description"] for t in stage["tools"])]:
            assert " ".join(told.split()) not in flat, told
        # nor the stage's own gate: that row of the skill's table sends the reader to the command
        (row,) = [line for line in skill.splitlines()
                  if line.startswith("|") and line.split("|")[2].strip() == stage["title"].lower()]
        assert "stage.mjs status" in row, row
        assert [rule for c in stage["checks"] for rule in c.get("lint", []) if re.search(rf"\b{rule}\b", row)] == [], row
        # and the row asks no question of its own: what a stage asks is the definition's to say
        assert "?" not in row, row
    # Gate 4a is the audit stage's checks, so its row sends the reader to the command and lists none of them
    (whole,) = [line for line in skill.splitlines() if line.startswith("| 4a |")]
    assert "stage.mjs status" in whole and "L15" not in whole and "silkscreen" not in whole, whole
    # the rules every connection gives its AI are read from the command too
    assert "`rules`" in skill
    for rule in definitions()["agent"]["rules"]:
        assert rule["says"] not in flat, rule["id"]


@pytest.mark.heavy
@needs_node
def test_status_gives_the_rules_every_agent_connection_states_and_the_rears_sentence_in_a_rear_stage(tmp_path):
    agent = definitions()["agent"]
    rec = ("--record", tmp_path / "record.json")
    started(rec)
    assert command("status", *rec)["rules"] == [r["says"] for r in agent["rules"]]
    # the kit says which sentence a rear stage adds; the command prints the rules with it
    from_kit = subprocess.run(
        ["node", "--input-type=module", "-e",
         "import {agentRules} from './kit/proposal.js'; import {checkoutStages} from './spec/tools/stage.mjs';"
         "const s = checkoutStages(); const r = agentRules(s, s.stages.find(x => x.id === 'rear-panel'));"
         "console.log(JSON.stringify(r.rear));"], capture_output=True, text=True, cwd=str(ROOT), timeout=120)
    assert from_kit.returncode == 0, from_kit.stderr
    assert json.loads(from_kit.stdout) == agent["rear"]


def test_the_skill_says_how_a_proposal_zip_from_the_page_is_taken_into_a_checkout():
    skill = SKILL.read_text()
    head = "## Taking in a proposal from the Add a device page"
    assert head in skill
    section = " ".join(skill.split(head)[1].split("\n## ")[0].split())
    # the record is replayed first, against the files it came with, and written into the checkout
    assert "stage.mjs replay --record <unzipped>/record.json --proposal <unzipped> --out library" in section
    # then the same Submit steps as any other device; the section does not repeat them
    assert skill.index("## Build in stages") < skill.index(head) < skill.index("## Submit: the steps after Gate 5")
    assert "Submit steps" in section and "devicelock" not in section and "publish.sh" not in section
    # what the zip says a maintainer has to look at
    for said in ("SUBMISSION.md", "shared candidate", "new standard needed", "Not checked against a drawing", "draft"):
        assert said in section, said
    # and the sign-off is still the human contributor's
    assert "Signed-off-by" in section


def test_the_submit_steps_stay_in_the_skill_after_the_staged_procedure():
    skill = SKILL.read_text()
    assert skill.index("## Build in stages") < skill.index("## Submit: the steps after Gate 5")
    submit = skill[skill.index("## Submit: the steps after Gate 5"):skill.index("## How the method is written")]
    steps = [line.split("|")[2].strip() for line in submit.splitlines() if re.match(r"\| \d \|", line)]
    assert steps == ["Up to date", "The lock", "The exports", "The changelog", "The tests", "Preflight",
                     "The sign-off", "The description"]
    # only the human agrees to the Developer Certificate of Origin
    assert "an assistant asks the contributor to read it and to say they agree" in " ".join(submit.split())
    # and the submit steps are not a build stage
    assert "devicelock" not in SOURCE.read_text() and "changelog" not in SOURCE.read_text()

