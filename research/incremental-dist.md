# Can dist build only what a change touches?

Research for #1972, a child of #1961 ("Pull requests that don't hurt").
Read on `origin/main` at `5d03379a4`, on 2026-12-01. This branch is never merged.

## Answer in brief

- **Yes for the renders, which are about 80% of `build.sh`. The indexes
  stay whole.** On five recent dist logs, rendering took 317 to 651 s and the
  index wave after it took 98 to 169 s. A pull request that starts from main's
  dist and renders only the devices it reaches drops the render phase to
  seconds. It still pays the index wave, the devicelock and the bundle.
- **Estimate for a one-device pull request: about 3.5 to 5 min of dist**,
  against 7.2 to 16.8 min today (median 12.0, #1962). With two cheap index
  fixes (below) it is about 2.5 to 3.5 min. That alone does not meet the
  10-minute p90 target of #1966: a light run would still be about
  4 + 11 (slowest shard) ≈ 15 min. The shards have to shrink too.
- **Where main's dist comes from: `actions/cache`, saved by a new job on each
  push to main, keyed by commit.** A pull request's run, a fork's included,
  can restore caches from the base branch. Only main's own runs can write
  them. Today nothing builds dist on a push to main (`gates.yml:203`), and the
  `build` artifact lives one day (`gates.yml:322`).
- **The existing `--fast` / `--if-stale` cannot be reused.** It compares
  mtimes, which a cache restore plus a fresh checkout make meaningless. Its
  input list also misses most of the build-path modules, `spec/schemas/` and
  the library-wide pluggable candidate set. "Reached" needs a content-keyed
  rule, given below.
- **About half the merges to main could take the fast path.** Of the last
  150 merges (2026-10-29 to 2026-11-30), 82 touched no build-path tool, schema
  or library-wide file. 55 of those 82 reached five devices or fewer.
  68 would take the slow path, 44 of them because they edited a file under
  `spec/schemas/` (28 of those `connectors.yaml`).

## 1. What the build does today

`build.sh` with no `--device`:

1. `rm -rf "$OUT"` (`build.sh`, the `STALE` block), then one `render.py`
   process per `library/devices/*/*/device.yaml` under `xargs -P nproc`. Before
   that, one process warms two content-keyed caches: L62's vocabulary and
   `render._pluggable_candidates` (#543).
2. Eleven processes in parallel, each walking the whole library:
   `devices_index`, `components_index`, `labs_index`, `gaps_index`,
   `registry_index`, `comparable_index`, `components_catalogue` (to
   `library/components/CATALOGUE.md`), `cable_types_index`, `din_rails_index`,
   `proposal_bundle` and `lint.py --list-rules`.
3. Then, in order, `proposal_prompts`, `rack_index` and
   `devicelock.aggregate` (`devices.lock.json`).

`publish.sh` is `build.sh`, then `rm -rf library/exports` and
`dcim_export.py` once per device plus a `--modules` pass and a `--racks` pass.
Last comes `npm_packages.py`. The `dist` job (`gates.yml:202-323`) runs
`NO_LINT=1 ./publish.sh --no-images`, then `devicelock.py --library library`,
`kit` and "exports are current". It then tars `library/dist` and
`library/packages` into the `build` artifact (retention 1 day) that the
shards download.

### There is an incremental mode, and it isn't safe to build on

`build.sh --fast` and `--device` pass `--if-stale` to `render.py`.
`render.is_stale` (`render.py:5697`) is **mtime-based**: "True unless every
output exists and is newer than every input". Its inputs come from
`render._inputs` (`render.py:5199`):

- The device's manifest, and the contracts and skins of every component it
  reaches. This is the same walk as `lint.device_dependencies`
  (`lint.py:1731`).
- `render.py`, `manifest.py` and `elements.py`, and **no other module**. The
  renderer imports `faces`, `plan`, `ears`, `bevel`, `section`, `fins`,
  `facets`, `capability`, `libwalk`, `adjustments`, `attrsections` and
  `halves` (`render.py:30-53`), and more after those.
- **No schema files.** The renderer reads `spec/schemas/pluggables.yaml` and
  `connectors.yaml` (`render.py:5729`, `5754`).
- **Not the library-wide candidate set.** `_pluggable_candidates`
  (`render.py:5977`) collects every contract in the library that declares
  `mates:`. `seat_turns` (`render.py:1479`) publishes those contracts per seat
  in each device's `configs.json` as `seat-turns`. So a new or edited optic
  changes the `configs.json` of devices that never name it.

The docstring says the list is "over-inclusive on purpose". For the
component walk that holds. For code, schemas and candidates it does not. On
top of that, mtimes do not survive the move: a cache or artifact restores
outputs with their old mtimes, and `actions/checkout` gives every source file
the current time. Every device would then read as stale.

### What the build already keys on content

- `render._pluggable_candidates` and `lint._id_corpus` keep their results on
  disk under a sha256 of every contract's bytes and of the code that computes
  them (`render.py:5785-5880`, #542, #543). That is the pattern to copy.
- Each face carries `source-sha256`, the digest of its device's
  `<device>.source.json` (`render.source_bytes`).
  `test_artifact_sufficiency.py::test_every_drawing_names_its_source_and_carries_none_of_it`
  checks it for every face. It covers the manifest only. It doesn't cover
  components or code.

## 2. Timings from the dist logs

These come from the timestamps of each tool's summary line in the dist job
log (`gh run view <id> --log`, read-only). "Render" runs from the start of
`publish.sh` to the first index's line. It includes the cache warm-up.
"Indexes" runs from there to `built N files`. "Exports" runs from there to
`exported N documents`. All values are seconds.

| run | tier | render | indexes | build.sh | exports | npm | devicelock | bundle+upload |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| [46420777891](https://github.com/roc-ops/Portrayal/actions/runs/46420777891) | light | 651 | 167 | 818 | 104 | 5 | 28 | 24 |
| [46450696280](https://github.com/roc-ops/Portrayal/actions/runs/46450696280) | full | 535 | 142 | 676 | 89 | 4 | 22 | 23 |
| [46525129366](https://github.com/roc-ops/Portrayal/actions/runs/46525129366) | full | 632 | 169 | 801 | 98 | 5 | 25 | 22 |
| [46540252692](https://github.com/roc-ops/Portrayal/actions/runs/46540252692) | full | 460 | 139 | 600 | 86 | 3 | 23 | 25 |
| [46562030520](https://github.com/roc-ops/Portrayal/actions/runs/46562030520) | full | 317 | 98 | 414 | 60 | 2 | 17 | 19 |

Inside the index wave, measured from its start, the last three to finish are
always `devices_index` (73 to 147 s), `gaps_index` (84 to 138 s) and
`comparable_index` (93 to 162 s). `components_index` takes 46 to 75 s and
`proposal_bundle` about 45 s. `rack_index`, `proposal_prompts` and the lock
aggregate add about 6 s after the wave. The `build` artifact is 162 to
170 MB gzipped (46420777891, 46562030520).

### Two index costs that don't need incremental builds to fix

I profiled each tool alone with `cProfile`, on a 12-core local machine
under load (load average about 23):

- **`comparable_index` parses YAML in pure Python.** `comparable_index.py:28`
  calls `yaml.safe_load`, and 196 of its 199 profiled seconds were in
  PyYAML's Python scanner. `manifest.load_yaml` already uses `CSafeLoader`
  (`manifest.py:38`). It loaded all 778 manifests in 9.5 s. `safe_load` took
  10.1 s for the first 100.
- **`devices_index` and `gaps_index` each lint every device.** Both call
  `capability.report`, which calls `_rule_warnings` → `lint.lint_device`
  for each of the 778 devices (`capability.py:621-632`). That was 136 to
  140 s of each one's 165 profiled seconds, mostly `libwalk.contract_path`
  (1.34 M calls). The two run the same per-device lint side by side, and the
  `lint` job runs it a third time.

Standalone wall clock on that machine: `devices_index` 64 s, `gaps_index`
68 s, `comparable_index` 70 s, `components_index` 29 s, `registry_index`
0.6 s. With `comparable_index` on `CSafeLoader` and the rule warnings
computed once, the wave's long pole would be about one lint pass, then
`components_index`. That speeds up full and incremental runs alike.

### Local single-device build

`NO_LINT=1 ./build.sh --device juniper/mx204 <empty dir>` took **110.6 s
wall** (user 175 s) on the same loaded machine. That is one render plus the
complete index wave, which is the cost model of the proposal minus the
cache restore. `render.py` alone for mx204 took 2.7 s. I did not run a full
local build: the machine was loaded by other work, and the CI numbers above
are the better comparison. I fed `dcim_export.py --device mx204` from that
one-device dist (a one-device dist plus whole indexes). It wrote the four
MX204 device types byte-identical to the committed `library/exports` in
0.7 s. `--racks` took 0.5 s.

## 3. Where main's dist could come from

| source | exists today? | who can read it | notes |
|---|---|---|---|
| `build` artifact of a main run | only from the nightly (`schedule`, `gates.yml:43`) and dispatches; **`dist` skips `push`** (`gates.yml:186-189, 203`) | any run with `actions: read`, through the REST API | `retention-days: 1` (`gates.yml:322`). A cross-run download needs `github-token` and `run-id` (actions/download-artifact v4 README, "Download Artifacts from other Workflow Runs or Repositories"). The repository already reads another run's artifact this way: `suite_times.fetch_base` (`suite_times.py:214`) with `GITHUB_TOKEN`, from `dist` and `build`, which hold `actions: read` (`gates.yml:209-212`). |
| `build` artifact of the merged PR's own run | yes | as above | That run built `refs/pull/N/merge` on the base as it stood then, not main's merge commit. It is the wrong tree to key on. |
| **`actions/cache`, saved on main** | no | "Workflow runs can restore caches created in either the current branch or the default branch". A pull request "can also restore caches created in the base branch", forks included | Writes from a pull request go to `refs/pull/.../merge` and "cannot be written to the default branch's scope". So a fork can read main's dist and cannot poison it. Limit 10 GB per repository by default. Entries not accessed for 7 days are evicted (GitHub docs, "Dependency caching reference"). |

**Proposal:** a job on `push` to main builds the full dist, as the nightly
does, and saves `library/dist` (plus `library/packages`) under the key
`dist-<sha>`. One entry is about 170 MB, so 10 GB holds about 50 merges.
The job takes about 10 runner-minutes per merge, and no pull request waits
on it. A pull request's `dist` restores with `restore-keys: dist-`, which
returns the newest entry in main's scope. It reads the sha from a file
inside the cache, fetches that one commit (`git fetch --depth=1 origin <sha>`,
as the lint job already does for its base, `gates.yml:167-173`), and takes
`git diff --name-only <cached sha> HEAD`.

**That diff covers main moving.** It holds the pull request's own changes
plus everything main merged since the cache was saved. It also makes a
missed cache harmless: the diff is only larger. If nothing restores, or the
sha cannot be fetched, the job does the full build it does today.

## 4. What "reached" has to mean

From the diff between the cached commit and HEAD:

| changed path | what to rebuild |
|---|---|
| `library/devices/<v>/<m>/**` with a `device.yaml` | that device |
| `library/components/<ns>/<name>/<vN>/**` | every device whose `lint.device_dependencies` includes it (the walk `preflight.lint_plan` makes, `preflight.py:919`; 11.3 s over the whole library, per #1963). **Also every device with a seat, if the contract declares `mates:` on either side of the diff** (`_pluggable_candidates`, above). The simplest safe rule is "all devices". |
| a device directory that no longer has a `device.yaml` (deleted, renamed or a listing) | **full**. Its `<name>.*` files and exports would otherwise linger. |
| `spec/schemas/**` | **full** |
| any module on the build path: the transitive `portrayal` imports of every tool `build.sh`/`publish.sh` runs (48 modules by `preflight._portrayal_imports` over the 17 entry points; #1963 counted 34 from the build alone) | **full** |
| `pyproject.toml`, `LICENSE`, `NOTICE`, `library/racks/**`, any other `library/` file outside devices/components | **full** |
| `library/lint-baseline.json`, `library/conformance-exceptions.yaml`, `*.md`, `docs/`, `spec/tests/`, `kit/`, `site/` | no render. Only `lint.py` reads the first two (`lint.py:16117`; no build tool names them). |

Better still, and the only form I would trust long term: store a digest per
device beside its outputs, over the bytes of its `device_dependencies`, the
build-path modules, the schemas and the candidate digest. A pull request
then re-renders every device whose digest differs. That is the #542/#543
cache rule applied to the whole drawing, and it removes the hand-kept table
above.

### How often the fast path would apply

This comes from a throwaway script, not committed. It classifies `git diff <merge>^1
<merge>` for the last 150 first-parent merges on main, using the table
above and the current tree's reach map:

| path | merges |
|---|---:|
| slow: `spec/schemas/**` (28 of them `connectors.yaml`) | 44 |
| slow: a build-path module (9 `dcim_export.py`) | 15 |
| slow: `library/racks/**` or another library-wide file | 9 |
| **fast** | **82** |
| ↳ reaches 0 devices (component-only or docs) | 17 |
| ↳ reaches 1 to 5 devices | 38 |
| ↳ reaches 6 to 50 | 26 |
| ↳ reaches more than 50 | 1 (317) |

Merges here are often batches (one pull request per related batch), so
single pushes inside a pull request would reach fewer. A narrower rule for
`connectors.yaml`, one that rebuilds only devices with an affected interface
when an entry is added, would move up to 28 more merges to the fast path.
That needs its own check.

## 5. What has to stay whole, and can it be incremental?

| output | today (s) | incremental? |
|---|---:|---|
| per-device renders (`<device>.*`) | 317 to 651 for all 778 | **yes**: reached devices only, on top of the cached files |
| `devices.json` | 73 to 147 | rows are per device, but each row runs `lint.lint_device` and lint reads library-wide vocabularies. Splicing rows from main is only safe under a per-row digest. **Keep whole**, and stop linting twice (above). |
| `gaps.json` | 84 to 138 | as `devices.json` |
| `comparable-facts.json` | 93 to 162 | keep whole. Switching to `CSafeLoader` should cut it to about a tenth. |
| `components.json` (+ detail, kits) | 46 to 75 | keep whole: it walks devices too, for what they seat (`components_index.py:284`) |
| `proposal/` bundle, prompts | about 45 | keep whole (one zip of tools plus 2,829 component files) |
| labs, registry, cable types, DIN rails, lint rules | under 1 each | whole, free |
| `rack.json`, `devices.lock.json` | about 6 | whole, free |
| `CATALOGUE.md` | inside the wave | whole, off the long pole |
| DCIM exports | 60 to 104 | **yes**. The committed `library/exports` is in the checkout, so: per-device `dcim_export.py --device` for reached devices (0.7 s each locally), `--modules` only when a component is reached, `--racks` always (0.5 s). Then the same "exports are current" `git diff`. A deleted device takes the full path. `preflight.regenerate_exports` (`preflight.py:328`) already builds the exports without rendering, from a stub dist. |
| npm packages | 2 to 5 | whole, free |
| `devicelock.py` | 17 to 28 | whole is fine. `--below` can scope it. |

## 6. Estimate: dist minutes for a one-device pull request

Hosted runner, light tier. The ranges span the slow and fast VMs #1962
found.

| step | today | proposed | basis |
|---|---:|---:|---|
| setup (checkout, python, node, pip) | 0.35 | 0.35 | #1962 median |
| cache restore of about 170 MB + untar of about 30,600 files | – | 0.3 to 0.6 | **estimate**. The bundle's `tar -czf` plus weight fetch took 16 to 24 s in reverse. |
| fetch the cached commit, diff, reach | – | under 0.1 (0.25 if a component changed) | `device_dependencies` walk 11.3 s (#1963) |
| render | 5.3 to 10.9 | under 0.2 | mx204 alone 2.7 s, plus the warm-up |
| index wave + rack + lock aggregate | 1.7 to 2.9 | 1.7 to 2.9 | dist logs above |
| exports | 1.0 to 1.7 | under 0.1 | local per-device timing |
| npm, devicelock, kit | 0.4 to 0.6 | 0.4 to 0.6 | dist logs |
| bundle + upload | 0.3 to 0.4 | 0.3 to 0.4 | dist logs |
| **dist job** | **7.2 to 16.8 (median 12.0)** | **about 3.5 to 5** | |
| with `comparable_index` on `CSafeLoader` and one lint pass for `devices_index`/`gaps_index` | | about 2.5 to 3.5 | the index wave falls to about one lint pass plus `components_index` |

The light run would go from a median of 23.7 min to about 15 min. The
slowest shard (median 11.0 min, #1962) would then be the long pole. The
10-minute p90 needs the shard work of #1963 as well.

## 7. Risks

- **A wrong reach rule produces a dist that looks fresh and is believed.**
  `build.sh`'s own header says this: "FULL IS THE DEFAULT and stays that
  way". Limit the incremental path to the light tier. Keep the full tier,
  which lands the required `build` check, the nightly and dispatches on the
  whole build. Add a canary: the push-to-main job builds whole, so it can
  also build incrementally from the previous cache and fail on any byte
  difference. That measures the reach rule on every merge.
- **Main moves.** This is handled by diffing from the cached sha, not from
  the base. A tool change on main forces the full path for every pull
  request until the next push-to-main cache is saved, about 10 min later.
- **Tool changes change every output.** They take the slow path by design
  (#1966). They were 15 of 150 merges, plus 44 for schemas.
- **Tests that compare dist to source.** The source-sha256 check on every
  face (`test_artifact_sufficiency.py:155`) holds for reused devices only if
  their manifest did not change, which the diff guarantees. Census tests
  that count devices or files read the whole indexes, which are rebuilt. A deleted device would
  leave files behind, which is why deletion takes the full path.
- **The cache is shared state.** Only main's scope can write it, and pull
  requests, forks included, can only read it (GitHub docs above). A
  restored dist from a broken main build is possible: save only after the
  job's own checks pass.
- **Cache eviction and the 10 GB limit.** About 50 entries. A miss falls
  back to the full build, so it costs time, never correctness.
- **mtimes.** Do not call `render.py --if-stale` on a restored dist. Render
  the reached devices unconditionally.

## Sources

- `build.sh`, `publish.sh`, `.github/workflows/gates.yml` at `5d03379a4`.
- `spec/tools/portrayal/render.py`: `_inputs` 5199, `is_stale` 5697,
  `_pluggable_candidates` 5977, the cache rules 5785-5880, `seat_turns` 1479,
  schema reads 5729/5754.
- `spec/tools/portrayal/lint.py`: `device_dependencies` 1731.
- `spec/tools/portrayal/preflight.py`: `lint_plan` 919,
  `_portrayal_imports` 868, `regenerate_exports` 328, `_stub_dist` 277.
- `spec/tools/portrayal/capability.py`: `_rule_warnings` 621.
- `spec/tools/portrayal/comparable_index.py:28`; `manifest.py:38`.
- `spec/tools/portrayal/suite_times.py:214` (cross-run artifact fetch).
- Dist job logs of runs 46420777891, 46450696280, 46525129366,
  46540252692 and 46562030520.
- GitHub docs, "Dependency caching reference" (cache scope, fork access,
  10 GB, 7 days). actions/download-artifact v4 README (cross-run downloads).
- research/pr-run-time.md (#1962), research/change-reachable-tests.md
  (#1963).
