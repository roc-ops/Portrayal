#!/usr/bin/env python3
"""The build stages of Add a device, written by the build (#1986, spec #1984).

A device is added in build stages, each ending in a stage review (ADR 0004).
The stages are defined once, in `spec/schemas/build-stages.yaml`: what each
produces, its instructions, its tools, its checks and what its review shows.
The instructions are not written there. Each stage names a heading of the
modelling guide, and this reads the section under it, so the guide stays the
one copy of the method. A guide that loses a section stops the build here.

It writes, next to the rest of the proposal bundle:

  proposal/stages.json   {format: 1, attempts, agent: {rules: [{id, says}], rear},
                          stages: [{id, face, title, produces, output,
                          instructions, tools, checks, review}],
                          side-runs: [{id, title, opens, stage, stages}]}

`agent` is what every agent connection tells its AI, stated once beside the
stages: the page's two connections and `stage.mjs status` all read it here.

A side run (#1997) is a short run of stages inside a stage of the device: a
part the library lacks is built in one. `opens` is the tool that starts it and
`stage` the stage of the device that offers that tool.

The kit's staged build (`createStagedBuild` in `@portrayal/kit/proposal`) reads
that file on a page. The checkout command (`spec/tools/stage.mjs`) asks this
module for the same document with `--json`, so a checkout needs no build.

Usage: proposal_stages.py --out library/dist     write proposal/stages.json
       proposal_stages.py --json                 print the document
       proposal_stages.py --outputs              each stage's output in the file set
                                                 read as JSON on stdin
       proposal_stages.py --component std/sfp@1 [--library library]
                                                 the size of a library part, and the
                                                 opening it composes, as JSON
       proposal_stages.py --check pins.json [--library library]
                                                 whether an approved stage's output
                                                 changed, from the pins `stage.mjs pins`
                                                 wrote: no record, no Node, exit 1 on
                                                 a change
"""
import argparse
import json
import re
import sys
from pathlib import Path

import yaml

from portrayal.proposal_prompts import section

REPO = Path(__file__).resolve().parents[3]
SOURCE = REPO / "spec" / "schemas" / "build-stages.yaml"
GUIDE = REPO / "docs" / "modelling-a-device.md"
PARTS = ("title", "produces", "output", "instructions", "tools", "checks", "review")


KINDS = ("lint", "facts", "device", "figure", "ears", "cutouts", "legends", "parts", "part", "faces", "ports", "proposal")
# the face a stage builds: the rear's stages are the front's again, and `all` is a
# stage about the whole device (the other four faces, the audit)
FACES = ("front", "rear", "all")
# what a lint check may be excused by: a mark the parts check gave the part the finding is on
UNLESS = ("new-standard-needed",)


def _stage(raw, guide, defined):
    """One stage of the document. `defined` is every tool an earlier stage
    defined, by name: `same: <name>` offers one of them again."""
    sid = raw.get("id")
    if not sid:
        raise ValueError("a build stage has no id")
    for part in PARTS:
        if not raw.get(part):
            raise ValueError(f"build stage {sid}: no {part}")
    heading = raw["instructions"].get("guide") if isinstance(raw["instructions"], dict) else None
    if not heading:
        raise ValueError(f"build stage {sid}: instructions names no `guide:` heading")
    if not isinstance(raw["output"], list) or any(not isinstance(p, str) or not p for p in raw["output"]):
        raise ValueError(f"build stage {sid}: output is a list of dotted paths into device.yaml")
    tools = []
    for t in raw["tools"]:
        if set(t) == {"same"}:
            if t["same"] not in defined:
                raise ValueError(f"build stage {sid}: `same: {t['same']}` names no tool an earlier stage defines")
            tools.append(defined[t["same"]])
            continue
        if not (t.get("name") and t.get("description") and isinstance(t.get("inputSchema"), dict)):
            raise ValueError(f"build stage {sid}: a tool needs name, description and inputSchema, got {t.get('name')!r}")
        if t["name"] in defined:
            raise ValueError(f"build stage {sid}: the tool {t['name']} is defined twice; a later stage says `same: {t['name']}`")
        defined[t["name"]] = t
        tools.append(t)
    for c in raw["checks"]:
        kinds = [k for k in KINDS if c.get(k)]
        if not (c.get("id") and c.get("says") and len(kinds) == 1 and isinstance(c[kinds[0]], list)):
            raise ValueError(f"build stage {sid}: a check needs id, says and one of {', '.join(KINDS)}, got {c.get('id')!r}")
        if "severity" in c and not (kinds == ["lint"] and c["severity"] == "error"):
            raise ValueError(f"build stage {sid}: check {c['id']}: `severity: error` goes on a lint check, and is the only severity")
        if "unless" in c and not (kinds == ["lint"] and c["unless"] in UNLESS):
            raise ValueError(f"build stage {sid}: check {c['id']}: `unless` goes on a lint check, and is one of {', '.join(UNLESS)}")
    shows = raw["review"].get("shows") if isinstance(raw["review"], dict) else None
    if not shows or any(not (s.get("id") and s.get("says")) for s in shows):
        raise ValueError(f"build stage {sid}: review needs `shows`, each with id and says")
    face = raw.get("face", "front")
    if face not in FACES:
        raise ValueError(f"build stage {sid}: `face` is one of {', '.join(FACES)}, got {face!r}")
    return {
        "id": sid,
        "face": face,
        "title": raw["title"],
        "produces": raw["produces"],
        "output": raw["output"],
        "guide": heading,
        "instructions": section(guide, heading).strip(),
        "tools": tools,
        "checks": raw["checks"],
        "review": {"shows": shows},
    }


def stages(source, guide):
    """The stages document from the text of build-stages.yaml and of the guide."""
    doc = yaml.safe_load(source)
    if doc.get("format") != 1:
        raise ValueError(f"build-stages.yaml is format {doc.get('format')!r}, not 1")
    attempts = doc.get("attempts")
    if not isinstance(attempts, int) or attempts < 1:
        raise ValueError("build-stages.yaml: attempts must be a whole number, 1 or more")
    defined = {}
    out = [_stage(s, guide, defined) for s in doc.get("stages") or []]
    if not out:
        raise ValueError("build-stages.yaml defines no stage")
    ids = [s["id"] for s in out]
    if len(set(ids)) != len(ids):
        raise ValueError(f"build-stages.yaml: a stage id is used twice: {ids}")
    sides = [_side_run(r, guide, defined, out) for r in doc.get("side-runs") or []]
    ids += [s["id"] for r in sides for s in r["stages"]]
    if len(set(ids)) != len(ids):
        raise ValueError(f"build-stages.yaml: a stage of a side run takes an id that is used already: {ids}")
    return {"format": 1, "attempts": attempts, "agent": _agent(doc.get("agent")), "stages": out, "side-runs": sides}


def _agent(raw):
    """What every agent connection tells its AI (ADR 0004): `{rules: [{id,
    says}], rear}`. The page's two connections and `stage.mjs status` read it
    from the stages document, so the rules are stated once. A connection may
    put a sentence inside a quoted shell argument, so none holds a quote mark,
    a backtick or a line break."""
    if not isinstance(raw, dict) or not isinstance(raw.get("rules"), list) or not raw["rules"]:
        raise ValueError("build-stages.yaml: `agent` needs `rules`, what every agent connection tells its AI")
    rules = []
    for r in raw["rules"]:
        if not (isinstance(r, dict) and r.get("id") and isinstance(r.get("says"), str) and r["says"].strip()):
            raise ValueError(f"build-stages.yaml: an agent rule needs id and says, got {r!r}")
        if r["id"] in [x["id"] for x in rules]:
            raise ValueError(f"build-stages.yaml: the agent rule {r['id']} is stated twice")
        rules.append({"id": r["id"], "says": r["says"].strip()})
    rear = raw.get("rear")
    if not isinstance(rear, str) or not rear.strip():
        raise ValueError("build-stages.yaml: `agent` needs `rear`, the sentence a stage that builds the rear adds")
    for said in [*(r["says"] for r in rules), rear]:
        if re.search(r"['\"`\n]", said.strip()):
            raise ValueError(f"build-stages.yaml: an agent sentence holds a quote mark, a backtick or a line break: {said.strip()!r}")
    return {"rules": rules, "rear": rear.strip()}


def _side_run(raw, guide, defined, stages):
    """One side run (#1997): a short run of stages inside a stage of the
    device. Its stages are read as the device's are. `opens` is the tool that
    starts it, which a stage of the device offers and no stage of a run. The
    front's components stage defines it and the rear's offers it again
    (#1996): a part is built for whichever face is being built. `stage` is the
    first stage that offers it."""
    rid = raw.get("id")
    if not (rid and raw.get("title") and raw.get("opens") and raw.get("stages")):
        raise ValueError(f"build-stages.yaml: a side run needs id, title, opens and stages, got {rid!r}")
    holders = [s["id"] for s in stages if any(t["name"] == raw["opens"] for t in s["tools"])]
    if not holders:
        raise ValueError(f"side run {rid}: `opens: {raw['opens']}` is the tool of a stage of the device, "
                         f"and none offers it")
    # a stage of the run may offer a tool of the run again (`same:`), never a tool of the device
    own = {}
    out = []
    for s in raw["stages"]:
        clash = [t["name"] for t in s.get("tools") or [] if t.get("name") in defined]
        if clash:
            raise ValueError(f"side run {rid}: the tool {clash[0]} is defined by a stage of the device already")
        out.append(_stage(s, guide, own))
    defined.update(own)
    return {"id": rid, "title": raw["title"], "opens": raw["opens"], "stage": holders[0], "stages": out}


def _at(doc, path):
    for key in path.split("."):
        if not isinstance(doc, dict) or key not in doc:
            return None
        doc = doc[key]
    return doc


def outputs(files, doc):
    """Each stage's output as a file set states it: `{stage id: {path: value}}`,
    a key the device does not write as None. A stage's value is None when the
    set holds no device box or the box does not parse; lint's L0 says why.

    This is what an approval pins and what the protection of an approved stage
    compares (`createStagedBuild({outputs})` in the kit)."""
    device = None
    boxes = [f for f in files if f.get("box") == "device"]
    if len(boxes) == 1:
        try:
            device = yaml.safe_load(boxes[0]["text"])
        except yaml.YAMLError:
            device = None
    if not isinstance(device, dict):
        return {s["id"]: None for s in doc["stages"]}
    return {s["id"]: {p: _at(device, p) for p in s["output"]} for s in doc["stages"]}


def check(pins, library):
    """Whether an approved stage's output changed, with no record and no Node.

    `pins` is what `stage.mjs pins` wrote: `{format: 1, device, approved:
    {stage id: {path: value}}}`, each stage's output as its review showed it.
    `library` is the folder the device is under (`devices/<vendor>/<name>/`).
    The answer has the shape of the kit's `build.check()`, failure for failure."""
    if pins.get("format") != 1 or not isinstance(pins.get("approved"), dict) or not pins.get("device"):
        raise ValueError("not a pins file of format 1; `stage.mjs pins --out` writes one")
    at = Path(library) / "devices" / pins["device"] / "device.yaml"
    try:
        device = yaml.safe_load(at.read_text())
    except (OSError, yaml.YAMLError):
        device = None
    failures = []

    def fail(stage, message):
        failures.append({"check": "approved-output", "stage": stage, "rule": None, "severity": "error", "line": None,
                         "says": "The output of an approved stage does not change unless the stage is reopened.",
                         "message": message, "hint": None})

    def said(value):
        return json.dumps(value, separators=(",", ":"), ensure_ascii=False)

    for stage, was in pins["approved"].items():
        head = f"The {stage} stage is approved"
        if not isinstance(device, dict):
            fail(stage, f"{head}, and the device file can no longer be read to compare its output.")
            continue
        for key, value in was.items():
            now = _at(device, key)
            if now != value:
                fail(stage, f"{head} and its {key} changed from {said(value)} to {said(now)}. "
                            f"Reopen the {stage} stage to change it.")
    return {"ok": True, "passed": not failures, "failures": failures, "approved": list(pins["approved"])}


def component(ref, library):
    """What a library part is, for a tool that centres it in an opening:
    `{ref, class, conforms, size: {w, h}, opening?}`, or None when `library`
    holds no such part. `opening` is `{at: [x, y], size: [w, h]}` in the part's
    own frame for a part that composes its opening (a cage under a lamp band):
    the library's lint centres THAT on the hole (L39), so the tool does too."""
    from portrayal import lint

    roots = [Path(library)]
    at = lint.resolve_component(ref, roots)
    if at is None:
        return None
    try:
        doc = yaml.safe_load(Path(at).read_text()) or {}
    except (OSError, yaml.YAMLError):
        return None
    size = doc.get("size") or {}
    if size.get("w") is None or size.get("h") is None:
        return None
    out = {"ref": ref, "class": doc.get("class"), "conforms": doc.get("conforms"),
           "size": {"w": size["w"], "h": size["h"]}}
    ap = opening(ref, roots)
    if ap:
        out["opening"] = ap
    return out


def opening(ref, roots):
    """The opening a library part composes, `{at: [x, y], size: [w, h]}` in the
    part's own frame, or None for a part that is its own opening. It is lint's
    own reading (`_composed_aperture`), so a tool that centres a part and the
    rule that checks it (L39) cannot disagree. `components_index.py` publishes
    it as `opening`, which is how a page with no contracts on disk reads it."""
    from portrayal import lint

    # lint reads the registry of standards when it runs as a command; here it is read the same way
    if not lint.STANDARDS:
        lint.STANDARDS.update(yaml.safe_load((REPO / "spec" / "schemas" / "standards.yaml").read_text())["standards"])
    ap = lint._composed_aperture(ref, [Path(r) for r in roots])
    if not ap:
        return None
    (aw, ah), (ax, ay) = ap
    return {"at": [ax, ay], "size": [aw, ah]}


def read(source=SOURCE, guide=GUIDE):
    return stages(Path(source).read_text(), Path(guide).read_text())


def build(out, source=SOURCE, guide=GUIDE):
    out = Path(out) / "proposal"
    out.mkdir(parents=True, exist_ok=True)
    doc = read(source, guide)
    (out / "stages.json").write_text(json.dumps(doc, indent=1) + "\n")
    return doc


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", help="the dist folder; writes proposal/stages.json in it")
    ap.add_argument("--json", action="store_true", help="print the document instead")
    ap.add_argument("--source", default=str(SOURCE))
    ap.add_argument("--guide", default=str(GUIDE))
    ap.add_argument("--outputs", action="store_true",
                    help="print each stage's output in the file set on stdin")
    ap.add_argument("--check", metavar="PINS",
                    help="compare the device under --library with the pins `stage.mjs pins` wrote; exit 1 on a change")
    ap.add_argument("--library", default=str(REPO / "library"), help="with --check: the folder the device is under")
    ap.add_argument("--component", metavar="REF",
                    help="print what the library part is (its size, and the opening it composes), or null")
    a = ap.parse_args()
    if a.component:
        json.dump(component(a.component, a.library), sys.stdout)
        return
    if a.check:
        out = check(json.loads(Path(a.check).read_text()), a.library)
        json.dump(out, sys.stdout, indent=1)
        sys.exit(0 if out["passed"] else 1)
    if a.outputs:
        json.dump(outputs(json.load(sys.stdin), read(a.source, a.guide)), sys.stdout)
        return
    if a.json:
        json.dump(read(a.source, a.guide), sys.stdout)
        return
    if not a.out:
        ap.error("give --out or --json")
    doc = build(a.out, a.source, a.guide)
    print(f"build stages: {len(doc['stages'])} stage(s) -> {Path(a.out) / 'proposal' / 'stages.json'}")


if __name__ == "__main__":
    main()
