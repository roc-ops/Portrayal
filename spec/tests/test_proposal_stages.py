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
    assert [s["id"] for s in doc["stages"]] == ["panel"]
    for s in doc["stages"]:
        assert s["title"] and s["produces"] and s["instructions"].strip(), s["id"]
        assert s["tools"] and s["checks"] and s["review"]["shows"], s["id"]
        for t in s["tools"]:
            assert t["name"] and t["description"] and t["inputSchema"]["type"] == "object", t
        for c in s["checks"]:
            assert c["id"] and c["says"] and c["lint"], c
    assert doc["attempts"] == 3


def test_the_panel_instructions_are_the_guides_panel_section_and_not_a_second_copy():
    panel = definitions()["stages"][0]
    assert panel["instructions"] == proposal_prompts.section(GUIDE.read_text(), "Stage 1: the panel").strip()
    # the section is really there, so this is not two empty strings agreeing
    assert "The rack face is not the chassis" in panel["instructions"]
    # and the source names the heading, it does not carry the text
    assert "The rack face is not the chassis" not in SOURCE.read_text()
    assert "guide: 'Stage 1: the panel'" in SOURCE.read_text()


def test_a_guide_that_loses_the_section_stops_the_build():
    with pytest.raises(ValueError, match="Stage 1: the panel"):
        proposal_stages.stages(SOURCE.read_text(), "# Modelling a device\n\n## Stage 2: the cutouts\n")


@pytest.mark.parametrize("drop", ["produces", "output", "instructions", "tools", "checks", "review"])
def test_a_stage_missing_a_part_of_its_definition_is_refused(drop):
    import yaml
    doc = yaml.safe_load(SOURCE.read_text())
    del doc["stages"][0][drop]
    with pytest.raises(ValueError, match=f"panel.*{drop}"):
        proposal_stages.stages(yaml.safe_dump(doc), GUIDE.read_text())


def test_a_stage_says_which_keys_of_the_device_are_its_output_and_they_are_read_from_a_file():
    doc = definitions()
    assert doc["stages"][0]["output"] == [
        "chassis.width", "chassis.height", "chassis.depth", "chassis.ru", "chassis.mount", "views.front.size"]
    text = ("name: sw-48\nchassis:\n  width: 440\n  height: 43.6\n  depth: 300\n  ru: 1\n"
            "views:\n  front:\n    size: {w: 440, h: 43.6}\n    silkscreen: []\n")
    files = [{"box": "device", "path": "example/sw-48/device.yaml", "text": text}]
    assert proposal_stages.outputs(files, doc) == {"panel": {
        "chassis.width": 440, "chassis.height": 43.6, "chassis.depth": 300, "chassis.ru": 1,
        "chassis.mount": None, "views.front.size": {"w": 440, "h": 43.6}}}
    # a file that does not parse has no output to protect or compare; lint's L0 says why
    files[0]["text"] = "chassis: [unclosed\n"
    assert proposal_stages.outputs(files, doc) == {"panel": None}
    assert proposal_stages.outputs([], doc) == {"panel": None}


# ---- the staged build, driven with scripted calls ------------------------------

SCRIPT = ROOT / "spec" / "tests" / "js" / "proposal-stages.mjs"
COMMAND = ROOT / "spec" / "tools" / "stage.mjs"
DEVICE = {"vendor": "example", "name": "sw-48", "manufacturer": "Example", "model": "SW-48"}
PANEL = {"width": 440, "height": 43.6, "depth": 300, "ru": 1,
         "source": "datasheet page 3, the dimensions row: 440 x 43.6 x 300 mm"}
NO_RU = {k: v for k, v in PANEL.items() if k != "ru"}

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def call(tool="set_panel", **args):
    return {"do": "call", "tool": tool, "args": args or PANEL}


CLEAN = []
L125 = [{"box": "device", "path": "example/sw-48/device.yaml", "line": None, "severity": "warning", "rule": "L125",
         "meaning": "a device says how it is installed", "hint": "give a rack device its `ru`",
         "message": "a rack device states `ru`."},
        # a rule the panel stage does not list, which must not fail it
        {"box": "device", "path": "example/sw-48/device.yaml", "line": None, "severity": "warning", "rule": "L45",
         "meaning": "a face draws something", "hint": "draw it", "message": "front: the face declares a size and nothing else"}]


def run(steps, device=DEVICE, doc=None, lint=None, outputs=False):
    """One scripted session in Node. Returns what each step returned, in order.
    `lint` scripts what each successive check is told (a list of problem lists);
    left out, the checks run the library's lint on this checkout."""
    case = {"device": device, "steps": steps}
    if lint is not None:
        case["lint"] = lint
    if outputs:
        case["outputs"] = True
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


@needs_node
def test_the_open_stage_gives_its_tools_and_a_call_writes_the_panel_into_the_proposal():
    stage, tools, before, made, files = run([
        {"do": "stage"}, {"do": "tools"}, {"do": "files"}, call(), {"do": "files"}])
    panel = definitions()["stages"][0]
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
    unknown, negative, missing, extra, inherited, files = run([
        call("add_cutout", x=1), call(**{**PANEL, "width": -5}),
        call(width=440, height=43.6, depth=300), call(**{**PANEL, "colour": "red"}),
        call("constructor", x=1), {"do": "files"}])
    assert inherited["ok"] is False and inherited["refused"].startswith("There is no tool named constructor")
    assert unknown == {"ok": False, "refused":
                       "There is no tool named add_cutout. The open stage is the panel stage; its tools are: set_panel."}
    assert negative == {"ok": False, "refused": "set_panel: `width` must be more than 0, got -5."}
    assert missing["ok"] is False and missing["refused"].startswith("set_panel: `source` is required")
    assert extra["ok"] is False and "there is no `colour`" in extra["refused"]
    assert files == []          # a refused call changes nothing


@needs_node
def test_a_review_opens_when_the_checks_pass_and_an_approval_closes_and_protects_the_stage():
    _, submitted, review, tools, waiting, approved, stage, late, files = run([
        call(), {"do": "submit"}, {"do": "review"}, {"do": "tools"}, call(**{**PANEL, "width": 441}),
        {"do": "verdict", "approved": True}, {"do": "stage"}, call(**{**PANEL, "width": 442}), {"do": "files"}],
        lint=[CLEAN])
    shows = definitions()["stages"][0]["review"]["shows"]
    assert submitted == {"ok": True, "passed": True, "failures": [],
                         "review": {"stage": "panel", "passed": True, "failures": [], "shows": shows, "attempts": 0}}
    assert review == submitted["review"]
    assert tools == []
    assert waiting == {"ok": False, "refused":
                       "The panel stage is waiting for its stage review. Wait for the verdict before changing it."}
    assert approved == {"ok": True, "approved": True, "next": None}
    assert stage is None
    assert late == {"ok": False, "refused":
                    "set_panel belongs to the panel stage, which is approved and protected, so it cannot be changed."}
    assert "width: 440\n" in files[0]["text"]       # neither refused call moved the panel


@needs_node
def test_a_review_does_not_open_while_a_check_fails_and_the_failures_say_which_rule():
    # the library's own lint, on this checkout: a rack device with no `ru` is L125
    _, failed, review, verdict, stage, _, passed = run([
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
    (failed,) = run([{"do": "submit"}])
    assert failed["passed"] is False and failed["review"] is None
    assert failed["failures"][0]["message"] == "Nothing has been built in the panel stage yet. Its tools are: set_panel."


@needs_node
def test_after_the_attempt_limit_the_review_opens_with_the_failures_listed_and_cannot_be_approved():
    _, one, two, three, review, approve, notes, stage = run([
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
    _, _, noted, tools, moved, again, approved = run([
        call(), {"do": "submit"}, {"do": "verdict", "notes": "about 2 mm too wide"}, {"do": "tools"},
        call(**{**PANEL, "width": 438}), {"do": "submit"}, {"do": "verdict", "approved": True}],
        lint=[CLEAN, CLEAN])
    assert noted["ok"] is True and noted["approved"] is False
    assert [t["name"] for t in tools] == ["set_panel"]
    assert moved["result"]["front"] == {"w": 438, "h": 43.6}
    assert again["passed"] is True and approved["approved"] is True


@needs_node
def test_the_action_record_lists_calls_and_verdicts_and_replaying_it_gives_the_same_proposal():
    steps = [call(**NO_RU), call("add_cutout", x=1), {"do": "submit"}, call(), {"do": "submit"},
             {"do": "verdict", "notes": "about 2 mm too wide"}, call(**{**PANEL, "width": 438}),
             {"do": "submit"}, {"do": "verdict", "approved": True}]
    # three checks are scripted, so the replay is shown to ask lint nothing
    *_, files, record, replayed = run(steps + [{"do": "files"}, {"do": "record"}, {"do": "replay"}],
                                      lint=[L125, CLEAN, CLEAN])
    assert record["format"] == 1
    assert record["device"] == {**DEVICE, "profile": "networking"}
    assert [(a["stage"], a["type"]) for a in record["actions"]] == [
        ("panel", "call"), ("panel", "call"), ("panel", "submit"), ("panel", "call"), ("panel", "submit"),
        ("panel", "verdict"), ("panel", "call"), ("panel", "submit"), ("panel", "verdict")]
    first, refused, failed = record["actions"][:3]
    assert (first["tool"], first["args"], first["ok"]) == ("set_panel", NO_RU, True)
    assert refused["ok"] is False and refused["refused"].startswith("There is no tool named add_cutout")
    assert failed["passed"] is False and failed["review"] is False and failed["failures"][0]["rule"] == "L125"
    assert record["actions"][5] == {"stage": "panel", "type": "verdict", "approved": False, "notes": "about 2 mm too wide"}
    assert record["actions"][-1] == {"stage": "panel", "type": "verdict", "approved": True}
    # the proposal the replay builds is the one the session built, and it is a real one
    assert "width: 438\n" in files[0]["text"]
    assert replayed == {"files": files, "record": record, "stage": None}


@needs_node
def test_a_record_whose_call_no_longer_answers_as_recorded_does_not_replay():
    _, record = run([call(), {"do": "record"}], lint=[])
    record["actions"][0]["result"]["front"]["w"] = 999
    p = subprocess.run(["node", str(SCRIPT)], capture_output=True, text=True, cwd=ROOT, timeout=300,
                       input=json.dumps({"stages": definitions(), "cases": {"case": {
                           "device": DEVICE, "steps": [{"do": "replay", "record": record}]}}}))
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    (step,) = out["results"]["case"]["steps"]
    assert "action 1 of 1 does not replay: set_panel now answers" in step["threw"]


@needs_node
def test_a_definition_that_names_a_tool_the_kit_does_not_have_is_refused():
    doc = definitions()
    doc["stages"][0]["tools"][0]["name"] = "set_bezel"
    p = subprocess.run(["node", str(SCRIPT)], capture_output=True, text=True, cwd=ROOT, timeout=300,
                       input=json.dumps({"stages": doc, "cases": {"case": {"device": DEVICE, "steps": []}}}))
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    assert "stage panel names the tool set_bezel, which this kit does not have" in out["results"]["case"]["error"]


# ---- a file edited by hand (#1993) ---------------------------------------------
# The procedure does not fix how an edit is made (ADR 0004): the page calls
# tools, the skill may edit device.yaml. The edited file goes in with `submit`.

def edited(text_from, old="width: 440\n", new="width: 438\n"):
    assert old in text_from
    return [{"box": "device", "path": "example/sw-48/device.yaml", "text": text_from.replace(old, new)}]


@needs_node
def test_a_file_edited_by_hand_is_submitted_in_place_of_what_the_tools_wrote_and_replays():
    _, (written,) = run([call(), {"do": "files"}], lint=[])
    mine = edited(written["text"])
    _, submitted, files, record, replayed = run([
        call(), {"do": "submit", "files": mine}, {"do": "files"}, {"do": "record"}, {"do": "replay"}], lint=[CLEAN])
    assert submitted["passed"] is True and submitted["review"]["stage"] == "panel"
    assert files == mine
    assert [a["type"] for a in record["actions"]] == ["call", "edit", "submit"]
    assert record["actions"][1] == {"stage": "panel", "type": "edit", "files": mine}
    assert replayed == {"files": mine, "record": record, "stage": replayed["stage"]}
    assert replayed["stage"]["state"] == "review"


@needs_node
def test_a_hand_edit_that_is_not_this_builds_device_is_refused_and_changes_nothing():
    other = [{"box": "device", "path": "example/other/device.yaml", "text": "name: other\n"}]
    _, wrong, shape, files, record = run([
        call(), {"do": "submit", "files": other}, {"do": "submit", "files": [{"path": "x"}]},
        {"do": "files"}, {"do": "record"}], lint=[])
    assert wrong == {"ok": False, "refused":
                     "A hand edit hands in this build's one device, a device box at example/sw-48/device.yaml."}
    assert shape == {"ok": False, "refused": "The files of a hand edit are a list of {box, path, text}."}
    assert "width: 440\n" in files[0]["text"]
    assert [a["type"] for a in record["actions"]] == ["call"]


# ---- an approved stage is protected from a hand edit (#1993) --------------------

APPROVED = [call(), {"do": "submit"}, {"do": "verdict", "approved": True}]


@needs_node
def test_a_check_fails_when_an_approved_stages_output_changed_and_says_what_moved():
    *_, files = run(APPROVED + [{"do": "files"}], lint=[CLEAN], outputs=True)
    text = files[0]["text"]
    note = edited(text, "confidence: datasheet", "confidence: drawing")      # not the panel's output
    *_, same, moved, elsewhere, record = run(APPROVED + [
        {"do": "check"}, {"do": "check", "files": edited(text)}, {"do": "check", "files": note}, {"do": "record"}],
        lint=[CLEAN], outputs=True)
    assert same == {"ok": True, "passed": True, "failures": [], "approved": ["panel"]}
    assert moved["ok"] is True and moved["passed"] is False and moved["approved"] == ["panel"]
    assert [f["message"] for f in moved["failures"]] == [
        "The panel stage is approved and its chassis.width changed from 440 to 438. "
        "Reopen the panel stage to change it."]
    assert moved["failures"][0]["check"] == "approved-output" and moved["failures"][0]["stage"] == "panel"
    assert elsewhere["passed"] is True
    # a check is a question; it is not part of how the proposal was built
    assert [a["type"] for a in record["actions"]] == ["call", "submit", "verdict"]
    assert record["actions"][1]["output"]["chassis.width"] == 440


# ---- the checkout command ------------------------------------------------------

def command(*args, ok=True, status=0):
    p = subprocess.run(["node", str(COMMAND), *map(str, args)], capture_output=True, text=True, cwd=ROOT, timeout=300)
    if not ok:
        assert p.returncode == 2, p.stdout
        return p.stderr
    assert p.returncode == status, p.stderr[-3000:]
    return json.loads(p.stdout)


START = ("--vendor", "example", "--name", "sw-48", "--manufacturer", "Example", "--model", "SW-48")


@needs_node
def test_the_checkout_command_and_the_module_read_the_same_definition(tmp_path):
    # what the build ships to the page, and what the module makes of it
    shipped = proposal_stages.build(tmp_path)
    assert json.loads((tmp_path / "proposal" / "stages.json").read_text()) == shipped
    (in_module,) = run([{"do": "stage"}], doc={"bundleUrl": (tmp_path / "proposal").as_uri() + "/"})
    assert in_module["instructions"] == shipped["stages"][0]["instructions"]
    # what the command reads in a checkout, and what it tells the skill
    assert command("definition") == shipped
    record = tmp_path / "record.json"
    started = command("start", "--record", record, "--vendor", "example", "--name", "sw-48",
                      "--manufacturer", "Example", "--model", "SW-48")
    assert started["stage"] == in_module
    assert started["stage"]["instructions"] == shipped["stages"][0]["instructions"] != ""


@needs_node
def test_the_checkout_command_runs_the_panel_stage_to_an_approval_and_writes_the_proposal(tmp_path):
    record = tmp_path / "record.json"
    rec = ("--record", record)
    command("start", *rec, "--vendor", "example", "--name", "sw-48", "--manufacturer", "Example", "--model", "SW-48")
    assert "already holds a build" in command("start", *rec, "--vendor", "example", "--name", "sw-48",
                                              "--manufacturer", "Example", "--model", "SW-48", ok=False)
    made = command("call", *rec, "set_panel", json.dumps(PANEL))
    assert made["result"]["front"] == {"w": 440, "h": 43.6}
    submitted = command("submit", *rec)           # the library's own lint, on this checkout
    assert submitted["passed"] is True and submitted["review"]["stage"] == "panel"
    status = command("status", *rec)              # a new process finds the review still waiting
    assert status["stage"]["state"] == "review" and status["review"] == submitted["review"]
    assert command("verdict", *rec, "notes", "about 2 mm too wide")["approved"] is False
    command("call", *rec, "set_panel", json.dumps({**PANEL, "width": 438}))
    assert command("submit", *rec)["passed"] is True
    assert command("verdict", *rec, "approve") == {"ok": True, "approved": True, "next": None}
    late = command("call", *rec, "set_panel", json.dumps(PANEL))
    assert late["ok"] is False and "approved and protected" in late["refused"]
    out = tmp_path / "library"
    files = command("files", *rec, "--out", out)["files"]
    written = out / "devices" / "example" / "sw-48" / "device.yaml"
    assert written.read_text() == files[0]["text"]
    assert "width: 438\n" in written.read_text()
    kinds = [a["type"] for a in json.loads(record.read_text())["actions"]]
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
    command("start", *rec, *START)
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
    assert command("check", *rec, "--from", lib) == {"ok": True, "passed": True, "failures": [], "approved": ["panel"]}
    device.write_text(device.read_text().replace("depth: 310\n", "depth: 320\n"))
    failed = command("check", *rec, "--from", lib, status=1)
    assert failed["passed"] is False
    assert [f["message"] for f in failed["failures"]] == [
        "The panel stage is approved and its chassis.depth changed from 310 to 320. Reopen the panel stage to change it."]
    assert "give --from" in command("check", *rec, ok=False)
    assert "no device.yaml" in command("check", *rec, "--from", tmp_path / "nowhere", ok=False)


# ---- the modelling skill follows the same procedure (#1993, ADR 0004) -----------

SKILL = ROOT / ".claude" / "skills" / "portrayal-model-device" / "SKILL.md"


def test_the_skill_runs_the_stage_command_stops_at_a_review_and_holds_no_stage_instructions_of_its_own():
    skill = SKILL.read_text()
    flat = " ".join(skill.split())
    for verb in ("status", "submit", "review", "verdict", "check"):
        assert f"stage.mjs {verb}" in skill, verb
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
        assert [rule for c in stage["checks"] for rule in c["lint"] if re.search(rf"\b{rule}\b", row)] == [], row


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

