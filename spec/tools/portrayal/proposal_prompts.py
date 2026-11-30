#!/usr/bin/env python3
"""The two prompts of Add a device, written by the build (#1952, spec #1946).

A visitor with only a general chat assistant pastes PROMPT 1 into it with a
datasheet. The assistant answers with a parts list in the format the parts
check reads (`kit/proposal-parts.js`). The page sorts it into a parts answer,
and the kit assembles PROMPT 2 from that answer (`kit/proposal-prompts.js`),
which asks for the device files themselves.

Neither prompt is kept by hand. This writes, next to the rest of the build:

  proposal/prompt-1.txt   prompt 1, the text the page's copy button gives
  proposal/prompts.json   {format: 1, library: {date, commit}, one: <prompt 1>,
                           two: {...}}: the rules prompt 2 is assembled from

What a prompt says about the library comes from the build's own indexes: the
port standards are the registry keys a shared part conforms to
(components.json, standards.json), so prompt 1 never names a standard the parts
check would call new. What it says about modelling comes from the modelling
guide and the glossary, quoted by heading: a guide that loses one of those
passages stops the build here rather than shipping a prompt without it.

It reads the dist the index passes wrote, so build.sh runs it after them.

Usage: proposal_prompts.py --dist library/dist [--guide docs/modelling-a-device.md] [--glossary GLOSSARY.md]
"""
import argparse
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PORT_NAMESPACES = ("std", "common")   # generic/ holds the mating side: plugs, lugs
PORT_CLASSES = {"port", "inlet"}
MATE_SIDE = re.compile(r"-(ganged|module|plug|cord)$")
FACES = ["front", "rear", "top", "bottom", "left", "right"]


# ---- reading the guide and the glossary ---------------------------------------

def _unwrap(text):
    """Markdown prose as one plain line: links to their text, bold markers and
    wrapping gone, and any sentence that sends the reader to another document
    dropped, since the assistant reading the prompt has no checkout."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text).replace("**", "")
    text = re.sub(r"\s+", " ", text).strip()
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z`])", text)
    return " ".join(s for s in sentences if not re.search(r"\b[\w-]+\.md\b", s))


def section(md, heading):
    """The body under a heading, up to the next heading of the same or a higher level."""
    m = re.search(rf"^(#+) {re.escape(heading)}\s*$", md, re.M)
    if not m:
        raise ValueError(f"the modelling guide has no heading {heading!r}")
    level = len(m.group(1))
    body = md[m.end():]
    end = re.search(rf"^#{{1,{level}}} ", body, re.M)
    return body[:end.start()] if end else body


def first_paragraph(text):
    for para in re.split(r"\n\s*\n", text.strip()):
        if para.strip() and not para.lstrip().startswith(("```", "|")):
            return _unwrap(para)
    raise ValueError("no paragraph")


def bullet(text, starts):
    """The list item that begins with `starts`, unwrapped."""
    m = re.search(rf"^- {re.escape(starts)}.*?(?=^- |^\s*$|\Z)", text, re.M | re.S)
    if not m:
        raise ValueError(f"no list item starting {starts!r}")
    return _unwrap(m.group(0)[2:])


def glossary_term(glossary, term):
    m = re.search(rf"^\*\*{re.escape(term)}\*\*:\s*\n(.+?)(?=^_Avoid_|^\s*$)", glossary, re.M | re.S)
    if not m:
        raise ValueError(f"GLOSSARY.md has no term {term!r}")
    return _unwrap(m.group(1))


def guide_passages(guide, glossary):
    """The passages both prompts quote, each found by its heading."""
    shape = section(guide, "The canonical shape")
    yaml_block = re.search(r"```yaml\n(.*?)```", shape, re.S)
    if not yaml_block:
        raise ValueError("the canonical shape has no yaml block")
    return {
        "modelled": re.sub(r"^`modelled`:\s*", "", bullet(section(guide, "Start here"), "`modelled`")),
        "every-face": first_paragraph(section(guide, "Every face")),
        "port-block": bullet(shape, "**A port block**"),
        "shape": yaml_block.group(1).rstrip() + "\n",
        "ganged": glossary_term(glossary, "Ganged"),
        "parts-list": glossary_term(glossary, "Parts list"),
        "proposal": glossary_term(glossary, "Proposal"),
    }


# ---- reading the library ------------------------------------------------------

def port_standards(library):
    """(ports, ganged): the registry keys a std/ or common/ port or inlet
    conforms to, the mating side and ganged forms left out; and the standards
    with a ganged form."""
    registry = library["standards"].get("standards", library["standards"])
    conformed = {e["conforms"] for e in library["components"]
                 if e.get("conforms") and e["ns"] in PORT_NAMESPACES and e.get("class") in PORT_CLASSES
                 and not e.get("superseded-by")}
    ports = sorted(k for k in conformed if k in registry and not MATE_SIDE.search(k))
    ganged = sorted(k[:-len("-ganged")] for k in conformed if k.endswith("-ganged") and k in registry)
    return ports, ganged


# ---- the prompts --------------------------------------------------------------

def prompt_one(library, passages, stamp):
    ports, ganged = port_standards(library)
    first = next((k for k in ("rj45", *ganged) if k in ganged), ganged[0] if ganged else ports[0])
    second = next((k for k in ("sfp", *ports) if k != first), first)
    return "\n".join([
        "You are helping me add a device to Portrayal, an open library of network hardware drawn from "
        f"plain-text files. Checked against the library as of {stamp['date']} ({stamp['commit']}).",
        "",
        "I will give you the device's datasheet, hardware guide and photos. Do not write any YAML yet. "
        f"First write its PARTS LIST. A parts list is: {passages['parts-list']} "
        "I paste it into a page that sorts it against the library and gives me the exact references "
        "for the next step.",
        "",
        "Reply with ONE code block in exactly this format, and nothing else inside it:",
        "",
        "```",
        "vendor: <manufacturer, as the datasheet prints it>",
        "model: <model, as printed>",
        "- port: <standard> | count: <n> | rows: <r> | form: ganged | face: front",
        "- part: <namespace>/<name> | count: <n> | face: rear",
        "- part: <short name> | conforms: <standard> | count: <n> | face: rear",
        "```",
        "",
        "PORT LINES",
        "- One line per run of identical ports on one face. <standard> is one of the port standards "
        "below, written exactly as listed.",
        "- count: how many ports in the run. rows: how many rows they sit in (2 for a stacked block).",
        f"- form: ganged or single. {passages['ganged']} Read it off the photo. If you cannot tell, "
        "leave `form` out and the page offers both.",
        "- Console, management, USB and power sockets are ports too, each on its own line.",
        "",
        "PART LINES",
        "- Everything that is not a port: power supplies, fan trays, line cards, blanks, ground studs.",
        "- A part sold only for this vendor's devices (its own PSU, fan tray or line card) is named "
        "<vendor>/<part number>, all lower case, with hyphens for spaces and slashes.",
        "- A part shared across vendors lives in the std, common or generic namespace. Name it there "
        "only if you know the reference; otherwise give a short name and `conforms: <standard>`.",
        "- Never invent a reference. An unknown name is fine: the page sorts it and says what to do.",
        "",
        f"FACES: face is one of {', '.join(FACES)}. Go over all six; the device will need each one "
        "drawn or stated to have nothing on it.",
        "",
        f"Port standards: {', '.join(ports)}",
        f"Ganged forms exist for: {', '.join(ganged)}",
        "A port line with form: ganged names its standard as the ganged list writes it.",
        "A port whose standard is not listed is a new standard: write it as the datasheet names it, "
        "and the page will say it must be added first.",
        "",
        "Example of the shape only (not this device):",
        "```",
        "vendor: Example Networks",
        "model: EX-48",
        f"- port: {first} | count: 48 | rows: 2 | form: ganged | face: front",
        f"- port: {second} | count: 4 | rows: 1 | form: single | face: front",
        f"- port: {second} | count: 1 | rows: 1 | form: single | face: rear",
        "- part: <vendor>/<psu part number> | count: 2 | face: rear",
        "```",
        "",
    ])


BLOCK_MIN = 8

# Where each box's file sits, as lintProposal reads a path. {ns} is the vendor's
# namespace, {model} the model as a slug, {name} a new component's name.
BOX_PATHS = {
    "device": "{ns}/{model}/device.yaml",
    "layout": "{ns}/{model}/layout.yaml",
    "component": "{ns}/{name}/v1/contract.yaml",
    "skin": "{ns}/{name}/v1/skins/default.svg",
}

PORT_BLOCK_EXAMPLE = """```yaml
views:
  front:
    panel:
      cutouts:
      - {block: <id>}
    silkscreen:
    - {block: <id>}
    components:
      blocks:
      - id: <id>
        ref: <the exact reference from PARTS>
        at: [<x>, <y>]        # millimetres on the face
        count: <n>
        rows: <r>
        pitch: registry       # or the measured pitch in mm
        row-pitch: <mm>
        gang: <ports per gang, if the run is split into gangs>
        gutter: <mm between gangs>
        number-from: 1
        cutouts: true
      placements:
      - {block: <id>}
```"""


def prompt_two_rules(passages):
    """The rules prompt 2 is assembled from, in the order it gives them. Each is
    {id, title, text}, and the port-block rule has an `example` the kit adds
    only when the answer has a run long enough to need it. The kit puts the
    parts from the answer before them."""
    return [
        {"id": "writing", "title": "WRITING THE DEVICE", "text": "\n".join([
            "- Use only the references listed under PARTS, written exactly. Never invent one, and never "
            "write a part from the std, common or generic namespaces yourself.",
            f"- Set `maturity: modelled`. Modelled means: {passages['modelled']}",
            "- Every figure comes from a source. Each `provenance` note names the document, and the table "
            "or figure, it was read from. A figure read off a picture says `confidence: estimated`. "
            "Leave out a figure you cannot source rather than guess it, and say what is missing under `gaps:`.",
            "- Sizes are millimetres. The modelled body is the metal between the ear folds: subtract "
            "the ears from a 19-inch (482.6 mm) width.",
            "- Every placement belongs to a group under `groups:` with its term and role.",
            "- Follow the shape below, in its key order.",
        ])},
        {"id": "port-block", "title": "PORT BLOCKS", "text": "\n".join([
            f"Any run of {BLOCK_MIN} or more identical ports goes in a `layout.yaml`, as a port block, "
            "instead of being placed one by one; the page expands it into the device.yaml. "
            f"{passages['port-block']}",
            "Everything a block cannot say stays longhand beside it, in the same file.",
        ]), "example": "\n".join([
            "Each block is written once under the face's `components.blocks` and marked "
            "with `{block: <id>}` where its cutouts, silkscreen and placements go:",
            PORT_BLOCK_EXAMPLE,
        ])},
        {"id": "six-faces", "title": "ALL SIX FACES", "text": "\n".join([
            f"Write all six views: {', '.join(FACES)}. {passages['every-face']}",
            "So each face is either drawn from a named source or has an `empty:` sentence that says "
            "which documents and photos you searched.",
        ])},
        {"id": "boxes", "title": "HOW TO REPLY", "text": "\n".join([
            "Write each file as its own code block. Put one heading line before each block naming the "
            "box it goes in and the file's path, exactly like this:",
            "### <box> box: <path>",
            "The boxes are `device` (a device.yaml), `layout` (a layout.yaml, instead of the device box), "
            "`component` (a new vendor component's contract.yaml) and `skin` (its SVG skin, optional). "
            "Never put two files in one block.",
        ])},
        {"id": "shape", "title": "THE SHAPE OF device.yaml", "text": f"```yaml\n{passages['shape']}```"},
    ]


def prompts(library, guide, glossary, stamp):
    """{one, two}: prompt 1's text and what the kit assembles prompt 2 from."""
    passages = guide_passages(guide, glossary)
    return {
        "one": prompt_one(library, passages, stamp),
        "two": {
            "proposal": passages["proposal"],
            "blockMin": BLOCK_MIN,
            "boxPaths": BOX_PATHS,
            "rules": prompt_two_rules(passages),
        },
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dist", default="library/dist")
    ap.add_argument("--guide", default=str(REPO / "docs" / "modelling-a-device.md"))
    ap.add_argument("--glossary", default=str(REPO / "GLOSSARY.md"))
    a = ap.parse_args()
    dist = Path(a.dist)
    library = {
        "components": json.loads((dist / "components.json").read_text())["components"],
        "vendors": json.loads((dist / "vendors.json").read_text()),
        "standards": json.loads((dist / "standards.json").read_text()),
    }
    stamp_file = dist / "proposal" / "library.json"
    stamp = json.loads(stamp_file.read_text()) if stamp_file.exists() else {"date": "unknown", "commit": "unknown"}
    stamp = {"date": stamp["date"], "commit": stamp["commit"]}
    p = prompts(library, Path(a.guide).read_text(), Path(a.glossary).read_text(), stamp)
    out = dist / "proposal"
    out.mkdir(parents=True, exist_ok=True)
    (out / "prompt-1.txt").write_text(p["one"])
    (out / "prompts.json").write_text(json.dumps({"format": 1, "library": stamp, **p}, indent=1) + "\n")
    print(f"proposal prompts: prompt 1 is {len(p['one'])} characters -> {out}")


if __name__ == "__main__":
    main()
