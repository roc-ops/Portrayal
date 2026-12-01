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

// WHAT A FACE'S <style> MAY SAY: the shape render writes, exactly as
// proposal_svg.py's style_fault holds it (a test keeps the two agreeing). A
// <style> in an inline SVG styles the whole page, and classes, ids and data-*
// attributes share the page's namespace, so a rule that loads nothing still
// hides or covers the page around the drawing (#1975 reviews). Each selector's
// subject must carry a mark only drawings carry (`state-*`, the kit's
// highlight/dim, data-class/-seg/-lamped; `[data-path]` may set the cursor and
// nothing else); declarations name only the properties render writes; and
// comments are read as CSS reads them. Every library face fits.
const KEYFRAME_STEP = /^(from|to|\d+(\.\d+)?%)(\s*,\s*(from|to|\d+(\.\d+)?%))*$/;
const PAGE_WIDE = /(^|[^\w-])(html|body|head|:root)(?![\w-])/i;
const OWN_CLASS = /^(state-[\w-]+|portrayal-highlight|portrayal-dim)$/;
const DRAWING_MARK = /\.(state-[\w-]+|portrayal-highlight|portrayal-dim)(?![\w-])|\[data-(class|seg|lamped)\]/;
const PROPERTIES = new Set(['--led-color', '--led-color-alt', 'opacity', 'filter', 'fill', 'cursor',
  'stroke', 'stroke-width', 'animation']);
const NOT = /:not\([^()\s>+~,]*\)/g;   // one compound: no combinator, no nesting
// an attribute selector read as CSS reads it, its quoted value holding nothing
// that is selector; every check runs on the selector with each cut to its name,
// so `:not([data-q=")"].state-a)` cannot end its :not( early (#1975 review)
const ATTRIBUTE = /\[\s*([\w-]+)\s*(?:[~|^$*]?=\s*(?:"[^"]*"|'[^']*'|[\w-]+)\s*)?\]/g;

function stripComments(css) {
  let out = '', i = 0, depth = 0;
  const n = css.length;
  while (i < n) {
    const c = css[i];
    if (c === '"' || c === "'") {
      const j = css.indexOf(c, i + 1);
      // CSS ends a string at a line break, so one that holds a break reads
      // differently from here on in a browser
      if (j < 0 || css.slice(i, j).includes('/*') || css.slice(i, j).includes('*/')
          || /[\n\r\f]/.test(css.slice(i, j))) return null;
      out += css.slice(i, j + 1); i = j + 1;
    } else if (css.startsWith('/*', i)) {
      // inside `url(` CSS reads `/*` as part of the address, not as a comment
      if (depth) return null;
      const j = css.indexOf('*/', i + 2);
      if (j < 0) return null;
      i = j + 2;
    } else if (css.startsWith('*/', i)) {
      return null;
    } else {
      if (c === '(') depth++; else if (c === ')' && depth > 0) depth--;
      out += c; i++;
    }
  }
  return out;
}

function selectorFault(sel, props) {
  if (!sel || PAGE_WIDE.test(sel) || sel.includes('*')) return true;
  const norm = sel.replace(ATTRIBUTE, (_, name) => `[${name}]`);
  if (/['"\\]/.test(norm) || /\[(?![\w-]+\])/.test(norm)) return true;
  if (/:(?!not\()/.test(norm)) return true;
  if (/[()]/.test(norm.replace(NOT, ''))) return true;
  if ([...norm.matchAll(/\.([\w-]+)/g)].some(m => !OWN_CLASS.test(m[1]))) return true;
  if ([...norm.matchAll(/\[([\w-]+)\]/g)].some(m => !m[1].startsWith('data-'))) return true;
  if ([...norm.matchAll(/(?:^|[\s>+~,(])([a-zA-Z][\w-]*)/g)].some(m => m[1] !== 'g')) return true;
  const parts = norm.trim().split(/[\s>+~]+/);
  const subject = parts[parts.length - 1].replace(NOT, '');
  if (DRAWING_MARK.test(subject)) return false;
  return !(subject === '[data-path]' && [...props].every(p => p === 'cursor'));
}

function declarations(body) {
  const props = new Set();
  for (const d of body.split(';')) {
    if (!d.trim()) continue;
    const at = d.indexOf(':');
    const name = at < 0 ? '' : d.slice(0, at).trim();
    if (at < 0 || !PROPERTIES.has(name) || /['"]|url\(\s*[^#\s]/i.test(d.slice(at + 1))) return null;
    // the one property a rule on [data-path] may set, on the kit's own HTML too
    if (name === 'cursor' && !['pointer', 'default'].includes(d.slice(at + 1).trim())) return null;
    props.add(name);
  }
  return props;
}

/** True when a <style>'s text could reach past its own drawing. */
export function styleFault(text) {
  if (String(text || '').includes('\uFEFF')) return true;
  if (String(text || '').includes('<')) return true;
  const css = stripComments(String(text || ''));
  if (css === null) return true;
  const n = css.length;
  let i = 0;
  const block = j => {
    const k = css.indexOf('}', j + 1);
    return k < 0 || css.slice(j + 1, k).includes('{') ? -1 : k;
  };
  const skip = j => { while (j < n && ' \t\r\n;'.includes(css[j])) j++; return j; };
  for (;;) {
    i = skip(i);
    if (i >= n) return false;
    const o = css.indexOf('{', i);
    if (o < 0) return true;
    const head = css.slice(i, o).trim();
    if (head.startsWith('@')) {
      if (!/^@keyframes\s+[\w-]+$/.test(head)) return true;
      let j = o + 1;
      for (;;) {
        j = skip(j);
        if (j < n && css[j] === '}') { i = j + 1; break; }
        const so = css.indexOf('{', j);
        if (so < 0 || !KEYFRAME_STEP.test(css.slice(j, so).trim())) return true;
        const k = block(so);
        if (k < 0 || declarations(css.slice(so + 1, k)) === null) return true;
        j = k + 1;
      }
      continue;
    }
    const k = block(o);
    if (k < 0) return true;
    const props = declarations(css.slice(o + 1, k));
    if (props === null) return true;
    if (head.split(',').some(s => selectorFault(s.trim(), props))) return true;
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
      // a browser builds the sheet from a <style>'s own text and drops what a child
      // element holds, so `#app<g>.state-a</g>{...}` reads as safe and applies `#app{...}`
      if (tag === 'style' && ((c.children || []).length
          || LOADS.test(c.textContent || '') || styleFault(c.textContent))) {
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
