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
    assert [s["id"] for s in doc["stages"]] == ["sources", "panel", "ears", "cutouts"]
    for s in doc["stages"]:
        assert s["title"] and s["produces"] and s["instructions"].strip(), s["id"]
        assert s["tools"] and s["checks"] and s["review"]["shows"], s["id"]
        for t in s["tools"]:
            assert t["name"] and t["description"] and t["inputSchema"]["type"] == "object", t
        for c in s["checks"]:
            kinds = [k for k in ("lint", "facts", "device", "figure", "ears") if c.get(k)]
            assert c["id"] and c["says"] and len(kinds) == 1, c
    assert doc["attempts"] == 3


def test_the_sources_stage_is_the_guides_section_on_sources_and_owns_the_facts_and_the_underlay():
    sources = definitions()["stages"][0]
    assert sources["instructions"] == proposal_prompts.section(
        GUIDE.read_text(), "Before you draw anything: sort the sources").strip()
    names = [t["name"] for t in sources["tools"]]
    assert names == ["list_sources", "read_page", "look_at_page", "set_device", "set_fact", "set_gap",
                     "choose_figure", "no_figure", "underlay_set_scale", "underlay_measure",
                     "underlay_orthographic", "underlay_set_origin", "underlay_shift", "underlay_rescale",
                     "underlay_status"]
    tools = {t["name"]: t["inputSchema"] for t in sources["tools"]}
    # a fact is never stated without the document and the page it was read on
    for name in ("set_device", "set_fact", "choose_figure"):
        assert {"document", "page"} <= set(tools[name]["required"]), name
    assert [c["id"] for c in sources["checks"]] == ["facts-stated", "fixed-device", "figure-settled"]
    assert [s["id"] for s in sources["review"]["shows"]] == ["facts-table", "figure-alignment"]


def test_measuring_is_a_tool_of_every_stage_that_draws_and_is_defined_once():
    sources, panel, _, cutouts = definitions()["stages"]
    by_name = {t["name"]: t for t in sources["tools"]}
    assert [t["name"] for t in panel["tools"]] == ["set_panel", "underlay_measure", "underlay_status"]
    assert panel["tools"][1:] == [by_name["underlay_measure"], by_name["underlay_status"]]
    assert cutouts["tools"][-2:] == panel["tools"][1:]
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
        "cutouts": {"views.front.panel.cutouts": None}}
    # a file that does not parse has no output to protect or compare; lint's L0 says why
    files[0]["text"] = "chassis: [unclosed\n"
    nothing = {"sources": None, "panel": None, "ears": None, "cutouts": None}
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
    assert chosen == {"ok": True, "result": {"figure": {**CHOOSE, **FIGURE}, "use": "unsettled"}}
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
    assert none["result"] == {"figure": None, "unchecked": mark}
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
    assert dev["chassis"] == {"width": 440, "height": 43.6, "depth": 300, "ru": 1}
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
                         "review": {"stage": "panel", "passed": True, "failures": [], "shows": shows, "attempts": 0}}
    assert review == submitted["review"]
    assert tools == []
    assert waiting == {"ok": False, "refused":
                       "The panel stage is waiting for its stage review. Wait for the verdict before changing it."}
    assert approved == {"ok": True, "approved": True, "next": "ears"}
    assert stage["id"] == "ears"
    assert late == {"ok": False, "refused":
                    "set_panel belongs to the panel stage, which is approved and protected, so it cannot be changed."}
    assert "width: 440\n" in files[0]["text"]       # neither refused call moved the panel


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
    assert record["format"] == 2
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
    assert "not an action record of format 2 (it is format 1" in step["threw"]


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
        "set_cutout", "add_cutout_row", "move_cutouts", "remove_cutouts", "underlay_measure", "underlay_status"]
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
                       "There is no stage named bezel. The stages are: sources, panel, ears, cutouts."}
    # the panel's review was waiting: it is closed, and the panel is submitted again later
    assert reopened == {"ok": True, "reopened": "sources", "closed": "panel", "kept": []}
    assert stage["id"] == "sources" and stage["state"] == "open" and review is None
    assert shifted["result"]["placement"]["x"] == -32          # the alignment can be corrected after its approval
    assert panel == {"ok": False, "refused":
                     "set_panel belongs to the panel stage, which is not open yet. "
                     "It opens once the sources stage is approved."}
    assert [(s["id"], s["state"]) for s in stages] == [
        ("sources", "open"), ("panel", "waiting"), ("ears", "waiting"), ("cutouts", "waiting")]
    assert stages[0]["title"] == "The sources and the facts"
    assert {"stage": "panel", "type": "reopen", "reopened": "sources"} in record["actions"]


# every stage approved, with a row of three openings whose last ends at x = 88.75
BUILT = EARED + [call("add_cutout_row", **ROW), {"do": "submit"}, {"do": "verdict", "approved": True}]


@needs_node
def test_reopening_keeps_the_later_stages_checks_them_again_and_returns_only_the_ones_that_fail():
    off = problem("L150", "error", "front: cutout p3 lies outside the face (74.5 to 88.75 on a 80 wide face)")
    done, reopened, kept, narrow, submitted, approved, stages, early, fixed, again, last, end, record, replayed = run([
        *BUILT, {"do": "stage"}, {"do": "reopen", "stage": "panel"}, {"do": "stages"},
        call(**{**PANEL, "width": 80}), {"do": "submit"}, {"do": "verdict", "approved": True}, {"do": "stages"},
        call("add_kit", **KIT), call("remove_cutouts", ids=["p3"]), {"do": "submit"},
        {"do": "verdict", "approved": True}, {"do": "stage"}, {"do": "record"}, {"do": "replay"}],
        # one lint for each submission, however many stages it is read for
        lint=[CLEAN, CLEAN, CLEAN, [off], CLEAN], host={"known": None})[len(BUILT):]
    assert done is None
    assert reopened == {"ok": True, "reopened": "panel", "closed": None, "kept": ["ears", "cutouts"]}
    assert [(s["id"], s["state"]) for s in kept] == [
        ("sources", "approved"), ("panel", "open"), ("ears", "approved"), ("cutouts", "approved")]
    assert narrow["ok"] is True
    # the panel passes its own checks; the review says what approving it will send back
    assert submitted["passed"] is True and submitted["failures"] == []
    later = submitted["review"]["later"]
    assert [(x["stage"], x["passed"]) for x in later] == [("ears", True), ("cutouts", False)]
    assert [(f["check"], f["rule"], f["message"]) for f in later[1]["failures"]] == [
        ("cutouts-on-face", "L150", off["message"])]
    assert approved == {"ok": True, "approved": True, "next": "cutouts", "returned": ["cutouts"]}
    assert [(s["id"], s["state"]) for s in stages] == [
        ("sources", "approved"), ("panel", "approved"), ("ears", "approved"), ("cutouts", "open")]
    # the ears were kept and passed, so they stay protected; the cutouts are open with what they held
    assert early["ok"] is False and "approved and protected" in early["refused"]
    assert fixed["result"] == {"ids": ["p3"], "face": "front", "count": 2}
    assert again["passed"] is True and "later" not in again["review"]
    assert last == {"ok": True, "approved": True, "next": None} and end is None
    # the record holds the reopening and what the later stages answered, so it replays with no lint
    kinds = [(a["stage"], a["type"]) for a in record["actions"][len(BUILT):]]
    assert kinds == [(None, "reopen"), ("panel", "call"), ("panel", "submit"), ("panel", "verdict"),
                     ("cutouts", "call"), ("cutouts", "call"), ("cutouts", "submit"), ("cutouts", "verdict")]
    assert record["actions"][len(BUILT) + 2]["later"] == later
    assert record["actions"][len(BUILT) + 3] == {"stage": "panel", "type": "verdict", "approved": True, "returned": ["cutouts"]}
    assert replayed == {"files": replayed["files"], "record": record, "stage": None}
    assert "width: 80\n" in replayed["files"][0]["text"] and "p3" not in replayed["files"][0]["text"]


@needs_node
def test_a_reopened_stage_may_change_its_output_and_the_stages_kept_after_it_stay_protected():
    *_, files = run([*BUILT, {"do": "files"}], lint=[CLEAN] * 3, outputs=True, host={"known": None})
    text = files[0]["text"]
    *_, open_again, moved, submitted, _, pinned, back = run([
        *BUILT, {"do": "reopen", "stage": "panel"}, call(**{**PANEL, "depth": 310}),
        {"do": "check"}, {"do": "check", "files": edited(text, "at: [46, 12]", "at: [47, 12]")},
        {"do": "submit"}, {"do": "verdict", "approved": True}, {"do": "check"},
        {"do": "check", "files": edited(text, "depth: 300\n", "depth: 300.5\n")}],
        lint=[CLEAN] * 4, outputs=True, host={"known": None})
    # the panel is open, so its depth may move; the cutouts after it are still pinned
    assert open_again == {"ok": True, "passed": True, "failures": [], "approved": ["sources", "ears", "cutouts"]}
    assert [(f["stage"], f["message"][:60]) for f in moved["failures"]] == [
        ("cutouts", "The cutouts stage is approved and its views.front.panel.cuto")]
    assert submitted["review"]["output"]["chassis.depth"] == 310
    # approved again, it is pinned at what its new review showed
    assert pinned["passed"] is True and pinned["approved"] == ["sources", "panel", "ears", "cutouts"]
    assert [f["message"] for f in back["failures"]] == [
        "The panel stage is approved and its chassis.depth changed from 310 to 300.5. Reopen the panel stage to change it."]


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


@needs_node
def test_the_checkout_command_says_what_it_needs():
    assert "give --record" in command("status", ok=False)
    assert "no command" in command("approve", "--record", "nowhere.json", ok=False)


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
    assert status["stage"] is None and [s["state"] for s in status["stages"]] == ["approved"] * 4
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
    assert command("verdict", *rec, "approve") == {"ok": True, "approved": True, "next": None}
    assert command("check", *rec, "--from", lib)["passed"] is True
    assert command("reopen", *rec, "bezel")["refused"].startswith("There is no stage named bezel.")
    assert "give the stage to reopen" in command("reopen", *rec, ok=False)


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

