"""The kit reads face SVG into the page without running anything in it
(portrayal-site#286, the second wall behind proposal_svg.py).

The 3D viewer measures every face in the live document: the hit index, relief
extraction, zone layout and lamp phases. `div.innerHTML = text` would run an
`<image onerror=...>` in the page's origin, and the Add a device page hands
the viewer a stranger's proposal build. kit/svg-inert.js parses as XML,
removes what could run or load, and imports the root.

Seams: svg-inert.js run in Node over fake-dom.mjs's JSON trees, and the four
modules' sources (no face text goes through innerHTML).
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "spec" / "tests" / "js" / "svg-inert.mjs"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")

FACE = {"t": "svg", "a": {"viewBox": "0 0 10 10", "data-proposal": "not reviewed"}, "c": [
    {"t": "style", "a": {}, "c": []},
    {"t": "defs", "a": {}, "c": [{"t": "path", "a": {"id": "p", "d": "M0 0h1"}}]},
    {"t": "g", "a": {"id": "psu-1", "data-path": "psu-1", "data-class": "psu"}, "c": [
        {"t": "rect", "a": {"width": "4", "height": "4", "fill": "url(#grad)", "class": "body"}},
        {"t": "use", "a": {"href": "#p", "xlink:href": "#p"}}]}]}


def planted(*extra, attrs=None):
    face = json.loads(json.dumps(FACE))
    face["c"][2]["c"] += list(extra)
    face["c"][2]["a"].update(attrs or {})
    return face


CASES = {
    "library": FACE,
    "script": planted({"t": "script", "a": {}, "c": []}),
    "onerror": planted({"t": "image", "a": {"href": "x", "onerror": "alert(1)"}}),
    "foreignObject": planted({"t": "foreignObject", "a": {}, "c": [{"t": "iframe", "a": {"src": "x"}}]}),
    "javascript": planted({"t": "a", "a": {"href": "javascript:alert(1)"}}),
    "external-use": planted({"t": "use", "a": {"xlink:href": "http://evil.example/x.svg#a"}}),
    "onload-root-attr": planted(attrs={"ONLOAD": "alert(1)", "style": "fill:url(http://evil.example/p)"}),
    "set": planted({"t": "set", "a": {"attributeName": "href", "to": "javascript:alert(1)"}}),
    # case-blind url(), image-set(), and a presentation attribute that loads (#1975 re-review)
    "upper-url-style": planted(attrs={"style": "mask:URL(https://evil.example/m.png)"}),
    "image-set-style": planted(attrs={"style": "mask-image:image-set('https://evil.example/m.png' 1x)"}),
    "url-fill": planted(attrs={"fill": "URL(https://evil.example/p#a)"}),
    # second re-review: a CSS escape, an XHTML element, and the attributes that load
    "escaped-url": planted(attrs={"style": "background-image:u\\72l(http://evil.example/e.png)"}),
    "xhtml-img": planted({"t": "img", "ns": "http://www.w3.org/1999/xhtml", "a": {"width": "1"}}),
    "video-poster": planted({"t": "video", "a": {"poster": "http://evil.example/p.png"}}),
    "src-function": planted(attrs={"style": "mask-image:src('http://evil.example/m.png')"}),
    "ping": planted({"t": "a", "a": {"href": "#r", "ping": "http://evil.example/ping"}}),
}


@pytest.fixture(scope="module")
def results():
    p = subprocess.run(["node", str(SCRIPT)], input=json.dumps({"cases": CASES}),
                       capture_output=True, text=True, cwd=ROOT, timeout=60)
    assert p.returncode == 0, p.stderr[-3000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    assert set(out["results"]) == set(CASES)
    return out["results"]


def test_a_library_face_is_read_unchanged(results):
    r = results["library"]
    assert r["removed"] == 0
    assert r["svg"] == full(FACE)


def full(tree):
    """`tree` as fake-dom writes it back: every node with its children list."""
    return {"t": tree["t"], "a": tree.get("a", {}), "c": [full(c) for c in tree.get("c", [])]}


@pytest.mark.parametrize("name", sorted(set(CASES) - {"library"}))
def test_what_could_run_or_load_is_removed_and_the_rest_kept(results, name):
    r = results[name]
    assert r["removed"] >= 1, name
    text = json.dumps(r["svg"])
    for word in ("script", "onerror", "alert", "foreignObject", "iframe", "evil.example", "javascript",
                 "ONLOAD", '"set"'):
        assert word not in text, (name, word, text)
    assert '"psu-1"' in text and '"#p"' in text and "url(#grad)" in text


FACE_READERS = {
    "viewer3d.js": "buildHitIndex",
    "relief.js": "extractRelief",
    "lamps.js": "openDoc",
    "zones.js": "layoutZones",
}


@pytest.mark.parametrize("module", sorted(FACE_READERS))
def test_no_face_svg_goes_through_inner_html(module):
    src = (ROOT / "kit" / module).read_text()
    assert "from './svg-inert.js'" in src, module
    assert "setSvg(div," in src, f"{module}: {FACE_READERS[module]} no longer reads through setSvg"
    # an innerHTML ASSIGNMENT of anything but '' or a literal template is a face read
    bad = [m.group(0) for m in re.finditer(r"\.innerHTML\s*=\s*(?!['\"`]\s*['\"`])[^;\n]+", src)]
    assert not bad, f"{module} assigns innerHTML: {bad}"


def test_the_shell_reads_its_2d_face_through_svg_inert_and_escapes_its_rows():
    """Third re-review of #1975: the shell's stage parsed a face with a bare
    DOMParser and imported it, so a proposal's <image onerror> ran; and its
    tree rows put a legend's words into innerHTML unescaped."""
    src = (ROOT / "kit" / "shell.js").read_text()
    assert "from './svg-inert.js'" in src
    assert "inertSvg(txt)" in src
    assert not re.search(r"parseFromString\(txt, 'image/svg\+xml'\)", src)
    # every text the face supplies goes through esc() on its way into a row
    for raw in ("${labelFor(n)}", "${n.group}", "${heading}", "${cls}</span>", "<code>${path}</code>",
                "<b>${state.module}</b>", "<code>${e.dataset.members}</code>"):
        assert raw not in src, raw


# THE ONLY `${...}` AN HTML TEMPLATE IN THESE MODULES MAY HOLD UNESCAPED: counts,
# fixed words and markup the module built itself from escaped parts. Anything
# else that reaches innerHTML can be a proposal's text (devices.json, configs.json
# and the faces are merged with the proposal's build), so it goes through esc().
# A new interpolation fails here until it is escaped or argued onto this list.
UNESCAPED_OK = {
    "kit/shell.js": {
        "roots.length", "n.kids.length", "n.kids.length ? '▸' : ''", "isBay && !occupied ? ' — open' : ''",
        "a === cur ? ' selected' : ''", "slotWidth(spanCtx.comp(card))", "by ? ' disabled' : ''",
        "opts.join('')", "o.selected ? ' selected' : ''", "label", "t", "t === now ? ' selected' : ''",
        "tOpts.join('')", "cur ? esc(cur) : 'nothing'", "id", "o === r.value ? ' selected' : ''",
        "r.type === 'number' ? 'number' : 'text'", "c.name === state.cfg ? ' selected' : ''",
        "v === state.view ? ' selected' : ''",
    },
    "kit/devsel.js": {"opt(cur)", "list.length", "list.length === 1 ? '' : 'es'"},
}


@pytest.mark.parametrize("module", sorted(UNESCAPED_OK))
def test_every_value_an_html_template_shows_is_escaped(module):
    """Fourth re-review of #1975: a proposal's `manufacturer` ran script in the
    device picker on load, and a bay's `accepts` in the occupant menu. Both
    were `${value}` inside markup."""
    src = (ROOT / module).read_text()
    raw = set()
    for m in re.finditer(r"`((?:[^`\\]|\\.)*)`", src):
        if "<" not in m.group(1):
            continue
        for e in re.findall(r"\$\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}", m.group(1)):
            e = e.strip()
            if not e.startswith(("esc(", "escHtml(")):
                raw.add(e)
    assert raw <= UNESCAPED_OK[module], sorted(raw - UNESCAPED_OK[module])


def test_every_face_or_skin_the_shell_and_swap_parse_is_scrubbed():
    """loadFaces imported a face with a bare DOMParser (importNode alone fires
    an <image onerror>), and swap.js seated a proposal's skin unscrubbed."""
    shell = (ROOT / "kit" / "shell.js").read_text()
    assert "new DOMParser()" not in shell, "the shell parses a face outside svg-inert"
    swap = (ROOT / "kit" / "swap.js").read_text().splitlines()
    parses = [i for i, line in enumerate(swap) if "new DOMParser().parseFromString(" in line]
    assert len(parses) == 3, parses
    for i in parses:
        assert any("scrubSvg(doc.documentElement)" in line for line in swap[i:i + 5]), swap[i]


def test_svg_inert_keeps_every_library_face_style():
    """The kit's style check (svg-inert's styleFault) passes every <style> the
    library builds, as the render tripwire's test holds for the Python one: a
    face the kit emptied would lose its lamp colours (#1975 seventh review)."""
    script = r"""
import { styleFault } from './kit/svg-inert.js';
import { readFileSync, readdirSync } from 'node:fs';
const dir = 'library/dist';
const ent = s => s.replace(/&gt;/g, '>').replace(/&lt;/g, '<').replace(/&quot;/g, '"')
  .replace(/&#39;|&apos;/g, "'").replace(/&amp;/g, '&');
let n = 0; const bad = [];
for (const f of readdirSync(dir, {recursive: true})) {
  if (!String(f).endsWith('.svg')) continue;
  for (const m of readFileSync(`${dir}/${f}`, 'utf8').matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)) {
    n++; if (styleFault(ent(m[1]))) bad.push(String(f));
  }
}
console.log(JSON.stringify({n, bad: bad.slice(0, 5), count: bad.length}));
"""
    p = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True,
                       cwd=ROOT, timeout=600)
    assert p.returncode == 0, p.stderr[-2000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["n"] > 1000, "library/dist is not built: run ./build.sh first"
    assert out["count"] == 0, out
