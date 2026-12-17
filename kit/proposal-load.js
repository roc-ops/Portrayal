// Loading a build's published JSON for the proposal modules (prompts.json,
// the parts check's components/vendors/standards.json). Internal to
// @portrayal/kit/proposal: not part of the page's contract.
//
// One place for what each loader needs: a `file:` URL read from disk under
// Node, anything else fetched; one promise per key, dropped again if it
// rejects so a later call retries; and the default folder beside the page.

const LOADED = new Map();

/** `rel` resolved against the page (`../dist/proposal/`, `../dist/`), or null
 *  outside a page. */
export function besidePage(rel) {
  return typeof location !== 'undefined' ? new URL(rel, location.href).href : null;
}

/** `base` with a trailing slash, so a file resolves inside it. */
export function asFolder(base) {
  return base.endsWith('/') ? base : `${base}/`;
}

/** The JSON at `url`. `name` heads the error a failed fetch throws. */
export async function readJson(url, name) {
  if (url.startsWith('file:')) {
    const { readFile } = await import('node:fs/promises');
    return JSON.parse(await readFile(new URL(url), 'utf8'));
  }
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${name}: ${url} answered ${res.status}`);
  return res.json();
}

/** `load()`'s promise, made once per `key` and forgotten if it rejects. */
export function once(key, load) {
  if (!LOADED.has(key)) {
    const p = load();
    p.catch(() => LOADED.delete(key));
    LOADED.set(key, p);
  }
  return LOADED.get(key);
}
