"""A pasted skin is checked against an allowlist of SVG before it is used
(portrayal-site#286 review; the kit half of #1946's Add a device page).

A proposal's skin box comes from a chat assistant that read vendor documents,
so a prompt-injected page can plant markup in it. The renderer copies a skin's
children into the face as they are, and the 3D viewer reads face SVG into the
page. So every skin a proposal brings is checked against an ALLOWLIST of SVG
elements and attributes (proposal_svg.py): whatever falls outside it is an
error on the skin's box (rule `unsafe-svg`, with its line), and is stripped
before anything is written, so it never reaches `faces` or `dist`.

Seams: proposal_svg.check (the allowlist, fast), lintProposal and
renderProposal through the kit (the page's path), and the presenter's server
(the same answers).
"""
import glob
import json
import subprocess
from pathlib import Path

import pytest

from portrayal import proposal_svg

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "spec" / "tests" / "fixtures" / "proposal-vendor-psu"
CLEAN = (FIXTURE / "components/example/psu-650w/v1/skins/default.svg").read_text()


def planted(extra):
    """The fixture skin with `extra` inserted as its last child, on line 6."""
    head, tail = CLEAN.rsplit("</svg>", 1)
    return head + extra + "\n</svg>" + tail


# What a planted skin carries, and the words that must never reach output.
UNSAFE = {
    "script": ('<script>alert(1)</script>', ["<script", "alert(1)"]),
    "onerror": ('<image href="x" onerror="alert(1)"/>', ["onerror", "alert(1)", "<image"]),
    "foreignObject": ('<foreignObject width="9" height="9"><div xmlns="http://www.w3.org/1999/xhtml">'
                      '<img src="x"/></div></foreignObject>', ["foreignObject", "<img", "<div"]),
    "javascript-href": ('<a href="javascript:alert(1)"><rect width="1" height="1"/></a>',
                        ["javascript:", "alert(1)"]),
    "external-use": ('<use href="http://evil.example/x.svg#a"/>', ["evil.example"]),
}


def test_a_clean_skin_passes_unchanged():
    text, problems = proposal_svg.check(CLEAN)
    assert problems == []
    assert text == CLEAN, "a clean skin is used byte for byte as pasted"


@pytest.mark.parametrize("name", sorted(UNSAFE))
def test_markup_outside_the_allowlist_is_found_on_its_line_and_stripped(name):
    extra, words = UNSAFE[name]
    text, problems = proposal_svg.check(planted(extra))
    assert problems, f"{name}: nothing found"
    assert all(p["line"] == len(CLEAN.splitlines()) for p in problems), problems
    assert all(p["message"] for p in problems)
    for w in words:
        assert w not in text, f"{name}: {w!r} survived:\n{text}"
    # what was safe is still there
    assert 'id="latch"' in text and "#2f6fb2" in text


@pytest.mark.parametrize("extra, word", [
    ('<rect width="1" height="1" style="fill:url(http://evil.example/p)"/>', "evil.example"),
    ('<rect width="1" height="1" fill="url(http://evil.example/p#g)"/>', "evil.example"),
    ('<rect width="1" height="1" style="width:expression(alert(1))"/>', "expression"),
    # CSS function names are case-blind, and image-set() loads with no url() at all (#1975 re-review)
    ('<rect width="1" height="1" style="mask:URL(https://evil.example/m.png)"/>', "evil.example"),
    ('<rect width="1" height="1" fill="URL(https://evil.example/p#g)"/>', "evil.example"),
    ('<rect width="1" height="1" style="mask-image:image-set(\'https://evil.example/m.png\' 1x)"/>', "evil.example"),
    ('<rect width="1" height="1" style="mask-image:-webkit-image-set(\'https://evil.example/m.png\' 1x)"/>',
     "evil.example"),
    # functions that take a URL besides url() (CSS Values 4 src(), image(), cross-fade())
    ('<rect width="1" height="1" style="mask-image:src(\'https://evil.example/m.png\')"/>', "evil.example"),
    ('<rect width="1" height="1" style="mask-image:image(\'https://evil.example/m.png\')"/>', "evil.example"),
    ('<rect width="1" height="1" style="mask-image:cross-fade(\'https://evil.example/a.png\', \'#b\', 50%)"/>',
     "evil.example"),
    ('<use xlink:href="data:image/svg+xml,&lt;svg/&gt;" xmlns:xlink="http://www.w3.org/1999/xlink"/>',
     "data:"),
    ('<style>rect{fill:red}</style>', "<style"),
    ('<set attributeName="href" to="javascript:alert(1)"/>', "javascript:"),
    ('<rect width="1" height="1" ONCLICK="alert(1)"/>', "alert(1)"),
])
def test_other_ways_out_are_refused(extra, word):
    text, problems = proposal_svg.check(planted(extra))
    assert problems and word not in text, (problems, text)


def test_a_same_document_use_is_kept():
    skin = planted('<use href="#latch" x="-10"/>')
    text, problems = proposal_svg.check(skin)
    assert problems == [] and text == skin


@pytest.mark.parametrize("decl", [
    '<!DOCTYPE svg [<!ENTITY x "boom">]>\n',
    '<!DOCTYPE svg SYSTEM "http://evil.example/x.dtd">\n',
    '<?xml-stylesheet href="http://evil.example/s.css"?>\n',
])
def test_a_doctype_entity_or_stylesheet_refuses_the_whole_skin(decl):
    text, problems = proposal_svg.check(decl + CLEAN)
    assert problems and problems[0]["line"] == 1
    assert text is None, "nothing of a skin that declares a DTD or entities is used"


def test_a_skin_that_does_not_parse_is_refused():
    text, problems = proposal_svg.check(CLEAN.replace("</svg>", ""))
    assert problems and text is None


def test_every_library_skin_is_inside_the_allowlist():
    """The allowlist was drawn from the library's own skins: a vendor part
    pasted from one of them, or drawn the way they are, is never refused."""
    skins = sorted(glob.glob(str(ROOT / "library/components/**/skins/*.svg"), recursive=True))
    assert len(skins) > 1000, "the library's skins were not found"
    refused = {}
    for f in skins:
        _, problems = proposal_svg.check(Path(f).read_text())
        if problems:
            refused[f] = problems[:2]
    assert not refused, list(refused.items())[:5]


# ---- through the kit, as the Add a device page calls it -----------------------

import test_proposal_lint_js as lint_js  # noqa: E402
import test_proposal_render_js as render_js  # noqa: E402
from test_proposal_components_js import CONTRACT_PATH, SKIN_PATH, with_skin  # noqa: E402
from test_proposal_lint_js import server  # noqa: E402,F401


def with_planted(name):
    extra, _ = UNSAFE[name]
    return [dict(f, text=planted(extra)) if f["box"] == "skin" else f for f in with_skin()]


def kit_cases():
    return {name: with_planted(name) for name in UNSAFE}


def unsafe(r):
    return [p for p in r["problems"] if p["rule"] == "unsafe-svg"]


# HEAVY: one Node process boots Pyodide and lints six proposals.
@pytest.fixture(scope="module")
def linted():
    return lint_js.run({"clean": with_skin(), **kit_cases()})


@pytest.fixture(scope="module")
def drawn():
    return render_js.run({"clean": (with_skin(), {}), **{n: (f, {}) for n, f in kit_cases().items()}})


@pytest.mark.heavy
@pytest.mark.parametrize("name", sorted(UNSAFE))
def test_an_unsafe_skin_is_an_error_on_its_box_at_its_line(linted, name):
    found = unsafe(linted[name])
    assert found, linted[name]["problems"]
    for p in found:
        assert (p["box"], p["path"], p["severity"]) == ("skin", SKIN_PATH, "error")
        assert p["line"] == len(CLEAN.splitlines())
        assert p["meaning"] and "#id" in p["hint"] and p["message"]


@pytest.mark.heavy
def test_a_clean_skin_gets_no_unsafe_svg_finding(linted):
    assert unsafe(linted["clean"]) == []


def everything(r):
    """Every byte the render hands back: the faces and the overlay build."""
    return "\n".join(list(r["faces"].values()) + list(r["dist"].values()))


@pytest.mark.parametrize("name", sorted(UNSAFE))
def test_nothing_unsafe_reaches_the_faces_or_the_build(drawn, name):
    r = drawn[name]
    out = everything(r)
    for w in UNSAFE[name][1]:
        assert w not in out, f"{name}: {w!r} reached the output"
    assert r["faces"]["rear"].count("#2f6fb2") >= 2, "the safe rest of the skin is still drawn"
    assert [p["rule"] for p in r["problems"]] and {p["rule"] for p in r["problems"]} == {"unsafe-svg"}


# HEAVY: a second render of the fixture on the server's path, against the whole library.
@pytest.mark.heavy
def test_a_clean_skin_is_drawn_byte_for_byte_as_before(drawn, tmp_path, monkeypatch):
    """The check passes a clean skin through untouched, so its drawing is the
    one it had before the check existed: the same render with the check
    switched off gives the same faces and build, byte for byte."""
    from portrayal import proposal_render

    r = drawn["clean"]
    assert r["problems"] == []
    monkeypatch.setattr(proposal_svg, "check", lambda text: (text, []))
    monkeypatch.setattr(proposal_svg, "output_faults", lambda text: [])
    before = proposal_render.render_files(with_skin(), [str(ROOT / "library")], tmp_path / "proposal",
                                          schemas=str(ROOT / "spec" / "schemas"))
    assert before["faces"] == r["faces"]
    assert {k: v for k, v in before["dist"].items() if k.endswith(".svg")} == \
        {k: v for k, v in r["dist"].items() if k.endswith(".svg")}


def with_device_text(old, new):
    return [dict(f, text=f["text"].replace(old, new, 1)) if f["box"] == "device" else f for f in with_skin()]


SCRIPT_TEXT = "<script>alert(1)</script>"
IMG_TEXT = '"><img src=x onerror=alert(1)>'


@pytest.fixture(scope="module")
def drawn_text():
    """Proposal text that is not a skin but reaches the SVG: a silkscreen
    legend, the model, a silkscreen fill."""
    yaml_text = with_device_text("text: OVL-SW,", f"text: '{SCRIPT_TEXT}',")
    yaml_text = [dict(f, text=f["text"].replace("model: OVERLAY-SWITCH", f"model: '{IMG_TEXT}'", 1))
                 if f["box"] == "device" else f for f in yaml_text]
    return render_js.run({
        "text": (yaml_text, {}),
        "fill": (with_device_text("fill: '#e8eaec', for: chassis", "fill: 'url(http://evil.example/p#a)', for: chassis"),
                 {}),
        "fill-upper": (with_device_text("fill: '#e8eaec', for: chassis",
                                        "fill: 'URL(http://evil.example/p#a)', for: chassis"), {}),
    }, errors=("fill", "fill-upper"))


def test_text_from_the_device_reaches_the_drawing_escaped(drawn_text):
    r = drawn_text["text"]
    out = "\n".join(list(r["faces"].values()) + [t for k, t in r["dist"].items() if k.endswith(".svg")])
    assert "<script" not in out and "<img" not in out
    # the build's JSON carries the same text as a JSON string: data, for a page to escape
    assert "<script" in r["dist"]["overlay-switch.source.json"]
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in r["faces"]["front"], "the legend is drawn, as text"


def test_a_value_from_the_device_that_loads_from_outside_stops_the_drawing(drawn_text):
    assert "runs or loads from outside" in drawn_text["fill"]["error"]
    assert "runs or loads from outside" in drawn_text["fill-upper"]["error"]


def test_no_library_face_trips_the_render_tripwire():
    """The tripwire refuses a drawing only for what the library never draws."""
    faces = sorted((ROOT / "library" / "dist").rglob("*.svg"))
    assert len(faces) > 1000, "library/dist is not built: run ./build.sh first"
    tripped = {}
    for f in faces:
        faults = proposal_svg.output_faults(f.read_text())
        if faults:
            tripped[str(f)] = faults[:3]
    assert not tripped, list(tripped.items())[:5]


# HEAVY: the server reads the whole library's L62 facts at start, about 8 s.
@pytest.mark.heavy
def test_the_server_gives_the_same_answers(linted, drawn, server):
    names = ["clean", "onerror", "script"]
    via = lint_js.run({n: ({"clean": with_skin()} | kit_cases())[n] for n in names}, tools={"server": server})
    for n in names:
        assert via[n]["problems"] == linted[n]["problems"], n
    via = render_js.run({n: (({"clean": with_skin()} | kit_cases())[n], {}) for n in names},
                        tools={"server": server})
    for n in names:
        assert via[n]["faces"] == drawn[n]["faces"], n
        assert via[n]["problems"] == drawn[n]["problems"], n


@pytest.mark.parametrize("face", [
    '<svg xmlns="http://www.w3.org/2000/svg"><style>rect{fill:ur&#108;(http://evil.example/x)}</style></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><style>rect{fill:url(\nhttp://evil.example/x)}</style></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><style>rect{fill:u\\72l(http://evil.example/x)}</style></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><img xmlns="http://www.w3.org/1999/xhtml" src="http://evil.example/i.png"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><rect width="1" height="1" src="http://evil.example/i.png"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><style><g/>@import url(http://evil.example/a.css);</style></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><rect width="1" height="1" ping="http://evil.example/p"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><style>@imp<style/>ort url(http://evil.example/a.css);</style></svg>',
], ids=["entity-split", "newline-split", "css-escape", "xhtml-img", "src-attribute", "style-with-child", "ping",
        "style-in-style"])
def test_the_tripwire_reads_a_style_whole_and_knows_live_markup(face):
    """Second re-review of #1975: expat hands a <style>'s text over in pieces,
    so a check per piece missed `ur&#108;(`; and an XHTML <img src> loads
    inside an SVG wherever it sits."""
    assert proposal_svg.output_faults(face), face


@pytest.mark.parametrize("old,new", [
    ("name: overlay-switch", "name: ../../ESCAPED-name"),
    ("name: overlay-switch", "name: /tmp/ESCAPED-abs"),
], ids=["relative", "absolute"])
def test_a_device_name_that_leaves_the_build_folder_is_refused_before_render(tmp_path, old, new):
    """Third re-review of #1975: render names its files after the device (and
    its configurations), so `name: ../../x` wrote two levels above the work
    folder on the presenter's server, before the tripwire ever ran."""
    from portrayal import proposal_render
    root = tmp_path / "a" / "b" / "proposal"
    with pytest.raises(ValueError, match="names the drawing's files"):
        proposal_render.render_files(with_device_text(old, new), [str(ROOT / "library")], root,
                                     schemas=str(ROOT / "spec" / "schemas"))
    assert not list(tmp_path.rglob("ESCAPED-*")), list(tmp_path.rglob("*"))



def test_a_configuration_face_name_that_leaves_the_build_folder_is_refused(tmp_path):
    """Fourth re-review: a configuration's own `views:` mapping names faces,
    and each becomes a file name; `x/../../../ESC` reached open()."""
    from portrayal import proposal_render
    files = with_device_text("configurations:\n", "configurations:\n  esc:\n    views: {'x/../../../ESC': front}\n")
    assert files != with_skin(), "the fixture no longer has a `configurations:` line to plant into"
    with pytest.raises(ValueError, match="names the drawing's files"):
        proposal_render.render_files(files, [str(ROOT / "library")], tmp_path / "a" / "b" / "proposal",
                                     schemas=str(ROOT / "spec" / "schemas"))
    assert not list(tmp_path.rglob("ESC*"))


@pytest.mark.parametrize("value", ["#22c55e; } body { display: none } x {", "red}", "url(<x>)", "@import"])
def test_a_state_colour_that_would_end_its_css_is_refused(value):
    """Fourth re-review: render writes `--led-color: {color};` into the face's
    <style> as given, and a <style> in an inline SVG styles the whole page."""
    from portrayal import render
    with pytest.raises(ValueError, match="would end the CSS"):
        render.state_style({"color": value})
    with pytest.raises(ValueError, match="would end the CSS"):
        render.state_style({"color": "#2c5", "behavior": {"mode": "blink", "color": value}})
    assert render.state_style({"color": "#22c55e"}) is not None


STYLE_CASES = {
    # what render writes, kept
    "#sys.state-ok, #sys .state-ok { --led-color: #22c55e; }": None,
    "g[data-ref^='acme/psu@'] .state-ok [data-seg='a'] { fill: red; }": None,
    "[data-path] { cursor: pointer; }": None,
    ".portrayal-dim { opacity: .3 }": None,
    ".state-ok [data-class='led'], .state-ok[data-class='led'] { fill: var(--led-color) }": None,
    "@keyframes k { 0% { opacity: 1 } 50% { opacity: 0 } }": None,
    # what reaches past the drawing, refused (#1975 fifth review)
    "#sys.state-a,body{opacity:0}b, #sys .state-a { --led-color: #f00; }": "reaches past",
    ".warning { opacity: 0 }": "reaches past",
    "#header { opacity: 0 }": "reaches past",
    "*:has(.state-x) { opacity: 0 }": "reaches past",
    "div.state-x { opacity: 0 }": "reaches past",
    "[style] { opacity: 0 }": "reaches past",
    "@media all { #a.state-x { fill: red } }": "at-rule",
    ".state-a { fill: red } .state-b { fill: { red } }": "block inside",
    # sixth review: a `/*` inside a string is not a comment to CSS
    """g[data-ref^='x@'] .state-a{fill:"/*"}body{display:none}.state-b{fill:"*/"}.state-c{fill:red}""":
        "comment or string",
    # a data-* anchor is not the drawing's own: the page's HTML carries data-* too
    "[data-mode] { position: fixed; inset: 0 }": "declaration",
    "[data-mode] { opacity: 0 }": "reaches past",
    "[data-path] { opacity: 0 }": "reaches past",
    "[data-x] * { opacity: 0 }": "reaches past",
    ".state-a ~ * { opacity: 0 }": "reaches past",
    ".state-a .warning { opacity: 0 }": "reaches past",
    "[data-class='led'] { position: fixed }": "declaration",
    ".state-a { fill: url(http://evil.example/x) }": "declaration",
    # seventh review: a quoted value is not selector, and :not() holds one compound
    ':not([data-q=")"].state-a) { opacity: 0 }': "reaches past",
    ':not([data-q=")"] .state-a) { filter: opacity(0) }': "reaches past",
    '[data-path=".state-a"] { opacity: 0 }': "reaches past",
    ":not(:not(.state-a)) { opacity: 0 }": "reaches past",
    "[data-path] { cursor: none }": "declaration",
    ".state-ok:not([data-lamped]) { opacity: .4 }": None,
}


@pytest.mark.parametrize("css", sorted(STYLE_CASES))
def test_a_face_style_is_held_to_the_shape_render_writes(css):
    want = STYLE_CASES[css]
    got = proposal_svg.style_fault(css)
    assert (got is None) if want is None else (got and want in got), (css, got)


def test_svg_inert_holds_a_style_to_the_same_shape():
    """The kit's second wall answers as the tripwire does, case for case."""
    script = ("import { styleFault } from './kit/svg-inert.js';"
              "const cases = JSON.parse(process.argv[1]);"
              "console.log(JSON.stringify(cases.map(c => styleFault(c))));")
    cases = sorted(STYLE_CASES)
    p = subprocess.run(["node", "--input-type=module", "-e", script, json.dumps(cases)],
                       capture_output=True, text=True, cwd=ROOT, timeout=60)
    assert p.returncode == 0, p.stderr[-2000:]
    assert json.loads(p.stdout) == [STYLE_CASES[c] is not None for c in cases]


@pytest.mark.parametrize("kind,value", [
    ("state", "a,body{display:none}b"), ("segment", "a'],body{x:y}[x='"), ("id", "a,body"), ("ref", "a/b'],body{x:y}"),
])
def test_a_name_render_writes_into_css_must_be_a_plain_name(kind, value):
    from portrayal import render
    with pytest.raises(ValueError, match="goes into the face's CSS"):
        render._css_name(kind, value)


def test_a_list_for_a_state_colour_is_refused_not_crashed_on():
    from portrayal import render
    with pytest.raises(ValueError, match="not a single value"):
        render.state_style({"color": ["#f00"]})


def test_a_placeholder_skin_quotes_the_proposals_element_ids():
    """The placeholder is drawn after the skin allowlist has run, so an element
    key carrying markup must not become markup (#1975 fifth review)."""
    from portrayal.proposal_components import placeholder_skin
    key = 'x"/><style>body{display:none}</style><rect id="y'
    svg = placeholder_skin({"size": {"w": 10, "h": 5}, "elements": {key: {"at": [1, 1], "size": [1, 1]}}})
    assert "<style>" not in svg
    assert proposal_svg.output_faults(svg) == []


def test_a_state_name_that_would_widen_its_css_rule_stops_the_drawing(tmp_path):
    """The fifth review's repro, end to end: a state named `a,body{display:none}b`
    on a placed lamp put `body{display:none}` into the face's <style>."""
    from portrayal import proposal_render
    old = "{id: sys, ref: common/led-dot@1, at: [424.0, 20.0], for: chassis,"
    new = ("{id: sys, ref: common/led-dot@1, at: [424.0, 20.0], for: chassis, "
           "states: [{name: 'a,body{display:none}b', color: '#f00'}],")
    files = with_device_text(old, new)
    assert files != with_skin(), "the fixture's sys placement moved"
    with pytest.raises(Exception, match="goes into the face's CSS|reaches past"):
        proposal_render.render_files(files, [str(ROOT / "library")], tmp_path / "proposal",
                                     schemas=str(ROOT / "spec" / "schemas"))



def test_an_unplaced_components_state_name_cannot_widen_its_css(tmp_path):
    """Sixth review: components_index drew a proposal component that no device
    places, with its state names in selectors, past render.py's name check."""
    from portrayal import proposal_render
    files = with_skin()
    contract = next(f for f in files if f["box"] == "component")
    bad_state = """{name: 'a{fill:"/*"}body{display:none}.state-b{fill:"*/"}.state-c', color: '#f00'}"""
    skin = next(f for f in files if f["box"] == "skin")
    extra = [dict(contract, path="components/example/psu-x/v1/contract.yaml",
                  text=contract["text"].replace("name: psu-650w", "name: psu-x")
                  .replace("{name: fault, color: '#eab308'}", bad_state)),
             dict(skin, path="components/example/psu-x/v1/skins/default.svg")]
    assert bad_state in extra[0]["text"]
    # the control: the same component with a plain state name IS drawn, so the
    # refusal below is about the name and not about an unplaced part
    good = [dict(extra[0], text=extra[0]["text"].replace(bad_state, "{name: fault, color: '#eab308'}")), extra[1]]
    drawn = proposal_render.render_files(files + good, [str(ROOT / "library")], tmp_path / "good" / "proposal",
                                         schemas=str(ROOT / "spec" / "schemas"))
    assert "components/example--psu-x--v1--default.svg" in drawn["dist"], sorted(drawn["dist"])[:20]
    with pytest.raises(Exception, match="goes into the face's CSS|reaches past|comment or string"):
        proposal_render.render_files(files + extra, [str(ROOT / "library")], tmp_path / "bad" / "proposal",
                                     schemas=str(ROOT / "spec" / "schemas"))


@pytest.mark.parametrize("colour", ["red/*", "'red'", '"red"'])
def test_a_state_colour_cannot_comment_out_the_rest_of_its_face(colour):
    from portrayal import render
    with pytest.raises(ValueError, match="would end the CSS"):
        render.state_style({"color": colour})


@pytest.mark.parametrize("face", [
    '<svg xmlns="http://www.w3.org/2000/svg"><style>#app<g>.state-a</g>{opacity:0}</style></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><style>.state-a{<g>fill:</g>position:fixed}</style></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><style>.state-a{fill:red}<g/></style></svg>',
], ids=["selector", "declaration", "empty-child"])
def test_a_style_holds_text_and_no_element(face):
    """Eighth review: a browser builds the sheet from a <style>'s own text and
    drops a child element's, so `#app<g>.state-a</g>{opacity:0}` read as a
    drawing's rule here and applied `#app{opacity:0}` there."""
    assert any("element inside" in f for f in proposal_svg.output_faults(face)), proposal_svg.output_faults(face)


def test_svg_inert_empties_a_style_that_holds_an_element():
    script = """
import { scrubSvg } from './kit/svg-inert.js';
const node = (localName, kids = [], textContent = '') => ({
  localName, namespaceURI: 'http://www.w3.org/2000/svg', attributes: [], children: kids, childNodes: kids,
  textContent, removeAttribute() {}, remove() {} });
const held = node('style', [node('g')], '#app.state-a{opacity:0}');
const plain = node('style', [], '.state-a{opacity:0}');
scrubSvg(node('svg', [held, plain]));
console.log(JSON.stringify([held.textContent, plain.textContent]));
"""
    p = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True,
                       cwd=ROOT, timeout=60)
    assert p.returncode == 0, p.stderr[-2000:]
    assert json.loads(p.stdout) == ["", ".state-a{opacity:0}"]


def test_a_byte_order_mark_in_a_style_is_refused_by_both_checks():
    """JavaScript's `\\s` matches U+FEFF and Python's does not, so the two
    checks split on it; neither accepts it now."""
    css = ".state-a\ufeff.state-b{opacity:0}"
    assert proposal_svg.style_fault(css)
    p = subprocess.run(["node", "--input-type=module", "-e",
                        "import { styleFault } from './kit/svg-inert.js';"
                        "console.log(styleFault(process.argv[1]))", css],
                       capture_output=True, text=True, cwd=ROOT, timeout=60)
    assert p.stdout.strip() == "true", p.stdout + p.stderr[-500:]


def test_a_skin_name_that_leaves_the_parts_folder_is_refused(tmp_path):
    """Eighth review: a configuration's `skins:` value became a file name, so
    `../../<anywhere>/x` drew any .svg on the machine into the face."""
    from portrayal import proposal_render
    secret = tmp_path / "elsewhere"
    secret.mkdir()
    (secret / "probe.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1">'
                                      '<text>TOP-SECRET-CONTENT</text></svg>')
    files = with_device_text("configurations:\n",
                             f"configurations:\n  esc:\n    skins: {{psu-650w: '../../../../../../../../..{secret}/probe'}}\n")
    assert files != with_skin(), "the fixture no longer has a `configurations:` line to plant into"
    with pytest.raises(Exception, match="names a file"):
        proposal_render.render_files(files, [str(ROOT / "library")], tmp_path / "a" / "proposal",
                                     schemas=str(ROOT / "spec" / "schemas"))


def test_a_contract_skin_name_that_leaves_its_folder_is_refused(tmp_path):
    from portrayal import proposal_render
    files = with_skin()
    contract = next(f for f in files if f["box"] == "component")
    assert "skins: [default]" in contract["text"] or "skins:" in contract["text"]
    import re as _re
    bad = _re.sub(r"skins:\s*\[[^\]]*\]", "skins: ['../../../../x']", contract["text"])
    assert bad != contract["text"], "the fixture's contract no longer writes `skins: [...]` on one line"
    files = [dict(f, text=bad) if f is contract else f for f in files]
    # the box is refused where it is written, so neither lint nor render opens the name
    from portrayal import proposal
    linted = proposal.lint_files(files, [str(ROOT / "library")], str(ROOT / "spec" / "schemas"), tmp_path / "lint")
    named = [p for p in linted["problems"] if p["rule"] == "bad-path" and "skin name" in p["message"]]
    assert named, linted["problems"][:5]
    assert not [p for p in linted["problems"] if p["rule"] in ("L3", "L4") and "viewBox" in p["message"]]
    try:
        drawn = proposal_render.render_files(files, [str(ROOT / "library")], tmp_path / "proposal",
                                             schemas=str(ROOT / "spec" / "schemas"))
    except Exception:
        return
    assert [p for p in drawn["problems"] if p["rule"] == "bad-path"], drawn["problems"]


@pytest.mark.parametrize("css", [
    "/<![CDATA[*]]>{} #app{opacity:0} *]]>/",
    ".state-a{fill:url(#a/*)} #app{opacity:0} .state-b{fill:url(#*/b)}",
    '.state-a[data-x="\n"]{opacity:0} /*\n]{} #app{opacity:0} /* */',
], ids=["cdata-marker", "comment-in-url", "newline-in-string"])
def test_text_the_checks_and_a_browser_read_differently_is_refused(css):
    """Ninth review: each of these read as a drawing's own rules to both
    checks and applied `#app{opacity:0}` in Chromium."""
    assert proposal_svg.style_fault(css), css
    p = subprocess.run(["node", "--input-type=module", "-e",
                        "import { styleFault } from './kit/svg-inert.js';"
                        "console.log(styleFault(process.argv[1]))", css],
                       capture_output=True, text=True, cwd=ROOT, timeout=60)
    assert p.stdout.strip() == "true", p.stdout + p.stderr[-500:]
