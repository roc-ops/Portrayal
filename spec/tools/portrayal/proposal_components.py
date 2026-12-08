#!/usr/bin/env python3
"""The component and skin boxes of a proposal (#1953): which are written into
the overlay, and what the visitor is told about the rest.

A proposal may bring new VENDOR components: a contract box, and optionally a
skin box. Before the set is written out (`proposal.write`), `screen()` sorts
each component and skin box:

  - in a shared namespace (`std/`, `common/`, `generic/`): refused, an error
    on its box. A shared component arrives through its own pull request,
    never with a proposal (GLOSSARY.md). A proposal that needs a missing one
    brings a shared candidate, a vendor component (ADR 0003), which is
    written like any other. The file is not written, so a device ref to it
    resolves against the library alone, or is L5.
  - a ref the library already has: set aside, a warning on its box, and the
    library's is used (ADR 0002). Not written, so lint and the 3D indexes
    never meet two parts with one ref.
  - otherwise written. A contract that declares skins with no skin box in
    the set at all is SKINLESS: lint reports its missing skin as it would in
    a checkout (L3, an error), with `L3_HINT`, and render draws it from a
    placeholder skin, the contract's outline and elements labelled
    "no skin yet". A clean proposal means what it means in a checkout.

EVERY SVG FILE of the set (a skin box, or any path ending `.svg`) that is
written goes through `proposal_svg.check` first, whatever calls `write`: what
falls outside its allowlist is an `unsafe-svg` error on the box, at its line,
and is stripped before the file is written, so it never reaches a face or the
overlay build (portrayal-site#286). A skin with nothing usable is not written,
and its part is drawn as a skinless one.

The rules (`shared`, `library-has`, `unsafe-svg`) are the kit's own, like
`expand`: lint has no opinion on what a proposal may bring.
"""
import re
from xml.sax.saxutils import quoteattr
from pathlib import Path

import yaml

SHARED = ("std", "common", "generic")
NO_SKIN = "no skin yet"

RULES = {
    "shared": ("a proposal brings only vendor components, never a shared one",
               "use the part the library has; if the library lacks it, file the part under the vendor's "
               "namespace as a shared candidate, and a maintainer writes the shared one later"),
    "library-has": ("the library wins over a proposal with the same ref",
                    "drop the box, or, if the part really differs, give it a new name or major"),
    "unsafe-svg": ("a proposal's SVG holds only the shapes and text a skin may use",
                   None),           # the hint is proposal_svg.HINT
}

# the hint on lint's L3 for a skinless contract, in place of lint's own
L3_HINT = (f"paste the skin into the component's skin box; until then the drawing shows the part as its "
           f"contract's outline, labelled \"{NO_SKIN}\"")

PART = re.compile(r"^components/([a-z0-9-]+)/([a-z0-9-]+)/v(\d+)/(.+)$")


def part_of(rel):
    """(ns, name, major, rest) for an overlay path under components/, else None."""
    m = PART.match(rel)
    return (m.group(1), m.group(2), int(m.group(3)), m.group(4)) if m else None


def _problem(rule, f, message, line=None):
    from portrayal.proposal import problem
    from portrayal.proposal_svg import HINT

    meaning, hint = RULES[rule]
    return problem(f, "warning" if rule == "library-has" else "error", rule, meaning, hint or HINT,
                   message, line)


def _safe_svg(rel, f, kept, notes):
    """An SVG file of the set through proposal_svg's allowlist: kept as
    pasted when clean, kept stripped of what was found, or left out when
    none of it may be used. Each finding is an `unsafe-svg` error on its box."""
    from portrayal.proposal_svg import check

    text, found = check(f.get("text") or "")
    notes += [_problem("unsafe-svg", f, x["message"], x["line"]) for x in found]
    if text is not None:
        kept.append((rel, f if not found else dict(f, text=text)))


def _in_library(ns, name, major, lib_roots):
    return any((Path(r) / "components" / ns / name / f"v{major}" / "contract.yaml").is_file()
               for r in lib_roots)


def skins_line(text):
    """The 1-based line of a contract's `skins:` key, or None."""
    return _line(text, r"^skins:")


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
        part = part_of(rel)    # by the checked path, whatever the box (#1975 review)
        if not part:
            if rel.lower().endswith(".svg"):
                _safe_svg(rel, f, kept, notes)
            else:
                kept.append((rel, f))
            continue
        ns, name, major, _ = part
        ref = f"{ns}/{name}@{major}"
        if ns in SHARED:
            notes.append(_problem("shared", f, (
                f"{ref} is in the shared namespace {ns}/, so this {f['box']} file was not used: a shared "
                f"component is never added with a proposal. File it under the vendor's namespace as a "
                f"shared candidate")))
        elif _in_library(ns, name, major, lib_roots):
            notes.append(_problem("library-has", f, (
                f"the library already has {ref}, so this {f['box']} file was set aside and the library's "
                f"{ref} is used")))
        elif rel.lower().endswith(".svg"):
            _safe_svg(rel, f, kept, notes)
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
        # quoted as an attribute: the key is the proposal's own text, and this
        # SVG is made after the skin allowlist has run (#1975 review)
        out.append(f'  <rect id={quoteattr(str(eid))} x="{_float_or(at[0]):g}" y="{_float_or(at[1]):g}" width="{_float_or(sz[0]):g}" '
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
