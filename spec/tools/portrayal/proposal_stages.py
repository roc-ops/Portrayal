#!/usr/bin/env python3
"""The build stages of Add a device, written by the build (#1986, spec #1984).

A device is added in build stages, each ending in a stage review (ADR 0004).
The stages are defined once, in `spec/schemas/build-stages.yaml`: what each
produces, its instructions, its tools, its checks and what its review shows.
The instructions are not written there. Each stage names a heading of the
modelling guide, and this reads the section under it, so the guide stays the
one copy of the method. A guide that loses a section stops the build here.

It writes, next to the rest of the proposal bundle:

  proposal/stages.json   {format: 1, attempts, stages: [{id, title, produces,
                          instructions, tools, checks, review}]}

The kit's staged build (`createStagedBuild` in `@portrayal/kit/proposal`) reads
that file on a page. The checkout command (`spec/tools/stage.mjs`) asks this
module for the same document with `--json`, so a checkout needs no build.

Usage: proposal_stages.py --out library/dist     write proposal/stages.json
       proposal_stages.py --json                 print the document
"""
import argparse
import json
import sys
from pathlib import Path

import yaml

from portrayal.proposal_prompts import section

REPO = Path(__file__).resolve().parents[3]
SOURCE = REPO / "spec" / "schemas" / "build-stages.yaml"
GUIDE = REPO / "docs" / "modelling-a-device.md"
PARTS = ("title", "produces", "instructions", "tools", "checks", "review")


def _stage(raw, guide):
    sid = raw.get("id")
    if not sid:
        raise ValueError("a build stage has no id")
    for part in PARTS:
        if not raw.get(part):
            raise ValueError(f"build stage {sid}: no {part}")
    heading = raw["instructions"].get("guide") if isinstance(raw["instructions"], dict) else None
    if not heading:
        raise ValueError(f"build stage {sid}: instructions names no `guide:` heading")
    for t in raw["tools"]:
        if not (t.get("name") and t.get("description") and isinstance(t.get("inputSchema"), dict)):
            raise ValueError(f"build stage {sid}: a tool needs name, description and inputSchema, got {t.get('name')!r}")
    for c in raw["checks"]:
        if not (c.get("id") and c.get("says") and c.get("lint")):
            raise ValueError(f"build stage {sid}: a check needs id, says and lint, got {c.get('id')!r}")
    shows = raw["review"].get("shows") if isinstance(raw["review"], dict) else None
    if not shows or any(not (s.get("id") and s.get("says")) for s in shows):
        raise ValueError(f"build stage {sid}: review needs `shows`, each with id and says")
    return {
        "id": sid,
        "title": raw["title"],
        "produces": raw["produces"],
        "guide": heading,
        "instructions": section(guide, heading).strip(),
        "tools": raw["tools"],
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
    out = [_stage(s, guide) for s in doc.get("stages") or []]
    if not out:
        raise ValueError("build-stages.yaml defines no stage")
    ids = [s["id"] for s in out]
    if len(set(ids)) != len(ids):
        raise ValueError(f"build-stages.yaml: a stage id is used twice: {ids}")
    tools = [t["name"] for s in out for t in s["tools"]]
    if len(set(tools)) != len(tools):
        raise ValueError(f"build-stages.yaml: a tool belongs to one stage only: {tools}")
    return {"format": 1, "attempts": attempts, "stages": out}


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
    a = ap.parse_args()
    if a.json:
        json.dump(read(a.source, a.guide), sys.stdout)
        return
    if not a.out:
        ap.error("give --out or --json")
    doc = build(a.out, a.source, a.guide)
    print(f"build stages: {len(doc['stages'])} stage(s) -> {Path(a.out) / 'proposal' / 'stages.json'}")


if __name__ == "__main__":
    main()
