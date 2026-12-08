// A PART THE LIBRARY LACKS, BUILT IN A SIDE RUN (#1997, spec #1984). Used by
// proposal-stages.js; nothing else imports it.
//
// The parts check answers a part the library does not hold as a new vendor
// component or as a shared candidate (ADR 0003). Either is a drawn part in the
// vendor's namespace, and it is built inside the device's build through stages
// of its own: the body, which is its contract, and the face, which is its
// skin. This module holds one such part while it is built, the tools that
// build it, and the two files it becomes.
//
//   newPart({ref, group, for, marks, profile})   a part with nothing stated
//   partTools(helpers)                           the tools, by the name a stage
//                                                gives them: (draft, args, ask,
//                                                part) => result
//   partFiles(part)                              [{box, path, text}]: the
//                                                contract, and the skin once
//                                                the body states a size
//   partPaths(ref)                               where those two files sit
//   partSize(part)                               {size, opening?} as a host
//                                                answers for a library part,
//                                                so a built part is centred in
//                                                its opening the same way
//   partFigures(part), partShapes(part)          what a review lists
//
// THE SKIN IS WRITTEN FROM THE FIRST CALL. A contract names its skin, and the
// library's lint reads both, so the body stage already has a drawing: the bare
// plate at the part's size, with each element as a plain box under its id.
// The face stage draws over it. A shape with an element's id is that element's
// drawing, and one with the id `body` replaces the plate.
const PATH = /^([^/]+)\/([^@]+)@(\d+)$/;
const METAL = '#b9bdc2';
const DARK = '#17191c';
const INK = '#ffffff';

/** Where a part's contract and default skin sit in the library. */
export function partPaths(ref) {
  const [, ns, name, major] = PATH.exec(ref);
  const folder = `${ns}/${name}/v${major}`;
  return { folder, contract: `${folder}/contract.yaml`, skin: `${folder}/skins/default.svg` };
}

export const newPart = ({ ref, group, for: stands = null, marks = [], profile }) => ({
  ref, group, for: stands, marks, profile, body: null, elements: [], shapes: [], texts: [], plain: null,
});

const esc = v => String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const attrs = o => Object.entries(o).filter(([, v]) => v !== undefined && v !== null).map(([k, v]) => ` ${k}="${esc(v)}"`).join('');

function shapeNode(s) {
  const paint = { fill: s.fill, stroke: s.stroke, 'stroke-width': s.stroke ? s.width ?? 0.2 : undefined };
  if (s.shape === 'path') return `<path${attrs({ id: s.id, transform: `translate(${s.at[0]} ${s.at[1]})`, d: s.path, ...paint })}/>`;
  const [x, y] = s.at, [w, h] = s.size;
  if (s.shape === 'ellipse') return `<ellipse${attrs({ id: s.id, cx: x + w / 2, cy: y + h / 2, rx: w / 2, ry: h / 2, ...paint })}/>`;
  return `<rect${attrs({ id: s.id, x, y, width: w, height: h, rx: s.rx, ...paint })}/>`;
}

function textNode(t) {
  const [x, y] = t.at;
  return `<text${attrs({ id: t.id, x, y, 'font-size': t.size ?? 2, 'font-family': 'Helvetica, Arial, sans-serif',
    'text-anchor': t.anchor ?? 'middle', transform: t.rotate ? `rotate(${t.rotate} ${x} ${y})` : undefined, fill: t.color ?? INK })}>${esc(t.text)}</text>`;
}

/** The part's default skin as SVG text. */
export function skinSvg(part) {
  const { w, h } = part.body;
  const drawn = new Set(part.shapes.map(s => s.id));
  const lines = [`<svg xmlns="http://www.w3.org/2000/svg" width="${w}mm" height="${h}mm" viewBox="0 0 ${w} ${h}">`];
  if (!drawn.has('body')) lines.push(`  <rect${attrs({ id: 'body', x: 0, y: 0, width: w, height: h, fill: part.body.color ?? METAL })}/>`);
  // an element nothing draws yet is a plain box under its id, so the skin always holds it
  const bare = part.elements.filter(e => !drawn.has(e.id)).map(e => `  <rect${attrs({ id: e.id, x: e.at[0], y: e.at[1], width: e.size[0], height: e.size[1],
    fill: e.class === 'cutout' ? DARK : 'none', stroke: e.class === 'cutout' ? undefined : DARK, 'stroke-width': e.class === 'cutout' ? undefined : 0.2 })}/>`);
  lines.push(...bare, ...part.shapes.map(s => `  ${shapeNode(s)}`));
  if (part.texts.length) lines.push('  <g id="silkscreen">', ...part.texts.map(t => `    ${textNode(t)}`), '  </g>');
  lines.push('</svg>');
  return `${lines.join('\n')}\n`;
}

function contractYaml(part, { flow, q }) {
  const b = part.body;
  const [, , name] = PATH.exec(part.ref);
  const size = { w: b.w, h: b.h, ...(b.d !== undefined ? { d: b.d } : {}) };
  const lines = [
    'format: 1',
    `kind: ${b.kind}`,
    `name: ${name}`,
    'version: 1.0.0',
    `class: ${flow(b.class)}`,
    `profile: ${part.profile}`,
    ...(b.interface ? [`interface: ${flow(b.interface)}`] : []),
    `description: ${q(b.description)}`,
    `size: ${flow(size)}`,
    `size-confidence: ${flow(Object.fromEntries(Object.keys(size).map(k => [k, b.confidence])))}`,
    ...(b.attrs && Object.keys(b.attrs).length ? [`attrs: ${flow(b.attrs)}`] : []),
    'provenance:',
    `  size: ${q(`${b.confidence} - ${b.source}`)}`,
    ...(part.plain ? [`  face: ${q(`The face is a plain plate. ${part.plain}`)}`] : []),
    ...(part.elements.length ? ['elements:', ...part.elements.map(e => `  ${e.id}: ${flow({ at: e.at, size: e.size, ...(e.class ? { class: e.class } : {}) })}`)] : []),
    'skins: [default]',
  ];
  return `${lines.join('\n')}\n`;
}

/** The part as files: nothing until its body is stated, then both. */
export function partFiles(part, helpers) {
  if (!part.body) return [];
  const at = partPaths(part.ref);
  return [{ box: 'component', path: at.contract, text: contractYaml(part, helpers) }, { box: 'skin', path: at.skin, text: skinSvg(part) }];
}

/** What a host answers for a library part, for this one: its size, and the
 *  opening it draws when it has one, which is what is centred in a cutout. */
export function partSize(part) {
  if (!part.body) return null;
  const hole = part.elements.filter(e => e.class === 'cutout');
  return { ref: part.ref, size: { w: part.body.w, h: part.body.h }, ...(hole.length === 1 ? { opening: { at: [...hole[0].at], size: [...hole[0].size] } } : {}) };
}

/** The body, as a review lists it. */
export function partFigures(part) {
  const b = part.body;
  if (!b) return [{ name: 'Part', value: `${part.ref}: nothing is stated yet` }];
  return [
    { name: 'Part', value: `${part.ref}, a ${b.kind === 'module' ? 'module that seats in a bay' : 'component that is placed'}` },
    ...(part.for ? [{ name: 'Shared candidate', value: `in place of ${part.for}: ${part.marks.join(', ')}` }] : []),
    { name: 'Class', value: b.class },
    { name: 'Size', value: `${b.w} x ${b.h} mm${b.d !== undefined ? `, ${b.d} mm deep` : ''}` },
    { name: 'Source', value: `${b.source} (${b.confidence})` },
    ...(b.interface ? [{ name: 'Interface', value: b.interface }] : []),
    ...(part.elements.length ? part.elements.map(e => ({ name: `Element ${e.id}`,
      value: `${e.class ? `${e.class}, ` : ''}${e.size[0]} x ${e.size[1]} mm, at ${e.at[0]}, ${e.at[1]} mm` })) : [{ name: 'Elements', value: 'none named' }]),
  ];
}

/** The face, as a review lists it: each shape and text in drawing order. */
export function partShapes(part) {
  if (part.plain && !part.shapes.length && !part.texts.length) return [{ name: 'Face', value: `a plain plate: ${part.plain}` }];
  return [
    { name: 'Shapes and texts', value: String(part.shapes.length + part.texts.length) },
    ...part.shapes.map(s => ({ name: s.id, value: [s.shape === 'path' ? 'a path' : `${s.shape}, ${s.size[0]} x ${s.size[1]} mm`, `at ${s.at[0]}, ${s.at[1]} mm`,
      s.fill && s.fill !== 'none' ? `filled ${s.fill}` : null, s.stroke ? `outlined ${s.stroke}` : null].filter(Boolean).join(', ') })),
    ...part.texts.map(t => ({ name: t.id, value: `${JSON.stringify(t.text)}, ${t.size ?? 2} mm type, at ${t.at[0]}, ${t.at[1]} mm` })),
  ];
}

/** The tools of a side run's stages. `h` is the helpers of proposal-stages.js. */
export function partTools(h) {
  const { refuse, copy, mm, SEGMENT, put, noneOf, around, inkBox } = h;
  const badId = (what, id) => `${what} id is lower-case letters, digits and hyphens, got ${JSON.stringify(id)}`;
  const need = part => (part.body ? null : 'the part has no body yet. State its class and size with set_part_body first');
  // the box of a thing on the part, in the part's millimetres, where it has one
  const boxOf = x => (x.text !== undefined ? inkBox({ at: x.at, text: x.text, 'font-size': x.size ?? 2, anchor: x.anchor, rotate: x.rotate })
    : x.size ? { x: x.at[0], y: x.at[1], w: x.size[0], h: x.size[1] } : null);
  const boxed = list => { const boxes = list.map(boxOf).filter(Boolean); return boxes.length ? { box: around(boxes) } : {}; };
  const outside = (part, at, size) => (at[0] < 0 || at[1] < 0 || at[0] + size[0] > part.body.w || at[1] + size[1] > part.body.h
    ? `it reaches outside the part, which is ${part.body.w} x ${part.body.h} mm` : null);
  const drawing = part => [...part.shapes, ...part.texts];
  const tool = run => ({ part: true, run });

  return {
    set_part_body: tool((draft, a, ask, part) => {
      if (!SEGMENT.test(a.class)) return refuse(`\`class\` is one word in lower-case letters, digits and hyphens, got ${JSON.stringify(a.class)}`);
      if (a.interface !== undefined && !SEGMENT.test(a.interface)) return refuse(`\`interface\` is one word in lower-case letters, digits and hyphens, got ${JSON.stringify(a.interface)}`);
      const body = { class: a.class, kind: a.kind ?? 'component', w: a.w, h: a.h, ...(a.d !== undefined ? { d: a.d } : {}),
        description: a.description, source: a.source, confidence: a.confidence ?? 'datasheet',
        ...(a.interface ? { interface: a.interface } : {}), ...(a.attrs ? { attrs: copy(a.attrs) } : {}), ...(a.color ? { color: a.color } : {}) };
      const was = part.body;
      part.body = body;
      const lost = part.elements.find(e => outside(part, e.at, e.size));
      if (lost) { part.body = was; return refuse(`the element ${lost.id} would lie outside a part ${a.w} x ${a.h} mm. Move or remove it first`); }
      return { part: part.ref, body: copy(body), box: { x: 0, y: 0, w: a.w, h: a.h }, elements: part.elements.map(e => e.id) };
    }),
    set_part_element: tool((draft, a, ask, part) => {
      const wrong = need(part) ?? (SEGMENT.test(a.id) ? null : badId('an element\'s', a.id))
        ?? (a.id === 'body' || a.id === 'silkscreen' ? `\`${a.id}\` is the skin's own name for the plate or the printing. Give the element another id` : null)
        ?? (a.class !== undefined && !SEGMENT.test(a.class) ? `\`class\` is one word, got ${JSON.stringify(a.class)}` : null);
      if (wrong) return refuse(wrong);
      const el = { id: a.id, at: [mm(a.x), mm(a.y)], size: [a.w, a.h], ...(a.class ? { class: a.class } : {}) };
      const out = outside(part, el.at, el.size);
      if (out) return refuse(`the element ${a.id}: ${out}`);
      put(part.elements, el);
      return { element: copy(el), box: boxOf(el), elements: part.elements.map(e => e.id) };
    }),
    remove_part_elements: tool((draft, a, ask, part) => {
      const lost = noneOf(part.elements, a.ids, 'element', 'The elements are');
      if (lost) return refuse(lost);
      part.elements = part.elements.filter(e => !a.ids.includes(e.id));
      return { ids: [...a.ids], elements: part.elements.map(e => e.id) };
    }),

    draw_part_shape: tool((draft, a, ask, part) => {
      const wrong = need(part) ?? (SEGMENT.test(a.id) ? null : badId('a shape\'s', a.id))
        ?? (a.id === 'silkscreen' ? '`silkscreen` is the skin\'s own name for the printing. Give the shape another id' : null)
        ?? (/logo/.test(a.id) ? 'a maker\'s logo is not drawn. A product name in plain text is fine' : null)
        ?? (part.texts.some(t => t.id === a.id) ? `${a.id} is a text of this part. Give the shape another id` : null);
      if (wrong) return refuse(wrong);
      let shape;
      if (a.shape === 'path') {
        if (!a.path) return refuse('a path needs `path`, its SVG path data from the point `x`, `y`');
        if (a.w !== undefined || a.h !== undefined || a.rx !== undefined) return refuse('a path has no `w`, `h` or `rx`: its size is in its path data');
        shape = { id: a.id, shape: 'path', at: [mm(a.x), mm(a.y)], path: a.path, fill: a.fill ?? 'none' };
      } else {
        if (a.w === undefined || a.h === undefined) return refuse(`${a.shape === 'rect' ? 'a rectangle' : 'an ellipse'} needs \`w\` and \`h\`, the size of its box`);
        if (a.path !== undefined) return refuse('only a path has `path`');
        if (a.rx !== undefined && a.shape !== 'rect') return refuse('only a rectangle has `rx`');
        shape = { id: a.id, shape: a.shape, at: [mm(a.x), mm(a.y)], size: [a.w, a.h], ...(a.rx !== undefined ? { rx: a.rx } : {}), fill: a.fill ?? DARK };
        const out = outside(part, shape.at, shape.size);
        if (out) return refuse(`the shape ${a.id}: ${out}`);
      }
      if (a.stroke) Object.assign(shape, { stroke: a.stroke, ...(a.width !== undefined ? { width: a.width } : {}) });
      else if (a.width !== undefined) return refuse('`width` is the width of the outline, and this shape has no `stroke`');
      put(part.shapes, shape);
      part.plain = null;
      return { shape: copy(shape), ...boxed([shape]), count: drawing(part).length };
    }),
    print_part_text: tool((draft, a, ask, part) => {
      const wrong = need(part) ?? (SEGMENT.test(a.id) ? null : badId('a text\'s', a.id))
        ?? (part.shapes.some(s => s.id === a.id) || part.elements.some(e => e.id === a.id) || a.id === 'body' || a.id === 'silkscreen'
          ? `${a.id} is a shape or an element of this part. Give the text another id` : null);
      if (wrong) return refuse(wrong);
      const text = { id: a.id, at: [mm(a.x), mm(a.y)], text: a.text, ...(a.size !== undefined ? { size: a.size } : {}),
        ...(a.anchor ? { anchor: a.anchor } : {}), ...(a.rotate ? { rotate: a.rotate } : {}), ...(a.color ? { color: a.color } : {}) };
      put(part.texts, text);
      part.plain = null;
      return { text: copy(text), ...boxed([text]), count: drawing(part).length };
    }),
    move_part_drawing: tool((draft, a, ask, part) => {
      const lost = noneOf(drawing(part), a.ids, 'shape or text', 'The drawing holds');
      if (lost) return refuse(lost);
      const moved = drawing(part).filter(x => a.ids.includes(x.id));
      for (const x of moved) x.at = [mm(x.at[0] + (a.dx ?? 0)), mm(x.at[1] + (a.dy ?? 0))];
      return { ids: moved.map(x => x.id), ...boxed(moved), count: drawing(part).length };
    }),
    remove_part_drawing: tool((draft, a, ask, part) => {
      const lost = noneOf(drawing(part), a.ids, 'shape or text', 'The drawing holds');
      if (lost) return refuse(lost);
      part.shapes = part.shapes.filter(x => !a.ids.includes(x.id));
      part.texts = part.texts.filter(x => !a.ids.includes(x.id));
      return { ids: [...a.ids], count: drawing(part).length };
    }),
    plain_part_face: tool((draft, a, ask, part) => {
      const wrong = need(part);
      if (wrong) return refuse(wrong);
      const n = drawing(part).length;
      if (n) return refuse(`the face has ${n} thing${n > 1 ? 's' : ''} drawn on it: ${drawing(part).map(x => x.id).join(', ')}. Remove them with remove_part_drawing first, if the face is plain`);
      part.plain = a.reason;
      return { face: 'plain', reason: a.reason, count: 0 };
    }),
  };
}
