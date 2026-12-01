#!/usr/bin/env python3
"""A proposal's layout box: the Python behind `expandLayout`, and behind
`lintProposal` given a layout, in `@portrayal/kit/proposal` (#1950).

A visitor may paste a `layout.yaml` rather than a `device.yaml`: port blocks
for the runs of identical ports, longhand for the rest. This expands it with
the library's own `expand.py`, never a port of it (ADR 0001), against the
library and then the proposal's own new vendor components, so the library wins
(ADR 0002). The text it returns is what `expand.py` writes for the same layout,
byte for byte.

Lint then runs on the device.yaml the layout became, and a finding on that file
is handed back pointing at the layout: at the block that made the item it names
when a block made it, at the line of the layout that holds what the message
names when one does, and at no line otherwise. The expanded file and line ride
along as `expanded`, so the page can show both.

A layout that does not expand is one problem against the layout box, rule
`expand`, on the block's line where one block is at fault. It is never a
crash: the visitor's assistant wrote it, and the page hands the message back.

Used in three steps, with the component fetches of a sparse library between
them (proposal-engine.js):

    placed = proposal.write(files, root)        # the layout lands as layout.yaml
    ... fetch proposal.unresolved(...)          # which also reads the blocks' refs
    ex = expand_written(placed, lib_roots, schemas, root)
    out = proposal.lint_written(placed, ...)    # lints the device.yaml it wrote
    out = point_back(out, ex)
"""
import contextlib
import copy
import io
import re
from pathlib import Path

import yaml

from portrayal import expand as E
from portrayal import proposal

RULE = "expand"
MEANING = "A layout must expand into a device.yaml with the library's expansion tool."
HINT = ("Fix the block or key the message names. A block needs id, ref, at and count; "
        "a pitch the registry does not state is given as a number.")


class LayoutError(Exception):
    def __init__(self, message, line=None):
        super().__init__(message)
        self.message, self.line = message, line


def device_path(layout_path):
    """The device.yaml a layout at `layout_path` becomes: its neighbour."""
    head, _, _ = str(layout_path).rpartition("/")
    return f"{head}/device.yaml" if head else "device.yaml"


def _refs_in(node):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "ref" and isinstance(v, str):
                yield v
            else:
                yield from _refs_in(v)
    elif isinstance(node, list):
        for v in node:
            yield from _refs_in(v)


def block_refs(layout):
    """Every component ref the layout's blocks name (the cage, its lamps, an
    outlet run's segments): what expansion reads, beyond the longhand
    placements lint's own walk already finds."""
    out = []
    for view in ((layout or {}).get("views") or {}).values():
        if isinstance(view, dict):
            out += list(_refs_in(((view.get("components") or {}).get("blocks")) or []))
    return out


def _block_nodes(text):
    """{(view, i): the 1-based line block i of that view starts on}, read off
    the YAML's own node marks."""
    out = {}
    try:
        root = yaml.compose(text)
    except yaml.YAMLError:
        return out

    def get(node, key):
        if isinstance(node, yaml.MappingNode):
            for k, v in node.value:
                if getattr(k, "value", None) == key:
                    return v
        return None

    views = get(root, "views")
    if isinstance(views, yaml.MappingNode):
        for k, view in views.value:
            blocks = get(get(view, "components"), "blocks")
            if isinstance(blocks, yaml.SequenceNode):
                for i, b in enumerate(blocks.value):
                    out[(k.value, i)] = b.start_mark.line + 1
    return out


def _why(e):
    """What an exception from expansion says, in the visitor's terms."""
    if isinstance(e, SystemExit):
        return str(e.code)
    if isinstance(e, KeyError):
        return f"needs `{e.args[0]}`"
    return f"{type(e).__name__}: {e}"


def expand_text(text, lib_roots, standards):
    """Expand one layout's text. Returns (device text, notes, made) where
    `made` is {item id: (view, block index)} for every placement, cutout, lamp
    and numeral a block produced. Raises LayoutError."""
    try:
        layout = yaml.safe_load(text)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        raise LayoutError(f"not YAML: {getattr(e, 'problem', None) or e}",
                          mark.line + 1 if mark else None) from None
    if not isinstance(layout, dict) or not isinstance(layout.get("views") or {}, dict):
        raise LayoutError("a layout is a YAML mapping with `views:` like a device.yaml", 1)
    lines = _block_nodes(text)
    made = {}
    # BLOCK BY BLOCK FIRST, with the library's own block expansion: a fault is
    # then the block's, on its line, and every item a block makes is known by
    # the block that made it, so a lint finding can be handed back to it
    for vname, view in layout["views"].items():
        blocks = ((view or {}).get("components") or {}).get("blocks") if isinstance(view, dict) else None
        for i, b in enumerate(blocks or []):
            where = lines.get((vname, i))
            if not isinstance(b, dict):
                raise LayoutError(f"view {vname}: block {i + 1} is not a mapping", where)
            try:
                if b.get("kind") == "outlet-run":
                    p, d, s = E.run_items(copy.deepcopy(b))
                    items = p + d
                else:
                    p, c, s = E.block_items(copy.deepcopy(b), lib_roots, standards)
                    items = p + c
            except BaseException as e:      # SystemExit is how expand.py says no
                if isinstance(e, KeyboardInterrupt):
                    raise
                raise LayoutError(f"block {b.get('id')!r} in view {vname}: {_why(e)}", where) from None
            for item in items:
                if isinstance(item, dict) and item.get("id"):
                    made.setdefault(str(item["id"]), (vname, i))
            for item in s:
                if isinstance(item, dict) and item.get("for"):
                    made.setdefault(str(item["for"]), (vname, i))
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            doc = E.expand(layout, lib_roots, standards)
    except BaseException as e:
        if isinstance(e, KeyboardInterrupt):
            raise
        msg = _why(e)
        raise LayoutError(msg, proposal.line_of(text, msg)) from None
    notes = [ln.strip().removeprefix("note: ") for ln in out.getvalue().splitlines() if ln.strip()]
    return E.dump(doc), notes, {k: lines.get(v) for k, v in made.items()}


def _problem(f, message, line):
    return proposal.problem(f, "error", RULE, MEANING, HINT, message, line)


def expand_written(placed, lib_roots, schemas, root):
    """Expand every layout of a set `proposal.write()` put under `root`: write
    the device.yaml each becomes beside it (at maturity `modelled` for lint,
    or as `expand.py` wrote it when `placed.modelled` is false, for a drawing)
    and add it to `placed`, as the file lint's findings are tagged with.

    Returns {"devices": [{box, path, layout, text, notes}], "problems": [...],
    "_from": {device path: what point_back needs}}; the devices' text is the
    expansion as written, not the copy lint reads."""
    roots = [str(r) for r in lib_roots] + [str(root)]
    standards = E.load_standards(Path(schemas))
    devices, problems, back = [], [], {}
    for rel, f in list(placed.items()):
        if f.get("box") != "layout":
            continue
        drel = device_path(rel)
        if drel in placed:
            problems.append(_problem(f, "the set has a device.yaml for this device as well as this layout; "
                                        "send one or the other", None))
            continue
        try:
            text, notes, made = expand_text(f.get("text") or "", roots, standards)
        except LayoutError as e:
            problems.append(_problem(f, e.message, e.line))
            # NO DEVICE CAME OF IT, so lint has nothing of it to read; and
            # lint's L62 corpus reads every devices/**/*.yaml, where a layout
            # that does not parse would stop the run, not be reported
            (Path(root) / rel).unlink(missing_ok=True)
            continue
        shown = device_path(f["path"])
        linted = proposal.at_modelled(text) if getattr(placed, "modelled", True) else text
        dst = Path(root) / drel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(linted)
        placed[drel] = {"box": "device", "path": shown, "text": linted}
        devices.append({"box": "device", "path": shown, "layout": f["path"], "text": text, "notes": notes})
        back[shown] = {"layout": f, "text": linted, "made": made}
    return {"devices": devices, "problems": problems, "_from": back}


def _id_line(text, message):
    """The line of `text` that gives an item an id the message names as a bare
    word (`port mgmt has no cutout`, `unresolvable ref ... (port-7)`), or None."""
    for word in re.findall(r"[A-Za-z0-9][\w-]*", message):
        n = proposal.id_line(text, word)
        if n:
            return n
    return None


def _layout_line(src, dline, message):
    """The line of the layout a finding on its expansion is about, or None:
    the block that made the item on the expanded line, else the layout's own
    line for what the message names, else the block that made an item the
    message names, else the line giving an id the message names."""
    ltext = src["layout"].get("text") or ""
    dlines = src["text"].splitlines()
    here = dlines[dline - 1] if dline and 1 <= dline <= len(dlines) else ""
    m = re.search(r"\b(?:id|for):\s*['\"]?([^,'\"}\s]+)", here)
    ident = m.group(1) if m else None
    if ident and src["made"].get(ident):
        return src["made"][ident]
    line = proposal.line_of(ltext, message)
    if line:
        return line
    for made, at in src["made"].items():
        if at and re.search(rf"(?<![\w-]){re.escape(made)}(?![\w-])", message):
            return at
    return _id_line(ltext, message)


def _fold_key(p, made):
    """What two findings on one layout share when they differ only in which
    expanded item they name: the box, path, line, rule, severity and meaning,
    and the message with every item a block made put as one placeholder."""
    words = re.split(r"([A-Za-z0-9][\w-]*)", p.get("message") or "")
    message = "".join("\0" if w in made else w for w in words)
    return (p.get("box"), p.get("path"), p.get("line"), p.get("rule"), p.get("severity"),
            p.get("meaning"), message)


def point_back(out, ex):
    """Hand findings on an expanded device.yaml back to the layout it came
    from, and put the layouts' own problems first.

    A block of 24 ports with one bad ref gives 24 findings that differ only in
    the port they name, all on the block's line: they FOLD into the first, which
    gains `count` (24) and `expandedAll`, every place with its own message
    ([{path, line, message}], the first being `expanded` and `message`). Every
    finding handed back has both keys, a lone one with count 1; findings on
    other files are as lint wrote them."""
    problems, folded = [], {}
    for p in out.get("problems") or []:
        src = ex["_from"].get(p.get("path"))
        if not src:
            problems.append(p)
            continue
        # the expanded line: an id the message names wins over the first
        # line holding its ref, which is the block's first port
        message = p.get("message") or ""
        dline = _id_line(src["text"], message) or p.get("line")
        place = {"path": p["path"], "line": dline}
        p = {**p, "box": src["layout"].get("box"), "path": src["layout"]["path"],
             "line": _layout_line(src, dline, message), "expanded": place}
        key = _fold_key(p, src["made"])
        if key in folded:
            first = folded[key]
            first["count"] += 1
            first["expandedAll"].append({**place, "message": message})
            continue
        p = {**p, "count": 1, "expandedAll": [{**place, "message": message}]}
        folded[key] = p
        problems.append(p)
    return {**out, "problems": ex["problems"] + problems}

def public(ex):
    """What `expandLayout` returns, less `library`."""
    return {"devices": ex["devices"], "problems": ex["problems"]}
