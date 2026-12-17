#!/usr/bin/env python3
"""The SVG a proposal brings, checked against an allowlist before it is used
(portrayal-site#286 review).

A proposal's skin box is text a chat assistant wrote after reading vendor
documents, so a prompt-injected page can plant markup in it. The renderer
copies a skin's children into the face as they are (render.py), and the 3D
viewer reads face SVG into the page, so a skin with `<image onerror=...>`
would run script on the site. Library skins are reviewed; a proposal's are
not. So every skin a proposal brings passes `check()` before it is written:

  - only the ELEMENTS in `ELEMENTS` and the ATTRIBUTES in `ATTRIBUTES` (and
    `data-*`) are kept. The lists are what the library's own skins use, plus
    a few static shape and text ones; nothing that runs, loads, links or
    animates (`script`, `foreignObject`, `image`, `a`, `style`, `set`,
    `animate`, `iframe`, every `on*` handler, ...).
  - an `href` / `xlink:href` must be a same-document `#id`.
  - no attribute value may hold `javascript:`, `expression(`, `@import`, a
    backslash escape, or a `url(...)` that is not `url(#id)`.
  - a DOCTYPE, an entity declaration or a processing instruction (an
    `xml-stylesheet`) refuses the whole skin, as does a skin that does not
    parse or whose root is not an SVG `svg`.

`check(text)` returns (text to write, findings). A clean skin is returned
byte for byte. Otherwise each finding names its line, and the text is the
skin with what was found removed (an element with everything inside it),
or None when nothing of it may be used. The kit turns each finding into an
`unsafe-svg` error on the skin's box (proposal_components.py), so a proposal
carrying one is never clean.
"""
import re
import xml.etree.ElementTree as ET
from xml.parsers import expat

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
XML_NS = "http://www.w3.org/XML/1998/namespace"

ELEMENTS = frozenset("""
    svg g defs symbol use title desc
    path rect circle ellipse line polyline polygon
    text tspan
    clipPath mask pattern marker linearGradient radialGradient stop
""".split())

ATTRIBUTES = frozenset("""
    id class display visibility opacity transform viewBox preserveAspectRatio width height x y
    version
    d points cx cy r rx ry fx fy x1 x2 y1 y2 pathLength
    fill fill-opacity fill-rule clip-rule stroke stroke-width stroke-opacity stroke-linecap
    stroke-linejoin stroke-dasharray stroke-dashoffset stroke-miterlimit color paint-order
    vector-effect shape-rendering text-rendering overflow style
    clip-path mask clipPathUnits maskUnits maskContentUnits patternUnits patternContentUnits
    patternTransform gradientUnits gradientTransform spreadMethod offset stop-color stop-opacity
    marker-start marker-mid marker-end markerWidth markerHeight markerUnits refX refY orient
    font-family font-size font-style font-weight font-variant letter-spacing word-spacing
    text-anchor dominant-baseline alignment-baseline baseline-shift text-decoration dx dy rotate
    textLength lengthAdjust
    href
""".split())

XML_ATTRIBUTES = frozenset({"space", "lang"})

DATA = re.compile(r"^data-[a-z0-9-]+$")
SAME_DOCUMENT = re.compile(r"^#[A-Za-z_][\w.:-]*$")
# CSS reads function names in any case: `URL(` loads exactly as `url(` does.
URL = re.compile(r"url\(\s*(['\"]?)\s*([^'\")\s]*)", re.I)
# `image-set(` (and `-webkit-image-set(`) loads from a bare string, no url() needed
BAD_VALUE = ("javascript:", "vbscript:", "expression(", "@import", "\\", "-moz-binding", "behavior:",
             "image-set(", "src(", "image(", "cross-fade(", "element(")
# namespaces a browser renders as live markup inside an SVG: an XHTML <img src> or
# <video poster> loads the moment it is parsed, shown or not (#1975 re-review)
LIVE_NS = frozenset({"http://www.w3.org/1999/xhtml", "http://www.w3.org/1998/Math/MathML"})
# attributes that load whatever element carries them
LOADING_ATTRIBUTES = frozenset({"src", "srcset", "poster", "background", "action", "formaction", "data", "ping"})

HINT = ("a skin is plain shapes and text: remove scripts, event handlers (on...), links, images, "
        "foreignObject, style elements and anything that loads from outside; an href may only "
        "point inside the skin (#id)")


def _split(name):
    """(namespace, local) of an expat 'uri local' or an ElementTree '{uri}local' name."""
    if name.startswith("{"):
        ns, local = name[1:].split("}", 1)
        return ns, local
    if " " in name:
        ns, local = name.split(" ", 1)
        return ns, local
    return "", name


def _shown(ns, local):
    return {XLINK_NS: "xlink:", XML_NS: "xml:"}.get(ns, f"{{{ns}}}" if ns and ns != SVG_NS else "") + local


def element_fault(name):
    """Why the element `name` may not be used, or None."""
    ns, local = _split(name)
    if ns != SVG_NS or local not in ELEMENTS:
        return f"<{_shown(ns, local)}> is not an element a skin may use"
    return None


def value_fault(value):
    """Why an attribute value may not be used, or None."""
    flat = re.sub(r"[\s\x00-\x1f]", "", value).lower()
    for bad in BAD_VALUE:
        if bad in flat:
            return f"its value holds {bad!r}"
    for m in URL.finditer(value):
        if not m.group(2).startswith("#"):
            return "its value has a url() that is not inside the skin (#id)"
    return None


def attribute_fault(name, value):
    """Why the attribute `name="value"` may not be used, or None."""
    ns, local = _split(name)
    shown = _shown(ns, local)
    if ns == XLINK_NS and local == "href" or not ns and local == "href":
        if not SAME_DOCUMENT.match(value.strip()):
            return f"{shown}={value[:60]!r} points outside the skin; only #id is allowed"
        return None
    if ns == XML_NS:
        allowed = local in XML_ATTRIBUTES
    else:
        allowed = not ns and (local in ATTRIBUTES or bool(DATA.match(local)))
    if not allowed:
        return f"{shown} is not an attribute a skin may use"
    fault = value_fault(value)
    return f"{shown}: {fault}" if fault else None


def _scan(text):
    """Walk `text` with expat. Returns (findings, refused): each finding
    {line, message}; `refused` when nothing of the skin may be used."""
    found, refused = [], False
    skip = [0]                       # depth inside an element already refused
    first = [True]

    p = expat.ParserCreate(namespace_separator=" ")

    def whole(message):
        nonlocal refused
        refused = True
        found.append({"line": p.CurrentLineNumber, "message": message})

    def start(name, attrs):
        if skip[0]:
            skip[0] += 1
            return
        if first[0] and _split(name) != (SVG_NS, "svg"):
            whole(f"the root is <{_shown(*_split(name))}>, not an SVG <svg>")
        first[0] = False
        fault = element_fault(name)
        if fault:
            found.append({"line": p.CurrentLineNumber, "message": f"{fault}; it was removed"})
            skip[0] = 1
            return
        for k, v in attrs.items():
            fault = attribute_fault(k, v)
            if fault:
                found.append({"line": p.CurrentLineNumber, "message": f"{fault}; it was removed"})

    def end(_name):
        if skip[0]:
            skip[0] -= 1

    p.StartElementHandler = start
    p.EndElementHandler = end
    p.StartDoctypeDeclHandler = lambda *a: whole("a skin may not declare a DOCTYPE")
    p.EntityDeclHandler = lambda *a: whole("a skin may not declare entities")
    p.ProcessingInstructionHandler = lambda target, _d: whole(
        f"a skin may not carry the processing instruction <?{target}?>")
    p.ExternalEntityRefHandler = lambda *a: whole("a skin may not refer to an external entity") or 1
    try:
        p.Parse(text, True)
    except expat.ExpatError as e:
        found.append({"line": e.lineno, "message": f"the skin does not parse as XML: {expat.ErrorString(e.code)}"})
        refused = True
    return found, refused


def _strip(root):
    """Remove from the ElementTree `root` what `_scan` found."""
    for parent in list(root.iter()):
        for child in list(parent):
            if element_fault(child.tag):
                parent.remove(child)
        for k, v in list(parent.attrib.items()):
            if attribute_fault(k, v):
                del parent.attrib[k]


def check(text):
    """(text to use, findings) for a skin a proposal brings; see the module
    doc. Text is the skin unchanged when there are no findings, the skin
    stripped of them, or None when none of it may be used."""
    found, refused = _scan(text)
    if not found:
        return text, []
    if refused:
        return None, found
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", XLINK_NS)
    root = ET.fromstring(text)
    _strip(root)
    return ET.tostring(root, encoding="unicode") + "\n", found


# ---- the tripwire on what render hands back ----------------------------------

# Elements no face may carry, whatever drew it: what runs, embeds, links or animates.
NEVER = frozenset("script foreignObject iframe object embed a image set animate animateMotion "
                  "animateTransform animateColor discard handler listener".split())


# WHAT A FACE'S <style> MAY SAY. A <style> in an inline SVG styles the whole
# page it sits in, and classes, ids and attributes share the page's namespace:
# a rule that loads nothing (`body{display:none}`, `[data-mode]{position:
# fixed}`) still hides or covers what the page says around the drawing (#1975
# reviews). So a face's CSS is held to the shape render writes:
#   - each selector's SUBJECT (its last compound) carries a mark only drawings
#     carry: a `state-*` class, the kit's `portrayal-highlight`/`portrayal-dim`,
#     or a `data-class`/`data-seg`/`data-lamped` attribute. `[data-path]`, which
#     the kit's own HTML also carries, may set the cursor and nothing else;
#   - no `*`, no type but `g`, no pseudo-class but `:not()`, no at-rule but
#     @keyframes, no html/body/:root;
#   - declarations name only the properties render writes, with no quotes, and
#     comments are read as CSS reads them: `/*` inside a string is not one.
# Every library face fits; kit/svg-inert.js holds the same shape.
KEYFRAME_STEP = re.compile(r"(from|to|\d+(\.\d+)?%)(\s*,\s*(from|to|\d+(\.\d+)?%))*\Z")
PAGE_WIDE = re.compile(r"(?<![\w-])(html|body|head|:root)(?![\w-])", re.I)
OWN_CLASS = re.compile(r"(state-[\w-]+|portrayal-highlight|portrayal-dim)\Z")
DRAWING_MARK = re.compile(r"\.(state-[\w-]+|portrayal-highlight|portrayal-dim)(?![\w-])"
                          r"|\[data-(class|seg|lamped)\]")
PROPERTIES = frozenset("--led-color --led-color-alt opacity filter fill cursor stroke stroke-width animation".split())
TYPE = re.compile(r"(?:^|[\s>+~,(])([a-zA-Z][\w-]*)")
NOT = re.compile(r":not\([^()\s>+~,]*\)")   # one compound: no combinator, no nesting


def _strip_comments(css):
    """`css` without its comments, read as CSS reads them; None when a string
    is not closed or holds a `/*` (a comment a regex would see and CSS not)."""
    out, i, n, depth = [], 0, len(css), 0
    while i < n:
        c = css[i]
        if c in "\"'":
            j = css.find(c, i + 1)
            # CSS ends a string at a line break, so one that holds a break is read
            # differently from here on by a browser
            if j < 0 or "/*" in css[i:j] or "*/" in css[i:j] or re.search(r"[\n\r\f]", css[i:j]):
                return None
            out.append(css[i:j + 1])
            i = j + 1
        elif css.startswith("/*", i):
            # inside `url(` CSS reads `/*` as part of the address, not as a comment
            if depth:
                return None
            j = css.find("*/", i + 2)
            if j < 0:
                return None
            i = j + 2
        elif css.startswith("*/", i):
            return None
        else:
            depth += (c == "(") - (c == ")" and depth > 0)
            out.append(c)
            i += 1
    return "".join(out)


# AN ATTRIBUTE SELECTOR, read as CSS reads it: a quoted value may hold `)`, `]`,
# `.state-a` or anything else, and none of it is selector. Every check below
# runs on the selector with each one cut to its bare name (`[data-class]`), so
# `:not([data-q=")"].state-a)` cannot end its `:not(` early or lend the
# subject a mark it does not carry (#1975 seventh review).
ATTRIBUTE = re.compile(r"""\[\s*([\w-]+)\s*(?:[~|^$*]?=\s*(?:"[^"]*"|'[^']*'|[\w-]+)\s*)?\]""")


def _selector_fault(sel, props):
    if not sel or PAGE_WIDE.search(sel) or "*" in sel:
        return True
    norm = ATTRIBUTE.sub(lambda m: f"[{m.group(1)}]", sel)
    if re.search(r"['\"\\]", norm) or re.search(r"\[(?![\w-]+\])", norm):
        return True
    if re.search(r":(?!not\()", norm):
        return True
    # one level of :not(), holding no parenthesis of its own
    if re.search(r"[()]", NOT.sub("", norm)):
        return True
    if any(not OWN_CLASS.match(c) for c in re.findall(r"\.([\w-]+)", norm)):
        return True
    if any(not a.startswith("data-") for a in re.findall(r"\[([\w-]+)\]", norm)):
        return True
    if any(t != "g" for t in TYPE.findall(norm)):
        return True
    # the subject: the last compound, after any combinator, less its :not()s
    subject = NOT.sub("", re.split(r"[\s>+~]+", norm.strip())[-1])
    if DRAWING_MARK.search(subject):
        return False
    return not (subject == "[data-path]" and props <= {"cursor"})


def _declarations(body):
    """The property names of a block's declarations, or None when one is not
    a plain `name: value` render would write."""
    props = set()
    for d in body.split(";"):
        if not d.strip():
            continue
        name, colon, value = d.partition(":")
        name = name.strip()
        if not colon or name not in PROPERTIES or re.search(r"['\"]|url\(\s*[^#\s]", value, re.I):
            return None
        # the cursor is the one property a rule on `[data-path]` may set, and
        # that attribute is on the kit's own HTML too: a hand or an arrow only
        if name == "cursor" and value.strip() not in ("pointer", "default"):
            return None
        props.add(name)
    return props


def style_fault(css):
    """Why a <style>'s text could reach past its own drawing, or None."""
    if "\ufeff" in css:
        return "a byte-order mark, which Python and JavaScript read differently"
    # no library face writes a `<` in a style, and an escaped `&lt;![CDATA[` is text
    # a browser keeps where a reader that strips CDATA markers would not
    if "<" in css:
        return "a `<`, which no drawing's style holds"
    css = _strip_comments(css)
    if css is None:
        return "a comment or string CSS would read differently"
    i, n = 0, len(css)

    def block(j):
        k = css.find("}", j + 1)
        return None if k < 0 or "{" in css[j + 1:k] else k

    def skip(j):
        while j < n and css[j] in " \t\r\n;":
            j += 1
        return j

    while True:
        i = skip(i)
        if i >= n:
            return None
        o = css.find("{", i)
        if o < 0:
            return "text outside any rule"
        head = css[i:o].strip()
        if head.startswith("@"):
            if not re.match(r"@keyframes\s+[\w-]+\Z", head):
                return f"an at-rule other than @keyframes ({head[:40]!r})"
            j = o + 1
            while True:
                j = skip(j)
                if j < n and css[j] == "}":
                    i = j + 1
                    break
                so = css.find("{", j)
                if so < 0 or not KEYFRAME_STEP.match(css[j:so].strip()):
                    return "a keyframe step that is not from, to or a percentage"
                k = block(so)
                if k is None:
                    return "a rule with a block inside its block"
                if _declarations(css[so + 1:k]) is None:
                    return "a declaration render does not write"
                j = k + 1
            continue
        k = block(o)
        if k is None:
            return "a rule with a block inside its block"
        props = _declarations(css[o + 1:k])
        if props is None:
            return "a declaration render does not write"
        for sel in head.split(","):
            if _selector_fault(sel.strip(), props):
                return f"a selector that reaches past the drawing ({sel.strip()[:40]!r})"
        i = k + 1


def output_faults(text):
    """What in a rendered face (or any SVG of the overlay build) could run or
    load: a NEVER element, an `on*` attribute, an href that is not `#id`, a
    value that runs or loads from outside. Library faces have none; a skin
    was stripped by `check`; so a fault here is something else of the
    proposal (a value from its YAML) that reached the SVG, and render refuses
    to hand the drawing back. Returns messages, [] when clean."""
    faults = []
    # a <style>'s text, joined: expat hands character data over in pieces (split
    # at newlines and entities), so a regex per piece misses `ur&#108;(`
    style = []
    depth = [0]  # how many <style> elements are open: one inside another keeps the outer's text whole

    def start(name, attrs):
        ns, local = _split(name)
        # a <style> stays open across any element inside it (`<style><g/>@import`),
        # and a <style> inside a <style> neither clears nor ends the text being read
        # (`@imp<style/>ort`): the CSS is checked once, whole, when the outermost closes
        # a browser builds the sheet from a <style>'s OWN text; text inside a child
        # element is read here and dropped there (`#app<g>.state-a</g>{opacity:0}`),
        # so a <style> holds text and nothing else
        if depth[0]:
            faults.append("a <style> with an element inside it")
        if local.lower() == "style":
            depth[0] += 1
        if local in NEVER or local.lower() in {n.lower() for n in NEVER} or ns in LIVE_NS:
            faults.append(f"<{local}>")
        for k, v in attrs.items():
            kns, klocal = _split(k)
            if klocal.lower() in LOADING_ATTRIBUTES:
                faults.append(f"{klocal}={v[:60]!r}")
            elif klocal.lower().startswith("on"):
                faults.append(f"{klocal}=")
            elif klocal == "href" and not SAME_DOCUMENT.match(v.strip()):
                faults.append(f"href={v[:60]!r}")
            elif value_fault(v) and not klocal.startswith("data-"):
                faults.append(f"{klocal}={v[:60]!r}")

    def chars(data):
        if depth[0]:
            style.append(data)

    def end(name):
        if _split(name)[1].lower() != "style" or not depth[0]:
            return
        depth[0] -= 1
        if depth[0]:
            return
        css = "".join(style)
        style.clear()
        # a backslash is a CSS escape (`u\72l(`), which no library face needs
        if "\\" in css or re.search(r"@import|expression\(|image-set\(|\b(?:src|image|cross-fade|element)\(|"
                                     r"url\(\s*['\"]?\s*[^#'\"\s]", css, re.I):
            faults.append("a <style> that loads from outside")
        elif (why := style_fault(css)):
            faults.append(f"a <style> with {why}")

    p = expat.ParserCreate(namespace_separator=" ")
    p.StartElementHandler = start
    p.EndElementHandler = end
    p.CharacterDataHandler = chars
    p.StartDoctypeDeclHandler = lambda *a: faults.append("a DOCTYPE")
    p.Parse(text, True)
    return faults
