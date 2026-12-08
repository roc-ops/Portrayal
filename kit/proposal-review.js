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
async function over(face, ctx, options) {
  const r = await ctx.drawn(options);
  const u = ctx.underlay;
  if (!r.faces?.[face]) return { undrawn: true };
  if (!u) return { picture: stagePicture({ face: r.faces[face] }), figure: 'none', note: `${UNCHECKED}: no source underlay was given.` };
  if (!u.status.measurable) {
    return { picture: stagePicture({ face: r.faces[face] }), figure: 'beside', beside: { href: u.href }, note: `${UNCHECKED}: ${u.status.why}` };
  }
  return { picture: stagePicture({ face: r.faces[face], underlay: { href: u.href, placement: u.status.placement } }), figure: 'under', note: null };
}

const SHOWS = {
  'panel-over-underlay': ctx => over('front', ctx, { without: ['silkscreen'] }),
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
 * `(files, options) => Promise<result>`), `underlay` is `{href, status}` or
 * nothing.
 */
export async function reviewContent({ review, files, render, underlay = null } = {}) {
  if (!review || !Array.isArray(review.shows)) throw new TypeError('reviewContent: give the open stage review, build.review()');
  const made = new Map();
  const drawn = options => {
    const key = JSON.stringify(options);
    if (!made.has(key)) made.set(key, render(files, options));
    return made.get(key);
  };
  const shows = [];
  for (const s of review.shows) {
    const draw = Object.hasOwn(SHOWS, s.id) ? SHOWS[s.id] : null;
    shows.push({ id: s.id, says: s.says, ...(draw ? await draw({ drawn, underlay }) : { undrawn: true }) });
  }
  return { stage: review.stage, passed: review.passed, failures: review.failures, attempts: review.attempts, shows };
}
