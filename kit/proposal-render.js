// renderProposal: a proposal drawn by the library's own renderer (#1949, spec
// #1946). Re-exported by `@portrayal/kit/proposal`; see the README there.
//
//   const r = await renderProposal(files, { config: 'base' });
//   const bare = await renderProposal(files, { without: ['silkscreen'] });
//   r.faces     {front: svg, rear: svg, ...}  the chosen configuration, banded
//   r.dist      {path: text}                  an overlay build, for the viewer
//   createViewer(el, { dist: proposalDist(r, '/dist/') }).load(r.device, r.config)
//
// THE DRAWING IS THE LIBRARY'S OWN, NEVER A PORT (ADR 0001): render.py, then
// devices_index.py and components_index.py, as `build.sh --overlay-library`
// runs them, in Pyodide (spec/tools/portrayal/proposal_render.py).
import { callTools } from './proposal.js';
import { renderOn } from './proposal-render-engine.js';
import { distResolver } from './dist.js';

/**
 * Draw a proposal. `options` are lintProposal's, plus `config`, the
 * configuration to draw (default: the device's default), and `without`, the
 * layers to leave out: `['silkscreen']` draws the punched panel with nothing
 * printed on it, as render.py's `--without silkscreen` does. A stage review
 * compares that bare panel with the figure (#1993, #1995).
 */
export async function renderProposal(files, options = {}) {
  const config = options.config ?? null;
  if (config !== null && typeof config !== 'string') throw new TypeError('renderProposal: config must be a configuration name');
  const without = options.without ?? [];
  if (!Array.isArray(without) || without.some(w => typeof w !== 'string')) throw new TypeError('renderProposal: without must be a list of layer names');
  return callTools('renderProposal', 'render', 'render', files, options, { config, without },
    engine => renderOn(engine, files, config, without));
}

const dataUrl = (path, text) =>
  `data:${path.endsWith('.svg') ? 'image/svg+xml' : 'application/json'};charset=utf-8,${encodeURIComponent(text)}`;

// an index the overlay build does not hold, as an empty one: a proposal with
// no parts of its own writes no components.json
const EMPTY = { 'components.json': '{"components":[]}', 'devices.json': '{"devices":[]}' };

/**
 * The `dist` for the kit's 3D viewer (and shell): `result.dist`, the
 * proposal's overlay build, read over `library`, the library's build (a base
 * URL, a path -> URL function, or what dist.js `packageDist` returns).
 *
 * A file the proposal built is served from the result as a `data:` URL; every
 * other path is the library's. The library-wide indexes are read as
 * `layeredDist` reads them (`layers`), so the proposal's own parts join
 * components.json. Synchronous, and nothing to free.
 */
export function proposalDist(result, library) {
  const own = result?.dist;
  if (!own || typeof own !== 'object') throw new TypeError('proposalDist: pass what renderProposal returned');
  const lib = distResolver(library, '../dist/');
  const mine = path => (path in own ? dataUrl(path, own[path])
    : path in EMPTY ? dataUrl(path, EMPTY[path]) : null);
  const distAt = path => (path in own ? dataUrl(path, own[path]) : lib(path));
  distAt.layers = [lib, path => mine(path) ?? lib(path)];
  distAt.names = ['the library', 'the proposal'];
  distAt.ready = Promise.resolve();
  return distAt;
}
