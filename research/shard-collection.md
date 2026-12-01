# Can a test shard collect only its own tests?

Research for #1976 (map #1961). Read against `origin/main` at 5d03379a4 on
2026-12-01. CI numbers come from the GitHub Actions API, job logs and run
artifacts, all read-only. Local numbers come from a 12-core laptop that other
work was loading at the time (load average 23 to 29). Treat them as ratios,
not as CI seconds. No full suite was run. Every local run was `--collect-only`,
or `-k` with a pattern that matches nothing, so collection was the whole run.

## Answer

**Yes, it is feasible, but splitting alone saves little on the shard the run
waits for.** Most of the start-up is not the number of files a shard collects.
It is **three separate parses of the whole device library** (778 manifests,
34 MB of YAML) during collection, repeated in every xdist worker of every
shard. Split by file, the shard that receives those three files still pays
for all three.

| local, `-n 4`, light tier, nothing run | shard 1 | shard 2 | slower shard |
|---|---:|---:|---:|
| today: every worker collects everything | 75 s | 75 s | 75 s |
| file split only (`pytest_ignore_collect`) | 34 s | 61 s | **61 s** |
| library parsed once, no split | 36 s | 36 s | **36 s** |
| both | 29 s | 23 s | **29 s** |

Scaled to CI, where this phase is 136 to 232 s against 75 s here, the
shard the run waits for saves about:

- **0.4 to 0.7 min** from the file split alone;
- **1.2 to 2.0 min** from parsing the library once, with no change to sharding;
- **1.4 to 2.4 min** from both.

These are estimates (see "Minutes saved"). One CI run with the change would
confirm them.

**Recommended order:**

1. **Parse the device library once per worker.** `test_viewbox.cases()` and
   `test_estimated_cable_capacity.DEVICES` parse it themselves. Make them read
   `libdata.library()`. This is two small edits and needs no change to the
   split or to the build check. A content-keyed pickle of `libdata.library()`
   in the shared run directory would remove most of the remaining parse.
   Unpickling the whole library takes 0.41 s, against 9.1 s to parse it.
2. **Then, if the extra half-minute is worth it, split by file before
   collection** with a `pytest_ignore_collect` hook in `shards.py`, driven by
   a file plan that `dist` writes once. **Do not pass explicit paths.** With
   pytest 9.0.2, 427 file arguments added about 55 s to collection.

## Where the 136 to 232 s goes

### What CI shows

`gates.yml` job `tests` runs `python3 -m pytest spec/tests -q -rs -n auto
-m "not heavy" --shard I/N ...`, piped through `tee`. The first lines that
`bringing up nodes...` writes are block-buffered. They reach the log in the
same flush as the first progress line, so the log cannot separate start-up
from collection. The phase from step start to the first `[ 0%]` line:

| run | job | shard | to first progress line | pytest wall |
|---|---|---|---:|---:|
| 46420777891 | 141864281503 | 1 of 2 | 216 s | 582 s |
| 46420777891 | 141864281505 | 2 of 2 | 217 s | 643 s |
| 44965653177 | 137036928645 | 1 of 2 | 214 s | 610 s |
| 44965653177 | 137036928630 | 2 of 2 | 192 s | 551 s |
| 44946299983 | 136978692678 | 1 of 2 | 184 s | 514 s |
| 44946299983 | 136978692663 | 2 of 2 | 137 s | 383 s |

This agrees with #1962's 136 to 232 s. Both `record.json` files of
46420777891 list 29,431 `collected` ids. Shard 1 kept 12,981 of them and
shard 2 kept 16,450.

### The parts, measured locally

**xdist worker start-up: about 5 s.** A `-n 4` run with nothing selected took
75.1 to 76.5 s. Each worker reached `pytest_collection_finish` at 69.6 to
69.8 s after its own start, so spawning and the controller account for
roughly 5 to 6 s. xdist does not schedule anything until every worker has
collected, so the phase lasts as long as the slowest worker's collection.

**Per-worker collection: about 92% of the phase.** Each of the four workers
collected all 916 files. User CPU was 159 s for a 76 s wall, so four full
collections ran side by side. On a four-vCPU hosted runner that leaves no
spare core.

**Inside one collection (single process, 64 s, 29,641 items):** a timing
plugin on `pytest_collectstart` and `pytest_collectreport` gave the
following per-module times.

| what | module | s | share |
|---|---|---:|---:|
| the device library, parsed by `libdata.library()` (first caller) | `test_comparable_facts.py:223` (`libdata.each_device()`) | 17.1 | 27% |
| the device library, parsed again by the module itself | `test_estimated_cable_capacity.py:15` (`DEVICES = {...}`) | 16.4 | 26% |
| the device library, parsed a third time | `test_viewbox.py:98` (`cases()`) | 15.6 | 24% |
| component contracts (`libdata.components()`) and a component walk | `test_plug_cable_end.py`, `test_character_display.py` | 6.6 | 10% |
| import and parametrisation of the other 911 modules | | 7.4 | 12% |
| configure, conftest | | 0.3 | 0% |

On its own, outside pytest, parsing the 778 manifests with `CSafeLoader`
takes 9.1 s and the 2,829 component contracts take 2.7 s. Inside a
collection, one device parse costs 15 to 17 s.

**Importing test modules is cheap.** The 911 ordinary modules cost 7.4 s
together. The cost is the parsing that runs at import time, inside
`@pytest.mark.parametrize(..., <library walk>)` arguments.

**Session fixtures are not in this phase.** `--collect-only` builds no
fixtures, and collection alone accounts for nearly all of the local phase.
In CI the first progress line also covers the first 72 tests, but the log's
buffering cannot separate them. The long session-fixture builds that #1962
saw, such as the 114 s stall at 6% in 44223047845, come after the first
progress line.

**Collection does not need `library/dist`.** A local collection without dist
produced every id in 46420777891's record. The 210 extra local ids all belong
to test files merged since that run, such as `test_proposal_svg_safety.py`.
`test_viewbox._dist_names()` lists dist when it exists and `[]` when it does
not, so its parameters change but its ids do not.

## How a shard keeps its share today

- `spec/tests/conftest.py` imports `pytest_addoption` and
  `pytest_collection_modifyitems` from `portrayal.shards`.
- The hook `shards.pytest_collection_modifyitems` runs `trylast`, after the
  `-m "not heavy"` deselection. It builds units and keeps its own.
  `split_id` makes each xdist group one unit and each other file one unit.
  `weigh` takes per-test seconds from `--shard-weights`, and a test missing
  from the weights weighs the median. `assign` deals the units longest first,
  each to the lightest shard. The kept units stay and the rest are reported as
  deselected.
- `dist` fetches the weights once with `shards.py fetch-weights`. They are
  the newest merged `test-times` artifact, which is always a full-tier run
  (`gates.yml`, step `publish test times`).
- The `build` job's step `every test ran once` runs `shards.py check`. It
  **requires every shard to have collected the same suite**, and the kept
  sets to cover it exactly once.

## The mechanisms

### Explicit paths: slower than today

I passed shard 1's 427 files (taken from 46420777891's record) as arguments.
Collection took 82 s, against 26 s for the same files selected by an ignore
hook. A cProfile of that run shows `_pytest/python.py:194
pytest_collect_file` called **393,294 times**, which is the 428 arguments
times the ~919 entries in the directory. Each argument walks `spec/tests`
again through `main.py` `Dir.collect` and builds a `Module` node for every
file. That cost 102 s of `nodes.py` `__init__` under the profiler, mostly in
`pathlib.relative_to`. The 427 imports themselves cost 41.8 s. In pytest
9.0.2 the cost grows with arguments times files, so explicit paths rule
themselves out.

### `pytest_ignore_collect`: works

I prototyped a plugin outside the repo. For a `test_*.py` file that is not in
the shard's list, it returns `True`. Nothing else changes. Every xdist worker
loads conftest and so applies the same hook. Times, single process: full
suite 61 to 64 s, shard 1's files 25 to 26 s, shard 2's files 49 to 52 s.
Shard 2 got all three library-parsing modules and shard 1 got none, which is
why the two shares differ.

### Parsing once: most of the gain without a split

I simulated "every module reads `libdata.library()`" with a plugin that
returns a cached result for a repeated `yaml.safe_load` of the same text.
Full collection fell from 61 to 64 s to **26 s**. With the file split on top,
shard 1 took 21.6 s and shard 2 took 21.2 s. Under `-n 4` the times were
36.4 s (full), 28.6 s (shard 1) and 23.5 s (shard 2). The floor that remains
is one library parse per worker, about 15 s. A pickle keyed by content would
cut that to about 0.4 s. This is unmeasured inside pytest, but it is the same
pattern conftest already uses for the lint cache: `_portrayal_cache_dir`, one
directory shared by every worker.

## What a file split loses, and what breaks

**Balance: nothing measurable.** Today's unit is already a file, or a group
when tests carry an `xdist_group`. A split before collection keeps the same
units. It weighs them by summing the weights per module stem (`junit_key`
uses the stem, and `spec/tests` has no duplicate stems). I simulated the split
against 46420777891's own light times, with `shards.assign` dealing per-file
units. In actual light seconds:

| split | shard 1 | shard 2 |
|---|---:|---:|
| today, what CI kept (from the records) | 1,394 | 1,603 |
| by file, full-run weights from 46562030520's `test-times`, heavy tests included | 1,562 | 1,434 |
| by file, light weights | 1,498 | 1,498 |

The light weights are the same data that is measured, so that row is a
best case. The middle row is the realistic one, and it is as balanced as
today. Because heavy tests stay in a file's weight, the full weights are
usable for the light tier. The `test-times-light` artifact would be better.
A new file has no weights. It needs a per-file default instead of today's
per-test median.

**xdist groups must be merged across files before collection.** Today a group
is a unit whichever files it spans, and a file can be split between shards:
46420777891's records put `test_onebuild.py` in both, because its
`group-probe` tests went one way and its plain tests the other. A file split
has to take the union of files that share any group:

- full tier: {`test_lint_baseline_and_waivers`, `test_onebuild`,
  `test_skeleton`} via `full-lint`; {`test_overlay_library`,
  `test_part_conformance_report`} via `public-dist`;
- light tier: none. The tests in `full-lint` and `public-dist` are all
  `heavy`; only `group-probe` and `preflight` run, each in one file.

The group names have to be known without importing the modules. A text scan
for `xdist_group("...")` finds every group in the tree today: `full-lint`,
`public-dist`, `shared`, `preflight`, `group-probe`, and `probe`. The last is
added at run time inside `test_onebuild.py`, so it stays within one file. The
weights' `@group` keys miss any group added since the last full run, so the
scan is the source to trust.

**`shards.py check` has to change.** Its premise, "every shard collected the
same suite", is exactly what a split before collection gives up. A
replacement:

- `dist` writes a plan, `{file: shard}`, over the `spec/tests/**/test_*.py`
  of the checkout;
- `check` proves the plan partitions that file list;
- each shard's record shows that it collected only files assigned to it.

A module that fails to import is a collection error and fails its shard, so
no test can go missing silently.

These tests assert the current design and would need rewriting:

- `test_shards.py`:
  - `test_the_shards_partition_the_collected_tests_exactly`
  - `test_a_group_stays_in_one_shard_and_a_file_stays_together`
  - `test_xdist_workers_keep_what_a_single_process_keeps`
  - `test_the_check_refuses_a_missing_shard_and_a_different_suite`
- `test_ci_gates.py`:
  - `test_the_shards_split_by_the_matrix_and_build_checks_the_split`
    (asserts `--shard-record`, `--shard-weights` and `shards.py check` in
    `gates.yml`)

**Tests that collect the whole suite: unaffected, with one condition.**
These start their own pytest over `spec/tests` and pass no `--shard`:

- `test_ci_gates.py::test_the_allow_list_matches_what_the_suite_skips_today`
  (`--co`, heavy);
- `test_sweeps_name_their_device.py::test_k_selects_one_device_across_every_parametrised_sweep`
  (`--collect-only -k juniper/mx204`, heavy);
- `test_shards.py`'s own nested runs (`-p portrayal.shards`).

They keep seeing the whole suite **only if the split is a command-line option,
as `--shard` is today, and not an environment variable**. A subprocess
inherits the environment, so a file list passed that way would silently shrink
the allow-list test's view of the suite. The prototype used an environment
variable only for convenience.

**Unaffected:** the following read the junit files, which still cover every
test once:

- `suite_times.py`;
- `suite_budget.py`;
- the `no silent skipping` step;
- `-m "not heavy"`, which still deselects inside each shard after collection.

## Minutes saved

The CI phase is 136 to 232 s (#1962), and the same phase measured locally is
75 s. Scaling by that factor of 1.8 to 3.1 gives the following savings on the
shard the run waits for.

| change | local, slower shard | CI estimate |
|---|---:|---:|
| file split only | 75 → 61 s | 25 to 43 s (0.4 to 0.7 min) |
| parse once, no split | 75 → 36 s | 70 to 121 s (1.2 to 2.0 min) |
| both | 75 → 29 s | 83 to 143 s (1.4 to 2.4 min) |
| both, plus a pickled library (unmeasured in pytest) | about 75 → 15 s | about 2 to 3 min |

The scaling assumes the phase is CPU-bound in the same proportions on the
runner. Four workers on four vCPUs make the runner the more contended of the
two machines, so the true saving may be larger. Against the 10-minute p90
target (#1966), this is 1.5 to 2.5 of the 9.3-minute median shard step.
Parsing once supplies most of that, and the shard plumbing does not have to
change for it.

## Sources

- `origin/main` 5d03379a4:
  - `.github/workflows/gates.yml`: jobs `dist` (step `bundle`), `tests`
    and `build` (steps `every test ran once`, `publish test times`);
  - `spec/tools/portrayal/shards.py`: `split_id`, `weigh`, `assign`,
    `pytest_collection_modifyitems`, `check`, `fetch_weights`;
  - `spec/tools/portrayal/suite_times.py`: `fetch_base`;
  - `spec/tests/conftest.py`;
  - `spec/tests/libdata.py`: `library`, `components`, `each_device`;
  - `spec/tests/test_viewbox.py`: `cases`, `_dist_names`;
  - `spec/tests/test_estimated_cable_capacity.py`: line 15;
  - `spec/tests/test_comparable_facts.py`: line 223;
  - `spec/tests/test_shards.py`;
  - `spec/tests/test_ci_gates.py`: line 430;
  - `spec/tests/test_sweeps_name_their_device.py`: line 46;
  - `pyproject.toml`: pytest `>=9.0,<9.2`, `addopts = "--dist loadgroup"`.
- CI runs:
  - 46420777891 (light; jobs 141864281503, 141864281505; artifacts
    `shard-1`, `shard-2`, `test-times-light`);
  - 44965653177 (jobs 137036928645, 137036928630);
  - 44946299983 (jobs 136978692678, 136978692663);
  - 46562030520 (full; artifact `test-times`).
- Local: pytest 9.0.2, pytest-xdist 3.8.0, Python 3.12.3. Timing, ignore and
  parse-once plugins were loaded with `-p` from outside the repo. cProfile was
  run on the explicit-path collection.
- #1962 `research/pr-run-time.md` on branch `research/pr-run-time`, for the
  136 to 232 s and the 2.4 tests-at-once figures.
