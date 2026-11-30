// SVG text into the page without running anything in it (portrayal-site#286).
//
// The viewer reads face SVG into the live document to measure it (the hit
// index, relief extraction, zone layout, lamp phases). `div.innerHTML = text`
// is the HTML parser: an `<image onerror=...>` or `<svg onload=...>` in the
// text runs in the page's origin, and the Add a device page hands the viewer a
// stranger's proposal build. The proposal tools already refuse such markup
// (spec/tools/portrayal/proposal_svg.py); this is the second wall.
//
// `inertSvg(text)` parses with DOMParser as image/svg+xml (an XML document,
// where scripts never run), removes what could run or load anything, and
// imports the root into the page's document. A library face carries none of
// what is removed (its <style> is kept), so it measures exactly as before.

// elements that run, embed or animate (SMIL `set`/`animate` can rewrite an href)
const DROP = new Set(['script', 'foreignobject', 'iframe', 'object', 'embed', 'handler', 'listener',
  'set', 'animate', 'animatemotion', 'animatetransform', 'animatecolor', 'discard']);

const flat = v => String(v).replace(/[\s\u0000-\u001f]/g, '').toLowerCase();
const RUNS = /javascript:|vbscript:/;
// CSS that loads from outside: an @import, a url() not inside the document (any case:
// CSS reads `URL(` too), an image-set() (which loads a bare string), IE's expression()
// any other function that takes a URL (src(), image(), cross-fade(), element()), and a
// backslash: a CSS escape (`u\72l(`) spells any of these past a plain match
const LOADS = /\\|@import|expression\(|image-set\(|\b(?:src|image|cross-fade|element)\(|url\(\s*(?!['"]?\s*#)/i;
// namespaces a browser renders live inside an SVG: an XHTML <img src> or <video poster>
// loads as soon as it is imported, shown or not
const LIVE_NS = new Set(['http://www.w3.org/1999/xhtml', 'http://www.w3.org/1998/Math/MathML']);
// attributes that load whatever element carries them
const LOADING = new Set(['src', 'srcset', 'poster', 'background', 'action', 'formaction', 'data', 'ping']);

// WHAT A FACE'S <style> MAY SAY: the shape render writes, as proposal_svg.py's
// style_fault holds it. A <style> in an inline SVG styles the whole page, and
// classes and ids share the page's namespace, so `body{display:none}` or
// `.warning{display:none}` loads nothing and still hides the page around the
// drawing (#1975 review). Every library face fits this.
const KEYFRAME_STEP = /^(from|to|\d+(\.\d+)?%)(\s*,\s*(from|to|\d+(\.\d+)?%))*$/;
const PAGE_WIDE = /(^|[^\w-])(html|body|head|:root)(?![\w-])/i;
const OWN_CLASS = /^(state-[\w-]+|portrayal-highlight|portrayal-dim)$/;
const NOT = /:not\([^()]*\)/g;

function selectorFault(sel) {
  const bare = sel.replace(/\[[^\]]*\]/g, '[]');
  const outside = bare.replace(NOT, '');
  if (!sel || !/[#.[]/.test(outside) || PAGE_WIDE.test(sel) || /:(?!not\()/.test(bare)) return true;
  if ([...bare.matchAll(/\.([\w-]+)/g)].some(m => !OWN_CLASS.test(m[1]))) return true;
  if ([...sel.matchAll(/\[\s*([\w-]+)/g)].some(m => !m[1].startsWith('data-'))) return true;
  if ([...bare.matchAll(/(?:^|[\s>+~,(])([a-zA-Z][\w-]*)/g)].some(m => m[1] !== 'g')) return true;
  return !/\.(state-[\w-]+|portrayal-highlight|portrayal-dim)|\[\s*data-/.test(sel.replace(NOT, ''));
}

/** True when a <style>'s text could reach past its own drawing. */
export function styleFault(text) {
  const css = String(text || '').replace(/\/\*[\s\S]*?\*\//g, '').replace('<![CDATA[', '').replace(']]>', '');
  const n = css.length;
  let i = 0;
  const block = j => {
    const k = css.indexOf('}', j + 1);
    return k < 0 || css.slice(j + 1, k).includes('{') ? -1 : k;
  };
  const ws = j => { while (j < n && ' \t\r\n;'.includes(css[j])) j++; return j; };
  for (;;) {
    i = ws(i);
    if (i >= n) return false;
    const o = css.indexOf('{', i);
    if (o < 0) return true;
    const head = css.slice(i, o).trim();
    if (head.startsWith('@')) {
      if (!/^@keyframes\s+[\w-]+$/.test(head)) return true;
      let j = o + 1;
      for (;;) {
        j = ws(j);
        if (j < n && css[j] === '}') { i = j + 1; break; }
        const so = css.indexOf('{', j);
        if (so < 0 || !KEYFRAME_STEP.test(css.slice(j, so).trim())) return true;
        const k = block(so);
        if (k < 0) return true;
        j = k + 1;
      }
      continue;
    }
    const k = block(o);
    if (k < 0) return true;
    if (head.split(',').some(s => selectorFault(s.trim()))) return true;
    i = k + 1;
  }
}

/** Remove from the element tree under `root` (itself included in the
 *  attribute pass) whatever could run or load: the elements in DROP, every
 *  `on*` attribute, an href that is not `#id` (or a `data:image/` on an
 *  `<image>`), a `javascript:` value, and a style that loads from outside.
 *  Returns how many things it removed. Works on any DOM-like tree. */
export function scrubSvg(root) {
  let removed = 0;
  const walk = el => {
    for (const a of [...(el.attributes || [])]) {
      const name = a.name.toLowerCase();
      const local = name.includes(':') ? name.slice(name.indexOf(':') + 1) : name;
      const v = flat(a.value);
      const bad = local.startsWith('on') || LOADING.has(local)
        || RUNS.test(v)
        || (local === 'href' && !v.startsWith('#')
            && !(String(el.localName || el.tagName).toLowerCase() === 'image' && v.startsWith('data:image/')))
        // any attribute, not only style: a presentation attribute (`fill`, `mask`) loads too
        || LOADS.test(a.value);
      if (bad) { el.removeAttribute(a.name); removed++; }
    }
    // comments and processing instructions: inert in XML, but `restyleText` and
    // `nodeSvg` hand the face on as HTML-serialised text, where `<!--><img ...>`
    // would come alive the moment anything re-parsed it as HTML
    for (const c of [...(el.childNodes || [])]) {
      if (c.nodeType === 7 || c.nodeType === 8) { c.remove(); removed++; }
    }
    for (const c of [...(el.children || [])]) {
      const tag = String(c.localName || c.tagName || '').toLowerCase();
      if (DROP.has(tag) || LIVE_NS.has(c.namespaceURI)) { c.remove(); removed++; continue; }
      if (tag === 'style' && (LOADS.test(c.textContent || '') || styleFault(c.textContent))) {
        c.textContent = ''; removed++;
      }
      walk(c);
    }
  };
  walk(root);
  return removed;
}

/** `text` as an `<svg>` element of `doc`, parsed as XML and scrubbed, ready to
 *  append; null when it is not an SVG document. */
export function inertSvg(text, doc = document) {
  const parsed = new DOMParser().parseFromString(String(text || ''), 'image/svg+xml');
  const root = parsed.documentElement;
  if (!root || String(root.localName || root.tagName).toLowerCase() !== 'svg'
      || (parsed.querySelector && parsed.querySelector('parsererror'))) return null;
  scrubSvg(root);
  return doc.importNode(root, true);
}

/** Put `text`'s scrubbed `<svg>` into `div` in place of its children, as
 *  `div.innerHTML = text` did, without running anything. Returns the svg or null. */
export function setSvg(div, text) {
  const svg = inertSvg(text, div.ownerDocument || document);
  div.replaceChildren(...(svg ? [svg] : []));
  return svg;
}
