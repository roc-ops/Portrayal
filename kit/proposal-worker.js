// The background worker `@portrayal/kit/proposal` starts in a browser
// (#1948): one Pyodide engine (proposal-engine.js) per worker, so lint never
// blocks the page. Messages in: {id, op: 'start' | 'lint' | 'expand' | 'render',
// engine, files, config};
// out: {id, result} or {id, error}.
import { createEngine } from './proposal-engine.js';
import { renderOn } from './proposal-render-engine.js';

let engine = null;

self.onmessage = async ({ data }) => {
  const { id, op, files } = data;
  try {
    engine ??= createEngine(data.engine);
    // a failed start must not be remembered, or one bad load poisons the worker
    engine.catch(() => { engine = null; });
    const e = await engine;
    const result = op === 'start' ? { library: e.library }
      : op === 'render' ? await renderOn(e, files, data.config)
      : await e[op](files);
    self.postMessage({ id, result });
  } catch (err) {
    self.postMessage({ id, error: String(err && err.message || err) });
  }
};
