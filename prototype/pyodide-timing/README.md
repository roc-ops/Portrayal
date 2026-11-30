# Timing prototype: real lint and render in the browser (#1956)

Throwaway evidence for ADR 0001. Kept on `prototype/pyodide-timing`, never merged.

A bare page loads Pyodide 0.28.3, unpacks a zip of one fixture device and only
the files its lint and render read, and runs the library's own `lint.py` and
`render.py` through their `main()` functions, with the arguments
`build.sh --overlay-library` gives them. Neither tool is ported or changed.

## Result

The targets are under 10 s for the first check and under 3 s for a re-check.
Both are met, and with bytecode shipped the first check is also met at 4x CPU
throttling.

Machine: Mac mini M4 Pro (Mac16,11), 12 cores, 24 GB, macOS 27.2.1. It is
faster than a normal laptop, so the `cpu4x` rows are Chromium throttled four
times over through DevTools, standing in for an ordinary laptop. Browsers are
Playwright 1.58's headless Chromium 145 and WebKit 26 (Safari's engine). "Cold"
is a fresh browser context with an empty cache, as for a first visit. Medians
of 3 runs; 5 re-checks per run.

| bundle | browser | first check | re-check (median) |
|---|---|---|---|
| source `.py` | Chromium, cold | 3.08 s | 0.29 s |
| source `.py` | WebKit, cold | 2.97 s | 0.26 s |
| source `.py` | Chromium, cold, CPU 4x | **11.24 s (fails)** | 1.28 s |
| bytecode `.pyc` | Chromium, cold | 2.24 s | 0.28 s |
| bytecode `.pyc` | WebKit, cold | 2.17 s | 0.27 s |
| bytecode `.pyc` | Chromium, cold, CPU 4x | 7.62 s | 1.26 s |

What the first check spent its time on (Chromium cold, then the CPU-4x run):

| stage | source | bytecode | source, 4x | bytecode, 4x |
|---|---|---|---|---|
| Pyodide start (download and boot) | 1.23 | 1.19 | 3.30 | 3.17 |
| packages (pyyaml, jsonschema and 7 deps) | 0.12 | 0.12 | 0.39 | 0.36 |
| bundle (fetch and unpack) | 0.03 | 0.05 | 0.15 | 0.19 |
| import lint and render | 1.17 | 0.36 | 5.05 | 1.55 |
| lint | 0.29 | 0.28 | 1.27 | 1.25 |
| render (12 SVGs: 6 faces x base and config) | 0.25 | 0.24 | 1.09 | 1.10 |

Importing the tools dominated: compiling about 44,000 lines of Python
source. Shipping unchecked-hash `.pyc` files cuts it by about two-thirds, and
then Pyodide's own start is the largest stage. A re-check is lint plus render
only, so it holds at about a quarter of a second, or 1.3 s throttled.

Every run checked its own result: the first check lints clean and draws 12
SVGs, each re-check's edit appears in the redrawn front, and a final edit to
a ref that does not exist (`std/rj45@9`) produces L5 in the browser.

## What the run downloads

Pyodide and the nine packages are 5.97 MB from the jsDelivr CDN. The bundle is
1.5 MB, or 2.7 MB with bytecode. These runs fetched Pyodide over the lab's
connection and served the bundle from localhost. On a 20 Mbit/s line the
first visit adds roughly 3.5 s of transfer, which is still under 10 s
unthrottled but not at 4x. A returning visitor hits the cache ("warm":
1.5 s in Chromium).

## The device, and how the bundle was chosen

`spec/tests/fixtures/overlay-example`: the overlay fixture, a made-up 1RU
switch built only from library parts, laid out like a proposal. It is linted
as an overlay (`--only-root` the fixture, `--device overlay-switch`).

`make_bundle.py` runs lint and render natively with an audit hook and keeps
every repository file they open: 262 files, 180 of them contracts, 7 skins,
the 55 tool modules and the schemas. #1947 has not landed, so this list stands
in for its component scoping. Before the browser was involved, the native
slice was checked against the full library:

- render output from the slice is byte-identical to a full-library render
  (26 files);
- with a broken edit (an unknown ref and a misplaced jack), lint on the slice
  reports the same four findings as on the full library: L5, L23, L76, L150.

Two library-wide reads are kept out of the bundle:

- **L62's vocabulary** (`lint._id_corpus`) parses all ~3,600 contracts and
  manifests. It is computed natively, shipped as `id-corpus.json` in the
  cache's own format, and seeded into `lint._ID_VOCAB_CACHE`. **Open for
  #1947:** a proposal's own files do not join this vocabulary in the browser.
  The real kit needs to ship the library's vocabulary and fold the proposal
  into it, or skip L62 and say so.
- **render's pluggable candidates** walk every contract to find the ~170
  that declare `mates:`. The candidates are in the bundle, so the walk runs
  unchanged in the browser and finds the same ones.

## Running it

```sh
unset PYTHONPATH        # a stray one can point at another worktree's tools
python3 prototype/pyodide-timing/make_bundle.py prototype/pyodide-timing/site "$(uv python find 3.13)"
python3 -m http.server 8765 --bind 127.0.0.1 --directory prototype/pyodide-timing/site
# open http://127.0.0.1:8765/  (or ?bundle=bundle-pyc.zip)
PLAYWRIGHT_CORE=/path/to/node_modules/playwright-core \
  node prototype/pyodide-timing/time_runs.mjs "http://127.0.0.1:8765/index.html?bundle=bundle-pyc.zip"
```

`run_check.py` is the Python side the page calls; `python3 run_check.py <dir>`
runs it natively against an unpacked bundle. The raw numbers are in `results/`.
