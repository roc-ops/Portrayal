// @portrayal/kit/proposal: a proposal checked against the library, with the
// library's own tools (#1948, spec #1946).
//
// A proposal is a file set, a list of `{box, path, text}`: the device box (a
// device.yaml), the layout box, and a contract box (with an optional skin box)
// per new vendor component. `path` is where the file would sit in the library,
// `vendor/model/device.yaml` or `devices/vendor/model/device.yaml`.
//
//   import { lintProposal } from '@portrayal/kit/proposal';
//   const r = await lintProposal(files, { bundleUrl: '/dist/proposal/' });
//   r.problems  [{box, path, line, severity, rule, meaning, hint, message}]
//   r.skipped   [{rule, reason}]   rules a proposal check does not run
//   r.library   {date, commit}     the library checked against
//   r.maturity  'modelled'         the level the device was linted at
//
// THE CHECK IS THE LIBRARY'S OWN LINT, NEVER A PORT OF IT (ADR 0001): lint.py
// with `--scoped` over the proposal as an overlay, in Pyodide in a background
// worker. `line` is null when a finding names nothing in its file that can be
// found, and `box` is null for a finding on no file of the set. Errors are not
// sorted before warnings here; that is the page's to choose.
//
// THE PRESENTER'S FALLBACK: `tools: { server: 'http://127.0.0.1:8770' }` sends
// the file set to a local server running the same tools on a checkout
// (spec/tools/portrayal/proposal_server.py) and returns the same shape. Never a
// public server: visitors' files are not sent anywhere.
//
// Options:
//   tools       'pyodide' (default) or { server: url }
//   bundleUrl   the build's `proposal/` folder (default `../dist/proposal/`)
//   pyodideUrl  pyodide.mjs (default the jsDelivr CDN in a browser, the
//               `pyodide` package under Node)
//   worker      false runs Pyodide on the calling thread; the default is a
//               worker in a browser and the calling thread under Node
import { createEngine } from './proposal-engine.js';
import { besidePage } from './proposal-load.js';

const IS_BROWSER = typeof window !== 'undefined' && typeof Worker !== 'undefined';
const BOXES = new Set(['device', 'layout', 'component', 'skin']);

function checkFiles(files, name = 'lintProposal') {
  if (!Array.isArray(files)) throw new TypeError(`${name}: files must be a list of {box, path, text}`);
  for (const f of files) {
    if (!f || !BOXES.has(f.box) || typeof f.path !== 'string' || !f.path || typeof f.text !== 'string') {
      throw new TypeError(`${name}: each file needs box (${[...BOXES].join(', ')}), path and text; got ${JSON.stringify(f && { box: f.box, path: f.path })}`);
    }
  }
}

function engineOptions(options) {
  const bundleUrl = options.bundleUrl || besidePage('../dist/proposal/') || undefined;
  return { bundleUrl, pyodideUrl: options.pyodideUrl };
}

// ---- in-process: Node, or a page that asks for no worker ---------------------
const ENGINES = new Map();

function localEngine(opts) {
  const key = JSON.stringify(opts);
  if (!ENGINES.has(key)) {
    const e = createEngine(opts);
    e.catch(() => ENGINES.delete(key));
    ENGINES.set(key, e);
  }
  return ENGINES.get(key);
}

// ---- in a worker: the browser's default --------------------------------------
const WORKERS = new Map();

function workerFor(opts) {
  const key = JSON.stringify(opts);
  if (!WORKERS.has(key)) {
    const w = new Worker(new URL('./proposal-worker.js', import.meta.url), { type: 'module' });
    const pending = new Map();
    let seq = 0;
    w.onmessage = ({ data }) => {
      const p = pending.get(data.id);
      if (!p) return;
      pending.delete(data.id);
      if (data.error) {
        const err = new Error(data.error);
        if (data.stack) err.stack = data.stack;
        p.reject(err);
      }
      else p.resolve(data.result);
    };
    w.onerror = e => {
      const where = e.filename ? ` (${e.filename}:${e.lineno})` : '';
      for (const p of pending.values()) p.reject(new Error(`${e.message || 'proposal worker failed'}${where}`));
      pending.clear();
      WORKERS.delete(key);
    };
    const call = (op, files, extra = {}) => new Promise((resolve, reject) => {
      const id = ++seq;
      pending.set(id, { resolve, reject });
      w.postMessage({ ...extra, id, op, files, engine: opts });
    });
    WORKERS.set(key, call);
  }
  return WORKERS.get(key);
}

const useWorker = options => options.worker ?? IS_BROWSER;

// ---- the local server: the presenter's fallback -------------------------------
async function viaServer(server, files, route = 'lint', name = 'lintProposal', extra = {}) {
  const r = await fetch(new URL(route, server.endsWith('/') ? server : `${server}/`), {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ ...extra, files }),
  });
  const body = await r.json().catch(() => null);
  if (!r.ok || !body || body.error) {
    throw new Error(`${name}: ${server}: ${body?.error || `HTTP ${r.status}`}`);
  }
  return body;
}

/**
 * Start the tools before the first check: Pyodide, the packages and the bundle
 * load while the visitor is away with prompt 1. Resolves with `{library}`.
 * A no-op for a server.
 */
export async function warmUp(options = {}) {
  const tools = options.tools ?? 'pyodide';
  if (typeof tools === 'object' && tools.server) return {};
  const opts = engineOptions(options);
  if (useWorker(options)) return workerFor(opts)('start');
  return { library: (await localEngine(opts)).library };
}

// One call, through whichever tools the options name: `op` is the engine's
// (and the worker's) operation, `route` the local server's. `extra` rides
// along to both (renderProposal's `config`), and `local(engine)` is the op on
// an engine on this thread when it is not the engine's own method.
// Exported as `callTools` for the kit's own modules (proposal-render.js); not
// part of the page's contract.
async function call(name, op, route, files, options, extra = {}, local = e => e[op](files)) {
  checkFiles(files, name);
  const tools = options.tools ?? 'pyodide';
  if (typeof tools === 'object' && tools.server) return viaServer(tools.server, files, route, name, extra);
  if (tools !== 'pyodide') throw new TypeError(`${name}: tools must be 'pyodide' or {server: url}, not ${JSON.stringify(tools)}`);
  const opts = engineOptions(options);
  try {
    if (useWorker(options)) return await workerFor(opts)(op, files, extra);
    return await local(await localEngine(opts));
  } catch (e) {
    throw asError(e, name);
  }
}
export { call as callTools };

/** Every failure as an Error with a message a page can show: Pyodide and a
 *  worker can reject with an object that is not one (an ErrorEvent, a
 *  failed load), which would print as "[object Object]". */
export function asError(e, name) {
  if (e instanceof Error) return e;
  const message = e?.message ?? e?.error?.message ?? e?.reason ?? (() => {
    try { return JSON.stringify(e, e && typeof e === 'object' ? Object.getOwnPropertyNames(e) : undefined); }
    catch { return String(e); }
  })();
  const err = new Error(`${name}: ${message}`);
  if (e?.stack) err.stack = `${err.stack}\ncaused by: ${e.stack}`;
  err.cause = e;
  return err;
}

/** Lint a proposal against the library at maturity `modelled`. A layout box
 *  is expanded first and linted as the device.yaml it becomes (#1950). */
export async function lintProposal(files, options = {}) {
  return call('lintProposal', 'lint', 'lint', files, options);
}

/** The device.yaml each layout box of a proposal becomes, by the library's
 *  own expansion (#1950): `{devices: [{box, path, layout, text, notes}],
 *  problems, library}`. */
export async function expandLayout(files, options = {}) {
  return call('expandLayout', 'expand', 'expand', files, options);
}

// THE PARTS CHECK (#1951) is plain JavaScript over the published components
// index, no Python; it lives in its own module. The parts list format and the
// parts answer shape are documented there.
export { partsCheck, checkParts, parsePartsList, loadPartsLibrary, indexLibrary, GROUPS, SHARED_NAMESPACES,
  MARK_SHARED_CANDIDATE, MARK_NEW_STANDARD } from './proposal-parts.js';

// renderProposal (#1949) lives in its own module; see proposal-render.js.
export { renderProposal, proposalDist } from './proposal-render.js';

// THE PROMPTS (#1952): prompt 1 is written by the build; prompt 2 is assembled
// from a parts answer, in plain JavaScript, in its own module.
export { promptTwo, loadPrompts } from './proposal-prompts.js';

// The box pairs a proposal's new vendor components need (#1953); see
// proposal-components.js.
export { componentBoxes } from './proposal-components.js';

// THE STAGED BUILD (#1986, spec #1984): a proposal built one build stage at a
// time, with a stage review after each; see proposal-stages.js.
export { createStagedBuild, replayRecord, loadStages, recordRefusal, RECORD_FORMAT,
  // facts a page and a checkout both take from here, so neither retypes them
  citedAt, knownDevice, agentRules } from './proposal-stages.js';

// THE SOURCE UNDERLAY (#1987, #1993): a figure scaled to millimetres, proved,
// and laid under the model; see proposal-underlay.js.
export { createUnderlay, callUnderlay, gridLines, CALLS, ORTHOGRAPHIC_PCT,
  underlayTree, underlayLayer, underlaySvg, markup, toDom } from './proposal-underlay.js';

// WHAT A STAGE REVIEW SHOWS (#1993): the model over the source underlay and the
// stage's figures, for the page and for a checkout's local review page; see
// proposal-review.js.
export { stagePicture, reviewContent } from './proposal-review.js';
