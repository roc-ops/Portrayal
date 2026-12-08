// The background worker `@portrayal/kit/proposal` starts in a browser
// (#1948): one Pyodide engine (proposal-engine.js) per worker, so lint never
// blocks the page. Messages in: {id, op: 'start' | 'lint' | 'expand' | 'render',
// engine, files, config, without};
// out: {id, result} or {id, error, stack}.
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
      : op === 'render' ? await renderOn(e, files, data.config, data.without)
      : await e[op](files);
    self.postMessage({ id, result });
  } catch (err) {
    // an Error does not survive postMessage as itself: send its words
    const message = err instanceof Error ? err.message
      : err?.message ?? (() => { try { return JSON.stringify(err); } catch { return String(err); } })();
    self.postMessage({ id, error: message || String(err), stack: err?.stack ? String(err.stack) : null });
  }
};
