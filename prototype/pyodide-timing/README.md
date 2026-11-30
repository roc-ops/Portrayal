# Timing prototype: real lint and render in the browser (#1956)

Throwaway evidence for ADR 0001. Kept on `prototype/pyodide-timing`, never merged.

A bare page loads Pyodide 0.28.3, unpacks a zip of one fixture device and only
the files its lint and render read, and runs the library's own `lint.py` and
`render.py` through their `main()` functions, with the arguments
`build.sh --overlay-library` gives them. Neither tool is ported or changed.

## Result

The targets: under 10 s for the first check, under 3 s for a re-check.

- **Re-check: met everywhere.** 0.3 s on this machine and at most 1.46 s on the
  slow-laptop stand-in, with or without a slow line.
- **First check: met unless the computer and the line are both slow.** 2.3 s
  here in both browsers. On the slow-laptop stand-in with bytecode shipped, it
  is 8.3 s on a fast line but **11.2 s on a 20 Mbit/s line (fails)**. Without
  bytecode it fails the slow laptop on any line (11.2 s, 14.3 s).
- **On the real page the visitor need not wait for the slow stages.** Pyodide,
  the packages and the bundle can start loading when `/add` opens. The first
  check only runs after the visitor has taken prompt 1 to an assistant and come
  back with a parts list. Python start-up then happens while they are away. What
  is left at the paste is import, lint and render: about 1 s here, and about
  4.1 s on the slow laptop on a 20 Mbit/s line (1.66 + 1.28 + 1.12). This
  prototype did not build or time that preloading. It is the page's job, and
  the numbers above show what it would hide.

Machine: Mac mini M4 Pro (Mac16,11), 12 cores, 24 GB, macOS 27.2.1. **No
laptop ran this.** The Mac is faster than a normal laptop, so the `CPU 4x` rows
are Chromium with its CPU throttled four times over through DevTools, as a
stand-in. That throttle slows the page's main thread. Pyodide compiles its
WebAssembly on background threads, so the start-up stage may be understated
even at 4x. The page is a plain URL, so one run on a real laptop would settle
it. Browsers are Playwright 1.58's headless Chromium 145 and WebKit 26
(Safari's engine). "Cold" is a fresh browser context with an empty cache, as
for a first visit. Cold rows are medians of 3 runs, with 5 re-checks per run.
"Warm" (a reload in the same context) is a single run. Times run from the
page script's start. Measured from navigation start, they are up to 0.22 s
longer (`first_check_from_navigation_s` in `results/`).

| bundle | browser | first check | re-check (median) |
|---|---|---|---|
| source `.py` | Chromium, cold | 3.15 s | 0.29 s |
| source `.py` | WebKit, cold | 3.05 s | 0.28 s |
| source `.py` | Chromium, cold, CPU 4x | **11.07 s (fails)** | 1.28 s |
| source `.py` | Chromium, cold, CPU 4x, 20 Mbit/s | **14.09 s (fails)** | 1.38 s |
| bytecode `.pyc` | Chromium, cold | 2.26 s | 0.30 s |
| bytecode `.pyc` | WebKit, cold | 2.27 s | 0.27 s |
| bytecode `.pyc` | Chromium, cold, CPU 4x | 8.24 s | 1.31 s |
| bytecode `.pyc` | Chromium, cold, CPU 4x, 20 Mbit/s | **11.04 s (fails)** | 1.31 s |
| bytecode `.pyc` | Chromium, warm (one run) | 1.61 s | 0.30 s |

The 20 Mbit/s rows add 40 ms latency and cover both the CDN and the bundle.

What the first check spent its time on, in seconds (Chromium, cold):

| stage | source | bytecode | bytecode, 4x | bytecode, 4x, 20 Mbit/s |
|---|---|---|---|---|
| Pyodide start (download and boot) | 1.23 | 1.17 | 3.46 | 5.19 |
| packages (pyyaml, jsonschema and 7 deps) | 0.12 | 0.11 | 0.38 | 0.44 |
| bundle (fetch and unpack) | 0.04 | 0.05 | 0.20 | 1.34 |
| import lint and render | 1.22 | 0.38 | 1.71 | 1.66 |
| lint | 0.29 | 0.29 | 1.30 | 1.28 |
| render (12 SVGs: 6 faces x base and config) | 0.26 | 0.25 | 1.17 | 1.12 |

The issue also asks about **component load**. It has no row of its own, for
two reasons. The component files arrive in the bundle stage, which is
0.05 s, or 1.34 s on the slow line. They are parsed inside lint and render,
where `load_yaml` reads each one the first time it is needed.

With source files, importing the tools dominated: compiling about 44,000 lines
of Python. Unchecked-hash `.pyc` files cut that by two-thirds. After that,
Pyodide's own download and start-up is the largest stage, and on a slow line it
is half the total. A re-check is lint plus render only, so it stays at about
0.3 s, or 1.3 s throttled.

Every run checked its own result. The first check lints clean and draws 12
SVGs. Each re-check's edit appears in the redrawn front. A final edit to a ref
that does not exist (`std/rj45@9`) gives L5 in the browser.

**Not measured: a Web Worker.** ADR 0001 puts the tools in a Pyodide worker,
and this page runs them on the main thread. A worker adds its own start-up and
messaging. The DevTools CPU throttle used here may not reach a worker, so a
worker build needs another way to stand in for a slow laptop.

## What the run downloads

Pyodide and the nine packages are 5.97 MB from the jsDelivr CDN. The bundle is
1.5 MB, or 2.7 MB with bytecode. The unthrottled runs fetched Pyodide over the
lab's connection and served the bundle from localhost. The 20 Mbit/s rows above
are the slow-line measurement.

## The device, and how the bundle was chosen

`spec/tests/fixtures/overlay-example`: the overlay fixture, a made-up 1RU
switch built only from library parts, laid out like a proposal. It is linted
as an overlay (`--only-root` the fixture, `--device overlay-switch`).

`make_bundle.py` runs lint and render natively with an audit hook and keeps
every repository file they open: 262 files, 180 of them contracts, 7 skins,
the 55 tool modules and the schemas. Only a handful of those contracts are parts
the device names. Most are the ~170 pluggable candidates that render reads to
build each cage's accept list, as it does for every device. So the bundle holds
more than "the components that device names", and the timing is conservative
for it. It is not the scoping #1947 will build, which is about lint. Before the browser was involved, the native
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
  The fixture's words are in it only because the vocabulary was computed with
  the fixture as a root, which favours the fixture.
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
