// The Python behind `@portrayal/kit/proposal`, in Pyodide (#1948, ADR 0001).
//
// One engine is one Python: Pyodide started once, PyYAML and jsonschema
// loaded, and the build's browser bundle (library/dist/proposal/tools.zip:
// the library's own tools and schemas) unpacked. Every check after the first
// reuses it. In a browser it runs inside proposal-worker.js, so the page stays
// responsive; under Node it runs in the caller's process.
//
// THE LIBRARY IS SPARSE. The bundle holds no components. Before each lint the
// engine asks Python which components the proposal reaches that are not on
// disk (`proposal.unresolved`), fetches each one's file from the bundle, and
// asks again until nothing new is missing. A ref the library does not have
// answers 404, stays missing, and lint reports it as L5, as a checkout would.
//
// Nothing here interprets lint. `proposal.py` runs `lint.py --scoped` and
// tags its findings; this file only moves files and JSON.

export const PYODIDE_VERSION = '0.28.3';
export const PYODIDE_CDN = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/pyodide.mjs`;

const LIB = '/bundle/library';
const IS_NODE = typeof process !== 'undefined' && !!process.versions?.node
  && typeof window === 'undefined' && typeof WorkerGlobalScope === 'undefined';

const slash = u => (u.endsWith('/') ? u : `${u}/`);

/** The bytes at `url`, or null for one that is not there. `file:` URLs are
 *  read from disk under Node, whose fetch does not take them. */
async function read(url) {
  if (IS_NODE && url.startsWith('file:')) {
    const { readFile } = await import('node:fs/promises');
    try {
      return new Uint8Array(await readFile(new URL(url)));
    } catch (e) {
      if (e.code === 'ENOENT') return null;
      throw e;
    }
  }
  const r = await fetch(url);
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return new Uint8Array(await r.arrayBuffer());
}

const text = bytes => new TextDecoder().decode(bytes);

/** The bundle's folder for a component ref, `ns/name@major` -> `ns/name/vN`. */
function refFolder(ref) {
  const m = /^([a-z0-9-]+)\/([a-z0-9-]+)@(\d+)$/.exec(ref);
  return m ? `${m[1]}/${m[2]}/v${m[3]}` : null;
}

/** The refs of a set's component and skin boxes, read off their paths. */
function boxRefs(files) {
  const refs = new Set();
  for (const f of files) {
    if (f.box !== 'component' && f.box !== 'skin') continue;
    const m = /^(?:components\/)?([a-z0-9-]+)\/([a-z0-9-]+)\/v(\d+)\//.exec(String(f.path).replace(/^\/+/, ''));
    if (m) refs.add(`${m[1]}/${m[2]}@${m[3]}`);
  }
  return [...refs];
}

async function loadPython(pyodideUrl) {
  const url = pyodideUrl || (IS_NODE ? 'pyodide' : PYODIDE_CDN);
  const { loadPyodide } = await import(url);
  // the packages and the wasm are found beside pyodide.mjs; a file: URL is
  // given to Node's Pyodide as a path
  let indexURL;
  if (url.endsWith('pyodide.mjs')) {
    indexURL = url.slice(0, url.lastIndexOf('/') + 1);
    if (IS_NODE && indexURL.startsWith('file:')) {
      const { fileURLToPath } = await import('node:url');
      indexURL = slash(fileURLToPath(indexURL));
    }
  }
  return loadPyodide(indexURL ? { indexURL } : {});
}

/**
 * Start a Python for proposals. `bundleUrl` is the build's `proposal/` folder.
 * Resolves once Python is up and the tools import, so a page can start it
 * when it opens and have the first check pay only for lint.
 */
export async function createEngine({ pyodideUrl, bundleUrl } = {}) {
  if (!bundleUrl) throw new Error('lintProposal: no bundleUrl (the build\'s dist/proposal/ folder)');
  const base = slash(bundleUrl);
  const [py, zip, stamp] = await Promise.all([
    loadPython(pyodideUrl),
    read(`${base}tools.zip`),
    read(`${base}library.json`),
  ]);
  if (!zip) throw new Error(`${base}tools.zip: not found; is this a build's proposal/ folder?`);
  await py.loadPackage(['pyyaml', 'jsonschema'], { messageCallback: () => {} });
  py.FS.mkdirTree('/bundle');
  py.unpackArchive(zip.buffer.slice(zip.byteOffset, zip.byteOffset + zip.byteLength), 'zip', { extractDir: '/bundle' });
  py.FS.mkdirTree(`${LIB}/components`);
  py.FS.mkdirTree('/work');
  py.runPython(`
import json, os, sys
os.chdir('/bundle')
if '/bundle/spec/tools' not in sys.path:
    sys.path.insert(0, '/bundle/spec/tools')
from portrayal import proposal, proposal_layout
_facts = json.loads(open('/bundle/id-corpus-facts.json').read())
`);
  const library = stamp ? (({ date, commit }) => ({ date, commit }))(JSON.parse(text(stamp)))
    : { date: null, commit: null };
  const tried = new Set();   // refs fetched, or found absent, for the life of this engine
  let n = 0;

  async function fetchComponent(ref) {
    tried.add(ref);
    const folder = refFolder(ref);
    if (!folder) return;
    const body = await read(`${base}components/${folder}.json`);
    if (!body) return;                       // not in the library: lint says L5
    const { files } = JSON.parse(text(body));
    for (const [rel, data] of Object.entries(files)) {
      const dst = `${LIB}/components/${folder}/${rel}`;
      py.FS.mkdirTree(dst.slice(0, dst.lastIndexOf('/')));
      if (typeof data === 'string') py.FS.writeFile(dst, data);
      else py.FS.writeFile(dst, Uint8Array.from(atob(data.base64), c => c.charCodeAt(0)));
    }
  }

  // Write the set as Python globals `_placed` (from `writer`, a Python
  // function of (files, root)) and `_root`, fetch what it reaches, and expand
  // any layout box into the device.yaml it becomes (#1950) as `_ex`, fetching
  // again for what that names. Every op starts here.
  async function prepare(files, writer = 'proposal.write') {
    // a fresh folder per check: lint's caches are cleared by proposal.reset(),
    // and a new path keeps the YAML cache from answering for an old text
    const root = `/work/p${++n}`;
    py.globals.set('_files_json', JSON.stringify(files));
    py.globals.set('_root', root);
    // THE LIBRARY WINS (ADR 0002, #1953): a component or skin box whose ref
    // the library has is set aside by `write`, which looks for the library's
    // copy on disk, so fetch those first
    await Promise.all(boxRefs(files).filter(r => !tried.has(r)).map(fetchComponent));
    py.runPython(`_placed = ${writer}(json.loads(_files_json), _root, ['${LIB}'])`);
    const resolve = async () => {
      for (;;) {
        const missing = JSON.parse(py.runPython(
          `json.dumps(proposal.unresolved(['${LIB}'], _root))`));
        const fresh = missing.filter(r => !tried.has(r));
        if (!fresh.length) break;
        await Promise.all(fresh.map(fetchComponent));
      }
    };
    await resolve();
    py.runPython(`_ex = proposal_layout.expand_written(_placed, ['${LIB}'], 'spec/schemas', _root)`);
    await resolve();
    return root;
  }

  async function lint(files) {
    await prepare(files);
    const out = JSON.parse(py.runPython(
      `json.dumps(proposal_layout.point_back(proposal.lint_written(_placed, ['${LIB}'], 'spec/schemas', _root, _facts), _ex))`));
    return { ...out, library };
  }

  async function expand(files) {
    await prepare(files);
    const out = JSON.parse(py.runPython('json.dumps(proposal_layout.public(_ex))'));
    return { ...out, library };
  }

  // ONE CHECK AT A TIME. A check awaits its fetches between Python calls, and
  // two interleaved would share the Python globals above. `serial(fn)` is how
  // another op (proposal-render.js) takes its turn.
  let queue = Promise.resolve();
  const serial = fn => (...args) => {
    const run = queue.then(() => fn(...args));
    queue = run.catch(() => {});
    return run;
  };

  return { lint: serial(lint), expand: serial(expand), library, py, prepare, serial, lib: LIB };
}
