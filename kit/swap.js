// Seating an occupant into a bay, in ONE place.
//
// Two callers need the identical surgery and they were never going to stay in
// step by accident:
//
//   shell.js   does it to the LIVE 2D DOM when the inspector's occupant select
//              changes, so the drawing on screen shows the swap;
//   viewer3d.js does it to the FETCHED FACE TEXT before relief is extracted from
//              it, because the 3D scene is built entirely out of that text and a
//              swap changes no file on disk.
//
// Before this module the second caller did not exist at all: the swap feature and
// the 3D view had never been connected, so every runtime swap was invisible in 3D
// on every device in both directions - swapping a card IN showed nothing and
// swapping one OUT still showed the configured occupant. It was found with an XFP
// card because that card has obvious ports; a cover-for-cover swap looks identical
// and nobody would have noticed.
//
// The obvious fix was to copy `rename` and `bayTransform` into viewer3d. That is
// the two-generators problem - two copies of a rule, each right on the day it was
// written, drifting silently afterwards - and this repository has already paid for
// it once in the state CSS. One home, two callers.
import { scrubSvg } from './svg-inert.js';

export const NS = 'http://www.w3.org/2000/svg';

// Place an occupant the way its bay holds it, matching render.py exactly.
// A rotated bay is not a translate: render.py rotates the component about its
// OWN centre and then translates so the rotated bounding box lands on the bay's
// `at`. The C40G is the case that exposes this - its slots are horizontal, so
// every card sits at rotate: 90, and a swap that only translated re-rendered the
// card upright inside a horizontal slot.
export function bayTransform(bay, c) {
  // THE SAME COMPOSITION render.py USES, and it must stay the same one:
  //
  //     translate(bay centre) rotate(deg) translate(-w/2, -h/2)
  //
  // Read left to right it states the intent: go to where the card belongs, turn
  // it, and put its middle there. Nothing is scaled - this is a rotation and two
  // translations, and the drawing stays at true millimetre scale throughout.
  //
  // The previous version translated to a PRE-COMPENSATED origin and rotated
  // about the component's own centre. That is algebraically the same thing, and
  // it is where the bug lived: it makes the caller solve backwards for an origin
  // that lands the ROTATED box correctly, and this file solved it from the
  // COMPONENT's size while render.py solved it from the BAY's. Those agree
  // exactly when the occupant matches its slot and diverge by half the mismatch
  // when it does not - so an A9K-RSP880-LT-SE swapped into an ASR 9006 landed
  // 16.4 mm from where the build puts it, and hung out through the side of the
  // chassis. There is no origin to solve for now.
  //
  // A CARD WIDER THAN ONE SLOT is placed by the box its bays make together
  // (spanBox), not by its own bay's, as render.py places it by manifest.py's
  // span_box.
  const box = spanBox(bay, c);
  if (box) bay = {...bay, ...box};
  const sz = c?.insert || c?.size;
  if (!sz || !bay.size) return `translate(${bay.at[0]},${bay.at[1]})`;
  const cx = bay.at[0] + bay.size.w / 2;
  const cy = bay.at[1] + bay.size.h / 2;
  const deg = bay.rotate || 0;
  return `translate(${cx},${cy})${deg ? ` rotate(${deg})` : ''}`
       + ` translate(${-sz.w / 2},${-sz.h / 2})`;
}

// A CARD WIDER THAN ONE SLOT (docs/pcie-two-slot-bays-design.md). The card
// says how many slots it takes (components.json `slot-width`), its bay which
// siblings it covers (`span`), and these read the pair the way manifest.py's
// slot_width / span_covers / span_box do, so the kit and the build cannot
// come to disagree about what a card covers or where it is drawn.
export const slotWidth = c => Math.max(1, Number.parseInt(c?.['slot-width'], 10) || 1);

// The sibling bay ids a part `width` slots wide covers when seated in `bay`:
// the first width - 1 of its `span`. [] for one slot; null when the bay names
// too few, and the part cannot seat there at all.
export function spanCovers(bay, width) {
  if (width <= 1) return [];
  const span = (bay?.span || []).filter(s => typeof s === 'string');
  return span.length >= width - 1 ? span.slice(0, width - 1) : null;
}

// The box a card is drawn in: its bay's, joined with the boxes of the
// siblings it covers (`bay.spanned`, [{id, at, size}] in `span` order, which
// nestedBays and slotResolver attach). null when the card is one slot wide or
// the bay cannot hold it, and the bay's own box stands.
export function spanBox(bay, c) {
  const covers = spanCovers(bay, slotWidth(c));
  if (!covers || !covers.length || !bay?.at || !bay?.size) return null;
  const sib = new Map((bay.spanned || []).map(s => [s.id.split('/').pop(), s]));
  const boxes = [bay, ...covers.map(id => sib.get(id))];
  if (boxes.some(b => !b?.at || !b?.size)) return null;
  const r4 = v => Math.round(v * 1e4) / 1e4;
  const x0 = Math.min(...boxes.map(b => +b.at[0])), y0 = Math.min(...boxes.map(b => +b.at[1]));
  const x1 = Math.max(...boxes.map(b => +b.at[0] + +b.size.w)), y1 = Math.max(...boxes.map(b => +b.at[1] + +b.size.h));
  return {at: [r4(x0), r4(y0)], size: {w: r4(x1 - x0), h: r4(y1 - y0)}};
}

// A nested bay's entry with its span's sibling boxes attached: `id` is its
// drawing path, `hostBays` the carrier's components.json `bays`.
export function withSpan(b, id, hostBays) {
  const e = {...b, id};
  if (!Array.isArray(b?.span) || !b.span.length) return e;
  const carrier = id.slice(0, id.lastIndexOf('/'));
  e.spanned = b.span.filter(s => hostBays?.[s])
    .map(s => ({id: `${carrier}/${s}`, at: hostBays[s].at, size: hostBays[s].size}));
  return e;
}

// WHY A BAY CANNOT TAKE `ref` BECAUSE OF A SPAN, or null. `path` is a nested
// bay's drawing path (`riser-1/module/slot-1`); `holds(p)` what the bay at a
// path holds now (a carrier's bay included, for its component), `comp(ref)`
// its components.json entry. Three refusals: the card is wider than the
// bay's `span` allows; a bay it would cover holds something; or a card in a
// sibling already covers this bay. Emptying a bay (`ref` null) is never
// refused. A device bay takes no span (R1) and is never refused here.
export function spanWhy(path, ref, {holds, comp}) {
  const cut = typeof path === 'string' ? path.lastIndexOf('/module/') : -1;
  if (cut < 0 || !ref) return null;
  const carrier = path.slice(0, cut), here = path.slice(cut + '/module/'.length);
  const bays = comp(holds(carrier))?.bays || {};
  const me = bays[here];
  if (!me) return null;
  const at = id => `${carrier}/module/${id}`;
  const width = slotWidth(comp(ref));
  const covers = spanCovers(me, width);
  if (covers === null)
    return `${path} cannot take ${ref}: it is ${width} slots wide, and ${here} spans no bay beside it to cover.`;
  for (const id of covers) {
    const held = holds(at(id));
    if (held) return `${path} cannot take ${ref}: it covers ${at(id)}, which holds ${held}. Empty ${id} first.`;
  }
  const by = coveredBy(path, {holds, comp});
  return by ? `${path} is covered by ${holds(by)} in ${by}. Empty ${by.split('/').pop()} first.` : null;
}

// The path of the bay whose card covers the nested bay at `path`, or null.
export function coveredBy(path, {holds, comp}) {
  const cut = typeof path === 'string' ? path.lastIndexOf('/module/') : -1;
  if (cut < 0) return null;
  const carrier = path.slice(0, cut), here = path.slice(cut + '/module/'.length);
  const bays = comp(holds(carrier))?.bays || {};
  for (const [id, b] of Object.entries(bays)) {
    if (id === here) continue;
    const held = holds(`${carrier}/module/${id}`);
    const covers = held ? spanCovers(b, slotWidth(comp(held))) : null;
    if (covers && covers.includes(here)) return `${carrier}/module/${id}`;
  }
  return null;
}

// Re-address a component's own namespace into the bay's, matching render.py:
//   id="bdm--plate"        -> id="front-0--module--plate"
//   data-path="bdm/status" -> data-path="front-0/module/status"
// The component's own root id/path is the wrapper's already, so it is dropped
// rather than renamed - two nodes claiming one path is the bug this fixes.
// AN ID BASE AND A PATH BASE ARE TWO ARGUMENTS, not one used twice. render.py
// joins an id with `--` and a path with `/`, so the same bay is the element
// `slot-1--module--ppm-2` at the path `slot-1/module/ppm-2`. On a bay of the
// DEVICE those are both `slot-1` and one parameter served both by luck; a bay
// nested inside a seated module is the case where they differ, and rewriting the
// paths with the id base put every descendant of a swapped module at a path
// nothing could address. `pathBase` defaults to `idBase`, so a device bay - and
// the existing caller in the tests - reads exactly as before.
//
// `segment` IS THE WORD THE BUILD INSERTS, and an occupant has none. A module in
// a bay lives one namespace level down - `front-0--module--plate` - because the
// bay is an opening that holds something. An optic seated through `occupants:`
// is a TOP-LEVEL placement of its own, `port-4-occupant`, and render.py names
// its children `port-4-occupant--tx` / `port-4-occupant/tx` with nothing in
// between. `''` means exactly that; the default keeps every bay caller
// byte-identical.
export function rename(wrap, name, idBase, pathBase = idBase, segment = 'module') {
  const idHead = segment ? `${idBase}--${segment}` : idBase;
  const pathHead = segment ? `${pathBase}/${segment}` : pathBase;
  const renamed = new Map();
  for (const el of wrap.querySelectorAll('[id],[data-path]')) {
    const id = el.getAttribute('id');
    if (id === name) el.removeAttribute('id');
    else if (id && id.startsWith(name + '--')) {
      const to = `${idHead}--${id.slice(name.length + 2)}`;
      renamed.set(id, to);
      el.setAttribute('id', to);
    }
    const dp = el.getAttribute('data-path');
    if (dp === name) el.setAttribute('data-path', pathHead);
    else if (dp && dp.startsWith(name + '/'))
      el.setAttribute('data-path', `${pathHead}/${dp.slice(name.length + 1)}`);
    // A `data-for` IS A PATH TOO, and names a slot in the same namespace. A
    // compiled cassette face seats its shipped caps as the build seats any
    // default, `data-for="fhd-2mtp12-lc-os2-a/lc01"` - its own namespace,
    // exactly as its data-paths are - and render.py, drawing the cassette in
    // a bay, writes `bay-2/module/lc01`. Left alone, a module swapped in by
    // the explorer held caps that named no slot of the device: the swap that
    // looked for the occupant of `bay-2/module/lc01` found none, and seated a
    // plug on top of the cap (B3 Task 10a). Each token is re-keyed as a
    // data-path is; a cross-view token (`/rear/psu-0`) and one naming
    // something outside this component are left as they are.
    rekeyFor(el, name, pathHead);
  }
  // A CONNECTION POINT NAMES THE NODE IT SITS ON BY ID, and an id is what
  // this renames. render.py writes `data-cp-on="<instance id>--<on>"` on a
  // point declared `on:` a relief feature (instance_group), and relief.js's
  // cablePoints looks that id up inside the marker's own group to read the
  // feature's `data-z-out` - where a cable leaves a boot. The marker is a
  // bare `<g data-cp>`, no id and no path, so the walk above never saw it:
  // a kit-seated duplex plug kept `lc-duplex-plug--a--body`, which names
  // nothing in the drawing, and its cable anchors fell back to the plug's
  // face in 3D (B3 Tasks 9 and 10c). A module swapped into a bay had the
  // same gap on its adapters' `mate` points. The token is re-keyed by the
  // rule its target's id was.
  for (const el of wrap.querySelectorAll('[data-cp-on]')) {
    const on = el.getAttribute('data-cp-on');
    if (on && on.startsWith(name + '--')) el.setAttribute('data-cp-on', `${idHead}--${on.slice(name.length + 2)}`);
  }
  // A TILTED PART NAMES ITS FACET BY ID, and an id is what this renames.
  // render.py writes `data-tilt-on="<inst_id>--<facet node>"` on every part
  // that stands `on` a tilted facet, and on every occupant seated in such a
  // part (the tilt is inherited, but the id it names is not re-derived).
  // kit/relief.js's `tiltOf`/`tiltTools` look that id up to find the facet.
  // Left alone, a swapped-in module's `data-tilt-on` still named the facet
  // under its OLD id, so the facet lookup found nothing: no tilt for the
  // module's parts, no punch through the facet surface, and its sloped teeth
  // drew solid with no port openings. The token is re-keyed by the rule its
  // target's id was - exactly the `data-cp-on` treatment.
  for (const el of wrap.querySelectorAll('[data-tilt-on]')) {
    const on = el.getAttribute('data-tilt-on');
    if (on && on.startsWith(name + '--')) el.setAttribute('data-tilt-on', `${idHead}--${on.slice(name.length + 2)}`);
  }
  // RENAMING A DEFINITION IS HALF THE JOB. A skin that clips, masks or fills by
  // reference carries `clip-path="url(#drive-carrier-25--w0)"` beside the
  // `<clipPath id="drive-carrier-25--w0">` it names. Moving the definition into
  // the bay's namespace and leaving the reference behind leaves it dangling -
  // and SVG does not fail a dangling clip-path, it draws the element UNCLIPPED.
  // So a swapped drive carrier rendered its honeycomb across the whole card
  // instead of through the three windows, and nothing anywhere said why.
  //
  // render.py has always done this - it collects the renames, then makes a
  // second pass rewriting every `url(#...)` it can see. This is that pass. 47
  // of the library's component skins carry such a reference.
  if (!renamed.size) return;
  for (const el of wrap.querySelectorAll('*')) {
    for (const {name: attr, value} of [...el.attributes]) {
      if (!value.includes('url(#')) continue;
      el.setAttribute(attr, value.replace(
        /url\(#([^)]*)\)/g, (m, id) => `url(#${renamed.get(id) || id})`));
    }
  }
}

// A `data-for` IS A PATH, re-keyed as a data-path is: each token that is
// `name` or under it moves under `pathHead`; a cross-view token and one
// naming something outside the component stay. ONE RULE for the two places a
// compiled skin is re-addressed into a device - a module seated in a bay
// (rename) and a module's back drawn in a rear hole (applyRearOverrides).
function rekeyFor(el, name, pathHead) {
  const df = el.getAttribute('data-for');
  if (!df) return;
  const to = df.split(/\s+/).map(t => t === name ? pathHead
    : t.startsWith(name + '/') ? `${pathHead}/${t.slice(name.length + 1)}` : t).join(' ');
  if (to !== df) el.setAttribute('data-for', to);
}

// The <g> that represents `ref` seated in `bay`, built from the component's
// compiled standalone skin. `ownerDoc` is whichever document will hold it - the
// live page for shell.js, a parsed face for viewer3d.js.
// `idBase` IS NOT `bayId`, AND ON A NESTED BAY THEY DIVERGE. A path uses `/` and
// a compiled id uses `--`, so the bay at path `slot-1/module/ppm-2` is the
// element `slot-1--module--ppm-2`. On a bay of the DEVICE the two happen to be
// the same string - `slot-1` - which is why one argument served both until a
// nested bay could be swapped at all: the removal below looked for an id built
// out of the path, found nothing, and the seat appended a SECOND occupant beside
// the first. The bay then held two modules and the drawing showed the old one.
// Callers pass the id off the bay element itself; it defaults to `bayId` so a
// device bay reads exactly as before.
export function seatModule(ownerDoc, bayId, bay, ref, comp, skinText, idBase = bayId) {
  const doc = new DOMParser().parseFromString(skinText, 'image/svg+xml');
  // a skin from a proposal's build goes into the face on screen: scrubbed
  // first, as every other face read is (#1975 review)
  if (doc.documentElement) scrubSvg(doc.documentElement);
  const wrap = ownerDoc.createElementNS(NS, 'g');
  wrap.setAttribute('id', `${idBase}--module`);
  wrap.setAttribute('data-path', `${bayId}/module`);
  // WITH ITS VERSION, as render.py writes every instance's ref
  // (`fs/fhd-2mtp12-lc-os2-a@4:3.1.0`) and occupantAttrs writes an occupant's.
  // Every reader here splits it off; the 3D pass is held to the build's face
  // attribute for attribute (test_explorer_3d_js.py), and this was the one
  // attribute of a swapped module that differed.
  wrap.setAttribute('data-ref', comp?.version && !String(ref).includes(':') ? `${ref}:${comp.version}` : ref);
  wrap.setAttribute('transform', bayTransform(bay, comp));

  // A standalone component skin is addressed in its OWN namespace: the file
  // carries `<g id="bdm" data-path="bdm">` plus siblings `bdm--screw-t` and so
  // on. render.py rewrites all of that into the bay's namespace when it builds a
  // device - `front-0--module`, `front-0/module/status` - and dropping the file's
  // nodes in verbatim skipped that step, so a swapped bay published a second root
  // called `bdm` into a drawing that already had one at `front-0/module`.
  const root = doc.getElementById(comp.name);
  if (root) for (const a of [...root.attributes])
    if (a.name.startsWith('data-') && a.name !== 'data-path' && !wrap.hasAttribute(a.name))
      wrap.setAttribute(a.name, a.value);
  for (const n of [...doc.documentElement.childNodes])
    (n === root ? [...n.childNodes] : [n]).forEach(k => wrap.appendChild(ownerDoc.importNode(k, true)));
  rename(wrap, comp.name, idBase, bayId);
  return wrap;
}

// what a projection does not carry: relief, refs, behaviour, connection points
const projectionDrops = n => n.startsWith('data-z-') || n.startsWith('data-cp')
  || ['data-depth', 'data-body-depth', 'data-ref', 'data-behaviour',
      'data-vent', 'data-groove', 'data-wall-depth'].includes(n);

// A GROUP MADE A PROJECTION, as render.py makes one: `data-path` becomes
// `data-of` (the path is already the part's own), and everything
// projectionDrops names goes, on the group and on every descendant. What the
// kit seats on a back (B3 Task 10b) is built exactly as a seat on a card is
// (seatOccupant: the same transform, ids, paths and lift) and then made this.
function asProjection(wrap) {
  for (const el of [wrap, ...wrap.querySelectorAll('*')]) {
    const dp = el.getAttribute('data-path');
    if (dp != null) {
      el.removeAttribute('data-path');
      el.setAttribute('data-of', dp);
    }
    for (const a of [...el.attributes])
      if (projectionDrops(a.name)) el.removeAttribute(a.name);
  }
  return wrap;
}

// WHOSE BACK A REAR PROJECTION IS. The projection strips `data-ref`; the
// rear-panel hole it is drawn in says which module sits in the bay, as
// `data-rear-ref` (render.py writes it, applyRearOverrides keeps it), and the
// projection is always that hole's direct child. The slots on a back are its
// `faces.rear` component's. (Filtered by parent rather than written as a `>`
// selector, which the node tests' DOM does not parse.)
const faceRef = f => (typeof f === 'string' ? f : f?.ref) || null;
const backRef = back => (back?.parentNode?.getAttribute?.('data-rear-ref') || '').split(':')[0];
const backsIn = (rootEl, sel = '[data-projection]') =>
  [...rootEl.querySelectorAll(sel)].filter(b => b.parentNode?.hasAttribute?.('data-rear-ref'));
function backProjection(rootEl, modulePath) {
  return backsIn(rootEl, `[data-projection][data-of="${CSS.escape(modulePath)}"]`)[0] || null;
}

// WHERE A BACK LANDS IN ITS HOLE - render.py's faces.rear_at, for the module
// the swap seated. A back is the back of the module's BODY, and the body stands
// where its own `body.footprint` says, so a cassette and an adapter panel in
// the same bay put their backs in different places. Seen from behind, left and
// right swap: the footprint is mirrored across the bay (`data-rear-bay`, the
// bay's own box as seen through the hole). No footprint: the body fills the face.
//
// A TURNED BAY (render.py's faces.rear_place): `turn` is the hole's
// `data-rear-rotate`, the bay's own rotate negated - seen from behind, a
// clockwise turn reads anticlockwise. The footprint is found in the bay with
// its axes swapped back, centred on the same hole, and the back's centre is
// turned about the hole's centre; the result is the unturned top-left of a
// drawing `back` ({w, h}) big, which the caller then turns about its own
// centre, as a placement is drawn.
export function rearAt(bayBox, comp, turn = 0, back = null) {
  const [bx, by, bw, bh] = String(bayBox).split(',').map(Number);
  const fp = comp?.body?.footprint || {at: [0, 0], size: [comp?.size?.w || 0, comp?.size?.h || 0]};
  const r = v => Math.round(v * 1e4) / 1e4;
  const t = (((+turn || 0) % 360) + 360) % 360;
  if (!t) return [r(bx + (bw - fp.at[0] - fp.size[0])), r(by + fp.at[1])];
  const cx = bx + bw / 2, cy = by + bh / 2;
  const [uw, uh] = t === 90 || t === 270 ? [bh, bw] : [bw, bh];
  const [tx, ty] = rearAt(`${cx - uw / 2},${cy - uh / 2},${uw},${uh}`, comp);
  const dw = +(back?.w || fp.size[0]), dh = +(back?.h || fp.size[1]);
  const vx = tx + dw / 2 - cx, vy = ty + dh / 2 - cy;
  const [c, s] = {90: [0, 1], 180: [-1, 0], 270: [0, -1]}[t]
    || [Math.cos(t * Math.PI / 180), Math.sin(t * Math.PI / 180)];
  return [r(cx + vx * c - vy * s - dw / 2), r(cy + vx * s + vy * c - dh / 2)];
}

// A BAY SEEN FROM BEHIND. render.py draws a seated module's back (`faces.rear`)
// inside the rear-panel hole its bay names, as a projection, and deepens the
// hole to the back of that module. A swap changes the front bay only - there is
// no bay on the rear face for applyOverrides to find - so without this the rear
// kept showing the module the BUILD seated: a 24-fibre cassette swapped in still
// showed a 1-12 MTP from behind.
//
// The hole carries what a swap needs (`data-rear-of`, `data-rear-bay`); the new
// module's rear face comes from its components.json entry. Built the way
// render.py builds a projection: `data-of` in place of `data-path`, and nothing
// the kit would extract as relief. In 3D the back is the module body's own.
//
// RESOLVES TO `{applied, refused, failed}`, the shape applyOccupantOverrides
// reports: `applied` counts the holes re-seated and the keys seated into the
// backs they now show; `refused` and `failed` are the keys on those backs the
// kit would not, or could not, seat - silent until B3 Task 10c, so a back key
// whose plug did not load looked seated in 3D and was not.
export async function applyRearOverrides(rootEl, overrides, loadSkin, compByRef) {
  let applied = 0;
  const refused = [], failed = [];
  const NSX = 'http://www.w3.org/2000/svg';
  for (const hole of rootEl.querySelectorAll('[data-rear-of]')) {
    const bayId = hole.getAttribute('data-rear-of');
    if (!Object.prototype.hasOwnProperty.call(overrides, bayId)) continue;
    const ref = overrides[bayId];
    const comp = ref ? compByRef(ref) : null;
    const rearRef = comp?.faces?.rear || null;
    const loaded = rearRef ? await loadSkin(rearRef) : null;
    for (const old of hole.querySelectorAll(':scope > [data-projection]')) old.remove();
    applied++;
    if (ref) hole.setAttribute('data-rear-ref', ref); else hole.removeAttribute('data-rear-ref');
    hole.removeAttribute('data-rear-at');
    if (!loaded) continue;            // emptied, or a module with no back to show
    const doc = new DOMParser().parseFromString(loaded.text, 'image/svg+xml');
    // a skin from a proposal's build goes into the face on screen: scrubbed
    // first, as every other face read is (#1975 review)
    if (doc.documentElement) scrubSvg(doc.documentElement);
    const turn = +hole.getAttribute('data-rear-rotate') || 0;
    const back = loaded.comp?.size || null;
    const [x, y] = rearAt(hole.getAttribute('data-rear-bay'), comp, turn, back);
    hole.setAttribute('data-rear-at', `${x},${y}`);
    const wrap = rootEl.ownerDocument.createElementNS(NSX, 'g');
    wrap.setAttribute('id', `${bayId}-rear`);
    // turned about the drawing's own centre, as render.py draws a placement
    const dw = +(back?.w || 0), dh = +(back?.h || 0);
    wrap.setAttribute('transform', `translate(${x},${y})`
      + (turn ? ` rotate(${turn} ${dw / 2} ${dh / 2})` : ''));
    const name = loaded.comp.name;
    const root = doc.getElementById(name);
    // THE ROOT'S OWN ATTRIBUTES COME ALONG, as render.py's projection keeps
    // instance_group's: `data-class` and `data-media` are what the tree rows
    // a part by, and without them a swapped cassette's back read as its skin's
    // <title> while the built one beside it read "module - fibre".
    for (const a of (root ? [...root.attributes] : []))
      if (!['id', 'transform', 'data-path'].includes(a.name) && !projectionDrops(a.name))
        wrap.setAttribute(a.name, a.value);
    wrap.setAttribute('data-projection', '1');
    wrap.setAttribute('data-of', `${bayId}/module`);
    for (const n of [...doc.documentElement.childNodes])
      (n === root ? [...n.childNodes] : [n])
        .forEach(k => wrap.appendChild(rootEl.ownerDocument.importNode(k, true)));
    for (const el of wrap.querySelectorAll('*')) {
      const id = el.getAttribute('id');
      if (id && id.startsWith(name + '--')) el.setAttribute('id', `${bayId}-rear--${id.slice(name.length + 2)}`);
      const dp = el.getAttribute('data-path');
      if (dp != null) {
        el.setAttribute('data-of', `${bayId}/module` + (dp.startsWith(name + '/') ? dp.slice(name.length) : ''));
        el.removeAttribute('data-path');
      }
      // WHAT A SHIPPED CAP IS FOR, in the device's namespace: the back's
      // drawing seats its flange adapters' default caps `data-for` its own
      // paths (`fhd-2mtp12-lc-rear/mtp1`), and the build, drawing the same
      // back in the bay, writes `bay-1/module/mtp1` - rename's rule
      rekeyFor(el, name, `${bayId}/module`);
      for (const a of [...el.attributes])
        if (projectionDrops(a.name)) el.removeAttribute(a.name);
    }
    hole.appendChild(wrap);
    // AND WHAT THE MAP SEATS ON THIS BACK (B3 Task 10b). A fresh back holds
    // what it ships - the caps came with the drawing - and the keys the map
    // names under this bay (`bay-1/module/mtp1`) are seated into it now,
    // since the back they were seated on before is the one just replaced.
    const under = Object.keys(overrides).filter(k => underCarrier(k, bayId));
    if (under.length) {
      const slots = backSlotsOf(wrap, compByRef).filter(e => under.includes(e.id));
      const occ = await applyOccupantOverrides(rootEl, slots, overrides, loadSkin);
      applied += occ.applied;
      refused.push(...occ.refused);
      failed.push(...occ.failed);
    }
  }
  return {applied, refused, failed};
}

// THE BACK A MODULE CARRIES INTO 3D (B3 Task 10c). viewer3d builds a
// cassette's back from the module's OWN back drawing - `body.sides.rear`,
// the compiled skin of its `faces.rear` component (relief.js's back pass) -
// and never from the rear face's projection, which is flat. So a key on a
// back (`bay-1/module/mtp1`) has to be seated into THAT drawing before any
// relief is cut from it, exactly as render.py would draw the back given the
// occupant: at the slot's lift (the flange adapter's 3.5), every `out`
// absolute as published, ids and paths in the back's own namespace
// (`fhd-2mtp12-lc-rear--mtp1-occupant`), the shipped cap it replaces gone.
//
// EVERY KEY UNDER THE BAY, whether or not the bay was swapped: the back is
// the module's, and the module in the bay is `moduleRef` (whatever the face
// now holds there). The slots are the drawing's own (nestedSlots on the back
// drawing, the rule every other slot is read by), each key translated from
// the device's namespace to the back's; a front part or bay of the module
// with the same id is not a back slot (backSlotsOf's rule, the build's
// key_on_back). The seat is applyOccupantOverrides', unchanged.
//
// `rootEl` is the back's parsed drawing and is changed in place. Resolves
// to `{applied, refused, failed, dropped}`, each named by the DEVICE's key,
// as the face pass names them.
export async function seatBack(rootEl, {bay, moduleRef}, overrides, loadSkin, compByRef) {
  const head = `${bay}/module/`;
  const keys = Object.keys(overrides || {}).filter(k => k.startsWith(head));
  const look = r => { try { return r ? compByRef(r) || null : null; } catch (e) { return null; } };
  const module = look(String(moduleRef || '').split(':')[0]);
  const front = new Set((module?.parts || []).map(q => q.id).concat(Object.keys(module?.bays || {})));
  const top = rootEl?.querySelector('[data-ref][data-path]');
  const name = top?.getAttribute('data-path');
  const slots = name && !name.includes('/')
    ? nestedSlots(rootEl, compByRef, {all: true}).filter(e => e.modulePath === name) : [];
  const back = new Set(slots.map(e => e.cage));
  // WHAT IS NOT SEATED IS SAID (`dropped`), so backSource can warn: a key
  // naming no slot of this back (or any key, when the drawing has no root),
  // and a back slot a front part of the module shadows - the front wins, as
  // in the build (key_on_back). A key on the module's FRONT - a part or bay
  // of it, or an occupant chained on one - is the face pass's, and is not
  // this function's to report.
  const map = {}, device = {}, dropped = [];
  for (const k of keys) {
    const rest = k.slice(head.length);
    const first = rest.split('/')[0].replace(/-occupant$/, '');
    if (back.has(rest) && !front.has(rest)) {
      const local = `${name}/${k.slice(head.length)}`;
      map[local] = overrides[k];
      device[local] = k;
    } else if (back.has(rest) || !front.has(first)) dropped.push(k);
  }
  if (!Object.keys(map).length) return {applied: 0, refused: [], failed: [], dropped};
  const res = await applyOccupantOverrides(rootEl, slots.filter(e => Object.prototype.hasOwnProperty.call(map, e.id)),
                                           map, loadSkin);
  return {applied: res.applied, refused: res.refused.map(id => device[id]),
          failed: res.failed.map(id => device[id]), dropped};
}

// SEATING AN OPTIC IN A CAGE is the other half of this module, and it is NOT
// seatModule with a different argument.
//
// PLACED BY MATE POINTS, NOT BY A BAY BOX. A bay is an opening with a size, and
// bayTransform centres the card in it. A cage has no box to centre anything in:
// the bay transform is the wrong tool for a part that is larger than its opening
// on purpose - a QSFP is 52 mm deep behind an 18 mm aperture, and its drawn face
// is not the cage's. What the build does instead (manifest.py `seat_point`,
// render.py `seat_at`) is land the optic's own `mate` connection point on the cage's,
// turned with the cage: the published cage carries its `mate` already in the
// device frame with the host's rotation applied, and `occupantAt` solves for the
// `at` that puts the optic's `mate` there while it is drawn at that same turn.
// That one formula is repeated from the build, and its parity is proved against
// a real build (spec/tests/test_cage_seat_js.py), not against itself.
//
// A SIBLING, NOT A CHILD. The build draws an occupant as a top-level placement
// beside its host, carrying `data-for="<cage>"` - that is the shape every
// consumer already reads. relief.js's `cablePoints` walks `data-for` to group a
// plug and the boot on it into one connector, and its lift is summed up the
// ANCESTOR chain; nested inside the cage, the optic would inherit the cage's
// lift twice and stop being the thing `data-for` names. So a swap removes the
// `data-for` occupant wherever it is and inserts the new one next to its host.
// A CAGE ON A CARD is the one exception, and it is the build's too (#484): the
// optic is a child of the CARD's group - still a sibling of its cage, never
// inside it - so it takes the card's translate and turn (nestedCages).
function turn([x, y], rotate) {
  const deg = (((+rotate || 0) % 360) + 360) % 360;
  const exact = {0: [1, 0], 90: [0, 1], 180: [-1, 0], 270: [0, -1]};
  const [c, s] = exact[deg] || [Math.cos(deg * Math.PI / 180), Math.sin(deg * Math.PI / 180)];
  return [x * c - y * s, x * s + y * c];
}

// A CAGE ON A FACET FORESHORTENS WHAT IT HOLDS (P3 amended). A card's cage
// `on` a tilted facet publishes that facet as `tilt` (render.py
// `component_cage_tilt`), and the build draws the optic in it
// `translate(at) scale(...) rotate(...)` - the facet's cos along its axis,
// about the optic's own origin, applied after the turn. `[sx, sy]` is that
// scale; [1, 1] for a cage on no facet.
export function tiltScale(tilt) {
  if (!tilt) return [1, 1];
  const c = Math.cos(tilt.deg * Math.PI / 180);
  return tilt.facing === 'up' || tilt.facing === 'down' ? [1, c] : [c, 1];
}

// render.py's `seat_at`, for a published cage and a components.json entry.
// ON A FACET it is `_seat_nested_occupants`' solve instead: the cage's own
// mate, foreshortened about the cage's origin (`_tilt_offset` on the cage -
// the published `mate` is the flat seat_point, so `mate - at` is its turned
// offset), less the optic's own mate, turned and foreshortened the same way.
// With no tilt both scales are 1 and it is `seat_at` again.
//
// `turnDeg` is the occupant's own turn on its seat (#829), RELATIVE to the
// seat: added to `cage.rotate` as render.py's solve_seat adds a configuration's
// `turn:` (seatRotate). 0, the default, is the seat's own direction.
export function occupantAt(cage, comp, turnDeg = 0) {
  const cx = comp.size.w / 2, cy = comp.size.h / 2;
  const [dx, dy] = turn([comp.mate[0] - cx, comp.mate[1] - cy], seatRotate(cage, turnDeg));
  const r4 = v => Math.round(v * 1e4) / 1e4;
  if (!cage.tilt) return [r4(cage.mate[0] - cx - dx), r4(cage.mate[1] - cy - dy)];
  const [sx, sy] = tiltScale(cage.tilt);
  const tx = cage.at[0] + sx * (cage.mate[0] - cage.at[0]);
  const ty = cage.at[1] + sy * (cage.mate[1] - cage.at[1]);
  return [r4(tx - sx * (cx + dx)), r4(ty - sy * (cy + dy))];
}

// The same shape as render.py's placement transform: the occupant turns about
// its OWN centre, with its host's rotate - and is SCALED BEFORE IT TURNS on a
// facet (instance_group's `tilt`), the scale written as facets.scale_transform
// writes it (`:.6g`, which pyG is).
export function occupantTransform(cage, comp, turnDeg = 0) {
  const [x, y] = occupantAt(cage, comp, turnDeg);
  const [sx, sy] = tiltScale(cage.tilt);
  const rot = seatRotate(cage, turnDeg);
  return `translate(${x},${y})`
       + (cage.tilt ? ` scale(${pyG(sx)},${pyG(sy)})` : '')
       + (rot ? ` rotate(${rot} ${comp.size.w / 2} ${comp.size.h / 2})` : '');
}

// THE TURN AN OCCUPANT IS DRAWN AT ON `cage`, given its own turn on the seat
// (#829): render.py's `summed_rotate(orot, turn)` - the cage's `rotate` and
// the turn summed into [0, 360). A turn of 0 leaves the cage's own answer
// untouched, `null` included, so an unturned seat draws what it always drew.
export function seatRotate(cage, turnDeg = 0) {
  const t = (((+turnDeg || 0) % 360) + 360) % 360;
  if (!t) return cage?.rotate;
  return ((((+cage?.rotate || 0) + t) % 360) + 360) % 360;
}

// A SEAT THAT TURNS (#829): the slot publishes `turns`, the angles an
// occupant may take on top of its `rotate` (render.py `_slot_dict`, from
// manifest.allowed_turns), only where there is more than one.
export const turnable = cage => Array.isArray(cage?.turns) && cage.turns.length > 1;

// WHICH TURN `ref` TAKES ON `cage` - one answer for the face on screen, the
// faces held and the 3D pass. `turns` is `{set, seat}`:
//   set   {slot id: turn} - what the reader (or the configuration) chose,
//         keyed by the drawing path as `swap=` keys are;
//   seat  {slot key: {ref: turn}} - the view's `seat-turns` (configs.json),
//         the default the build computes when nothing chose one.
// A turn the slot does not allow is not taken, and a slot that turns nothing
// is 0 - what the build seats there.
export function seatTurn(cage, ref, turns = null) {
  if (!turnable(cage)) return 0;
  const ok = t => t != null && t !== '' && cage.turns.includes(+t);
  const own = turns?.set && Object.prototype.hasOwnProperty.call(turns.set, cage.id)
    ? turns.set[cage.id] : null;
  if (ok(own)) return +own;
  const bare = String(ref || '').split(':')[0];
  const seat = turns?.seat?.[cage.key ?? cage.id]?.[bare];
  return ok(seat) ? +seat : 0;
}

// A LIFTED SLOT IS SEATED, AS THE BUILD SEATS IT (B3 Task 9). For a slot whose
// aperture stands off the face by L, the build does two things to what it
// seats: `data-z-lift` on the occupant group, AND every descendant's
// `data-z-out` moved by render.py's `_inset_feature(feat, back=-L,
// group_lift=L)` - because `out` is absolute and `lift` is summed. The kit
// refused every such slot until it did both; seatOccupant now does
// (liftOccupant, insetFeature below), held to real builds by
// spec/tests/test_lifted_seat_js.py. The library's shipped dust caps made the
// refusal untenable: every one sits in a bore 3.175 or 1.2 proud.
//
// TWO CAGES ARE STILL REFUSED, because the build does something to the optic
// the kit does not, and no cage in the library exists to hold an
// implementation to.
//   mirror        render.py RAISES for an occupant in a mirrored host (the
//                 optic's handedness would be wrong), so the kit must not
//                 quietly seat an un-mirrored one there;
//   group-states  the build's `apply_states` rewrites the lamps inside a
//                 seated optic from its host group's `states`; the kit does
//                 not, so a kit-seated optic would carry none of them.
// Both are published on the cage entry (render.py `cage_entries`), 0 of each
// today. A refusal names its reason so the caller can say why.
export function refusalReason(cage) {
  if (!cage) return null;
  if (cage.mirror) return 'mirror';
  if (cage['group-states']) return 'group-states';
  return null;
}

// render.py's `_inset_feature`, PORTED, not re-derived: a relief feature on an
// instance mounted `back` mm behind the face, of which `groupLift` is already
// carried by a group's `data-z-lift`. `out` is absolute and moves by `back`;
// `lift` moves by `back + groupLift`; `cyl`/`bar`/`uhandle` are lengths whose
// base is `lift`, so their top moves and they are re-measured from the new
// base. A feature left wholly behind the face is dropped (null). Numbers in,
// numbers out; rounded to 4 places as the build rounds (occupantAt's r4).
export function insetFeature(feat, back, groupLift = 0) {
  if (!back && !groupLift) return feat;
  const r4 = v => Math.round(v * 1e4) / 1e4;
  const f = {...feat};
  const lb = back + groupLift;
  // a SUNK facet (recessed facets) is below the plate on purpose: its negative
  // lift and out are neither clamped nor dropped (render.py's `sunk`)
  const sunk = !!f.facet && (f.lift || 0) < 0;
  let top = null;
  for (const k of ['cyl', 'bar', 'uhandle'])
    if (f[k] != null) top = (f.lift || 0) + f[k];
  if (f.out != null) {
    f.out = r4(f.out - back);
    if (f.out <= 0 && !sunk) return null;
  }
  if (f.lift != null) {
    f.lift = r4(sunk ? f.lift - lb : Math.max(0, f.lift - lb));
    if (!f.lift) delete f.lift;
  }
  if (top != null) {
    top -= lb;
    if (top <= 0) return null;
    for (const k of ['cyl', 'bar', 'uhandle'])
      if (f[k] != null) f[k] = r4(top - (f.lift || 0));
  }
  return f;
}

// HOW THE BUILD SPELLS A NUMBER, two ways. A figure `_inset_feature` rewrote
// is written `str(float)`: shortest round-trip, and `44.0`, never `44`. The
// occupant group's own `data-z-lift` is written `f"{lift:g}"`: six
// significant figures, no trailing zeros.
const pyFloat = v => (Number.isInteger(v) ? v.toFixed(1) : String(v));
export function pyG(v) {
  const n = Number(Number(v).toPrecision(6));
  if (!n) return '0';
  const e = Math.floor(Math.log10(Math.abs(n)));
  if (e >= -4 && e < 6) return String(n);
  const [mant, exp] = n.toExponential().split('e');
  return `${mant}e${exp[0] === '-' ? '-' : '+'}${exp.replace(/^[+-]/, '').padStart(2, '0')}`;
}

// The `_inset_feature` keys a relief feature carries, and every attribute the
// build writes from a feature - all absent when the feature is dropped.
const INSET_KEYS = ['out', 'lift', 'cyl', 'bar', 'uhandle'];
const FEATURE_ATTRS = ['top', 'sink', 'out', 'dome', 'vent', 'cyl', 'lift', 'bar', 'uhandle',
                       'dia', 'profile', 'profile-y', 'color', 'hole-color', 'shape', 'knurl',
                       'thread'].map(k => `data-z-${k}`).concat(['data-depth', 'data-wall', 'data-wall-depth']);

// EVERY FEATURE BELOW A SEATED OCCUPANT, MOVED AS THE BUILD MOVES IT. The skin
// the kit copies is the component's STANDALONE drawing, built at back 0; the
// build draws the same component seated with back -L and group lift L
// (`_seat_nested_occupants`: z_inset - lift, z_group_lift + lift; a device
// seat: -seat_lift, seat_lift), so every feature of it goes through
// `_inset_feature(feat, -L, L)`. `L` is the EFFECTIVE lift - the slot's own
// plus every ancestor's (`seat-depth`) - because `out` is measured from the
// panel, not from the card.
//
// AN INSTANCE GROUP IS NOT A FEATURE. An element with `data-ref` - a part the
// occupant composes, or an occupant seated inside it (a plug's boot) - carries
// the `data-z-lift` its composition wrote, which the build never passes
// through `_inset_feature`; its features, below it, are moved like any other.
function liftOccupant(wrap, L) {
  if (!L) return;
  for (const el of wrap.querySelectorAll('*')) {
    if (el.getAttribute('data-ref') != null) continue;
    const feat = {};
    for (const k of INSET_KEYS) {
      const v = el.getAttribute(`data-z-${k}`);
      if (v != null) feat[k] = +v;
    }
    if (!Object.keys(feat).length) continue;
    // the facet flag is what exempts a sunk facet from the clamp
    const deg = el.getAttribute('data-facet-deg');
    if (deg != null) feat.facet = {deg: +deg, facing: el.getAttribute('data-facet-facing')};
    const moved = insetFeature(feat, -L, L);
    if (!moved) {
      for (const a of FEATURE_ATTRS) el.removeAttribute(a);
      continue;
    }
    for (const k of INSET_KEYS) {
      if (moved[k] == null) el.removeAttribute(`data-z-${k}`);
      else el.setAttribute(`data-z-${k}`, pyFloat(moved[k]));
    }
  }
}

// EVERY ATTRIBUTE THE OCCUPANT <g> CARRIES except its transform, as a plain
// {name: value} map so it can be checked without a DOM. Three sources, in the
// order the build layers them:
//   the skin root's data-*        - what the optic says about itself (copied as
//                                   seatModule copies them: data-path excluded);
//   cage['occupant-attrs']        - render.py's `group_side_attrs` for the host,
//                                   published per cage: a `media: qsfp-dd` group
//                                   over the contract's `media: fiber`;
//   identity                      - id, data-path, data-ref, data-for;
//   the slot's lift               - `data-z-lift`, omitted at 0.
// Nothing else.
//
// THE GROUP CARRIES ITS OWN LIFT, NOT THE EFFECTIVE ONE. relief.js sums
// `data-z-lift` up the ancestors, so a slot on a card in a raised bay writes
// only what the slot adds - `cage.lift` less nestedCages' `seat-depth`, the
// component's published figure - exactly as render.py writes `f"{lift:g}"`
// from solve_seat. The ancestors' part goes into the shift (liftOccupant). If the build ever writes an attribute none of these can supply,
// the parity test fails rather than this growing a special case.
//
// AN ID AND A PATH ARE TWO ARGUMENTS, as they are for rename: a device-level
// occupant is `port-4-occupant` at both, but one seated on a card is the
// element `front-6--module--xg0-occupant` at the path
// `front-6/module/xg0-occupant` (occupantNames). `occPath` defaults to
// `occId`, so a device cage reads exactly as before.
export function occupantAttrs(cage, ref, comp, skinRootAttrs = {}, occId = occupantNames(cage).id,
                              occPath = cage.moduleId ? occupantNames(cage).path : occId,
                              turnDeg = 0) {
  const out = {};
  for (const [k, v] of Object.entries(skinRootAttrs || {}))
    if (k.startsWith('data-') && k !== 'data-path') out[k] = v;
  Object.assign(out, cage['occupant-attrs'] || {});
  out['id'] = occId;
  out['data-path'] = occPath;
  out['data-ref'] = `${ref}:${comp.version}`;
  out['data-for'] = cage.id;
  const own = (+cage.lift || 0) - (+cage['seat-depth'] || 0);
  if (Math.abs(own) > 1e-9) out['data-z-lift'] = pyG(own);
  // ON A SEAT THAT TURNS, the turn it was seated at (#829), as render.py
  // writes `data-seat-turn` on every occupant of such a seat
  if (turnable(cage)) out['data-seat-turn'] = String((((+turnDeg || 0) % 360) + 360) % 360);
  // THE FACET IT STANDS ON, as _seat_nested_occupants names it: the facet
  // node of the CARD it is seated in (`<card id>--<on>`), and the facing in
  // the card's frame - what relief.js tiltOf reads to build it tilted in 3D.
  if (cage.tilt && cage.moduleId) {
    out['data-tilt-on'] = `${cage.moduleId}--${cage.tilt.on}`;
    out['data-tilt'] = pyG(cage.tilt.deg);
    out['data-tilt-facing'] = cage.tilt.facing;
  }
  return out;
}

// The <g> that represents `ref` seated in `cage`, built from the component's
// compiled standalone skin - the occupant's counterpart of seatModule - with
// every feature moved by the slot's effective lift (liftOccupant).
// Returns null for a refused cage rather than a half-seated optic
// (refusalReason: mirrored, or in a group that carries states).
// `occId` / `occPath` default to occupantNames(cage): the bare
// `<cage>-occupant` for a device cage, the module-qualified pair for a cage
// on a seated card (nestedCages).
export function seatOccupant(ownerDoc, cage, ref, comp, skinText,
                             occId = occupantNames(cage).id,
                             occPath = cage.moduleId ? occupantNames(cage).path : occId,
                             turnDeg = 0) {
  if (refusalReason(cage)) return null;
  const doc = new DOMParser().parseFromString(skinText, 'image/svg+xml');
  // a skin from a proposal's build goes into the face on screen: scrubbed
  // first, as every other face read is (#1975 review)
  if (doc.documentElement) scrubSvg(doc.documentElement);
  const root = doc.getElementById(comp.name);
  const rootAttrs = {};
  if (root) for (const a of [...root.attributes]) rootAttrs[a.name] = a.value;
  const wrap = ownerDoc.createElementNS(NS, 'g');
  for (const [k, v] of Object.entries(occupantAttrs(cage, ref, comp, rootAttrs, occId, occPath, turnDeg)))
    wrap.setAttribute(k, v);
  wrap.setAttribute('transform', occupantTransform(cage, comp, turnDeg));
  for (const n of [...doc.documentElement.childNodes])
    (n === root ? [...n.childNodes] : [n]).forEach(k => wrap.appendChild(ownerDoc.importNode(k, true)));
  rename(wrap, comp.name, occId, occPath, '');
  liftOccupant(wrap, +cage.lift || 0);
  return wrap;
}

// TWO SWAPS IN FLIGHT ON ONE TARGET MUST END AS ONE, AND AS THE LATER ONE.
// Every apply below awaits a skin fetch, and a focused select fires `change`
// on every arrow key, and a view change re-seats every touched key while a
// swap may still be loading - so two applies on one cage or one bay overlap
// whenever the network is slow. Removing before the await let both find the
// old occupant gone and both insert: the face held TWO optics, the select
// showed whichever `seat()` finished last, and that is what 3D and the URL
// were given.
//
// ONE MECHANISM FOR BAYS AND CAGES: a claim per target. `seatClaims()` makes a
// claim book; `claim(key)` takes a new claim on `key`, retiring any older one,
// and returns a predicate that is true while that claim is still the newest.
// Both applies take it as `isCurrent` and consult it AFTER their await, right
// before the surgery: a stale claim touches nothing. So the later REQUEST
// wins, whichever fetch resolves first. The caller keeps the same predicate
// and checks it again before writing its own state, so the drawing and the
// state are decided by the same claim. A caller with no concurrency of its
// own (viewer3d.js applies one map to a freshly parsed face) passes nothing.
//
// A CARRIER'S CLAIMS GO WITH IT. `claim.retireUnder(carrier)` retires every
// claim keyed under a bay (underCarrier, the rule pruneCarrier drops state
// by): an optic swap on a card still loading when the card is replaced or
// emptied would otherwise pass its checks after the await, append its optic
// to the card that left, and write its ref into the state under the NEW card
// - 2D empty, state and 3D holding it. The caller retires them where it
// prunes.
export function seatClaims() {
  const newest = new Map();
  const claim = key => {
    const mine = (newest.get(key) || 0) + 1;
    newest.set(key, mine);
    return () => newest.get(key) === mine;
  };
  claim.retireUnder = carrier => {
    for (const [k, n] of newest) if (underCarrier(k, carrier)) newest.set(k, n + 1);
  };
  return claim;
}

// Apply an occupant override map - cage id -> ref, or -> null/'' for an emptied
// cage - to one compiled face. `cages` is the published `cages[view]` list,
// and may carry cages on seated cards too (nestedCages: keyed by the drawing's
// path, `front-6/module/xg0`, and seated INSIDE the card's group), and
// `loadSkin(ref)` returns {comp, text} or null (it may return a promise).
//
// The OWN-KEY rule is applyOverrides': `{port-4: null}` means the optic was
// pulled and must remove the built one, where an absent key means nobody
// touched that cage.
//
// WHAT IS REMOVED is the cage's occupant (occupantsOf): the element that is
// `data-for` the cage and either `data-behaviour="occupies"` or a part the
// cage accepts - the build's occupant or a previous swap's, a plug included
// (a plug carries no behaviour; see isOccupantOf). An LED and a port's
// silkscreen label are `data-for` the port too, and matching on `data-for`
// alone would take the lamp out with the optic.
//
// LOADED FIRST, REMOVED AFTER: there is no await between taking the old optic
// out and putting the new one in, so even two unclaimed calls cannot stack
// (see seatClaims for which of them wins).
//
// ASYNC: it RESOLVES TO `{applied, refused, failed}` - await it and read the
// result. `applied` is how many cages the map changed (the count
// applyOverrides returns). `refused` is the ids of cages the map asked to fill
// that the kit will not (see refusalReason); a refused cage is left EMPTY -
// its old occupant removed, nothing seated - so the drawing never shows an
// optic the 3D would place wrong. `failed` is the ids whose skin did not load
// (a fetch that failed, a ref the index does not know): nothing is removed,
// so the cage KEEPS what it held, and the caller learns the swap did not
// happen rather than finding an empty cage its state calls seated. A stale
// claim is none of the three - it is simply not this call's to make. swap.js
// has no console calls; reporting is the caller's job, as with
// applyAllOverrides' `dropped`. Emptying a refused cage (null) is not refused.
//
// AND AT THE TURN IT TAKES (#829): `turns` is seatTurn's `{set, seat}`, so a
// lug seated here faces where the build would face it - the reader's turn,
// else the view's published default. A key in `turns.set` and not in
// `overrides` is a TURN-ONLY change: what the slot holds now is taken out and
// seated again at the new turn, unless it is already drawn at it.
export async function applyOccupantOverrides(rootEl, cages, overrides, loadSkin,
                                             isCurrent = () => true, turns = null) {
  let applied = 0;
  const refused = [], failed = [];
  for (const cage of cages) {
    const keyed = Object.prototype.hasOwnProperty.call(overrides, cage.id);
    const turnOnly = !keyed && turnable(cage) && !!turns?.set
      && Object.prototype.hasOwnProperty.call(turns.set, cage.id);
    if (!keyed && !turnOnly) continue;
    const host = slotElement(rootEl, cage);
    if (!host) continue;
    // A CAGE ON A CARD SEATS INSIDE THE CARD. Its module group is re-found
    // by path HERE, not taken from the entry, and must still hold the card
    // the entry was read from: a bay swap between nestedCages and this call
    // replaces that group, and a cage of the card that left is no cage.
    const card = cage.moduleId ? cardOf(rootEl, cage) : null;
    if (cage.moduleId && !card) continue;
    const ref = keyed ? overrides[cage.id] : occupantRef(rootEl, cage);
    if (turnOnly) {
      if (!ref) continue;                     // nothing seated, nothing to turn
      const now = occupantsOf(rootEl, cage)[0];
      if (now && +(now.getAttribute('data-seat-turn') || 0) === seatTurn(cage, ref, turns)) continue;
    }
    const refuse = !!ref && !!refusalReason(cage);
    const loaded = ref && !refuse ? await loadSkin(ref) : null;
    if (!isCurrent(cage.id)) continue;        // a newer swap owns this cage
    if (ref && !refuse && !loaded) { failed.push(cage.id); continue; }
    for (const old of occupantsOf(rootEl, cage)) removeSeat(rootEl, old);
    applied++;
    if (refuse) { refused.push(cage.id); continue; }
    if (!ref) continue;                       // deliberately empty
    const names = occupantNames(cage);
    const occ = seatOccupant(rootEl.ownerDocument, cage, ref, loaded.comp, loaded.text,
                             names.id, cage.moduleId ? names.path : names.id,
                             seatTurn(cage, ref, turns));
    // ON A BACK (B3 Task 10b) the seat is the same one, made a projection as
    // render.py makes what it seats there: `data-of` for `data-path`, and no
    // relief, ref, behaviour or connection point
    if (cage.projection) asProjection(occ);
    // a device cage's optic is its host's next sibling; a card cage's is a
    // child of the card's group, where render.py appends it - after the
    // card's own parts and BEFORE its connection-point markers, which
    // instance_group emits last of all - so it takes the card's translate
    // and turn. The markers draw nothing; the order is the build's so that a
    // seated optic holding a plug (P3 amended) is the build's child for child.
    if (card) card.insertBefore(occ, [...card.children].find(n => n.getAttribute('data-cp') != null) || null);
    else host.after(occ);
  }
  return {applied, refused, failed};
}

// AN OCCUPANT GOES WITH WHAT IS CHAINED ON IT (#611). A boot is a sibling of
// the plug it sits on, `data-for` the plug's own path, as the build draws a
// chained tier - so taking the plug out leaves the boot standing in the air
// unless it goes too. The chain is followed as far as it runs: whatever is
// seated at `<path>-occupant`, `data-for` <path>, and on that in turn.
function removeSeat(rootEl, el) {
  const path = el.getAttribute('data-path');
  el.remove();
  if (!path) return;
  for (const n of [...rootEl.querySelectorAll(`[data-for="${CSS.escape(path)}"]`)])
    if (n.getAttribute('data-path') === `${path}${OCC}`) removeSeat(rootEl, n);
}

// WHAT A SLOT HOLDS, KNOWN BY WHAT NAMES IT AND WHAT IT IS - not by how it
// moves. An occupant is the element `data-for` the slot that is either
// `data-behaviour="occupies"` (an optic, a dust cap) OR a part the slot
// accepts (its `data-ref`, less the version, is in the slot's `accepts`).
//
// THE SECOND HALF IS THE PLUGS (B3 Task 10a). generic/lc-plug@2,
// lc-duplex-plug@2, sc-plug@1, mpo12-plug@1 and mpo24-plug@1 are `class:
// port` and carry NO behaviour, deliberately: test_behaviour.py holds every
// `port` to none ("a port that gains a behaviour would be given a 3D body and
// an eject control"), and each plug's `provenance.behaviour` records the
// ruling and names a class of its own for a plug body as the durable fix,
// out of scope. So a plug the kit or the build seated was never taken out:
// the removal looked for `occupies`, found nothing, and the next swap
// stacked a cap on the plug. Giving the plugs the behaviour would reopen
// that ruling and hand every plug a 3D eject control (10c's FRU keying);
// the kit reading the slot's own accept list changes nothing it draws.
//
// `data-for` ALONE IS NOT ENOUGH, as it never was: a port's LED and its
// silkscreen are `data-for` the port too, and no slot accepts an LED. A slot
// known only by id (`{id}`, no accepts) falls back to `occupies` alone - what
// the kit read before.
export function isOccupantOf(el, slot) {
  if (!el || !slot || typeof el.getAttribute !== 'function') return false;
  if (el.getAttribute('data-for') !== slot.id) return false;
  if (el.getAttribute('data-behaviour') === 'occupies') return true;
  const ref = (el.getAttribute('data-ref') || '').split(':')[0];
  if (!ref) return isProjectedOccupant(el, slot);
  return !!ref && (slot.accepts || []).includes(ref);
}

// AN OCCUPANT ON A BACK (B3 Task 10b) carries neither of those: a projection
// strips `data-ref` and `data-behaviour` (projectionDrops), from the build's
// seat and the kit's alike. What is left is its name - render.py seats an
// occupant at `<slot>-occupant`, the path a projection keeps as `data-of` -
// and that is what an LED or a label `data-for` the same slot never has.
// (A configuration may name an occupant `{ref, id}` instead; no library
// configuration keys a back that way, and one that did would not be found.)
function isProjectedOccupant(el, slot) {
  return el.getAttribute('data-path') == null
    && el.getAttribute('data-of') === `${slot.id}-occupant`;
}
export function occupantsOf(rootEl, slot) {
  if (!rootEl || !slot) return [];
  return [...rootEl.querySelectorAll(`[data-for="${CSS.escape(slot.id)}"]`)]
    .filter(el => isOccupantOf(el, slot));
}

// WHAT A CAGE HOLDS ON THIS FACE, as a ref without its version - what a
// caller records when a swap `failed` and the cage kept its old optic, so its
// state says what the drawing shows. null for an empty cage. `cage` is the
// slot entry (so a plug is found - isOccupantOf) or, as before, its id.
export function occupantRef(rootEl, cage) {
  const slot = typeof cage === 'string' ? {id: cage} : cage;
  const ref = occupantsOf(rootEl, slot)[0]?.getAttribute('data-ref') || '';
  return ref ? ref.split(':')[0] : null;
}

// The path of a bay's opening in a compiled drawing. render.py gives the bay rect
// `data-path="<bayId>"` and seats the occupant inside it, which is what makes one
// selector work on the live DOM and on a fetched face alike.
function bayGroup(rootEl, bayId) {
  return rootEl.querySelector(`[data-path="${CSS.escape(bayId)}"]`);
}

// WHICH NESTED BAYS EXIST DEPENDS ON WHAT IS SEATED, so they cannot be in the
// device manifest and never could be: a `dcp-2` has two traffic slots, and
// whether it also has two PPM bays depends on whether the thing in slot 1 is an
// A22 or a DCP-404. They are read off the DRAWING instead, which is the only
// place that knows.
//
// The carrier is the path up to the last `/module` - `slot-1/module/ppm-1` is a
// bay in whatever is seated in `slot-1` - and its `data-ref` names the component
// whose `bays` components.json now publishes.
//
// RESOLVED ON DEMAND, NOT MERGED INTO THE DEVICE'S OWN LIST. `meta.bays` means
// "the bays this device declares" and the status line counts it; a nested bay is
// a property of the current population, not of the device, and folding the two
// together would make that count answer a different question depending on what
// happened to be seated.
export function nestedBays(rootEl, compByRef) {
  const out = [];
  for (const el of rootEl.querySelectorAll('[data-class="bay"]')) {
    const path = el.getAttribute('data-path') || '';
    const cut = path.lastIndexOf('/module/');
    if (cut < 0) continue;                    // a bay on the device itself
    const carrier = bayGroup(rootEl, path.slice(0, cut + '/module'.length));
    const ref = (carrier?.getAttribute('data-ref') || '').split(':')[0];
    const host = ref ? compByRef(ref) : null;
    const bay = host?.bays?.[path.slice(cut + '/module/'.length)];
    if (bay) out.push(withSpan(bay, path, host.bays));
  }
  return out;
}

// THE CHAINED TIER (#611): a seated occupant that PRESENTS something is a slot
// at its own path. A generic/lc-plug@2 in `port-4` is drawn at
// `port-4-occupant` and presents `lc-plug` at its boot point; render.py seats
// common/lc-boot@1 there under the chained key `port-4-occupant` and draws it
// at `port-4-occupant-occupant`, `data-for` the plug. A single-bore optic is
// the same case one level down: it takes a plug at its own key, never at its
// bore (manifest.slot_in_slot_at). Before this the kit swapped cages only, so
// a boot was the build's alone and a swapped plug cabled from its face.
//
// WHAT THE ENTRY IS, from the seat and the slot it sits in (`parent`): the
// component's published `presents` (render.component_presents - its own
// frame, placed at the origin), carried through the seat's own placement.
// The seat stands where occupantAt put it, turned with its host, so the
// presented point lands by seat_point from there; the chained occupant takes
// the same turn and stands on the SUM of the lifts, which is how the build
// stacks a chain (a plug at 10, its boot at 10 + 12.5). A seat on a facet
// carries the facet: `at` is the seat's own (foreshortened) translate and
// `mate` the flat point, as occupantAt reads a tilted cage. It is drawn where
// its seat is - a sibling in the same group - so it inherits the parent
// slot's card.
function chainedSlots(rootEl, compByRef, parents) {
  const out = [];
  const queue = [...parents];
  const seen = new Set(parents.map(s => s.id));
  while (queue.length) {
    const s = queue.shift();
    const id = `${s.id}${OCC}`;
    if (seen.has(id)) continue;
    const seat = occupantsOf(rootEl, s).find(n => n.getAttribute('data-path') === id);
    const ref = (seat?.getAttribute('data-ref') || '').split(':')[0];
    let comp = null;
    try { comp = ref ? compByRef(ref) : null; } catch (e) { comp = null; }
    const p = comp?.presents;
    if (!p || !comp.size || !comp.mate) continue;
    const at = occupantAt(s, comp);
    const cx = comp.size.w / 2, cy = comp.size.h / 2;
    const [dx, dy] = turn([p.mate[0] - cx, p.mate[1] - cy], s.rotate);
    const r4 = v => Math.round(v * 1e4) / 1e4;
    const rot = (s.rotate == null && p.rotate == null) ? null
      : ((((+s.rotate || 0) + (+p.rotate || 0)) % 360) + 360) % 360;
    const e = {
      ...p, id, key: slotKey(id), cage: id.split('/').pop(), chained: true, host: s.id,
      at, mate: [r4(at[0] + cx + dx), r4(at[1] + cy + dy)], rotate: rot,
      lift: (+s.lift || 0) + (+p.lift || 0), 'seat-depth': s['seat-depth'] || 0,
      tilt: s.tilt || null, mirror: !!s.mirror, 'group-states': false, bores: [],
      // the host group's side rides the chain: the build draws each tier in
      // its host's group, so a boot carries the port's data-group and rate as
      // the plug under it does
      'occupant-attrs': s['occupant-attrs'],
      module: s.module, modulePath: s.modulePath, moduleId: s.moduleId,
      carrier: s.carrier, projection: s.projection,
    };
    for (const k of Object.keys(e)) if (e[k] === undefined) delete e[k];
    seen.add(id);
    out.push(e);
    queue.push(e);
  }
  return out;
}

// EVERY SLOT ON THE FACE, read off the drawing (B3 Task 10a; #484 began it
// with the cages on seated cards). Which slots exist on a modular chassis is
// a property of what its bays hold, so they are in no device manifest: every
// `[data-ref]` group is looked up in the index, and each of its component's
// own `cages` (components.json, in the COMPONENT's frame, cages and
// connector slots alike - `kind`) becomes an entry keyed by the drawing's
// path. The carrier is any instance, at any depth:
//   a card in a bay           `front-6/module` -> `front-6/module/xg0`;
//   a cassette in a bay       `bay-1/module`   -> `bay-1/module/lc1`;
//   an adapter composed in it `bay-1/module/lc1` -> `bay-1/module/lc1/1`;
//   an adapter on the device  `xc01`           -> `xc01/1`;
//   a module's back           `bay-1/module`   -> `bay-1/module/mtp1`, drawn as
//                             a projection on the rear face (backSlotsOf).
//
// AN OCCUPANT'S OWN SLOTS ARE SLOTS (P3, amended 2026-09-24): a seated
// optic's `tx` and `rx` are `<slot>-occupant/tx`, keyed `nt-a/qsfp-2-occupant/tx`
// as the build keys them. Anything else inside an element that names its
// host with `data-for` is skipped (insideOccupant).
//
// A SLOT ON A SLOT IS ONE OF ITS BORES, OR IT IS NOT A SLOT. A cage wrapper
// publishes the aperture it composes as its own cage (component_cages keeps
// P2 to connector slots), and its host - the card, or the device - already
// publishes that same aperture looked through the wrapper, at the wrapper's
// path. So a slot whose carrier is itself a slot (`deviceCages`, or another
// entry here) is kept only when the carrier names it in its `bores` - the
// duplex adapter's two, which L115 makes the other level of one opening.
// Across the built library (2026-09-23) that rule drops the 112 wrapper
// apertures (`port-1/aperture`, `front-6/module/xg0/cage`) and keeps every
// card cage nestedCages ever found; without `deviceCages` a device-level
// wrapper's aperture cannot be told apart and is kept.
//
// THE CAGE IS NOT MOVED INTO THE DEVICE FRAME. The occupant is seated inside
// the carrier's group (applyOccupantOverrides), which already carries every
// translate and turn above it, so occupantTransform runs on the
// component-frame `mate` and `rotate` unchanged - render.py's
// _seat_nested_occupants does the same with the same seat_point/seat_at.
//
// SEATED ON THE EFFECTIVE FACTS (R4), the carrier's as well as the slot's,
// because the kit copies the occupant's standalone skin:
//   lift    the slot's own (a composed part's lift is in it already), PLUS
//           every `data-z-lift` from the carrier's group up (seatDepth) - the
//           shift liftOccupant applies; the occupant's own `data-z-lift` is
//           the sum less `seat-depth` (occupantAttrs);
//   mirror  the slot's own, or the carrier drawn mirrored: the build refuses
//           both.
// A device placement's author `lift:` writes no `data-z-lift`, so a slot on
// such a carrier would be shifted short; no placement in the library composes
// a slot and carries one (Task 9, concern 4).
//
// Each entry adds, to the component's slot: `id` (the drawing path), `key`
// (slotKey: the configuration's module-less key, P1), `cage` (the
// component-local id), `seat-depth`, `module` (the carrier's group element),
// `modulePath`, `moduleId` (its element id, which names the occupant) and
// `carrier` (the ref without its version, which applyOccupantOverrides
// re-checks).
//
// THE FREE LEVEL ONLY, unless `all`. A duplex adapter's slot and its two
// bores are one opening at two levels (L115): while the adapter's slot holds
// something its bores are not offered, and while a bore holds something the
// adapter's slot is not (freeLevel). What the explorer OFFERS is that;
// what a swap SEATS through is `all`, because an override map that empties
// one level and fills the other is applied in one pass, in any order.
export function nestedSlots(rootEl, compByRef, {deviceCages = [], all = false} = {}) {
  const raw = [];
  for (const mod of rootEl.querySelectorAll('[data-ref]')) {
    const modulePath = mod.getAttribute('data-path');
    if (!modulePath || insideOccupant(mod)) continue;
    const carrier = (mod.getAttribute('data-ref') || '').split(':')[0];
    let comp = null;
    try { comp = carrier ? compByRef(carrier) : null; } catch (e) { comp = null; }
    const cages = comp?.cages;
    if (!Array.isArray(cages) || !cages.length) continue;
    const depth = seatDepth(mod);
    const mirrored = /scale\(\s*-/.test(mod.getAttribute('transform') || '');
    for (const c of cages) {
      const id = `${modulePath}/${c.id}`;
      if (!bayGroup(rootEl, id)) continue;    // a slot the skin never drew
      raw.push({...c, id, key: slotKey(id), cage: c.id, lift: (+c.lift || 0) + depth,
                'seat-depth': depth, mirror: !!c.mirror || mirrored,
                module: mod, modulePath, moduleId: mod.getAttribute('id') || '', carrier});
    }
  }
  for (const back of backsIn(rootEl))
    raw.push(...backSlotsOf(back, compByRef));
  const hosts = new Map([...(deviceCages || []), ...raw].map(e => [e.id, e]));
  const out = raw.filter(e => {
    const host = hosts.get(e.modulePath);
    return !host || (host.bores || []).includes(e.cage);
  });
  out.push(...chainedSlots(rootEl, compByRef, [...(deviceCages || []), ...out]));
  if (all) return out;
  const hidden = freeLevel(rootEl, [...(deviceCages || []), ...out]);
  return out.filter(e => !hidden.has(e.id));
}

// THE SLOTS ON A MODULE'S BACK (B3 Task 10b), read off the rear projection
// render.py draws in the hole its bay names. A projection strips `data-ref`,
// so the group is known by its hole's `data-rear-ref` - the seated module - and its slots
// are that module's `faces.rear` component's `cages`, each at the module's
// own path (`bay-1/module/mtp1`, keyed `bay-1/mtp1`) as the build publishes
// them. Only the back's own slots: the build accepts a key on a back only one
// step under a device bay's module (manifest.nested_key_host), and a part of
// a flange adapter is no slot. A front part or bay of the same id wins, as it
// does in the build (key_on_back); spec/tests/test_rear_slots.py holds every
// module to having none.
//
// The entry is a card's, with `projection` set: `module` is the projection
// group the occupant is seated in, `moduleId` its id (`bay-1-rear`, which
// names the occupant `bay-1-rear--mtp1-occupant` as the build does),
// `carrier` the back's component and `moduleRef` the module it is the back
// of, which applyOccupantOverrides re-checks.
function backSlotsOf(back, compByRef) {
  const modulePath = back.getAttribute('data-of');
  const moduleRef = backRef(back);
  const look = r => { try { return r ? compByRef(r) || null : null; } catch (e) { return null; } };
  const module = look(moduleRef);
  const carrier = faceRef(module?.faces?.rear);
  const cages = look(carrier)?.cages;
  if (!modulePath || !Array.isArray(cages)) return [];
  const drawn = new Set([...back.querySelectorAll('[data-of]')].map(e => e.getAttribute('data-of')));
  const front = new Set((module.parts || []).map(q => q.id).concat(Object.keys(module.bays || {})));
  const depth = seatDepth(back);
  const out = [];
  for (const c of cages) {
    const id = `${modulePath}/${c.id}`;
    if (!drawn.has(id) || front.has(c.id)) continue;
    out.push({...c, id, key: slotKey(id), cage: c.id, lift: (+c.lift || 0) + depth,
              'seat-depth': depth, mirror: !!c.mirror, module: back, modulePath,
              moduleId: back.getAttribute('id') || '', carrier, moduleRef, projection: true});
  }
  return out;
}

// Kept for the callers #484 wrote; every slot is found now, not only a card's.
export const nestedCages = (rootEl, compByRef, opts) => nestedSlots(rootEl, compByRef, opts);

// A CONFIGURATION'S KEY FOR A DRAWING PATH (P1): the path with every
// `module` step dropped - manifest.slot_key_prefix, the build's own reading.
// `bay-1/module/lc1/1` -> `bay-1/lc1/1`; `xc01/1` stays as it is.
export function slotKey(path) {
  return String(path).split('/').filter(s => s !== 'module').join('/');
}

// Inside, or itself, something that names what it sits in with `data-for`
// and is NOT A SEAT. Not a COVER either, which names what it lies over the
// same way and is `mounts` or `fills` (liesOver's reading): a card that says
// what it fronts is still a carrier. An LED's `data-for` is caught, and
// costs nothing - an LED carries no slots.
//
// A SEAT IS WALKED (P3, amended 2026-09-24). An occupant the build or the
// kit seated in a slot is drawn at `<slot>-occupant` (occupantNames), and
// its own slots are keys the build seats: `nt-a/qsfp-2-occupant/tx` is the
// optic's tx bore in the card cage `nt-a/qsfp-2`, and render.py draws a plug
// there at `nt-a/module/qsfp-2-occupant/tx-occupant` (nested_key_host's
// chained segment, _seat_nested_occupants on the optic's own group). Before
// this the kit read no slot inside any occupant, so a cabled QSFP28 could be
// built and never swapped. What stays skipped is what sits inside an element
// that is `data-for` something without being its seat.
function insideOccupant(el) {
  for (let n = el; n && typeof n.getAttribute === 'function'; n = n.parentNode) {
    const f = n.getAttribute('data-for');
    if (f == null || ['mounts', 'fills'].includes(n.getAttribute('data-behaviour'))) continue;
    if (n.getAttribute('data-path') !== `${f}-occupant`) return true;
  }
  return false;
}

// THE LEVEL OF A DUPLEX ADAPTER THAT IS NOT FREE, as the ids to hide. For a
// slot with `bores` (published: the ids, under its own key, a connector here
// would fill): while it holds an occupant its bores are hidden; while any
// bore does, it is. Both filled cannot come of anything the explorer offers
// and the build refuses it (L115); the adapter level is shown then, so the
// drawing's contradiction is still reachable to be undone.
export function freeLevel(rootEl, slots) {
  const byId = new Map((slots || []).map(e => [e.id, e]));
  const filled = e => occupantsOf(rootEl, e).length > 0;
  const hide = new Set();
  for (const e of slots || []) {
    const bores = (e.bores || []).map(b => byId.get(`${e.id}/${b}`)).filter(Boolean);
    if (!bores.length) continue;
    if (filled(e)) for (const b of bores) hide.add(b.id);
    else if (bores.some(filled)) hide.add(e.id);
  }
  return hide;
}

// EVERY SLOT OF THE FACE AS IT STANDS: the device's own (`cages[view]`, from
// the index) and those read off the drawing (nestedSlots). What the explorer
// seats through, and what the 3D pass applies an override map to - one list,
// so the two cannot disagree about which slots exist. No face, no nested
// slots. `offered` narrows it to what the inspector may offer: the free
// level of each duplex adapter, device-level adapters included (freeLevel).
export function faceCages(rootEl, deviceCages = [], compByRef, {offered = false} = {}) {
  const device = deviceCages || [];
  if (!rootEl) return [...device];
  const nested = nestedSlots(rootEl, compByRef, {deviceCages: device, all: true});
  // A SEAT THE INDEX LISTS AND THE DRAWING YIELDS TOO (a placed part's own seat,
  // `ground-studs-rear/stud-tr`) IS ONE SLOT, AS THE DRAWING YIELDS IT: that entry
  // carries the carrier, its group and its depth, which a swap seats through
  const drawn = new Set(nested.map(e => e.id));
  const every = [...device.filter(d => !drawn.has(d.id)), ...nested];
  if (!offered) return every;
  const hidden = freeLevel(rootEl, every);
  return every.filter(e => !hidden.has(e.id));
}

// WHICH SLOT `path` NAMES on this face, or null - the explorer's inspector
// asks it of every selection. From the element at `path` upward, the first
// that is either
//   a slot itself - the slot, or one of its own parts (`port-4/opening`,
//                   the SMM-8x10G's composed `front-2/module/xg0/cage`), or
//   an occupant   - an element `data-for` a slot that isOccupantOf it: a
//                   click on the optic, cap or plug, or on anything inside
//                   it, offers the same select as the slot.
// Only the OFFERED level answers (faceCages' `offered`): a click on a bore
// under a duplex cap walks on up to the adapter, whose slot is the free one.
// `data-for` alone is not enough: a port's LED is `data-for` it too, and must
// stay the LED. Walked by `parentNode` and read by `getAttribute`, so a
// parsed face and the fake DOM the tests use answer as the live page does. A
// card is a `fills` module, not an occupant, so a card's own plate names no
// slot.
export function cageAt(rootEl, path, deviceCages = [], compByRef) {
  if (path == null || !rootEl) return null;
  const cages = faceCages(rootEl, deviceCages, compByRef, {offered: true});
  // A CHAINED SLOT IS NAMED ONLY BY WHAT IT HOLDS (#611). Its id is its
  // seat's path, so a click on the plug would otherwise find the boot's slot
  // and no longer the bore the plug is in; the boot, `data-for` the plug,
  // still finds it below. The inspector offers it beside the seat's own.
  const byId = id => cages.find(c => c.id === id && !c.chained) || null;
  const byFor = id => cages.find(c => c.id === id) || null;
  const own = byId(path);
  if (own) return own;
  // a part of a back is drawn `data-of` its path (B3 Task 10b): on the face
  // that shows the back, a projection is the only place that path is drawn
  const start = bayGroup(rootEl, path) || rootEl.querySelector(`[data-of="${CSS.escape(path)}"]`);
  for (let n = start; n && n !== rootEl && typeof n.getAttribute === 'function';
       n = n.parentNode) {
    const hit = byId(n.getAttribute('data-path') ?? n.getAttribute('data-of'));
    if (hit) return hit;
    const host = byFor(n.getAttribute('data-for'));
    if (host && isOccupantOf(n, host)) return host;
  }
  return null;
}

// WHAT THE SELECT OFFERS FOR A SLOT, as {value, label, selected} rows:
// `empty` first, then the slot's `accepts` in its own order, the one it ships
// holding (`default`, P5) marked "(ships with)". A slot that ships nothing -
// a cage, the shuttered adapter - marks none. `current` is the ref it holds
// now, '' or null for empty.
export function slotOptions(slot, current) {
  const cur = current || '';
  return [{value: '', label: '— empty —', selected: cur === ''}]
    .concat((slot?.accepts || []).map(a => ({
      value: a, label: a === slot.default ? `${a} (ships with)` : a, selected: a === cur})));
}

// relief.js's reading of depth: `data-z-lift` summed up the ancestor chain,
// from the card's group to the root.
//
// THE THIRD SPELLING OF ONE WALK, on purpose, and the other two are
// relief.js's `nodeTools(svg).liftOf` (the 3D extractor, on `dataset` and
// `parentElement` of a live SVG) and `resolveCablePoint`'s `ancestors` sum
// (cablePoints, over a plain list). Not shared: liftOf reads `dataset` and
// stops at its own svg, the cable sum takes no DOM at all, and this one must
// walk a parsed face or a fake-dom tree that has only getAttribute and
// parentNode - three callers with three shapes of input, and a helper for a
// four-line loop would be a new module for all of them to import. If the
// rule changes - an ancestor stops counting, `out` starts to - it changes in
// all three.
function seatDepth(el) {
  let total = 0;
  for (let n = el; n && typeof n.getAttribute === 'function'; n = n.parentNode)
    total += +(n.getAttribute('data-z-lift') || 0) || 0;
  return total;
}

// The element a slot is drawn as: its `data-path`, or on a back, the part
// of the projection that is `data-of` it.
function slotElement(rootEl, cage) {
  if (!cage.projection) return bayGroup(rootEl, cage.id);
  const back = backProjection(rootEl, cage.modulePath);
  return back?.querySelector(`[data-of="${CSS.escape(cage.id)}"]`) || null;
}

// The card's group a nested cage sits in, if it is still the card the cage was
// read from; null otherwise. On a back, the projection, if it is still the
// back of the module the slot was read from.
function cardOf(rootEl, cage) {
  if (cage.projection) {
    const back = backProjection(rootEl, cage.modulePath);
    return back && backRef(back) === cage.moduleRef ? back : null;
  }
  const mod = bayGroup(rootEl, cage.modulePath);
  const ref = (mod?.getAttribute('data-ref') || '').split(':')[0];
  return mod && ref === cage.carrier ? mod : null;
}

// WHAT AN OCCUPANT IS CALLED, as render.py names it. On a device cage the id
// and the path are one string, `port-4-occupant`. On a card the build names it
// inside the card's namespace (instance_group with `<card id>--<cage>-occupant`
// and `<card path>/<cage>-occupant`), so the two diverge:
// `front-6--module--xg0-occupant` at `front-6/module/xg0-occupant`.
export function occupantNames(cage) {
  if (cage?.moduleId)
    return {id: `${cage.moduleId}--${cage.cage}-occupant`, path: `${cage.id}-occupant`};
  return {id: `${cage.id}-occupant`, path: `${cage.id}-occupant`};
}

// A CONFIGURATION'S BAY KEY IS NOT A DRAWING PATH. device.yaml keys a nested
// bay without the `/module` steps - `slot-1/ppm-1`, `riser-1/slot-1` - which is
// what render.py's seating and lint's L8 both read, while the drawing, and so
// every bay id here, puts `module` between the steps: `slot-1/module/ppm-1`.
// Looking a configuration's occupant up by the drawing's id missed every nested
// one, and the picker showed the bay's default over the module actually built
// into the face - the dcp-2 ila-node's PPM-AD1-1510 read as the dummy cover.
export function configBayPath(key) {
  return String(key).split('/').join('/module/');
}

// WHAT A CONFIGURATION SEATS IN EACH BAY, keyed by the DRAWING's path - the ONE
// reading of `configs[].bays`, as builtOccupants is of `configs[].occupants`.
// Every reader goes through it: shell.js's state, the swap test
// (`swapOverrides`) and the reload filter (applySwaps' `built`). A reader that
// took the map raw compared `slot-1/module/ppm-1` with the manifest's
// `slot-1/ppm-1`, found no entry, fell back to the bay's default - and an
// UNTOUCHED dcp-2 ila-node page decided the PPM the build put there was a
// swap, wrote it into `swap=` and sent it to the 3D scene as an override.
export function builtBays(cfg) {
  const bays = cfg?.bays;
  if (!bays || typeof bays !== 'object') return {};
  return Object.fromEntries(Object.entries(bays).map(([k, ref]) => [configBayPath(k), ref]));
}

// Apply a whole override map to one compiled face. `overrides` is bay id -> ref,
// or -> null/'' for an emptied bay; bays it does not mention keep whatever the
// configuration built. `loadSkin(ref)` returns {comp, text} or null.
//
// EMPTYING A BAY IS A REAL OVERRIDE and is why the map's own keys are what is
// walked rather than its truthy values: `{slot-0: null}` means the user took the
// card out, which must remove the configured occupant, where an ABSENT key means
// they never touched that bay. Reading it the other way makes an emptied bay
// silently re-fill itself, which is the failure in the other direction and would
// look exactly like the bug this module exists to fix.
//
// `isCurrent(bayId)` is a claim from seatClaims, consulted after the await
// and before any surgery - the one mechanism a cage swap uses too. A bay
// whose claim went stale while its skin loaded is left to the newer swap:
// taking its module out here and seating the stale card after the newer one
// had seated would leave the bay holding two.
export async function applyOverrides(rootEl, bays, overrides, loadSkin, isCurrent = () => true) {
  let applied = 0;
  for (const bay of bays) {
    if (!Object.prototype.hasOwnProperty.call(overrides, bay.id)) continue;
    const g = bayGroup(rootEl, bay.id);
    if (!g) continue;
    const idBase = g.getAttribute('id') || bay.id;
    const ref = overrides[bay.id];
    // LOADED FIRST, REMOVED AFTER, as applyOccupantOverrides does: no await
    // between the removal and the insert. An unknown ref still leaves the bay
    // open, as it always has.
    const loaded = ref ? await loadSkin(ref) : null;
    if (!isCurrent(bay.id)) continue;         // a newer swap owns this bay
    g.querySelector(`[id="${CSS.escape(idBase)}--module"]`)?.remove();
    // WHAT IS SEEN THROUGH THE EMPTY OPENING (render.py `seen-through`) belongs
    // to the empty opening: a seated part hides it, an emptied bay shows it. The
    // build writes it either way, hidden by `display`, and this toggles the same
    // attribute. An unknown ref leaves the bay open, so it leaves the mark.
    const seatedNow = !!(ref && loaded);
    for (const s of g.querySelectorAll(':scope > [data-class="seen-through"]')) {
      if (seatedNow) s.setAttribute('display', 'none');
      else s.removeAttribute('display');
    }
    applied++;
    if (bay.span?.length) markSpan(rootEl, bay, ref && loaded ? loaded.comp : null);
    if (!ref) continue;                       // deliberately empty
    if (!loaded) continue;                    // unknown ref: leave the bay open
    g.appendChild(seatModule(rootEl.ownerDocument, bay.id, bay, ref,
                             loaded.comp, loaded.text, idBase));
  }
  return applied;
}

// THE BAYS A SEATED CARD COVERS, on the drawing, as render.py marks them: each
// covered bay's group carries `data-covered-by` the card's bay, and the card's
// bay group moves after the last one it covers, so the card paints over their
// openings. Whatever this bay covered before is uncovered first, so emptying
// the bay or seating a one-slot card clears the marks.
export function markSpan(rootEl, bay, comp) {
  for (const el of rootEl.querySelectorAll(`[data-covered-by="${CSS.escape(bay.id)}"]`))
    el.removeAttribute('data-covered-by');
  const covers = spanCovers(bay, slotWidth(comp)) || [];
  const carrier = bay.id.slice(0, bay.id.lastIndexOf('/'));
  let last = null;
  for (const id of covers) {
    const s = bayGroup(rootEl, `${carrier}/${id}`);
    if (s) { s.setAttribute('data-covered-by', bay.id); last = s; }
  }
  const g = bayGroup(rootEl, bay.id);
  if (last && g && last.parentNode && last.parentNode === g.parentNode) last.after(g);
}

// EVERY LEVEL, BY FOLLOWING THE FRONTIER. A device's own bays are known before
// anything is applied; nested ones are not, because which nested bays exist -
// and where they are - is a property of the carrier CURRENTLY seated. So the
// only way to apply an override map to a face is to seat what you know, look
// again, and repeat while looking still finds something new.
//
// It ran ONCE and buried every nested swap in 3D; then TWICE, which covered the
// two levels the library actually has. Two is not the number - it is the depth
// of today's deepest carrier. The moment a component that declares bays appears
// in another's `accepts` list, a third level exists and the pass that stops at
// two skips it silently: the 2D drawing swaps, the scene built from this text
// does not, and nothing reports anything. That is the same 2D/3D divergence
// twice already fixed one level at a time, and this is the shape that stops
// fixing it one level at a time.
//
// Returns `{applied, dropped}`: how many bays were seated, and the ids of any
// the override map named that the walk never reached. `dropped` is non-empty
// only when `maxDepth` cut the walk short.
//
// `seen` is what makes the walk terminate on its own: a bay is applied at its
// OWN level and never revisited, so each pass retires at least one level and the
// loop ends when a pass finds nothing left rather than when a counter runs out.
// (It used to say "at the level it first appears at", which was the bug the
// levelling below fixes - a bay can appear in a frontier several levels before
// it is its turn.) `maxDepth` is the belt - render.py bounds its own recursion
// at MAX_BAY_DEPTH = 3 for the same reason - so a drawing with a cycle in it
// cannot spin here.
export async function applyAllOverrides(rootEl, deviceBays, overrides, loadSkin,
                                        compByRef, maxDepth = 4) {
  let n = await applyOverrides(rootEl, deviceBays, overrides, loadSkin);
  const seen = new Set(deviceBays.map(b => b.id));
  // ONLY THE BOUNDED EXIT CAN DROP ANYTHING, and saying so is cheaper than
  // proving it again below. Leaving the loop because the frontier came back
  // empty IS the proof that nothing is left; re-deriving it afterwards walks
  // every bay in the drawing a second time to be told what the loop just
  // established. `applyBayOverrides` runs per view per config, so that is one
  // wasted walk per face on the path that always succeeds.
  let truncated = true;
  for (let depth = 0; depth < maxDepth; depth++) {
    const found = nestedBays(rootEl, compByRef).filter(b => !seen.has(b.id));
    // ONE LEVEL PER PASS, and this is not an optimisation. A COMPILED FACE
    // ALREADY CARRIES ITS NESTING - render.py seats every configured `default:`
    // at build time, and the dist holds 248 level-2 bay groups across 52 files
    // before any override is applied - so `nestedBays` does not hand back one
    // level at a time. It walks `[data-class="bay"]` and level-limits nothing,
    // which means a single frontier can hold a carrier AND something seated
    // inside it.
    // Applied together, the deeper one's `at`/`rotate` were read off the carrier
    // the shallower one is about to replace, and `seen` then guarantees they are
    // never re-derived: the occupant lands where the OLD carrier's bay was.
    // So a bay with an ancestor in the same frontier waits for the next pass,
    // by which time the carrier above it has settled and it resolves against
    // what is actually seated. The `+ '/'` is load-bearing - without it
    // `slot-1/module/ppm-10` reads as a descendant of `slot-1/module/ppm-1`.
    const frontier = found.filter(
      b => !found.some(o => o !== b && b.id.startsWith(o.id + '/')));
    if (!frontier.length) { truncated = false; break; }
    for (const b of frontier) seen.add(b.id);
    n += await applyOverrides(rootEl, frontier, overrides, loadSkin);
  }
  // WHAT WAS LOST, IF ANYTHING - because the two ways out of that loop mean
  // opposite things and used to be indistinguishable. Running out of frontier is
  // completion; running out of `maxDepth` is truncation, and an override the
  // caller asked for was never applied. 2D would show the swap and 3D would not,
  // which is the divergence this whole family of fixes has been about, and it
  // would have gone unreported.
  //
  // NAMED BY THE MAP, not merely unreached. The walk continues while a frontier
  // holds anything NEW, so `depth === maxDepth && frontier.length` is true of a
  // deep drawing nobody swapped anything in - it would announce that overrides
  // were dropped when none were. What was actually lost is the bays still
  // unprocessed THAT THE OVERRIDE MAP NAMES.
  //
  // Reported rather than logged. swap.js has no console calls and runs in two
  // places - the live page and a headless parse of a fetched face - so it says
  // what happened and lets the caller decide how to say it. viewer3d has the
  // `[portrayal] …` voice for that.
  //
  // IT NAMES WHAT IS VISIBLE, WHICH IS NOT NECESSARILY ALL THAT WAS LOST. A bay
  // that would only have appeared once a deeper carrier was seated cannot be in
  // the document to be counted, so a truncated walk can hide further work behind
  // the work it already skipped. `dropped` is therefore a floor: non-empty means
  // something was definitely lost, empty means nothing visible was.
  const dropped = truncated
    ? nestedBays(rootEl, compByRef)
        .filter(b => !seen.has(b.id)
                     && Object.prototype.hasOwnProperty.call(overrides, b.id))
        .map(b => b.id)
    : [];
  return {applied: n, dropped};
}

// WHICH VIEWS OF A CONFIG AN OVERRIDE MAP TOUCHES - the guard that used to
// live inline in viewer3d.js's `applyBayOverrides`, and was bay-only: it read
// `devIndex.bays` alone, so a cage-only override named no bay in any view,
// every view was skipped, and the swap never reached the fetched face text the
// 3D scene is built from - the same 2D/3D divergence this file's header
// describes for a bay swap, now for a cage.
//
// It lives HERE rather than in viewer3d.js because viewer3d.js imports
// `three`, which a plain node process cannot resolve (no import map support,
// no `three` devDependency) - so a pure decision viewer3d.js needs cannot be
// unit-tested from inside it without a browser. swap.js is already the seating
// home for both a bay swap and a cage swap, so it is the home for the question
// "which views did either kind touch" too.
//
// `devIndex` is the loaded `<device>.configs.json`; `devIndex.bays` and
// `devIndex.cages` are each keyed by view. A view is rewritten when:
//   - one of ITS BAYS is named in `overrides` - the original rule, untouched;
//   - one of ITS CAGES is named in `overrides` - the case this function adds;
//   - a key names a slot ON one of its cages - a bore of a duplex adapter
//     placed on the device, `xc01/1` (B3): no `/module/` in it, and no cage
//     of that id, so it named no view and 3D never saw the swap - or a slot
//     on what one of its cages holds, `port-4-occupant/tx` (P3 amended);
//   - `overrides` names a nested (`/module/`) path AND the view has bays at
//     all. A nested path is never a device bay id (nestedBays only ever
//     produces one by walking what a device bay's OWN drawing seated - see
//     nestedBays above), so it is found only by walking from a bay, and a
//     view with no bays has nothing to walk, cages included;
//   - a key names a slot (`<placement>/<part>`) that no bay and no cage of
//     ANY view claims - a slot on a placed part that composes several and is
//     no cage itself (#814). Then EVERY view is rewritten.
//
// The view set is read off BOTH `devIndex.bays` and `devIndex.cages`, not
// gated on `devIndex.bays` existing at all - a device that declares cages and
// no bays anywhere (an optics-only faceplate) used to be skipped outright by
// the old `!devIndex?.bays` guard before this function's decision was ever
// consulted.
//
// A TURN IS A REWRITE TOO (#829): `turns` is {slot id: turn}, and a key in it
// names its view exactly as a swap of the same key would.
export function viewsToRewrite(devIndex, overrides, turns = {}) {
  overrides = {...Object.fromEntries(Object.keys(turns || {}).map(k => [k, null])),
               ...(overrides || {})};
  const keys = Object.keys(overrides || {});
  if (!keys.length) return [];
  const nestedOverride = keys.some(k => k.includes('/module/'));
  const byBays = devIndex?.bays || {};
  const byCages = devIndex?.cages || {};
  const views = new Set([...Object.keys(byBays), ...Object.keys(byCages)]);
  // A slot on a part that is PLACED and is not itself a cage - a pole of a
  // barrier block, `psu1-input/lug-2`; an inlet of a multi-inlet panel - is
  // claimed by no bay and no cage of any view, so the rules above name
  // nothing and 3D never saw the swap (#814). Which view holds it cannot be
  // read off the index, so every view is named: seatFace is a no-op on a
  // face that has no such slot.
  const claimedBy = (k, view) =>
    (byBays[view] || []).some(b => b.id === k)
    || (byCages[view] || []).some(c => c.id === k || k.startsWith(c.id + '/') || underCarrier(k, c.id));
  const unclaimedSlot = keys.some(k => k.includes('/') && !k.includes('/module/')
                                      && ![...views].some(view => claimedBy(k, view)));
  if (unclaimedSlot) return [...views];
  const out = [];
  for (const view of views) {
    const bays = byBays[view] || [];
    const cages = byCages[view] || [];
    if (nestedOverride && bays.length) { out.push(view); continue; }
    if (bays.some(b => Object.prototype.hasOwnProperty.call(overrides, b.id))
        || cages.some(c => Object.prototype.hasOwnProperty.call(overrides, c.id)
                           || keys.some(k => k.startsWith(c.id + '/') || underCarrier(k, c.id))))
      out.push(view);
  }
  return out;
}

// ONE FACE, EVERY OVERRIDE: what viewer3d.js does to each fetched face text
// before the scene is cut from it, here so node can run it (viewer3d imports
// `three`). Bays first, every level (applyAllOverrides), and THEN the cages -
// the device's and those on the cards now seated (faceCages), read off the
// face after the bays settled, so a cage on a card this same map seats is the
// new card's and not the one that left. Handed only the device's cages, the
// pass seated no optic on any card: 2D showed the choice and 3D did not.
// Resolves to applyAllOverrides' `{applied, dropped}` plus
// applyOccupantOverrides' `refused` / `failed` (applied summed), and the
// `cages` it applied to, so a caller can say why one was refused.
//
// SLOTS ON AN OCCUPANT ARE SEATED BY THE FRONTIER TOO (P3 amended), for the
// reason applyAllOverrides gives for bays: `nt-a/module/qsfp-2-occupant/tx`
// exists only once the optic is seated, and a face the build populated
// already shows the BUILD's optic's tx. Applied in one pass with its host,
// the plug went into the optic about to be taken out. So a slot waits while
// a slot it is on (`<slot>-occupant/...`) is still to be applied, and the
// face is read again after each pass. `seen` ends the walk; `maxDepth` is
// the belt, as it is there.
//
// `turns` is seatTurn's `{set, seat}` (#829): every occupant this pass seats
// faces as the build would face it, and a key in `turns.set` alone re-seats
// what its slot holds at the new turn.
export async function applyFaceOverrides(rootEl, {bays = [], cages = [], turns = null}, overrides,
                                         loadSkin, compByRef, maxDepth = 4) {
  const {applied, dropped} = await applyAllOverrides(rootEl, bays, overrides, loadSkin, compByRef);
  const own = k => Object.prototype.hasOwnProperty.call(overrides || {}, k)
    || Object.prototype.hasOwnProperty.call(turns?.set || {}, k);
  const seen = new Set();
  const res = {applied: 0, refused: [], failed: []};
  const slotsNow = () => faceCages(rootEl, cages, compByRef);
  let all = slotsNow();
  for (let depth = 0; depth < maxDepth; depth++) {
    const todo = all.filter(c => !seen.has(c.id) && own(c.id));
    const frontier = todo.filter(c => !todo.some(o => o !== c && underCarrier(c.id, o.id)));
    if (!frontier.length) break;
    for (const c of frontier) seen.add(c.id);
    const r = await applyOccupantOverrides(rootEl, frontier, overrides, loadSkin, undefined, turns);
    res.applied += r.applied;
    res.refused.push(...r.refused);
    res.failed.push(...r.failed);
    all = slotsNow();
  }
  return {applied: applied + res.applied, dropped, refused: res.refused, failed: res.failed,
          cages: all};
}

// A FACE THAT IS NOT ON SCREEN, GIVEN THE SWAPS. The explorer's merged tree
// (3D) lists every face, and all but the mounted one are parsed straight from
// the build, which knows only the configuration. The mounted face is seated
// by the shell's `reseat()`; these were not, so the tree listed a bay the
// reader had filled as "open" on every face but the one the 2D view last
// showed. This is the whole pass one detached face needs, applied as the 3D
// scene applies it: `applyFaceOverrides` for its bays and cages, then
// `applyRearOverrides` for the rear holes that show a swapped front bay's
// back - a face may hold those and no bay at all. Resolves to the face pass's
// result with `rear`, the holes re-seated, and `applied` counting both.
//
// The rear pass's refused and failed keys join the face pass's (B3 Task
// 10c), once each: a key on a back the face pass read off the build's back
// and the rear pass re-seated on the swapped one is one key.
export async function seatFace(rootEl, {bays = [], cages = [], turns = null}, overrides, loadSkin, compByRef) {
  const face = await applyFaceOverrides(rootEl, {bays, cages, turns}, overrides, loadSkin, compByRef);
  const rear = await applyRearOverrides(rootEl, overrides, loadSkin, compByRef);
  const once = (a, b) => [...new Set([...a, ...b])];
  return {...face, applied: face.applied + rear.applied, rear,
          refused: once(face.refused, rear.refused), failed: once(face.failed, rear.failed)};
}

// EVERY FACE THE 3D SCENE IS CUT FROM, GIVEN THE SWAPS (B3 Task 10c) - the
// pass viewer3d.js runs over the device's fetched faces before relief reads
// any of them, here so node can run it (viewer3d imports `three`). Each face
// that viewsToRewrite names, and every face that holds a rear hole, goes
// through seatFace - the pass the merged tree's faces not on screen already
// take. The rear holes used to be walked by applyRearOverrides alone, which
// re-seats only the bays the map swaps, so a plug put on the back of a
// cassette nobody swapped (`bay-4/module/mtp`) never reached the rear face 3D
// was cut from.
//
// `faces` is {view: parsed root}, changed in place; `devIndex` the device's
// `{bays, cages, 'seat-turns'}` by view (configs.json). `turns` is the
// reader's {slot id: turn} (#829); each face seats with it and its own view's
// `seat-turns`, the default a lug takes where nobody chose. Resolves to
// {view: seatFace's result} for the faces it seated.
export async function seatViews(faces, devIndex, overrides, loadSkin, compByRef, turns = {}) {
  const named = new Set(viewsToRewrite(devIndex, overrides, turns));
  const out = {};
  if (!Object.keys(overrides || {}).length && !Object.keys(turns || {}).length) return out;
  for (const [view, root] of Object.entries(faces || {})) {
    if (!root) continue;
    if (!named.has(view) && !root.querySelector('[data-rear-of]')) continue;
    out[view] = await seatFace(root, {bays: devIndex?.bays?.[view] || [],
                                      cages: devIndex?.cages?.[view] || [],
                                      turns: {set: turns || {},
                                              seat: devIndex?.['seat-turns']?.[view] || {}}},
                               overrides, loadSkin, compByRef);
  }
  return out;
}

// THE FACES HELD BUT NOT MOUNTED, KEPT SEATED - the shell's bookkeeping for
// them, here so node can run it. `seat(face, view, map, loadSkin)` is the
// per-face pass (the shell's is `seatFace`).
//
// ONE QUEUE, IN ORDER. `load` and `swap` are jobs on one chain, so a swap
// made while faces are loading is seated into them once they are held, and
// two swaps of one key reach every face in the order they were made. A job
// that fails does not stop the ones behind it.
//
// EACH FACE REMEMBERS WHAT IT WAS SEATED WITH, and a later job skips an entry
// the face already holds: faces loaded with the state's whole delta, then
// handed the swap that was queued while they loaded, would take every module
// out and seat it again - refetching its skin and dropping whatever the
// reader had pulled inside it. A face the queue never seated (the one that
// was mounted, now held) has no record and takes every entry.
//
// `live()` is the caller saying the faces it meant are still the held ones -
// the same device and configuration as when the job was ASKED for, not when
// it ran - and it is read again after every await. Both jobs resolve to what
// they changed (faces stored, entries applied), so a caller can skip a
// redraw that would show nothing new.
//
// A job's skins are loaded once: every face that holds a swapped module asks
// for the same skin, and a module shown front and back asks twice per face.
//
// `stamp(key, value)` is what "the face already holds it" compares - the value
// itself unless the caller says more: the shell stamps a slot's turn on too
// (#829), so turning a lug re-seats it in every held face though its ref is
// the one they hold.
export function faceQueue({seat, loadSkin, stamp = (k, v) => v ?? null}) {
  let work = Promise.resolve();
  const run = job => {
    const r = work.then(job);
    work = r.catch(() => {});
    return r;
  };
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  const holds = new WeakMap();
  // A CARRIER RE-SEATED FORGETS WHAT WAS UNDER IT: the module that left
  // took its slots' occupants with it, so a face that held a plug in
  // `bay-1/module/lc01` does not hold one in the cassette that replaced it,
  // and the same swap asked again must be seated (pruneCarrier's rule).
  const note = (face, map) => {
    const h = holds.get(face) || {};
    for (const k of Object.keys(map))
      for (const held of Object.keys(h))
        if (underCarrier(held, k) && !own(map, held)) delete h[held];
    for (const [k, v] of Object.entries(map)) h[k] = stamp(k, v);
    holds.set(face, h);
  };
  const todo = (face, map) => {
    const h = holds.get(face);
    return Object.fromEntries(Object.entries(map)
      .filter(([k, v]) => !(h && own(h, k) && h[k] === stamp(k, v))));
  };
  const skins = () => {
    const memo = new Map();
    return ref => {
      if (!memo.has(ref)) memo.set(ref, Promise.resolve(loadSkin(ref)));
      return memo.get(ref);
    };
  };
  return {
    // fetch every view not yet held, in parallel, and seat each with the
    // delta as it stands once its text has arrived
    load(views, {has, fetch, delta, store, live}) {
      return run(async () => {
        const skin = skins();
        const stored = await Promise.all(views.map(async view => {
          if (!live() || has(view)) return 0;
          const face = await fetch(view);
          if (!face || !live()) return 0;
          const map = delta();
          await seat(face, view, map, skin);
          if (!live() || !store(view, face)) return 0;
          note(face, map);
          return 1;
        }));
        return stored.reduce((a, b) => a + b, 0);
      });
    },
    // one swap into every held face that does not already hold it
    swap(map, {held, live}) {
      return run(async () => {
        const skin = skins();
        let applied = 0;
        for (const [view, face] of held()) {
          if (!live()) break;
          const entries = todo(face, map);
          if (!Object.keys(entries).length) continue;
          applied += (await seat(face, view, entries, skin))?.applied || 0;
          if (!live()) break;
          note(face, entries);
        }
        return applied;
      });
    },
  };
}

// THE SWAP STATE AS A URL PARAMETER, so a swap survives a reload. A runtime
// swap changes no file on disk - it lives in the explorer's memory - and a
// page that forgets it on reload shows the reader the build again with nothing
// to say that their choice was dropped.
//
//   swap=<key>~<ref>,<key>~<ref>,<key>~
//
// `~` separates key from ref, `,` separates entries, and an EMPTY ref is an
// emptied bay or cage - the own-key rule applyOverrides states: `slot-0~` is
// "the card was taken out", which is not the same as `slot-0` never appearing.
// Bay ids, nested bay paths (`slot-1/module/ppm-2`) and cage ids are all
// data-paths in one namespace, so one map carries all three.
//
// Each key and ref is encodeURIComponent-ed, and `~` is escaped as well:
// encodeURIComponent leaves `~` alone (it is unreserved), and a key that
// contained one would otherwise split in the wrong place. The result is made
// only of unreserved characters, `%XX`, `,` and `~`, so it can sit in a query
// string as it is - the caller must not run it through URLSearchParams, which
// would decode it once on the way back and turn an escaped `,` into a real one.
//
// Keys are sorted by the rule index.html's `swapKey` uses (code-unit order),
// so the same state always writes the same URL.
const enc = s => encodeURIComponent(s).replace(/~/g, '%7E');

export function encodeSwaps(map) {
  if (!map || typeof map !== 'object') return '';
  return Object.keys(map).sort((a, b) => a < b ? -1 : a > b ? 1 : 0)
    .map(k => `${enc(k)}~${map[k] ? enc(String(map[k])) : ''}`).join(',');
}

// NEVER THROWS, and one bad entry does not take the rest with it: a `swap=`
// value is typed, pasted and truncated by people, and the worst it may do is
// be ignored. Unknown shapes - no `~`, two of them, an empty key, a malformed
// escape, a non-string - are dropped entry by entry. `__proto__` is dropped
// too, because assigning it to a plain object sets the prototype instead of a
// key.
export function decodeSwaps(s) {
  const out = {};
  if (typeof s !== 'string' || !s) return out;
  for (const part of s.split(',')) {
    const i = part.indexOf('~');
    if (i <= 0 || part.indexOf('~', i + 1) >= 0) continue;
    let k, v;
    try {
      k = decodeURIComponent(part.slice(0, i));
      v = decodeURIComponent(part.slice(i + 1));
    } catch (e) { continue; }
    if (!k || k === '__proto__') continue;
    out[k] = v || null;
  }
  return out;
}

// THE TURNS AS A URL PARAMETER (#829), BESIDE `swap=` AND NOT IN IT:
//
//   turn=<key>~<deg>,<key>~<deg>
//
// A third `~` piece in `swap=` would have been shorter, and every link
// written before it would have lost the lug: decodeSwaps drops an entry with
// two `~`, and an older kit reading a newer link would drop the swap the turn
// rode on. A parameter of its own costs an old kit nothing - it does not read
// it - and a link without one is the build's default turns. Escaped and sorted
// as encodeSwaps is, so one state is one string.
export function encodeTurns(map) {
  if (!map || typeof map !== 'object') return '';
  return Object.keys(map).sort((a, b) => a < b ? -1 : a > b ? 1 : 0)
    .filter(k => Number.isInteger(+map[k]) && map[k] !== null && map[k] !== '')
    .map(k => `${enc(k)}~${(((+map[k]) % 360) + 360) % 360}`).join(',');
}

// NEVER THROWS, for decodeSwaps' reason, and one bad entry does not take the
// rest with it. A value is a whole number of degrees and nothing else: no
// sign games, no fractions, no units. `__proto__` is dropped. Whether the
// slot exists and allows the turn is acceptTurns' question, not this one's.
export function decodeTurns(s) {
  const out = {};
  if (typeof s !== 'string' || !s) return out;
  for (const part of s.split(',').slice(0, 256)) {
    const i = part.indexOf('~');
    if (i <= 0 || part.indexOf('~', i + 1) >= 0) continue;
    let k;
    try { k = decodeURIComponent(part.slice(0, i)); } catch (e) { continue; }
    const v = part.slice(i + 1);
    if (!k || k === '__proto__' || !/^\d{1,3}$/.test(v)) continue;
    out[k] = +v % 360;
  }
  return out;
}

// WHICH ENTRIES OF A RELOADED TURN MAP ARE REAL (#829) - the gate acceptSwaps
// is for `swap=`, for the same reason: what passes is written back into the
// URL and handed to the 3D scene. A turn is taken only for a slot that exists
// (slotResolver, with the caller's own `bayRef`/`occRef`, so a slot on a
// module a link swaps in is found) and that PUBLISHES `turns` holding that
// angle. Returns `{accepted, ignored}`.
export function acceptTurns(map, opts = {}) {
  const accepted = {}, ignored = [];
  const R = slotResolver(opts);
  for (const [k, v] of Object.entries(map || {})) {
    let e = null;
    try { e = R.entryAt(k); } catch (err) { e = null; }
    if (e?.isCage && turnable(e) && e.turns.includes(+v)) accepted[k] = +v;
    else ignored.push(k);
  }
  return {accepted, ignored};
}

// THE TURNS A CONFIGURATION STATES (#829), as {slot path: turn} - the
// occupants it keys with a mapping that carries `turn:`, at the drawing's
// path as builtOccupants puts the refs. A key that states none is absent: its
// turn is the default the build computed (`seat-turns`), which is what the
// state falls back to as well.
export function builtTurns(cfg, cages, ctx = null) {
  const occ = cfg?.occupants;
  const out = {};
  if (!occ || typeof occ !== 'object') return out;
  const toPath = ctx ? keyPath(cfg, cages, ctx) : configBayPath;
  for (const [k, v] of Object.entries(occ)) {
    if (!v || typeof v !== 'object' || !Number.isInteger(v.turn)) continue;
    out[k.includes('/') ? toPath(k) : k] = ((v.turn % 360) + 360) % 360;
  }
  return out;
}

// WHICH TURNS IN THE STATE ARE THE READER'S - what differs from what the
// configuration states (builtTurns). That map is `turn=`, so an untouched
// page writes none.
export function turnOverrides({cfgTurns = {}, built = {}}) {
  const out = {};
  for (const [k, v] of Object.entries(cfgTurns || {}))
    if (v != null && (Object.prototype.hasOwnProperty.call(built || {}, k) ? built[k] : null) !== v)
      out[k] = v;
  return out;
}

// ONE QUERY PARAMETER, UNDECODED. The counterpart of the warning above: the
// swap string carries its own escaping, so it is read raw.
export function rawParam(search, name) {
  for (const part of String(search || '').replace(/^\?/, '').split('&')) {
    const i = part.indexOf('=');
    if ((i < 0 ? part : part.slice(0, i)) === name) return i < 0 ? '' : part.slice(i + 1);
  }
  return null;
}

// A QUERY STRING WITH SOME PARAMETERS SET, every other one kept as it was
// written. `vals` maps a name to a RAW value (already encoded), or to
// null/'' to remove it. Other parameters - `tex`, which relief.js reads off
// the same location - survive untouched and in their own order.
export function searchWith(search, vals) {
  const kept = String(search || '').replace(/^\?/, '').split('&')
    .filter(p => p && !Object.prototype.hasOwnProperty.call(vals, p.split('=')[0]));
  const set = Object.entries(vals).filter(([, v]) => v != null && v !== '')
    .map(([k, v]) => `${k}=${v}`);
  const all = [...set, ...kept];
  return all.length ? `?${all.join('&')}` : '';
}

// WHICH ENTRIES OF A RELOADED SWAP MAP ARE REAL - the gate between a `swap=`
// somebody wrote (or edited, or pasted from another device) and the state the
// explorer keeps. Whatever passes is written back into the URL AND sent to the
// 3D scene, and applyOverrides above does not check accepts: an entry the 2D
// face would refuse, taken in anyway, is seated in 3D and not in 2D, and it
// lives in the URL for good. So an entry is taken ONLY when it names a bay or
// cage that exists AND its ref is one that bay or cage accepts; an empty ref
// is always allowed for one that exists. Everything else is `ignored`.
//
// A NESTED BAY EXISTS BY VIRTUE OF WHAT ITS CARRIER HOLDS, so it is resolved
// the way nestedBays resolves one off a drawing - the carrier's component and
// its published `bays` - but from the STATE rather than the DOM, because the
// carrier may be on a face that is not on screen. And it is resolved LEVEL BY
// LEVEL, shallowest first - the frontier rule applyAllOverrides follows -
// because what the carrier holds is this same map's decision when the map
// names the carrier: `slot-1~a22,slot-1/module/ppm-1~x` is only valid once
// `slot-1~a22` has been. A carrier entry that is itself refused leaves the
// built carrier in charge.
//
//   bays, cages   the device's own, every view (flattened)
//   built(path)   what the configuration puts at `path`: a ref, null for
//                 built empty, or UNDEFINED for "no answer" - then the resolved
//                 bay's own `default` is what the build seated there. Undefined
//                 and null are different on purpose: an emptied bay is not one
//                 that falls back to its default.
//   compByRef     ref -> components.json entry (may throw on a malformed ref)
//
// A CAGE ON A SEATED CARD (#484) is resolved by the same walk, because it
// exists for the same reason a nested bay does: `front-6/module/xg0` is a cage
// only while what `front-6` holds - this map's decision, else the build's -
// is a component whose own `cages` (components.json) name `xg0`. It is looked
// for after the card's bays.
//
// A SLOT ON AN OCCUPANT (P3 amended) is resolved through what its host slot
// holds - this map's answer, else the build's, else what it ships (`holds`)
// - so `nt-a/module/qsfp-2-occupant/tx` is a slot only while the optic in
// `nt-a/module/qsfp-2` publishes `tx`. The host is decided first: the keys
// are sorted by `/module/` depth, then by `-occupant/` depth.
//
// Returns `{accepted, ignored, cages}`: `cages` is the accepted keys that are
// cages, device or card, so the caller files each where it belongs - a card
// cage's key looks like a nested bay's, and only this walk knows which it is.
export function acceptSwaps(map, {bays = [], cages = [], built = () => null,
                                  builtOcc = () => undefined, compByRef,
                                  placementRef = () => null}) {
  const accepted = {}, ignored = [], cageKeys = [];
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  // what a bay holds given what is decided so far: this map's answer, else
  // the build's (`built`), else - undefined, "no answer" - its own default
  const R = slotResolver({bays, cages, compByRef, placementRef,
    bayRef: (path, bay) => {
      if (own(accepted, path)) return accepted[path];
      const was = built(path);
      return was !== undefined ? was : bay.default ?? null;
    },
    // and what a slot holds, for a key on its occupant (P3 amended): the
    // same answer the exclusion below reads
    occRef: path => holds(path)});
  const depth = k => k.split('/module/').length;
  // every `-occupant` step, the chained tier's included (#611): a boot is
  // judged after the plug it goes on has been
  const chain = k => k.split(OCC).length;
  const keys = Object.keys(map && typeof map === 'object' ? map : {})
    .sort((a, b) => depth(a) - depth(b) || chain(a) - chain(b) || (a < b ? -1 : 1));
  const isCage = new Set();
  for (const key of keys) {
    const ref = map[key] || null;
    const target = R.entryAt(key);
    if (!target || (ref && !(target.accepts || []).includes(ref))) { ignored.push(key); continue; }
    accepted[key] = ref;
    if (target.isCage) isCage.add(key);
  }
  // THE EXCLUSION (L115), on the state this map leaves: a fill on one level
  // of a duplex adapter is not taken while the other level holds something -
  // this map's answer, else the configuration's (`builtOcc`), else what the
  // slot ships (`default`), or a fresh seat's when this map re-seated the
  // carrier. Judged against the map as accepted, before any is dropped, so
  // two fills that collide are both refused rather than the first winning.
  // a bay or a slot this map re-seated holds a fresh seat below it
  function reseated(id) { return Object.keys(accepted).some(k => underCarrier(id, k)); }
  function holds(id) {
    if (own(accepted, id)) return accepted[id];
    const was = reseated(id) ? undefined : builtOcc(id);
    return was !== undefined ? was : R.entryAt(id)?.default ?? null;
  }
  const clash = [];
  for (const key of Object.keys(accepted)) {
    if (!accepted[key] || !isCage.has(key)) continue;
    const e = R.entryAt(key);
    const cut = key.lastIndexOf('/');
    const up = cut > 0 ? R.entryAt(key.slice(0, cut)) : null;
    const bore = !!up?.isCage && (up.bores || []).includes(key.slice(cut + 1));
    if ((e.bores || []).some(b => holds(`${key}/${b}`)) || (bore && holds(key.slice(0, cut))))
      clash.push(key);
  }
  // A CARD WIDER THAN ONE SLOT (docs/pcie-two-slot-bays-design.md, R2), on
  // the same state and with the same both-refused rule: a two-slot card is
  // not taken while a bay it would cover holds something, and nothing is
  // taken into a bay a card covers. `why` says which, by key, and is left
  // out when nothing was refused this way.
  const why = {};
  const bayHolds = id => {
    if (own(accepted, id)) return accepted[id];
    const was = reseated(id) ? undefined : built(id);
    return was !== undefined ? was : R.entryAt(id)?.default ?? null;
  };
  const comp = ref => {
    if (!ref || !compByRef) return null;
    try { return compByRef(String(ref).split(':')[0]) || null; } catch (e) { return null; }
  };
  for (const key of Object.keys(accepted)) {
    if (!accepted[key] || isCage.has(key)) continue;
    const said = spanWhy(key, accepted[key], {holds: bayHolds, comp});
    if (said) why[key] = said;
  }
  for (const key of [...clash, ...Object.keys(why)]) { delete accepted[key]; isCage.delete(key); ignored.push(key); }
  return {accepted, ignored, cages: keys.filter(k => isCage.has(k)),
          ...(Object.keys(why).length ? {why} : {})};
}

// WHAT IS AT A PATH, WITHOUT A DRAWING - the one reading of "which bay or
// slot does this key name" for everything that has no face to look at: the
// reload's gate (acceptSwaps), the delta (swapOverrides), a configuration's
// keys (builtOccupants) and a fresh seat's defaults (pruneCarrier's
// caller). nestedSlots is the same answer read off a drawing, and the two are
// held to each other on real faces (test_nested_slots_js.py).
//
//   bays, cages     the device's own, every view, flattened
//   bayRef(p, bay)  the ref the bay at `p` holds, as the caller decides it
//   compByRef       ref -> components.json entry (may throw)
//   placementRef(p) the ref of the DEVICE placement at `p` - the one fact no
//                   index publishes (configs.json's cages carry no ref), so a
//                   caller reads it off a face; null when it cannot
//
// `entryAt(path)` walks it the way the drawing nests: a device bay or slot;
// a nested bay (`<carrier>/module/<id>` in the carrier's `bays`); a slot on
// whatever instance the parent path names - the module in a bay, a part a
// component composes (components.json `parts`), a device placement. The
// slot-on-a-slot rule is nestedSlots': only a bore of it. Slots come back
// `isCage` with their `key`; bays as they are. `refAt(path)` is the
// component drawn at a path: a bay's module, a part, a placement - or what a
// slot holds, at `<slot>-occupant` (P3 amended): `occRef(p, slot)` is the
// caller's answer for the slot at `p`, by default what it ships holding. So
// `nt-a/module/qsfp-2-occupant/tx` is the tx bore of whatever optic the
// caller says `nt-a/module/qsfp-2` holds.
export function slotResolver({bays = [], cages = [], bayRef = (p, b) => b.default ?? null,
                              compByRef, placementRef = () => null,
                              occRef = (p, s) => s.default ?? null}) {
  const comp = ref => {
    if (!ref || !compByRef) return null;
    try { return compByRef(String(ref).split(':')[0]) || null; } catch (e) { return null; }
  };
  const place = p => { try { return placementRef ? placementRef(p) || null : null; } catch (e) { return null; } };
  // what the slot a `<slot>-occupant` path names holds, or undefined when the
  // path names no slot's occupant
  const held = path => {
    if (!path.endsWith(OCC)) return undefined;
    const slotPath = path.slice(0, -OCC.length);
    const slot = entryAt(slotPath);
    return slot?.isCage ? occRef(slotPath, slot) || null : undefined;
  };
  function refAt(path) {
    if (path.endsWith('/module')) {
      const bayPath = path.slice(0, -'/module'.length);
      const bay = entryAt(bayPath);
      return bay && !bay.isCage ? bayRef(bayPath, bay) || null : null;
    }
    // the slot's answer first: placementRef reads the BUILT face, and at
    // `port-4-occupant` that is the build's optic, not the one swapped in
    const h = held(path);
    if (h !== undefined) return h;
    const cut = path.lastIndexOf('/');
    if (cut < 0) return place(path);
    const name = path.slice(cut + 1);
    return (comp(refAt(path.slice(0, cut)))?.parts || []).find(q => q.id === name)?.ref || null;
  }
  function entryAt(path) {
    if (!path || typeof path !== 'string') return null;
    const bay = bays.find(b => b.id === path);
    if (bay) return bay;
    const cage = cages.find(c => c.id === path);
    if (cage) return {...cage, key: slotKey(path), isCage: true};
    // THE CHAINED TIER (#611): `<slot>-occupant` is a slot when what the slot
    // holds - the caller's answer, `occRef` - presents something (components.
    // json `presents`): a boot on the plug in `port-1`, a plug in the optic in
    // `xg0`. nestedSlots reads the same slot off a drawing (chainedSlots);
    // without this the reload's gate ignored every such key, so a shared link
    // lost the boots it named.
    if (path.endsWith(OCC)) {
      const hostPath = path.slice(0, -OCC.length);
      const host = entryAt(hostPath);
      const p = host?.isCage ? comp(occRef(hostPath, host))?.presents : null;
      if (p) return {...p, id: path, key: slotKey(path), isCage: true, chained: true};
    }
    const cut = path.lastIndexOf('/');
    if (cut <= 0) return null;
    const parent = path.slice(0, cut), name = path.slice(cut + 1);
    if (name === 'module') return null;
    const c = comp(refAt(parent));
    if (!c) return null;
    const b = parent.endsWith('/module') ? c.bays?.[name] : null;
    if (b) return withSpan(b, path, c.bays);
    const slot = (Array.isArray(c.cages) ? c.cages : []).find(g => g.id === name);
    if (!slot) return backEntry(path, parent, name, c);
    const host = parent.endsWith('/module') ? null : entryAt(parent);
    // (a cage's own bores are its slots; so are the cages of a part seated in a cage that presents its own interface)
    if (host?.isCage && !host.chained && !(host.bores || []).includes(name)) return null;
    return {...slot, id: path, key: slotKey(path), isCage: true};
  }
  // A SLOT ON A MODULE'S BACK (B3 Task 10b): one step under the module in a
  // DEVICE bay, a slot of the module's `faces.rear` component that no front
  // part or bay of the module shares an id with - manifest.nested_key_host's
  // reading. The build also asks that the bay shows its back somewhere
  // (`rear:`), which configs.json does not publish; every bay in the library
  // that takes a module with a back does (test_nested_slots_js.py pins it).
  function backEntry(path, parent, name, c) {
    if (!parent.endsWith('/module') || !bays.some(b => `${b.id}/module` === parent)) return null;
    if ((c.parts || []).some(q => q.id === name) || c.bays?.[name]) return null;
    const slot = (comp(faceRef(c.faces?.rear))?.cages || []).find(g => g.id === name);
    return slot ? {...slot, id: path, key: slotKey(path), isCage: true, back: true} : null;
  }
  return {entryAt, refAt};
}

// WHAT A CONFIGURATION SEATS IN EACH CAGE, as {cage id: ref | null} - the ONE
// reading of `configs[].occupants` everything in the kit uses (shell.js's
// state and inspector, index.html's "is this a swap" test). The schema lets a
// value be a ref string OR a mapping `{ref, id, attrs, skin}`
// (spec/schemas/device.schema.json, render.py's expansion reads both), and it
// lets a key name an OCCUPANT rather than a cage - the chained form,
// `{port-4: plug, port-4-occupant: boot}`, seats a boot on the plug. Reading
// the map raw handed the inspector an object to compare with its option
// strings (a seated optic shown as "empty", and swapping back to it a
// permanent "swap"), and handed the swap test a boot on a key that is no
// cage - so an UNTOUCHED page wrote `swap=port-4-occupant~...` on load and
// warned about it on every reload.
//
// So: a value is reduced to its ref, and a key is kept only when it is a cage
// of this device (`cages`, every view, flattened), nested, or - since #611 -
// the CHAINED TIER at the build's default name: `port-4-occupant` is the slot
// nestedSlots publishes on the plug seated in `port-4` (chainedSlots), so the
// boot the build put there is this slot's built answer and an untouched page
// writes no swap for it. An occupant a configuration names with its own `id`
// is still dropped, with anything keyed on that id: its seat is not drawn at
// `<host>-occupant`, so no slot is published for what sits on it.
//
// A KEY ON A SEATED CARD (#484) is the manifest's module-less path,
// `front-6/xg0`, and is returned at the DRAWING's, `front-6/module/xg0` -
// configBayPath, the translation builtBays makes for a nested bay key - so the
// state, the swap test and the 3D map all meet the path nestedCages reads off
// the face. Read raw it matched no cage, the state held nothing for a cage the
// build had filled, and the inspector showed that optic as empty (#440's
// lesson, one level down). It is not checked against `cages`, which are the
// device's own: the build refuses a nested key that names no host
// (render.py's _seat_nested_occupants), so a shipped configuration's nested
// keys are real. Its chained tiers are dropped by the same rule, inside the
// card's namespace - `front-6/xg0-occupant`, or `front-6/<id>`.
//
// A SLOT AT ANY DEPTH (B3, P1) is keyed the same way, part ids after the
// bays - `bay-1/lc1/1` - and the drawing puts `module` only after a BAY:
// `bay-1/module/lc1/1`, not configBayPath's `bay-1/module/lc1/module/1`.
// Which steps are bays is the configuration's population's answer, so with
// `ctx` ({bays: the device's own, flattened; compByRef}) each key is walked
// through slotResolver, the bays at what this configuration seats in them.
// Without it a nested key is read by configBayPath, as it always was - right
// for the one level #484 keyed.
export function builtOccupants(cfg, cages, ctx = null) {
  const occ = cfg?.occupants;
  const out = {};
  if (!occ || typeof occ !== 'object') return out;
  const toPath = ctx ? keyPath(cfg, cages, ctx) : configBayPath;
  const cageIds = new Set((cages || []).map(c => c.id));
  const refOf = v => typeof v === 'string' ? v : (v && typeof v === 'object' ? v.ref : null);
  const occIds = new Set(Object.entries(occ).map(([k, v]) => {
    const cut = k.lastIndexOf('/');
    const local = (v && typeof v === 'object' && v.id) || `${k.slice(cut + 1)}-occupant`;
    return cut < 0 ? local : `${k.slice(0, cut)}/${local}`;
  }));
  // a chained key at the build's default name: `<host key>-occupant`, its host
  // a key of this map whose occupant carries no `id` of its own
  const chained = k => k.endsWith(OCC) && Object.prototype.hasOwnProperty.call(occ, k.slice(0, -OCC.length))
    && !(occ[k.slice(0, -OCC.length)] && typeof occ[k.slice(0, -OCC.length)] === 'object'
         && occ[k.slice(0, -OCC.length)].id);
  for (const [k, v] of Object.entries(occ)) {
    const nested = k.includes('/');
    if (occIds.has(k) && !chained(k)) continue;
    if (!(nested || cageIds.has(k) || chained(k))) continue;
    out[nested ? toPath(k) : k] = refOf(v) || null;
  }
  return out;
}

// A configuration's module-less key at the drawing's path: `module` after
// each step that is a bay, found by slotResolver with the bays at what `cfg`
// seats in them (builtBays, else each bay's default).
function keyPath(cfg, cages, {bays = [], compByRef, placementRef} = {}) {
  const cb = builtBays(cfg);
  const R = slotResolver({bays, cages, compByRef, placementRef,
    bayRef: (p, bay) => Object.prototype.hasOwnProperty.call(cb, p) ? cb[p] : bay.default ?? null});
  return key => {
    const segs = String(key).split('/');
    let path = segs[0];
    for (const seg of segs.slice(1)) {
      const at = R.entryAt(path);
      path = `${path}${at && !at.isCage ? '/module' : ''}/${seg}`;   // a bay holds a module
    }
    return path;
  };
}

// WHICH ENTRIES OF THE EXPLORER'S STATE ARE SWAPS - what differs from what the
// build seated. That map is what goes into `swap=` and to the 3D scene, so an
// entry here that the user never made is a URL written on an untouched page.
//   cfg            the configuration (`configs[]` entry) on screen
//   bays, cages    the device's own, every view, flattened
//   cfgBays        bay id / nested path -> ref|null, the state's
//   cfgOccupants   cage id -> ref|null, the state's (builtOccupants-shaped)
// A bay's built answer is the configuration's `bays` entry (read through
// builtBays, so a nested key meets the drawing's path) when it has one,
// else the bay's own `default`; a cage's is builtOccupants' - a cage the
// configuration does not name is built empty.
//
// A CAGE ON A CARD THE STATE HAS SWAPPED was never populated by the build: the
// card in that bay is a fresh seat of its component, whose cages hold nothing.
// So its built answer is empty, whatever the configuration put in the old
// card's cage of the same id - read the other way, the configured optic chosen
// on the new card was "no swap", 3D was handed the card alone and showed the
// cage empty. The bays are therefore decided first, and a cage key under a bay
// that differs is measured against nothing.
//
// A NESTED BAY FOLLOWS THE SAME RULE. Under a carrier the state has swapped,
// the bay's built answer is what a fresh seat of the NEW carrier holds there -
// its component's `default` - never the configuration's entry for the old
// carrier's bay of the same id: read that way, choosing the module the build
// had put there was "no swap", `swap=` recorded only the carrier and 3D showed
// the new carrier's default. On the build's own carrier a bay the
// configuration does not name is built at its component's default too. Both
// need `compByRef` (the component index); without it a nested bay's default
// reads as empty, which still gets the swapped-carrier case right for any
// module that is chosen.
//
// Bays are decided SHALLOWEST FIRST, whatever order the state map holds them
// in, so a carrier is in `out` before anything under it asks.
//
// A SLOT THAT SHIPS SOMETHING (B3, P5) is built holding its `default` when
// the configuration does not key it, and a fresh seat of its carrier holds
// that default too. So an occupant key's built answer is the configuration's
// entry (on the build's own carrier), else the slot's `default` - read by
// slotResolver with the bays at what the STATE seats, so a slot on a swapped
// cassette is measured against that cassette's cap. Emptying a shipped cap
// is then a swap (`lc1~`) and putting it back is none. `placementRef` is
// slotResolver's: a slot on a device placement (`xc01/1`) needs the
// placement's ref to find what it ships.
export function swapOverrides({cfg, bays = [], cages = [], cfgBays = {}, cfgOccupants = {},
                              compByRef = null, placementRef = () => null}) {
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o || {}, k);
  const cageIds = new Set(cages.map(c => c.id));
  const occ = builtOccupants(cfg, cages, compByRef ? {bays, compByRef, placementRef} : null);
  const cb = builtBays(cfg);
  const R = slotResolver({bays, cages, compByRef, placementRef,
    bayRef: (p, bay) => own(cfgBays, p) ? cfgBays[p] : own(cb, p) ? cb[p] : bay.default ?? null,
    occRef: p => own(cfgOccupants, p) ? cfgOccupants[p] : builtOcc(p)});
  const out = {};
  // under a bay or a slot this delta already names (underCarrier): a fresh
  // seat, which holds what it ships and nothing the configuration put there
  const swappedAbove = id => Object.keys(out).some(k => underCarrier(id, k));
  const defaultIn = (carrierRef, id) => nestedDefault(compByRef, carrierRef, id);
  const shipped = id => R.entryAt(id)?.default ?? null;
  const builtOcc = id => (!swappedAbove(id) && own(occ, id)) ? occ[id] ?? null : shipped(id);
  const built = id => {
    if (cageIds.has(id) || own(occ, id)) return builtOcc(id);
    const carrier = carrierOf(id);
    if (carrier != null && swappedAbove(id))
      return defaultIn(own(cfgBays, carrier) ? cfgBays[carrier] : built(carrier), id);
    if (own(cb, id)) return cb[id] || null;
    if (carrier != null) return defaultIn(built(carrier), id);
    return bays.find(b => b.id === id)?.default || null;
  };
  const depth = id => id.split('/module/').length;
  const bayEntries = Object.entries(cfgBays || {}).sort(([a], [b]) => depth(a) - depth(b));
  for (const [id, ref] of bayEntries)
    if ((ref || null) !== built(id)) out[id] = ref || null;
  // an occupant key is measured as a slot, whatever its path looks like - a
  // card's cage and a nested bay share a shape, and the state knows which.
  // A slot before the slots on what it holds (every `-occupant` step, the
  // chained tier's included - #611), so a plug in an optic the state swapped
  // is measured against the fresh optic, and a boot on a swapped plug against
  // the fresh plug, which holds none.
  const chain = id => id.split(OCC).length;
  const occEntries = Object.entries(cfgOccupants || {}).sort(([a], [b]) => chain(a) - chain(b));
  for (const [id, ref] of occEntries)
    if ((ref || null) !== builtOcc(id)) out[id] = ref || null;
  return out;
}

// The bay path a nested key sits in - `slot-1` for `slot-1/module/ppm-1` - or
// null for a device's own bay.
function carrierOf(id) {
  const cut = String(id).lastIndexOf('/module/');
  return cut < 0 ? null : String(id).slice(0, cut);
}

// The bay at `id` in a fresh seat of `carrierRef`: the component's own
// declaration (components.json `bays`), or null when there is no index, no
// such component (compByRef throws on a ref that is not ns/name@major) or no
// such bay.
function nestedBay(compByRef, carrierRef, id) {
  if (!compByRef || !carrierRef) return null;
  let comp = null;
  try { comp = compByRef(carrierRef); } catch (e) { comp = null; }
  return comp?.bays?.[String(id).slice(carrierOf(id).length + '/module/'.length)] || null;
}
const nestedDefault = (compByRef, carrierRef, id) =>
  nestedBay(compByRef, carrierRef, id)?.default || null;

// WHAT A FRESH SEAT OF `ref` IN `carrier` HOLDS IN THE CONFIGURATION'S NESTED
// BAYS under it - `pruneCarrier`'s `freshBays` when the ref going back in is
// the build's own. Keyed by the drawing's path (builtBays), each at the
// component's default, level by level: a bay two deep is read off whatever
// the fresh seat holds in the bay above it, and is left out when that holds
// nothing or has no such bay. Only the configuration's keys: a bay it does
// not name was built at its default already, so a fresh seat changes nothing.
export function freshBaysUnder(cfg, carrier, ref, compByRef) {
  const refAt = path => path === carrier ? ref
    : nestedDefault(compByRef, refAt(carrierOf(path)), path);
  const out = {};
  for (const k of Object.keys(builtBays(cfg)).filter(k => underCarrier(k, carrier))) {
    const bay = nestedBay(compByRef, refAt(carrierOf(k)), k);
    if (bay) out[k] = bay.default || null;
  }
  return out;
}

// AN OPTIC CANNOT OUTLIVE THE CARD IT SAT IN (#484 R5). Replacing or emptying
// what the bay `carrier` holds drops every entry keyed under it -
// `front-6/module/...`, card cages and nested bays alike - from the explorer's
// state slice: `cfgBays`, `cfgOccupants`, `touched`, and the `refused` /
// `failed` notes. Everything else reads that state (swapOverrides for `swap=`
// and the 3D override map, the inspector's select), so this is the one place
// the drop happens. The carrier's own key is the caller's to write.
//
// `builtUnder` is for the one case a drop is not enough: the card put back is
// the BUILD's own card. It is a fresh seat of the component, so it holds none
// of the optics the configuration put in it - but with the carrier back to
// its built ref no swap names the card, and 3D, handed nothing, would show the
// build's optics. So each entry of `builtUnder` (builtOccupants' reading of
// this configuration) under `carrier` that is not empty is recorded as
// emptied, which is what the face shows. The caller passes it only then.
// `freshBays` is the same case for the configuration's NESTED BAYS under the
// carrier (freshBaysUnder): a fresh seat holds each at its component's
// default, not at the module the build put there, so each is recorded at
// that default - or 3D, handed nothing, would keep the build's module while
// 2D shows the default.
//
// PURE: returns a new slice; the one it is handed is not changed.
// Is `key` under the bay `carrier` - `front-6/module/...` - or under what
// the slot `carrier` holds - `nt-a/module/qsfp-2-occupant/...` (P3 amended):
// the one reading pruneCarrier, seatClaims' retireUnder and faceQueue share.
// One rule serves both because neither suffix can follow the other kind: a
// bay holds a `module`, and a slot holds an `-occupant`.
export function underCarrier(key, carrier) {
  const k = String(key), c = String(carrier);
  if (k.startsWith(`${c}/module/`)) return true;
  // what the slot holds, and anything on or in it: `<slot>-occupant/...`, and
  // since #611 the chained tier itself - `<slot>-occupant` is the key a boot
  // on the plug in `<slot>` is seated at, and a boot on that `-occupant` again
  return k.startsWith(c) && /^(-occupant)+(\/|$)/.test(k.slice(c.length));
}
const OCC = '-occupant';

//
// `fresh(k)` is what a fresh seat holds at the slot `k` - its shipped
// `default` (B3, P5), which the caller reads (slotResolver). A slot the
// configuration keyed is recorded at that whenever the two differ: a plug the
// configuration seated where the cassette ships a cap is the cap again, and a
// cap it emptied is back. The default, `() => null`, is #484's rule - a card's
// cage ships nothing, so every non-empty entry is recorded emptied.
export function pruneCarrier(slice, carrier, builtUnder = {}, freshBays = {}, fresh = () => null) {
  const under = k => underCarrier(k, carrier);
  const keep = o => Object.fromEntries(Object.entries(o || {}).filter(([k]) => !under(k)));
  const out = {cfgBays: keep(slice?.cfgBays), cfgOccupants: keep(slice?.cfgOccupants),
               touched: new Set([...(slice?.touched || [])].filter(k => !under(k))),
               refused: keep(slice?.refused), failed: keep(slice?.failed)};
  for (const [k, ref] of Object.entries(builtUnder || {})) {
    if (!under(k)) continue;
    const now = fresh(k) ?? null;
    if ((ref || null) !== now) { out.cfgOccupants[k] = now; out.touched.add(k); }
  }
  for (const [k, ref] of Object.entries(freshBays || {}))
    if (under(k)) { out.cfgBays[k] = ref || null; out.touched.add(k); }
  return out;
}

// DOES `el` LIE OVER THE PART AT `path`? - the cover half of shell.js's
// `over()`, which decides what `reveal()` takes off when a part is selected.
// A cover declares what it hides with `data-for`: the bezel names its drives,
// the C40G's filter cover names all four PSU bays. But `data-for` is also how
// a SEATED OPTIC names its cage, and the two are opposite relations. An
// occupant sits IN what it is for; a cover sits OVER it. `mounts` and `fills`
// are the behaviours of a part that goes on or in front of an opening - the
// same reading the tree's pull control gives them - and `occupies` is the
// behaviour of what the opening holds. Read as a cover, the optic was pulled
// every time its port was selected, and a cage swap ends by selecting the port:
// the optic just chosen vanished and the "removed" chip counted it.
export function liesOver(el, path) {
  if (!el || !path) return false;
  const behaviour = el.getAttribute('data-behaviour');
  if (!behaviour || behaviour === 'occupies') return false;
  const cp = el.getAttribute('data-path');
  return !!cp && cp !== path
    && (el.getAttribute('data-for') || '').split(/\s+/).includes(path);
}

// WHAT A FACE LISTS, AND WHAT A CLICK ON IT NAMES. The tree is built from the
// drawing: every `data-path` is a row. A projection (render.py's `plan:` and
// `rear:`, applyRearOverrides above) carries `data-of` in its place, naming
// the seated part's path, so a part seen from two faces is still one part.
// That is right for the part itself, which the face holding it lists. It is
// wrong for what only the projection draws: a cassette's back is its MTP
// bulkheads, `bay-1/module/mtp1`, and no face draws those with a data-path -
// so they were on no row anywhere, and a click on one selected the rear cutout
// it is seen through. So a face lists every projected path it does not also
// draw as a part, and a click names the nearest part OR projected part.
export function faceEntries(root) {
  const drawn = new Set([...root.querySelectorAll('[data-path]')]
    .map(e => e.getAttribute('data-path')));
  const out = [];
  for (const e of root.querySelectorAll('[data-path],[data-of]')) {
    const dp = e.getAttribute('data-path');
    if (dp != null) out.push({path: dp, el: e});
    else if (!drawn.has(e.getAttribute('data-of')))
      out.push({path: e.getAttribute('data-of'), el: e, projected: true});
  }
  return out;
}
export function ownerPath(el) {
  for (let n = el; n && typeof n.getAttribute === 'function'; n = n.parentNode) {
    const p = n.getAttribute('data-path') ?? n.getAttribute('data-of');
    if (p != null) return p;
  }
  return null;
}

// THE FACE'S TREE: each row of faceEntries under the row it lists beneath, the
// nesting the Explorer shows (shell.js buildTree) and the `parent` render.py
// writes into every `<face>.elements.json` (#727). One rule, so it lives here
// where a node test can call it without a page, and the build's Python copy is
// held to it row for row by spec/tests/test_face_elements_parity.py - a change
// here that is not made there fails that test, which is the point.
//
// Returns the roots; each node is {path, el, kids, projected}, one per path,
// first element wins. `entries` defaults to faceEntries(root).
export function faceTree(root, entries = faceEntries(root)) {
  const byPath = new Map();
  for (const {path, el: e, projected} of entries) {
    if (!byPath.has(path)) byPath.set(path, {path, el: e, kids: [], projected});
  }
  const roots = [];
  for (const n of byPath.values()) {
    const cut = n.path.lastIndexOf('/');
    let parent = cut < 0 ? null : byPath.get(n.path.slice(0, cut));
    // A PROJECTION LISTS UNDER WHAT IT IS SEEN THROUGH. `bay-1/module` on the
    // rear face has no `bay-1` there to nest in; it is drawn inside the panel
    // cutout the bay names, and that cutout is where the reader looks for it.
    if (!parent && n.projected) {
      const home = byPath.get(ownerPath(n.el.parentNode));
      if (home && home !== n) parent = home;
    }
    // `for:` in the manifest - an LED belongs to its port, a button to its module.
    // Nest under the first target, so an indicator lists under the thing it
    // indicates rather than in a pile of 52 LEDs somewhere else in the tree.
    // A cross-view target is written device-absolute, `/rear/psu-0`, and is not
    // a path in this drawing - a front-view tree cannot nest a rear-view bay,
    // because the rear-view bay is not here. Nest under the first LOCAL target,
    // and leave the row where it naturally falls when there is none. The
    // binding is not dropped: shell.js xrefOf() puts the qualified target on the
    // row as text, so a front-panel PSU lamp reads "led-ps0 → rear/psu-0"
    // rather than sitting silently unexplained among the unbound lamps.
    // A HOLE THAT SOMETHING FILLS IS THAT THING'S APERTURE, NOT A PEER OF IT.
    // Panel cutouts get a namespaced path, `cutout:<id>`, which has no parent
    // component in it, so every one of them landed at the root. On the AGR420
    // that was 74 rows - `cutout:port-0` to `cutout:port-73` - each naming a
    // hole the port listed three rows above already accounts for.
    //
    // The manifest says which is which without being asked: a cutout is
    // declared, then a component is placed in it under THE SAME id. So a
    // cutout whose id is also a path is that node's aperture and nests under
    // it, exactly as a component's own `port-1/aperture/opening` already does.
    // A cutout nothing names is a feature in its own right and stays - which
    // is every cutout on every Cisco chassis, where `shelf-0`, `ft-0` and
    // `esd` are real openings with no module modelled behind them and this row
    // is the only place the tree admits they exist.
    if (!parent && n.path.startsWith('cutout:')) {
      const filled = byPath.get(n.path.slice(7));
      if (filled && filled !== n) parent = filled;
    }
    if (!parent && n.el.getAttribute('data-for')) {
      const local = n.el.getAttribute('data-for').split(' ').filter(t => t[0] !== '/');
      // A PART THAT NAMES SEVERAL OWNERS IS NOT A CHILD OF THE FIRST ONE.
      // The C40G's snap-on filter cover is `for` all four PSU bays, and taking
      // the first target buried a removable full-width panel inside PSU 1 -
      // so the owner looking for it in the list could not find it, and the
      // three other bays it covers said nothing about it.
      //
      // Only for PLACED COMPONENTS, which is what data-ref marks. A shared
      // legend is the opposite case and stays as it was: "0/1" printed between
      // two ports is a mark, it names both, and nesting it under the first of
      // an adjacent pair reads correctly. Lifting those out would have put 74
      // rows back at the top of the AGR420, which is the tree this already fixed.
      const single = local.length === 1 || !n.el.getAttribute('data-ref');
      const here = single ? local[0] : null;
      const owner = here && byPath.get(here);
      if (owner && owner !== n) parent = owner;
      // AN INDICATOR WITH ONLY CROSS-VIEW TARGETS STILL BELONGS TO SOMETHING.
      // Leaving it at the root made it a SIBLING of the chassis row, while the
      // lamps beside it on the same faceplate - the ones naming a local target
      // - nested INSIDE that row. One declared group then rendered as two
      // headings in two places, which is what "why are there two LED sections"
      // was seeing: DIAG and Location inside the chassis, Fan and the two PSU
      // lamps outside it, split by nothing more than where the thing each one
      // watches happens to live.
      //
      // The panel is the answer. A lamp pointing at `/rear/psu-1` is screwed to
      // THIS faceplate and reports on something behind it; the target being
      // elsewhere says what it watches, never where it is. So fall back to the
      // chassis - not to the root, which is not a place on the device.
      if (!parent) {
        const body = byPath.get('chassis');
        if (body && body !== n) parent = body;
      }
    }
    (parent ? parent.kids : roots).push(n);
  }
  return roots;
}
