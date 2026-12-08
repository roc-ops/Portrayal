// WHAT A STAGE REVIEW SHOWS (#1993, spec #1984, ADR 0004). Re-exported from
// @portrayal/kit/proposal.
//
// A build stage ends in a stage review, and the stage's definition lists what
// the review puts in front of the person (`review.shows`). This module turns
// that list into things to look at, for the Add a device page and for the
// local review page a checkout writes. Both call it, so both show one picture.
//
//   await reviewContent({review, files, render, underlay})
//                                    what `build.review()` asks to be shown:
//                                    {stage, passed, failures, attempts, shows}
//                                    and `later` for a stage that was reopened:
//                                    [{stage, passed, failures}], the stages
//                                    after it, checked again, and `notices`
//                                    and `candidates` where the review has them
//                                    A review says which face it is of
//                                    (`review.face`), and a rear stage shows
//                                    the rear over its own figure (`hrefs.rear`)
//   stagePicture({face, underlay})   the model over the source underlay: one
//                                    <svg>, as text, in the model's millimetres
//
// Each entry of `shows` keeps the definition's `id` and `says` and gains what
// to draw. An id this module does not draw yet comes back `undrawn: true`, so a
// page says so and never shows an empty box as if it were a review.
//
// THE UNDERLAY IS UNDER THE MODEL ONLY WHEN IT MAY BE MEASURED. `underlay` is
// `{href, status}`: the figure and `underlay.status()`. A figure with no proved
// scale, or one the orthographic check says may only be counted on, is handed
// back to be shown BESIDE the model, with the reason, and the picture is marked
// "Not checked against a drawing".
//
// THE DRAWING IS THE LIBRARY'S OWN (ADR 0001). `face` is a face from
// `renderProposal`. Nothing here draws a device; it places the drawing over the
// figure.
import { SVG_NS, markup, underlayTree } from './proposal-underlay.js';
import { partFigures, partPaths, partShapes } from './proposal-part.js';

const round = v => Math.round((v + Number.EPSILON) * 1000) / 1000 || 0;

// A face as the renderer wrote it, made a nested <svg> that sits at its own
// viewBox in the model frame: a face's unit is a millimetre and its top-left
// is 0, 0, so its viewBox is where it lies.
function nested(face) {
  const m = /<svg\b[^>]*>/.exec(String(face));
  const vb = m && /\bviewBox="([^"]+)"/.exec(m[0]);
  const box = vb && vb[1].trim().split(/[\s,]+/).map(Number);
  if (!box || box.length !== 4 || !box.every(Number.isFinite)) throw new TypeError('stagePicture: the face is not an SVG with a viewBox');
  const [x, y, width, height] = box;
  const root = m[0]
    .replace(/\s(?:x|y|width|height)="[^"]*"/g, '')
    .replace(/\bviewBox=/, `x="${x}" y="${y}" width="${width}" height="${height}" viewBox=`);
  return { box: { x, y, width, height }, svg: root + face.slice(m.index + m[0].length).trimEnd() };
}

/**
 * The model over the source underlay, as SVG text. `face` is the face's SVG.
 * `underlay` is `{href, placement}`: the figure and `underlay.placement()`.
 * Left out, the picture is the model alone. `grid` is the underlay's grid step
 * in mm, or false. The picture's box holds the whole face and the whole figure.
 */
export function stagePicture({ face, underlay = null, grid = 10 } = {}) {
  const model = nested(face);
  const boxes = [model.box, ...(underlay ? [underlay.placement] : [])];
  const x0 = Math.min(...boxes.map(b => b.x)), y0 = Math.min(...boxes.map(b => b.y));
  const x1 = Math.max(...boxes.map(b => b.x + b.width)), y1 = Math.max(...boxes.map(b => b.y + b.height));
  return markup({
    tag: 'svg',
    attrs: { xmlns: SVG_NS, class: 'stage-picture', 'data-frame': 'mm', viewBox: `${round(x0)} ${round(y0)} ${round(x1 - x0)} ${round(y1 - y0)}` },
    kids: [
      ...(underlay ? [underlayTree({ href: underlay.href, placement: underlay.placement, grid })] : []),
      { tag: 'g', attrs: { class: 'stage-model' }, kids: [{ raw: model.svg }] },
    ],
  });
}

const UNCHECKED = 'Not checked against a drawing';

// ---- what each `shows` id draws -------------------------------------------------
// `ctx.drawn(options)` is the proposal drawn once per set of options;
// `ctx.underlay` is as given to reviewContent.
async function over(ctx, options) {
  const face = ctx.face;
  const r = await ctx.drawn(options);
  const u = ctx.underlay;
  if (!r.faces?.[face]) return { undrawn: true };
  if (!u) return { picture: stagePicture({ face: r.faces[face] }), figure: 'none', note: ctx.unchecked ?? `${UNCHECKED}: no source underlay was given.` };
  // a figure the sources stage has not settled for measuring is never under the model
  if (!u.status.measurable || (ctx.source && ctx.source.figure.use !== 'measure')) {
    return { picture: stagePicture({ face: r.faces[face] }), figure: 'beside', beside: { href: u.href },
      note: ctx.unchecked ?? `${UNCHECKED}: ${u.status.why ?? 'the figure is not aligned'}` };
  }
  return { picture: stagePicture({ face: r.faces[face], underlay: { href: u.href, placement: u.status.placement } }), figure: 'under', note: null };
}

// ---- the sources and facts stage -------------------------------------------------
const FACT_NAMES = { 'part-numbers': 'Part numbers', width: 'Width', height: 'Height', depth: 'Depth',
  'rack-units': 'Rack units', weight: 'Weight', power: 'Power', airflow: 'Airflow' };
const factName = id => FACT_NAMES[id] ?? id;
const cited = s => (s?.document ? `${s.document}, page ${s.page}${s.where ? `, ${s.where}` : ''}` : null);

function factsTable({ sources }) {
  if (!sources) return { undrawn: true };
  const d = sources.device;
  return {
    facts: [
      ...(d ? [
        { name: 'Manufacturer', value: d.manufacturer, source: cited(d.source) },
        { name: 'Model', value: d.model, source: cited(d.source) },
        { name: 'In the library as', value: `${d.vendor}/${d.name}`, source: null },
      ] : []),
      ...sources.facts.map(f => ({ name: factName(f.fact), value: f.value, source: cited(f) })),
    ],
    gaps: sources.gaps.map(g => ({ name: factName(g.fact), note: g.note })),
    stops: sources.stops.map(s => s.says),
    notices: (sources.notices ?? []).map(s => s.says),
  };
}

// The figure alone, in the model's millimetres, with the face it was checked
// against outlined where the model will be drawn.
function alignedPicture(href, status) {
  const at = status.placement;
  const o = status.orthographic;
  return markup({
    tag: 'svg',
    attrs: { xmlns: SVG_NS, class: 'stage-picture', 'data-frame': 'mm', viewBox: `${at.x} ${at.y} ${at.width} ${at.height}` },
    kids: [
      underlayTree({ href, placement: at }),
      ...(o ? [{ tag: 'rect', attrs: { class: 'face-outline', x: 0, y: 0, width: o.width, height: o.height }, kids: [] }] : []),
    ],
  });
}

function figureAlignment({ source: sources, href }) {
  if (!sources) return { undrawn: true };
  const f = sources.figure;
  if (!f) return { figure: 'none', note: sources.unchecked ?? `${UNCHECKED}: no figure is chosen.`, figures: [] };
  const where = { name: 'Figure', value: `${f.document}, page ${f.page}${f.figure ? `, ${f.figure}` : ''}` };
  if (f.use !== 'measure') {
    return {
      figure: 'beside', beside: { href }, note: sources.unchecked ?? `${UNCHECKED}: ${f.status.why ?? 'the figure is not aligned yet'}`,
      figures: [where, { name: 'Used for', value: f.use === 'count' ? 'counting and ordering ports only' : 'nothing yet' }],
    };
  }
  const p = f.status.proof;
  return {
    figure: 'under', picture: alignedPicture(href, f.status), note: null,
    figures: [
      where,
      { name: 'Scale', value: `${f.status.pxPerMm} pixels to the millimetre` },
      { name: 'Proved on', value: `a known ${p.mm} mm, which measures ${p.measured} mm` },
      { name: 'Used for', value: 'measuring' },
    ],
  };
}

// The device as the renderer read it: a file edited by hand shows what it says.
// It is read from a drawing this review already made, whichever that is.
const deviceOf = async ctx => {
  const r = await (ctx.any() ?? ctx.drawn({ without: ['silkscreen'] }));
  return JSON.parse(r.dist[`${r.device}.source.json`]);
};

// ---- the ears and the kits --------------------------------------------------------
const EAR_WIDE = 480;   // a face this wide has its ears in it (the library's ears.EAR_WIDE)

function positionWords(p) {
  return [
    `${p.name}${p.label ? ` (${p.label})` : ''}`,
    p.at !== undefined ? `${p.at} mm behind the faceplate` : null,
    p.racks ? `${p.racks.join(' and ')} racks only` : null,
    p.part ? `needs ${p.part.part} of ${p.part.kit}` : null,
    p.default ? 'the position it ships in' : null,
  ].filter(Boolean).join(', ');
}

async function earsAndKits(ctx) {
  const device = await deviceOf(ctx);
  const c = device.chassis || {};
  const mount = c.mount ?? 'rack';
  if (mount !== 'rack') return { figures: [{ name: 'Ears', value: `none: the device mounts as ${mount}, and only a rack device has ears and kits` }] };
  const ears = c.ears === 'behind' ? { behind: true } : c.ears || {};
  const made = ears.none ? 'none: the part is not bolted to the posts'
    : ears.behind ? 'folded back behind a body as wide as the rack'
      : c.width >= EAR_WIDE ? 'built into the face, which is drawn whole' : 'separate from the face, and not drawn on it';
  const note = device.provenance?.ears?.note;
  return { figures: [
    { name: 'Ears', value: made },
    ...(ears.h !== undefined ? [{ name: 'Span', value: `${ears.h} mm high, from ${ears.y ?? 0} mm above the bottom of the chassis` }] : []),
    ...(ears.color ? [{ name: 'Colour', value: ears.color }] : []),
    ...(ears.positions?.length ? ears.positions.map(p => ({ name: 'Position', value: positionWords(p) })) : [{ name: 'Positions', value: 'none named' }]),
    ...(c.kits?.length ? c.kits.map(k => ({ name: 'Kit', value: [k.ref, k.supply, k.variant].filter(Boolean).join(', ') })) : [{ name: 'Kits', value: 'none listed' }]),
    ...(note ? [{ name: 'Source', value: note }] : []),
  ] };
}

async function cutoutsCount(ctx) {
  const cuts = (await deviceOf(ctx)).views?.[ctx.face]?.panel?.cutouts ?? [];
  if (!cuts.length) return { figures: [{ name: 'Openings', value: 'none: the face has no opening in it' }] };
  return { figures: [
    { name: 'Openings', value: String(cuts.length) },
    ...cuts.map(c => ({ name: c.id, value: `${c.shape ?? 'rect'}, ${c.size[0]} x ${c.size[1]} mm, at ${c.at[0]}, ${c.at[1]} mm` })),
  ] };
}

// ---- the silkscreen and the components ---------------------------------------------
const listed = v => (Array.isArray(v) ? v : [v]).map(o => (o === 'chassis' ? 'the whole unit' : o)).join(' and ');
const at = p => `at ${p.at[0]}, ${p.at[1]} mm`;
const turned = p => (p.rotate ? `turned ${p.rotate} degrees` : null);

async function legendsList(ctx) {
  const marks = (await deviceOf(ctx)).views?.[ctx.face]?.silkscreen ?? [];
  if (!marks.length) return { figures: [{ name: 'Legends and marks', value: 'none: nothing is printed on the face' }] };
  return { figures: [
    { name: 'Legends and marks', value: String(marks.length) },
    ...marks.map(m => ({ name: m.id ?? m.text ?? 'mark', value: [
      m.text !== undefined ? JSON.stringify(String(m.text)) : 'a line or symbol',
      m['font-size'] !== undefined ? `${m['font-size']} mm type` : null, turned(m), at(m),
      m.for !== undefined ? `for ${listed(m.for)}` : 'for nothing it names',
    ].filter(Boolean).join(', ') })),
  ] };
}

async function componentsList(ctx) {
  const device = await deviceOf(ctx);
  const groups = device.groups ?? {};
  const parts = device.views?.[ctx.face]?.components?.placements ?? [];
  const bays = device.views?.[ctx.face]?.components?.bays ?? [];
  const numbered = p => (p.group ? `${groups[p.group]?.term ?? 'number'} ${p['rel-pos'] ?? '(no number)'} of ${p.group}` : 'in no group');
  return { figures: [
    { name: 'Parts', value: parts.length ? String(parts.length) : 'none: nothing is placed on the face' },
    ...(bays.length ? [{ name: 'Bays', value: String(bays.length) }] : []),
    ...Object.entries(groups).map(([id, g]) => ({ name: `Group ${id}`, value: `${g.term}, ${g.role}, numbered from ${g['index-origin'] ?? 1}` })),
    ...parts.map(p => ({ name: p.id, value: [p.ref, numbered(p), turned(p), p.at ? at(p) : null].filter(Boolean).join(', ') })),
    // a bay is a slot with a module in it: its size, and the module the device ships with
    ...bays.map(b => ({ name: b.id, value: [`a bay ${b.size?.w} x ${b.size?.h} mm`, numbered(b),
      b.default ? `with ${b.default} in it` : `empty, takes ${(b.accepts ?? []).join(' or ') || 'nothing it names'}`, b.at ? at(b) : null].filter(Boolean).join(', ') })),
    // a shared candidate is listed with its marks: they are the parts check's, and travel with it
    ...(ctx.review.candidates ?? []).map(c => ({ name: 'Shared candidate',
      value: `${c.ref}, in place of ${c.for}: ${c.marks.join(', ')}${c.built ? '' : '; it is not built yet'}` })),
  ] };
}

// ---- a part the library lacks, built in a side run (#1997) --------------------------
// The part is shown alone, in its own millimetres: its skin as the proposal
// holds it, whether the tools wrote it or a hand did. It is seen over the
// source underlay once it is placed, at the review of the stage that places it.
function partPicture(ctx) {
  const ref = ctx.review.part;
  const skin = ref && ctx.files.find(f => f.path.replace(/^components\//, '') === partPaths(ref).skin);
  if (!skin) return { undrawn: true };
  const model = nested(skin.text);
  const { x, y, width, height } = model.box;
  return { figure: 'none', note: null, picture: markup({
    tag: 'svg',
    attrs: { xmlns: SVG_NS, class: 'stage-picture part-picture', 'data-frame': 'mm', viewBox: `${round(x)} ${round(y)} ${round(width)} ${round(height)}` },
    kids: [{ tag: 'g', attrs: { class: 'stage-model' }, kids: [{ raw: model.svg }] }],
  }) };
}
// What the tools hold of the part. A part whose files were written by hand is
// read in the files themselves: the kit reads no YAML.
const byHand = ctx => [{ name: 'Part', value: `${ctx.review.part}: its files were written by hand, and are read in the files` }];
const partListed = list => ctx => ({ figures: ctx.part?.body ? list(ctx.part) : byHand(ctx) });

// ---- the other four faces, and the audit (#1996) -----------------------------------
const SIDES = ['top', 'bottom', 'left', 'right'];
const titled = s => `${s[0].toUpperCase()}${s.slice(1)}`;

async function facesList(ctx) {
  const device = await deviceOf(ctx);
  return { figures: SIDES.map(f => {
    const v = device.views?.[f];
    const gap = (device.gaps ?? []).find(g => g.what === `${f}-face`);
    const value = v ? `${v.size?.w} x ${v.size?.h} mm. ${v.empty ?? 'It has detail drawn on it.'}`
      : gap ? `left out (${gap.reason}): ${gap.note} Wanted: ${gap.wanted}` : 'not stated yet';
    return { name: titled(f), value };
  }) };
}

// Every port by name, beside the document and page that shows it.
function portsByName({ review }) {
  if (!Array.isArray(review.ports)) return { undrawn: true };
  return { ports: review.ports.map(p => ({ face: p.face, id: p.id, name: p.name, part: p.ref, source: cited(p.source) })) };
}

// The figure alone, cut to the box the model's drawing has, so the two can be
// looked at side by side over the same millimetres.
function matched(face, href, placement) {
  const { box } = nested(face);
  return markup({
    tag: 'svg',
    attrs: { xmlns: SVG_NS, class: 'stage-picture', 'data-frame': 'mm', viewBox: `${round(box.x)} ${round(box.y)} ${round(box.width)} ${round(box.height)}` },
    kids: [underlayTree({ href, placement, grid: false })],
  });
}

// EACH BUILT FACE BESIDE ITS SOURCE AT MATCHED SCALE. `model` and `source` are
// two pictures over the same millimetres. A face whose figure may not be
// measured has its figure handed back as it is (`beside`), with the reason.
async function facesBesideSources(ctx) {
  const r = await ctx.drawn({});
  const faces = [];
  for (const face of ['front', 'rear']) {
    if (!r.faces?.[face]) continue;
    const model = stagePicture({ face: r.faces[face] });
    const s = ctx.sourceOf(face);
    const href = ctx.hrefOf(face);
    if (!s?.figure) faces.push({ face, model, figure: 'none', note: s?.unchecked ?? `${UNCHECKED}: no figure is chosen.` });
    else if (s.figure.use !== 'measure') faces.push({ face, model, figure: 'beside', beside: { href }, note: s.unchecked ?? `${UNCHECKED}: ${s.figure.status.why ?? 'the figure is not aligned'}` });
    else faces.push({ face, model, figure: 'matched', source: matched(r.faces[face], href, s.figure.status.placement), note: null });
  }
  return { faces };
}

// The device for the 3D viewer: `three` is the drawing's {device, config, dist},
// which `proposalDist` and the kit's viewer take as they stand.
async function device3d(ctx) {
  const r = await ctx.drawn({});
  const missing = r.missing ?? [];
  return { three: { device: r.device, config: r.config ?? null, dist: r.dist }, missing,
    note: missing.length ? `The 3D object needs all six faces, and this proposal has no ${missing.join(', ')} face.` : null };
}

function proposalState({ review }) {
  const f = review.finished;
  if (!f) return { undrawn: true };
  const unchecked = Object.fromEntries((f.unchecked ?? []).map(u => [u.face, u.says]));
  return { figures: [
    { name: 'Finished as', value: f.maturity ? `${f.maturity}: ${f.clean ? 'a clean proposal' : 'not a clean proposal'}` : 'not said yet' },
    { name: 'Missing', value: f.missing?.length ? f.missing.join(' ') : 'nothing' },
    ...Object.entries(f.faces ?? {}).map(([face, state]) => ({ name: titled(face), value: `${state.replace('-', ' ')}${unchecked[face] ? `. ${unchecked[face]}` : ''}` })),
  ] };
}

const SHOWS = {
  'part-outline': partPicture,
  'part-figures': partListed(partFigures),
  'part-drawing': partPicture,
  'part-shapes': partListed(partShapes),
  'faces-list': facesList,
  'ports-by-name': portsByName,
  'faces-beside-sources': facesBesideSources,
  'device-3d': device3d,
  'proposal-state': proposalState,
  'legends-over-underlay': ctx => over(ctx, {}),
  'legends-list': legendsList,
  'components-over-underlay': ctx => over(ctx, {}),
  'components-list': componentsList,
  'cutouts-over-underlay': ctx => over(ctx, { without: ['silkscreen'] }),
  'cutouts-count': cutoutsCount,
  'ears-and-kits': earsAndKits,
  'ears-face': ctx => over(ctx, { without: ['silkscreen'] }),
  'facts-table': factsTable,
  'figure-alignment': figureAlignment,
  'panel-over-underlay': ctx => over(ctx, { without: ['silkscreen'] }),
  async 'panel-figures'(ctx) {
    const r = await ctx.drawn({ without: ['silkscreen'] });
    const device = JSON.parse(r.dist[`${r.device}.source.json`]);
    const c = device.chassis || {};
    const from = device.provenance?.chassis || {};
    const mm = v => (v === undefined ? 'not stated' : `${v} mm`);
    return { figures: [
      { name: 'Width', value: mm(c.width) }, { name: 'Height', value: mm(c.height) }, { name: 'Depth', value: mm(c.depth) },
      { name: 'Rack units', value: c.ru === undefined ? 'not stated' : String(c.ru) },
      { name: 'Mount', value: c.mount ?? 'rack' },
      { name: 'Source', value: from.note ? `${from.note}${from.confidence ? ` (${from.confidence})` : ''}` : 'not stated' },
    ] };
  },
};

/**
 * What an open stage review shows. `review` is `build.review()`, `files` is
 * `build.files()`, `render` is `renderProposal` (or a checkout's own:
 * `(files, options) => Promise<result>`). `sources` is `build.sources()`: the
 * device, the facts and the figure the sources stage holds. `href` is that
 * figure as the page or the command can show it, a URL of the rendered page.
 * `hrefs` is the same for each built face that has a figure, `{front, rear}`.
 * `part` is `build.part(review.part)` for a review of a side run's stage: the
 * part as its tools hold it.
 * With no `sources`, `underlay` gives a figure directly, as `{href, status}`.
 */
export async function reviewContent({ review, files, render, sources = null, href = null, hrefs = null, underlay = null, part = null } = {}) {
  if (!review || !Array.isArray(review.shows)) throw new TypeError('reviewContent: give the open stage review, build.review()');
  const made = new Map();
  const drawn = options => {
    const key = JSON.stringify(options);
    if (!made.has(key)) made.set(key, render(files, options));
    return made.get(key);
  };
  // THE FACE THE REVIEW IS OF (#1996). A rear stage shows the rear face over
  // the rear's own figure; every other stage shows the front. A stage about
  // the whole device (`face: 'all'`) reads each face's source itself.
  const face = review.face === 'rear' ? 'rear' : 'front';
  const sourceOf = f => sources?.faces?.[f] ?? (f === 'front' ? sources : null);
  const hrefOf = f => hrefs?.[f] ?? (f === 'front' ? href : null);
  const source = sourceOf(face);
  if (!underlay && source?.figure) underlay = { href: hrefOf(face), status: source.figure.status };
  const ctx = { drawn, any: () => made.values().next().value ?? null, review, files, part, underlay, sources, source, sourceOf, hrefOf, face,
    href: hrefOf(face), unchecked: source?.unchecked ?? null };
  const shows = [];
  for (const s of review.shows) {
    const draw = Object.hasOwn(SHOWS, s.id) ? SHOWS[s.id] : null;
    shows.push({ id: s.id, says: s.says, ...(draw ? await draw(ctx) : { undrawn: true }) });
  }
  return { stage: review.stage, ...(review.face ? { face: review.face } : {}), passed: review.passed, failures: review.failures, attempts: review.attempts, shows,
    // a review of a side run's stage: the part it is of
    ...(review.part ? { part: review.part, run: review.run } : {}),
    // a reopened stage: what the approved stages after it answered when checked again
    ...(review.later ? { later: review.later } : {}),
    // what the person is told at this review, and the shared candidates the proposal brings
    ...(review.notices ? { notices: review.notices } : {}),
    ...(review.candidates ? { candidates: review.candidates } : {}) };
}
