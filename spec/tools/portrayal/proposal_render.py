#!/usr/bin/env python3
"""A proposal drawn by the library's own renderer: the Python behind
`renderProposal` in `@portrayal/kit/proposal` (#1949).

The file set is written out as an overlay library exactly as `proposal.write`
writes it for lint, and then built the way `build.sh --overlay-library` builds
an overlay: `render.py` over the proposal's device with the library beneath
it, then `devices_index.py` and `components_index.py` with `--only-root` the
proposal. Nothing in the renderer is reimplemented; each tool's `main()` runs
with the argv its command line gives it.

What comes back:

  faces    {face: svg text} for the chosen configuration, each with the
           PROPOSAL band added ABOVE the drawing (the viewBox grows upward, so
           no part of the face is covered). This is what the page shows and
           what a visitor downloads.
  dist     {path: text}, the overlay build: what the kit's 3D viewer reads,
           beside the library's own build. Its faces are the renderer's bytes
           with only a `data-proposal` mark on the root, because the viewer
           maps a face's viewBox onto the box, and a band there would squash
           the face.
  missing  the six faces the device does not draw, by capability.py's own
           test (a size and something on it, or an `empty:` sentence): what a
           `draft` proposal is told it lacks.
  problems the component and skin boxes the drawing did not use as pasted
           (#1953, proposal_components.py): refused (`shared`) or set aside
           for the library's (`library-has`). A contract with no skin box is
           drawn as its outline labelled "no skin yet"; lint's L3 says so,
           and render adds no problem for it.

The same code runs in Pyodide (sparse library, components fetched by the kit
first) and on the presenter's local server (a checkout's whole library).
"""
import contextlib
import io
import json
import re
import sys
from pathlib import Path

import yaml

from portrayal import capability
from portrayal.manifest import load_yaml

BAND = "PROPOSAL, not reviewed"
BAND_FILL = "#b91c1c"
BAND_INK = "#ffffff"


def _run(module, argv):
    """`module.main()` with `argv`, its output swallowed. A non-zero exit is
    an error naming what the tool said: a failed render is never a drawing."""
    out = io.StringIO()
    saved = sys.argv
    sys.argv = argv
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                module.main()
            except SystemExit as e:
                if e.code not in (0, None):
                    raise RuntimeError(f"{argv[0]} stopped ({e.code}): {out.getvalue()[-2000:]}") from None
    finally:
        sys.argv = saved
    return out.getvalue()


def _leading_number(s):
    """The number an SVG length starts with, its unit dropped: '12.5mm' is 12.5."""
    return float(re.match(r"\s*(-?[\d.]+)", s).group(1))


def band(svg):
    """The face with the PROPOSAL band drawn in a strip above it. The viewBox
    and the height grow by the strip; the drawing's own coordinates do not
    move. The band is ordinary SVG text, so it survives a download."""
    m = re.search(r"<svg\b[^>]*>", svg)
    if not m:
        raise ValueError("not an SVG")
    head = m.group(0)
    vb = re.search(r'viewBox="([^"]+)"', head)
    x, y, w, h = (float(v) for v in vb.group(1).replace(",", " ").split())
    bh = round(min(max(0.2 * min(w, h), 5.0), 16.0), 2)
    fs = round(bh * 0.6, 2)
    new = head.replace(vb.group(0), f'viewBox="{x:g} {y - bh:g} {w:g} {h + bh:g}"', 1)
    hm = re.search(r'height="([^"]+)"', head)
    if hm:
        unit = re.sub(r"^\s*-?[\d.]+", "", hm.group(1))
        new = new.replace(hm.group(0), f'height="{_leading_number(hm.group(1)) + bh:g}{unit}"', 1)
    new = new[:-1] + ' data-proposal="not reviewed">'
    # wide enough for the words at this size, but never wider than the face
    natural = 0.6 * fs * len(BAND)
    fit = f' textLength="{0.94 * w:g}" lengthAdjust="spacingAndGlyphs"' if natural > 0.94 * w else ""
    strip = (f'<g id="proposal-band" data-proposal-band="">'
             f'<rect x="{x:g}" y="{y - bh:g}" width="{w:g}" height="{bh:g}" fill="{BAND_FILL}"/>'
             f'<text x="{x + w / 2:g}" y="{y - bh / 2:g}" font-family="sans-serif" font-size="{fs:g}" '
             f'font-weight="bold" fill="{BAND_INK}" text-anchor="middle" dominant-baseline="central"'
             f'{fit}>{BAND}</text></g>')
    # last in the document, so nothing the face draws paints over it
    i = svg.rindex("</svg>")
    return svg[:m.start()] + new + svg[m.end():i] + strip + "\n" + svg[i:]


def mark(svg):
    """A dist face: the renderer's bytes, marked as a proposal on its root."""
    return re.sub(r"<svg\b([^>]*)>", r'<svg\1 data-proposal="not reviewed">', svg, count=1)


def missing_faces(device):
    """The six faces the device does not draw, in capability.py's order and by
    its test: a face with a size and something on it, or with an `empty:`
    sentence, is drawn."""
    views = device.get("views") or {}
    ch = device.get("chassis") or {}
    return [n for n in capability.FACES
            if not (n in views and capability.effective_size(n, views[n], ch)
                    and capability._has_content(views[n]))]


def device_file(placed, root):
    """The proposal's device.yaml under `root`."""
    devs = [rel for rel, f in placed.items()
            if f.get("box") == "device" and rel.startswith("devices/") and rel.endswith("device.yaml")]
    if len(devs) != 1:
        raise ValueError("renderProposal: the file set needs exactly one device, a device box with a"
                         f" device.yaml or a layout box (it has {len(devs)})")
    return Path(root) / devs[0]


def write(files, root, lib_roots=()):
    """Write the set under `root` as `proposal.write` does for lint, but with
    the device's text as the visitor wrote it (and a layout's expansion as
    `expand.py` wrote it): lint reads a proposal at `modelled`, a drawing (and
    its source.json) says what the device states. A contract that came with no
    skin gets the "no skin yet" placeholder (#1953)."""
    from portrayal import proposal, proposal_components

    placed = proposal.write(files, root, lib_roots, modelled=False)
    proposal_components.write_placeholders(placed.skinless, root)
    return placed


def render_files(files, lib_roots, root, config=None, schemas="spec/schemas", without=()):
    """Write the set under `root`, expand a layout box (#1950), and draw it
    against `lib_roots`. `without` names layers to leave out, as render.py's
    `--without` does: a stage review compares the bare panel (#1993)."""
    from portrayal import proposal_layout

    placed = write(files, root, lib_roots)
    ex = proposal_layout.expand_written(placed, lib_roots, schemas, root)
    return render_written(placed, lib_roots, root, config, ex, without)


def expanded_or_raise(ex):
    """Nothing when a layout box expanded (or there was none); a layout that
    did not expand is an error with its message."""
    if ex and ex.get("problems") and not ex.get("devices"):
        p = ex["problems"][0]
        at = f" (line {p['line']})" if p.get("line") else ""
        raise ValueError(f"renderProposal: the layout {p.get('path')} does not expand{at}: {p.get('message')}")


def refuse_unsafe(faces, dist):
    """THE TRIPWIRE (portrayal-site#286): no face or SVG of the build that
    could run or load anything leaves render. A pasted skin was already
    stripped (proposal_svg.check, at write); this catches anything else of
    the proposal that reached the SVG. A drawing that trips it is an error,
    never handed back."""
    from portrayal.proposal_svg import output_faults

    svgs = [(f"face {v}", t) for v, t in faces.items()]
    svgs += [(rel, t) for rel, t in dist.items() if rel.endswith(".svg")]
    for where, text in svgs:
        faults = output_faults(text)
        if faults:
            raise ValueError(f"renderProposal: {where} would carry markup that runs or loads from outside "
                             f"({', '.join(sorted(set(faults))[:5])}); a proposal's text may not put it in a drawing")


SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*\Z")


LAYERS = ("silkscreen",)


def render_written(placed, lib_roots, root, config=None, ex=None, without=()):
    """Build the set `write()` put under `root` (with `ex`, what
    `proposal_layout.expand_written` made of its layout) against `lib_roots`
    and return what `renderProposal` hands back, less `library`."""
    from portrayal import components_index, devices_index, proposal, render

    root = Path(root)
    out = root.parent / f"{root.name}-dist"
    expanded_or_raise(ex)
    dev_yaml = device_file(placed, root)
    try:
        device = load_yaml(dev_yaml)
    except yaml.YAMLError as exc:
        # not a crash: the page shows lint's L0 on the same line (#1975 review)
        at = proposal.parse_error_line(dev_yaml.read_text())
        raise ValueError(f"renderProposal: the device box does not parse"
                         f"{f' (line {at})' if at else ''}: {str(exc).splitlines()[0]}") from None
    if not isinstance(device, dict) or not device.get("name"):
        raise ValueError("renderProposal: the device box does not hold a device with a `name`")
    # NAMES BECOME FILE NAMES. render writes `{name}.{config}.{view}.svg` and
    # friends under the build folder, so a `name: ../../x` wrote outside it on
    # the presenter's server (#1975 review). Lint says the same (L1, segment),
    # but render does not wait for lint.
    names = [("name", device["name"])]
    names += [(f"configuration {k!r}", k) for k in (device.get("configurations") or {})]
    names += [(f"view {k!r}", k) for k in (device.get("views") or {})]
    # a configuration's own `views:` mapping names faces too, and each becomes a
    # file name (manifest.resolve_views); `x/../../../y` reached open() (#1975 review)
    for cname, cfg in (device.get("configurations") or {}).items():
        if isinstance(cfg, dict) and isinstance(cfg.get("views"), dict):
            names += [(f"configuration {cname!r} view {k!r}", k) for k in cfg["views"]]
    for what, value in names:
        if not isinstance(value, str) or not SLUG.match(value):
            raise ValueError(f"renderProposal: the device's {what} must be lower-case letters, digits and "
                             f"hyphens (it names the drawing's files): {str(value)[:60]!r}")
    libs = []
    for r in [str(r) for r in lib_roots] + [str(root)]:
        libs += ["--library", r]
    for layer in without:
        if layer not in LAYERS:
            raise ValueError(f"renderProposal: there is no layer {str(layer)[:40]!r} to leave out; "
                             f"the layers are {', '.join(LAYERS)}")
    left_out = [a for layer in without for a in ("--without", layer)]
    _run(render, ["render.py", str(dev_yaml), *libs, "--out", str(out), *left_out])
    _run(devices_index, ["devices_index.py", *libs, "--only-root", str(root), "--out", str(out)])
    # THE PROPOSAL'S OWN PARTS, indexed only when it has some: the index walks
    # the library for its seat counts, ten seconds on a checkout, for an empty
    # list. A root with no parts has no components.json, as in a dist.
    if any(f.get("box") == "component" for f in placed.values()):
        _run(components_index, ["components_index.py", *libs, "--only-root", str(root), "--out", str(out)])

    name = device["name"]
    index = json.loads((out / f"{name}.configs.json").read_text())
    names = [c["name"] for c in index["configs"]]
    chosen = config or index["default"]
    if chosen not in names:
        raise ValueError(f"renderProposal: no configuration {chosen!r}; the device has {', '.join(names)}")
    files = next(c for c in index["configs"] if c["name"] == chosen)["files"]
    faces = {view: band((out / f).read_text()) for view, f in files.items()}

    # THE DEFAULT CONFIGURATION'S COPIES (`<device>.<face>.svg`) are left out:
    # the viewer finds every face through configs.json, and they would double
    # what the worker hands the page
    copies = {f"{name}.{v}{ext}" for c in index["configs"] for v in c["files"]
              for ext in (".svg", ".elements.json")}
    dist = {}
    for f in sorted(p for p in out.rglob("*") if p.is_file()):
        rel = f.relative_to(out).as_posix()
        if rel in copies:
            continue
        text = f.read_text()
        dist[rel] = mark(text) if rel.endswith(".svg") and not rel.startswith("components/") else text
    refuse_unsafe(faces, dist)
    return {
        "device": name,
        "config": chosen,
        "configs": [{"name": c["name"], "default": c["name"] == index["default"],
                     "description": c.get("description") or ""} for c in index["configs"]],
        "faces": faces,
        "missing": missing_faces(device),
        "dist": dist,
        # the boxes the drawing left out (#1953): lintProposal's problems
        # with rules `shared` and `library-has`
        "problems": list(getattr(placed, "notes", ())),
    }


def main():
    """A checkout's own renderProposal: the file set as JSON on stdin, the
    result as JSON on stdout. `spec/tools/stage.mjs` draws a stage review's
    local page with it (#1993)."""
    import argparse
    import tempfile

    ap = argparse.ArgumentParser(description="draw a proposal, read as JSON on stdin")
    ap.add_argument("--library", action="append", default=[])
    ap.add_argument("--schemas", default="spec/schemas")
    ap.add_argument("--config", default=None)
    ap.add_argument("--without", action="append", default=[], choices=LAYERS)
    a = ap.parse_args()
    files = json.load(sys.stdin)
    with tempfile.TemporaryDirectory(prefix="proposal-") as tmp:
        result = render_files(files, a.library or ["library"], Path(tmp) / "proposal", a.config, a.schemas, a.without)
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()

