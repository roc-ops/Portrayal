// Fetch the packages the kit's engine loads (proposal-engine.js) into the
// Node `pyodide` package once, so test processes started side by side never
// download and write the same wheel at the same time. Node's Pyodide caches a
// wheel it fetches from the CDN beside pyodide.mjs with a plain write, so a
// second process can read a half-written file. argv[2]: the pyodide.mjs path.
import { pathToFileURL } from 'node:url';

const { loadPyodide } = await import(pathToFileURL(process.argv[2]).href);
const py = await loadPyodide();
await py.loadPackage(['pyyaml', 'jsonschema'], { messageCallback: () => {} });
py.runPython('import yaml, jsonschema');
console.log(JSON.stringify({ ran: true }));
process.exit(0);
