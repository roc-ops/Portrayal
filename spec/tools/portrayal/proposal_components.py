#!/usr/bin/env python3
"""The component and skin boxes of a proposal (#1953): which are written into
the overlay, and what the visitor is told about the rest.

A proposal may bring new VENDOR components: a contract box, and optionally a
skin box. Before the set is written out (`proposal.write`), `screen()` sorts
each component and skin box:

  - in a shared namespace (`std/`, `common/`, `generic/`): refused, an error
    on its box. A shared component arrives through its own pull request,
    never with a proposal (GLOSSARY.md). The file is not written, so a device
    ref to it resolves against the library alone, or is L5.
  - a ref the library already has: set aside, a warning on its box, and the
    library's is used (ADR 0002). Not written, so lint and the 3D indexes
    never meet two parts with one ref.
  - otherwise written. A contract that declares skins with no skin box in
    the set at all is SKINLESS: lint does not report its missing skin (L3)
    but gives one `no-skin` warning, and render draws it from a placeholder
    skin, the contract's outline and elements labelled "no skin yet".

The rules (`shared`, `library-has`, `no-skin`) are the kit's own, like
`expand`: lint has no opinion on what a proposal may bring.
"""
import re
from pathlib import Path

import yaml

SHARED = ("std", "common", "generic")
NO_SKIN = "no skin yet"

RULES = {
    "shared": ("a proposal brings only vendor components, never a shared one",
               "use the part the library has, or file a part only this vendor makes under the vendor's "
               "namespace; a new shared part needs its own pull request first"),
    "library-has": ("the library wins over a proposal with the same ref",
                    "drop the box, or, if the part really differs, give it a new name or major"),
    "no-skin": ("a new vendor component with no skin is drawn as its outline",
                "paste the skin into the component's skin box if the assistant can draw one; it is optional"),
}

PART = re.compile(r"^components/([a-z0-9-]+)/([a-z0-9-]+)/v(\d+)/(.+)$")


def part_of(rel):
    """(ns, name, major, rest) for an overlay path under components/, else None."""
    m = PART.match(rel)
    return (m.group(1), m.group(2), int(m.group(3)), m.group(4)) if m else None


def _problem(rule, f, message, line=None, severity=None):
    from portrayal.proposal import problem

    meaning, hint = RULES[rule]
    return problem(f, severity or ("error" if rule == "shared" else "warning"), rule, meaning, hint,
                   message, line)


def _in_library(ns, name, major, lib_roots):
    return any((Path(r) / "components" / ns / name / f"v{major}" / "contract.yaml").is_file()
               for r in lib_roots)


def _line(text, pattern):
    for n, line in enumerate(text.splitlines(), 1):
        if re.match(pattern, line):
            return n
    return None


def screen(files, lib_roots, overlay_path):
    """Sort the set. Returns (kept: [(rel, file)], notes: [problem],
    skinless: {contract rel: spec}). `overlay_path(f)` is where a file sits in
    the overlay."""
    kept, notes = [], []
    for f in files:
        rel = overlay_path(f)
        part = part_of(rel) if f.get("box") in ("component", "skin") else None
        if not part:
            kept.append((rel, f))
            continue
        ns, name, major, _ = part
        ref = f"{ns}/{name}@{major}"
        if ns in SHARED:
            notes.append(_problem("shared", f, (
                f"{ref} is in the shared namespace {ns}/, so this {f['box']} file was not used: a shared "
                f"component is never added with a proposal; it needs its own pull request first")))
        elif _in_library(ns, name, major, lib_roots):
            notes.append(_problem("library-has", f, (
                f"the library already has {ref}, so this {f['box']} file was set aside and the library's "
                f"{ref} is used")))
        else:
            kept.append((rel, f))
    skins = {rel.rsplit("/skins/", 1)[0] for rel, f in kept if "/skins/" in rel}
    skinless = {}
    for rel, f in kept:
        part = part_of(rel)
        if f.get("box") != "component" or not part or part[3] != "contract.yaml":
            continue
        try:
            spec = yaml.safe_load(f.get("text") or "")
        except yaml.YAMLError:
            continue                    # lint reports a contract that does not parse
        if not isinstance(spec, dict) or not spec.get("skins") or rel.rsplit("/", 1)[0] in skins:
            continue
        skinless[rel] = spec
        ref = f"{part[0]}/{part[1]}@{part[2]}"
        notes.append(_problem("no-skin", f, (
            f"{NO_SKIN}: {ref} has no skin box, so it is drawn as its contract's outline, labelled "
            f"\"{NO_SKIN}\""), line=_line(f.get("text") or "", r"^skins:")))
    return kept, notes, skinless


def _float_or(v, default=0.0):
    """`v` as a float, or `default` when it is not a number."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def placeholder_skin(spec):
    """The skin a skinless contract is drawn with: its outline and each
    element's box, dashed, and the words "no skin yet". None for a part with
    no face size."""
    size = spec.get("size") or {}
    w, h = _float_or(size.get("w")), _float_or(size.get("h"))
    if w <= 0 or h <= 0:
        return None
    ink = "#9ca3af"
    sw = round(max(min(w, h) * 0.02, 0.2), 2)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:g}mm" height="{h:g}mm" '
           f'viewBox="0 0 {w:g} {h:g}" data-skin="{NO_SKIN}">',
           f'  <rect id="outline" x="{sw / 2:g}" y="{sw / 2:g}" width="{w - sw:g}" height="{h - sw:g}" '
           f'fill="#2a2d31" stroke="{ink}" stroke-width="{sw:g}" stroke-dasharray="{sw * 4:g} {sw * 2:g}"/>']
    for eid, el in (spec.get("elements") or {}).items():
        if not isinstance(el, dict):
            continue
        at, sz = el.get("at") or [0, 0], el.get("size") or [0, 0]
        if len(at) < 2 or len(sz) < 2:
            continue
        led = ' fill="var(--led-color, none)"' if el.get("class") == "led" else ' fill="none"'
        out.append(f'  <rect id="{eid}" x="{_float_or(at[0]):g}" y="{_float_or(at[1]):g}" width="{_float_or(sz[0]):g}" '
                   f'height="{_float_or(sz[1]):g}"{led} stroke="{ink}" stroke-width="{sw / 2:g}"/>')
    out += _label(spec, w, h, ink)
    out.append("</svg>")
    return "\n".join(out) + "\n"


def _boxes(spec):
    """What the label must not sit on: each element's box, and each composed
    part's anchor as a point (its size is in another contract, and the label is
    placed from this one alone, so a browser and a server agree)."""
    out = []
    for el in (spec.get("elements") or {}).values():
        if isinstance(el, dict) and len(el.get("at") or []) >= 2 and len(el.get("size") or []) >= 2:
            (x, y), (bw, bh) = el["at"][:2], el["size"][:2]
            out.append((_float_or(x), _float_or(y), _float_or(x) + _float_or(bw), _float_or(y) + _float_or(bh)))
    for part in spec.get("parts") or []:
        if isinstance(part, dict) and len(part.get("at") or []) >= 2:
            x, y = _float_or(part["at"][0]), _float_or(part["at"][1])
            out.append((x, y, x, y))
    return out


def _label(spec, w, h, ink):
    """The words "no skin yet" on a backing pill, in the first corner (then
    the middle) that is clear of `_boxes`; composed parts are drawn over the
    skin, so a label under one would be lost."""
    fs = round(min(h * 0.14, 0.9 * w / (0.55 * len(NO_SKIN))), 2)
    tw, th, pad = 0.55 * fs * len(NO_SKIN) + fs * 0.6, fs * 1.4, max(w, h) * 0.02
    spots = [(pad, pad), (w - pad - tw, pad), (pad, h - pad - th), (w - pad - tw, h - pad - th),
             ((w - tw) / 2, (h - th) / 2)]
    boxes = _boxes(spec)

    def clear(x, y):
        return all(bx1 <= x or bx0 >= x + tw or by1 <= y or by0 >= y + th for bx0, by0, bx1, by1 in boxes)

    x, y = next((s for s in spots if clear(*s)), spots[-1])
    x, y = round(x, 2), round(y, 2)
    return [f'  <g id="silkscreen">',
            f'    <rect x="{x:g}" y="{y:g}" width="{tw:.2f}" height="{th:.2f}" rx="{th / 4:.2f}" '
            f'fill="#111315" fill-opacity="0.85"/>',
            f'    <text x="{x + tw / 2:.2f}" y="{y + th / 2:.2f}" font-family="sans-serif" font-size="{fs:g}" '
            f'fill="{ink}" text-anchor="middle" dominant-baseline="central">{NO_SKIN}</text>',
            "  </g>"]


def write_placeholders(skinless, root):
    """A placeholder for every skin each skinless contract declares, beside
    it under `root`. Render only: lint never sees them."""
    for rel, spec in skinless.items():
        svg = placeholder_skin(spec)
        if svg is None:
            continue
        folder = Path(root) / rel.rsplit("/", 1)[0] / "skins"
        folder.mkdir(parents=True, exist_ok=True)
        for skin in spec.get("skins") or []:
            if isinstance(skin, str) and re.fullmatch(r"[a-z0-9-]+", skin):
                (folder / f"{skin}.svg").write_text(svg)
