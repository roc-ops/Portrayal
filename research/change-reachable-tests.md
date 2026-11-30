# Which tests a change can reach

Research for #1963, a child of #1961 ("Pull requests that don't hurt").
Everything here was measured on `origin/main` at `a689367b1`. This branch is
never merged.

## The question

Can we choose the tests a change reaches from the diff alone, by building on
the `device_dependencies` walk that preflight already uses? How much of the
suite's time goes to tests that walk the whole library, and how much to tests
about one device? Which tests cannot be tied to paths at all?

## Answer in brief

- **Partly.** About 30% of the suite's seconds sit in tests that name the
  devices or components they check, or that check one library item per test.
  Those can be chosen from the diff. About 43% sit in tests whose assertion
  spans the whole library. Any library change reaches them, so choosing tests
  cannot shrink that 43% on a library PR.
- **A change to a build-path tool reaches everything.** The build's entry
  points import 34 of the 53 `portrayal` modules. A change to any of those 34
  reaches every test that renders, lints or reads `dist`, so the right
  selection is the full suite. The other 19 modules (preflight, suite_budget,
  shards, changelog and so on) reach only the tests that import them.
- **Shared components fan out widely.** The median contract reaches 1 device.
  16 contracts reach 100 or more of the 778 devices. `std/usb-a@1` reaches 54%
  of them, `common/led-dot@1` 54%, `std/rj45@2` 52% and `std/c14-inlet@1` 44%.
- **Static literal scanning is not reliable enough.** Where I checked by hand,
  a regex and AST classifier disagreed with my label on 37% of the seconds. A
  read map recorded during the nightly full run is the dependable way to
  choose tests (see "What would work").
- **Some tests can't be tied to paths:** suite-collection tests, the
  `git ls-files` scan, tests that compare against CI state they fetch, and
  tests that drive `node`. They are listed in their own section below.

## Sources and method

- **Timing data.** The `test-times` artifact of the scheduled full run
  46382195262 (2026-11-30), whose `headSha` is `a689367b1`, the same tree
  analysed here. It holds 32,251 tests and **12,206 summed seconds**. For the
  tier split I used the `test-times-light` artifact of run 46420777891. Note
  that `spec/test-budget-reference.json` holds per-file times only, and its
  `full.files` sum of 9,561 s comes from an older run, so I used the per-test
  artifact.
- **Where a test's seconds land.** Work that several tests share is charged
  to whichever test asks for it first: `onebuild.full_lint()`,
  `onebuild.components_index()`, a `warmrender` build and an xdist group.
  `spec/tests/onebuild.py` says so in its docstring. One example:
  `test_lint_baseline_and_waivers::test_a_clean_tree_reports_no_change` shows
  403 s, and most of that is the whole-library lint itself.
- **Classifier.** `research/change-reachable-tests/classify.py`. For each test
  function it collects the source of the function, its decorators, and the
  module-level helpers, fixtures (autouse ones included) and constants the
  function reaches. It then looks for features in that source:
  - library walks: `libdata.library()`, `iter_devices`, globs over
    `devices/` and `components/`;
  - `onebuild`;
  - reads of `dist` and `exports`;
  - `node`;
  - paths under `docs/`;
  - `git ls-files`;
  - device slugs and component refs written as literals.

  It also matches each test's parameter id against the device slugs and
  model names.
- **Hand labels.** I read the 50 slowest functions, which hold 40.5% of the
  seconds, and labelled each one by hand. Those labels replace the
  classifier's result in the totals below. The classifier agreed with my
  label on 63% of those seconds. The disagreements came from two sources.
  First, named checks that build a slug at run time, such as
  `f"cisco/asr-{chassis}"` in `test_asr9000_4th_gen_se_seating.py`, which no
  literal scan sees. Second, tool-mechanism tests that copy the real library
  as a corpus, such as `test_id_vocab_cache.py`'s `lib` fixture. Read the
  figures for the remaining 59% of the seconds with that error rate in mind.
- **Component fan-out.** `research/change-reachable-tests/fanout.py` runs
  `lint.device_dependencies` (`spec/tools/portrayal/lint.py:1673`) for every
  device and inverts the result. This is the same walk `preflight.lint_plan`
  makes (`spec/tools/portrayal/preflight.py:919`). The whole library takes
  11.3 s.
- **Tool reach.** `research/change-reachable-tests/toolreach.py` runs
  `preflight._portrayal_imports` over the entry points that `build.sh` calls.

## Where the seconds go

| What decides the test's reach | Seconds | Share | Tests | Share already `heavy` |
|---|---:|---:|---:|---:|
| **Library-wide.** The assertion spans every device or component, or the full lint, the component index or the whole `dist` | 5,272 | 43.2% | 852 | 95% |
| **Named devices or components.** The test names what it checks | 3,296 | 27.0% | 13,757 | 76% |
| **One library item per test.** A sweep parametrised per device or component | 180 | 1.5% | 9,213 | 54% |
| **A tool's mechanism**, on fixtures or temporary trees | 1,547 | 12.7% | 4,543 | 93% |
| **A tool run over the real library.** The classifier could not tell whether the library is the subject or only a corpus | 447 | 3.7% | 2,203 | 66% |
| **kit or site JS**, run through `node` | 1,120 | 9.2% | 1,460 | 88% |
| **The whole suite or repository.** Collection, `git ls-files` | 299 | 2.4% | 25 | ~100% |
| **Literal docs or workflow text** | 45 | 0.4% | 198 | 34% |

How to read the table:

- **Per-device work is many cheap tests; library-wide work is few expensive
  ones.** The per-item sweeps are 9,213 tests that together take 180 s,
  because the library is parsed once per session (`spec/tests/libdata.py`).
  The 852 library-wide tests take 5,272 s. Their cost is the subprocess each
  one waits on: the full lint, an index build, a render of many devices, or
  `pytest --collect-only`.
- **The light tier already leaves out nearly all of the library-wide
  seconds.** Of the 5,272 s, 95% is `heavy`, so the light tier skips it. Its
  remaining 1,545 s is mostly tests that name their devices. On a light
  pull-request run, choosing tests would mostly trim that named 27%. On a full
  run, choosing tests for a library change leaves the 43% in place.
- **Some named tests reach one device but pay for the whole library.** They
  run a library-wide tool and then filter its output down to their own
  device:
  - `test_asr9000_4th_gen_se_seating` (147 s) and
    `test_asr9000_sip_700_seating` (105 s) call `devicelock.check(LIBRARY)`
    and keep only `cisco/asr-*`;
  - `test_edgecore_dc_supply_faces::test_the_lock_agrees_with_the_three_devices_and_the_five_parts`
    (43 s) does the same with `devicelock.check(LIB)`;
  - `test_ac_inlets_and_fixed_cords::test_the_part_offers_no_interface_slot_or_mate`
    (96 s) reads the shared `onebuild.components_index()`.

  Choosing tests can skip these, but when a change does reach them they still
  cost what they cost. Making them check only their own device is a separate,
  cheap win.

## What each kind of change reaches

| The change | What it must run | What choosing tests could skip |
|---|---|---|
| One device's files under `library/devices/<v>/<m>/` | Its named and per-item tests, all library-wide tests, and the suite-collection tests | Other devices' named and per-item tests, tool tests, and JS tests that don't read `dist`. About half the full tier at most |
| One component major | The same, for every device that `device_dependencies` reaches from it | Depends on fan-out: half for a leaf part, little for `std/rj45` or `std/usb-a` |
| A component that no device places (461 of 2,829 contracts) | Its per-component tests, and the library-wide and index tests | As for a device change |
| One of the 34 build-path `portrayal` modules, `spec/schemas/`, `conftest.py`, `libdata.py`, `onebuild.py` or `pyproject.toml` | Everything | Nothing |
| One of the 19 modules off the build path | The tests that import it | Nearly everything |
| `kit/` or `site/` JS | The `*_js.py` tests that name the module (preflight's `check_kit` already does this) and the dist-reading JS tests | Most of the suite |
| A doc that a test reads by name (four `docs/*.md` files, `DESIGN.md`, `CONTRIBUTING.md`, `changelog.d/`) | Those tests, plus the docs glob scans and `test_no_internal_hosts` | Nearly everything |
| A test file | That file, plus the suite-collection tests | Nearly everything |

## Tests that cannot be tied to paths

1. **Tests that collect the whole suite.** These are
   `test_ci_gates::test_the_allow_list_matches_what_the_suite_skips_today`
   (143 s, `pytest --co` over `spec/tests`),
   `test_sweeps_name_their_device::test_k_selects_one_device_across_every_parametrised_sweep`
   (101 s, `--collect-only -k juniper/mx204`), and `test_shards`. A
   parametrisation is computed from the library at collection, so these are
   reached by any test file and by any library change.
2. **`git ls-files`.** `test_no_internal_hosts.py:135` reads every tracked
   file, so any path reaches it. It also misses files that are not yet
   committed.
3. **Inputs that are not in the tree.** `test_ci_gates`, `test_suite_times`
   and `test_test_budget` compare against CI state they fetch or record, and
   `suite_budget.py --fetch-base` reads the newest merged run. No diff
   describes what they read.
4. **Device sets computed by a filter.** Some tests pick their devices by
   filtering the library: `nested_devices()` in `test_config_bay_keys`, the
   placements of each lug in `test_ground_stud_lugs`, and "nothing in the
   library seats version 1" in `test_mx10k_fan_trays` and
   `test_jnp10k_pwr_ac2_v2`. A device that the change makes newly match the
   filter is in reach, and no list of paths names it in advance. Only "any
   library change" is safe for these.
5. **Glob scans of docs.** `test_quoted_prose`, `test_no_decider_in_text` and
   `test_qsfp_transceiver_dead_skins` glob for Markdown, so a new doc reaches
   them. The literal docs paths can be mapped. This is why `gates.yml` has no
   `paths-ignore` (#183). The docs-asserted files are mappable; only the
   globbing tests need a directory rule.
6. **What `node` reads.** 215 test modules start `node`. Python can't see the
   files a `node` process reads, so these tests map by the module they name.
   The ones that read the built `dist` (for example
   `test_rack_offered_ends_land`, 191 s, and `test_face_elements_parity`) read
   the whole of it, which makes them library-wide.
7. **Literal scanning misses slugs built at run time.** Static mapping misses
   slugs assembled from keys (the asr9000 tests) and model names used as bare
   keys. That is the 37% disagreement measured above.

## What would work, and what would not

- **Extending preflight's walk alone won't work.** `lint_plan` maps a diff to
  the devices it reaches, which is right for lint. Tests are not organised by
  device, though. Their device lists hide inside helpers and computed filters
  (items 4 and 7 above), and two-thirds of the seconds (8,068 s, 66%) sit in
  modules that start a subprocess.
- **A recorded read map would work for the Python side.** During the nightly
  full run, record the files each test opens and the directories it lists.
  Upload the result beside `test-times`. On a pull request, choose the tests
  whose recorded reads touch the diff.
  - **Directory listings.** Recording these catches added files.
  - **Hooks to use.** Python 3.12, which `pyproject.toml` requires, raises
    audit events for `open`, `os.scandir`, `os.listdir`, `glob.glob` and
    `subprocess.Popen` (checked locally: a `pathlib` glob raises
    `os.scandir`).
  - **Subprocesses.** Python children need the hook installed through
    `sitecustomize` on the `PYTHONPATH` they inherit.
  - **`node` tests.** These keep the explicit module mapping that
    `check_kit` already uses.
  - **Always run.** The tests in items 1 to 3 run on every pull request.
  - **Fall back to the full suite** for the build-path modules, schemas, test
    infrastructure, `pyproject.toml` and workflows.
- **The cap for library pull requests.** On a full-tier run of a library pull
  request, even a perfect selection saves at most about half: the 43%
  library-wide share is always reached. To cut that share, make each
  library-wide test cheaper, or rewrite it as a per-item sweep, which this
  suite shows costs very little per test. The other option is a named test
  that checks only its own device instead of filtering a library-wide run.

## Reproducing

```sh
gh run download 46382195262 -R roc-ops/Portrayal -n test-times -D <dir>
python3 -I research/change-reachable-tests/classify.py . <dir>/test-times.json <out.json>
PYTHONPATH=spec/tools python3 research/change-reachable-tests/fanout.py <fan.json>
PYTHONPATH=spec/tools python3 research/change-reachable-tests/toolreach.py
```
