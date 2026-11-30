# Where a PR run's time goes today

Research for #1962 (map #1961). Measured on 2026-11-30 from the GitHub Actions
API (`gh api repos/roc-ops/Portrayal/actions/runs/<id>/jobs`), job logs
(`gh api .../actions/jobs/<id>/logs`) and run artifacts (`test-times-light`,
`shard-*`), against `.github/workflows/gates.yml` as it stands on `origin/main`
(a689367b1). Every number below is a measurement from one of those runs; the
run ids are listed in the appendix.

## Sample

- The last 100 `gates` runs (2026-11-17 22:54 to 2026-11-30 14:38 UTC).
- 61 successful runs were analysed: **37 light-tier pull-request runs**, 11
  full-tier pull-request runs and 13 nightly `schedule` runs. Cancelled and
  failed runs were left out.
- The tier is read from the job list: a light run has `tests 1 of 2` and
  `tests 2 of 2`; a full run has four shards (`gates.yml`, `tests.strategy.matrix`).
- Every one of the 353 jobs ran on the `ubuntu-latest` label (GitHub-hosted,
  image `ubuntu-26.04`, per the dist job's log header).

## Headline

| | n | min | median | max |
|---|---:|---:|---:|---:|
| light PR run, wall clock | 37 | 18.5 | **23.7** | 28.7 min |
| full PR run (the `full-gates` batch branches) | 11 | 30.6 | 34.9 | 40.8 min |
| nightly schedule (full) | 13 | 27.9 | 35.6 | 42.5 min |

**The "23 to 38 minutes" range mixes the two tiers.** Every light run finished
in 18.5 to 28.7 min. Every PR run over 30 min was a full-tier run of a
`claude/batch-*` branch (or one with the `full-gates` label), which runs four
shards and the `heavy` tests.

## The critical path of a light run

```
lint  ───────(4.4)                                  (runs in parallel, off the path)
dist  ──────────────────(12.0)──┐
                                ├─ tests 1 of 2 ──(≈10)──┐
                                └─ tests 2 of 2 ──(≈10)──┴─ light suite (0.3)
```

Wall clock = dist + slowest shard + `light suite` job, to within 0.07 min
(median; max 0.38 min) on all 37 runs. Lint ends at a median 4.5 min into the
run, long before dist does, so **lint is not on the critical path**.

Medians over the 37 light PR runs (minutes):

| segment | min | median | max | share of the median wall |
|---|---:|---:|---:|---:|
| runner queue, dist (run created → job started) | 0.03 | **0.05** | 0.33 | 0% |
| runner queue, each shard (job created → started) | 0.02 | 0.03 | 0.12 | 0% |
| **dist job** | 8.4 | **12.0** | 16.8 | 54% |
| **slowest shard per run** | 7.3 | **11.0** | 12.7 | 43% |
| `light suite` (verdict) job | 0.25 | 0.32 | 0.58 | 1% |
| lint job (parallel, not on the path) | 3.6 | 4.4 | 6.6 | – |

**Queue time is effectively zero.** No light run waited more than 20 s for a
runner; the largest queue in the whole sample was 5.1 min, on one full-tier run
(44964713175).

### Inside the dist job (n = 37)

| step | min | median | max |
|---|---:|---:|---:|
| checkout, setup-python, setup-node, `pip install` (cached) | – | ≈0.35 | – |
| `NO_LINT=1 ./publish.sh --no-images` | 7.2 | **10.8** | 15.5 |
| ↳ `build.sh`: render every device + the indexes, to "built N files" | 6.3 | **9.4** | 13.6 |
| ↳ DCIM exports, "built" to "exported N documents" | 0.9 | 1.4 | 1.7 |
| ↳ npm packages, to "wrote N packages" | 0.04 | 0.06 | 0.09 |
| `devicelock` (whole library) | 0.25 | 0.38 | 0.48 |
| `kit` (npm test) | 0.02 | 0.02 | 0.03 |
| `bundle` (tar dist + packages, fetch shard weights) + upload | – | ≈0.37 | – |

The sub-phases come from the timestamps on publish.sh's own summary lines in
each dist log. Each light run built 29,677 to 30,639 dist files, 5,761 to 5,839
export documents and 814 to 851 npm packages, from the 778 `device.yaml` files
on main.

**Dist time falls into three clusters that have nothing to do with the
change**: about 7.5, 10 and 14.7 min for `build and publish`, with the same tier
and the same image. Full-tier runs and nightly runs fall into the same three
clusters (for example 44884697358, nightly: 7.2; 45002650485, nightly: 15.0).
Lint, which runs on its own VM, varies independently from 3.4 to 6.3 min. This
looks like the speed of the runner VM: the same tree builds about twice as
slowly on a slow VM. It accounts for most of the 18.5 to 28.7 min spread.

### Inside a test shard (n = 74 shard jobs)

| step | min | median | max |
|---|---:|---:|---:|
| setup (checkout, python, node, pip, poppler, download, unpack) | – | ≈0.6 | (poppler up to 2.0) |
| `tests` (pytest) | 6.2 | **9.3** | 12.0 |

Shards are reasonably balanced: the gap between a run's two shards has a median
of 1.65 min (max 4.2).

**About a third of each shard goes on collection and start-up.** From the shard
logs, I measured the time from the start of the `tests` step to pytest's first
progress line on six shards (runs 44223047845, 44743945522 and 44946299983). It
was 136 to 232 s, against a step time of 384 to 649 s. That phase covers xdist
bringing up its workers, each worker collecting the suite, and the first session
fixtures. **Each shard collects all 29,431 light-tier items, then keeps its
half**: both `record.json` files from 46420777891 list 29,431 `collected` ids.
Run 44223047845 shard 1 also stalls for 114 s between 6% and 7%, where a
session fixture builds.

Run 46420777891 shows how much the start-up costs in parallel throughput. Shard
1 summed 1,394 s of junit test time in a 582 s pytest wall (12,981 tests).
Shard 2 summed 1,603 s in 643 s (16,450 tests). That is about 2.4 to 2.5 tests
running at once on average.

## The suite itself (light tier, 12 runs of `test-times-light`)

These are summed junit seconds per test, which is the `test-times-light`
artifact the `light suite` job writes (`suite_times.py`). The runs are
46420777891, 44965653177, 44946299983, 44931537400, 44916529362, 44913141911,
44864802229, 44860846045, 44855072891, 44839640280, 44743945522 and 44223047845.

- **29,431 test ids** per run (most recent). Summed: 30.9 to 52.8 min, median
  **42.2 min**. The spread follows the same VM-speed effect as dist.
- The time is concentrated: 50% of it is in the slowest ~130 test ids, 80% in
  the slowest ~800.
- 855 test files ran. The ten most expensive files (median seconds per run)
  are:

| file | s | share |
|---|---:|---:|
| test_cable_ends_3d | 132 | 5.2% |
| test_amphenol_every_port | 107 | 4.2% |
| test_dcim_interfaces | 96 | 3.8% |
| test_cage_accepts | 80 | 3.1% |
| test_components_catalogue | 68 | 2.7% |
| test_bay_module_slots | 66 | 2.6% |
| test_dcim_mgmt_ports | 34 | 1.3% |
| test_components_index_catalogue_columns | 33 | 1.3% |
| test_data_speeds | 33 | 1.3% |
| test_duplex_slot | 27 | 1.1% |

- The slowest single test ids run 30 to 44 s each. **Almost all of that time is
  fixture setup** charged to whichever test runs first in a worker, which
  `suite_times.py`'s docstring warns about. The test bodies are one-line
  assertions:
  - `test_cable_ends_3d::test_no_solid_is_built_inside_out[...]` (35 to 44 s,
    3 to 4 times a run). The module fixture `seated` renders agr560 with every
    cable end seated. Each xdist worker that gets one of the module's 11 params
    renders it again.
  - `test_bay_module_slots::test_an_optic_still_forwards_its_one_aperture[generic/sfp-lc-simplex@2]`
    (38 s) and `test_components_index_catalogue_columns::...` (33 s). Both wait
    for `onebuild.components_index()`, the component indexer over the whole
    library.
  - `test_components_catalogue::test_the_page_tells_the_reader_how_to_regenerate_it`
    (37 s). The module fixture `generated` runs `components_catalogue.build`
    over the whole library.
  - `test_dcim_mgmt_ports::test_a_mgmt_or_console_port_is_never_exempt` (34 s).
    `_census()` walks and exports every device.
  - `test_data_speeds::test_only_the_modelled_device_declares_speeds` (32 s)
    and `test_dcim_interfaces::test_no_device_with_traffic_ports_exports_none_of_them`
    and `test_every_plain_speed_the_library_uses_has_a_row` (29 s each). Each
    is a walk over every device.

### How much of the suite is about other devices

This split is approximate: it classifies by name, using the vendor directories
and model slugs on main. Medians over the 12 runs:

| bucket | files | test ids | summed min | share |
|---|---:|---:|---:|---:|
| files named for a vendor or device (`test_<vendor>_*`, `test_<model>_*`) | 358 | 13,322 | 11.9 | 29% |
| all other files (library-wide invariants, schema, tooling, topics) | 497 | 15,937 | 30.4 | 71% |

The same 12 runs, split instead by parameter:

| parameter | test ids | summed min | share |
|---|---:|---:|---:|
| a device (`vendor/model` or model slug); `test_viewbox` alone has 4,772 | 13,596 | 6.8 | 16.5% |
| a component ref (`ns/name@N`) | 2,550 | 5.1 | 12.5% |
| something else | 5,672 | 2.9 | 6.9% |
| not parametrized | 7,437 | 27.3 | 63% |

## Which costs are whole-library work a single-device change does not need

On the critical path of a light run, with medians:

1. **The full dist build, about 9.4 min of 12.0.** `build.sh` without
   `--device` runs `rm -rf library/dist`, then renders all 778 devices with
   `xargs -P nproc`. It then rebuilds every index (devices, components, labs,
   gaps, registry, comparable, catalogue, cable types, DIN rails, lint rules,
   rack, devicelock aggregate). A one-device change alters one device's files
   and its rows in the indexes. The shards still need a complete dist: they
   read `library/dist` and unpack this build.
2. **The full DCIM export and npm packaging, about 1.4 min.** `publish.sh`
   re-exports all ~5,800 documents and ~840 packages. The gate it serves,
   "exports are current", only needs the exports the change can affect.
3. **Collection on every shard, about 2.3 to 3.9 min per shard.** Each shard
   collects all 29,431 light ids, with parametrization over every device and
   component, and then discards half. This start-up does not shrink when the
   shards are split further; it repeats in each one.
4. **Library-wide session and module fixtures, 30 to 44 s each on a worker's
   critical path.** These are the component indexer, the components catalogue,
   the DCIM census, walks over every device, and the agr560 all-cables render
   once per worker. They check invariants across the library. A change that
   touches no component, cable or DCIM mapping cannot change their answer,
   apart from the device's own rows.
5. **Tests about other devices: about 12 summed min (29%)** in files named for
   a vendor or device, plus the per-device sweeps of library-wide tests (about
   6.8 summed min, for example `test_viewbox`'s 4,772 cases). A single-device
   change needs its own device's cases, not the other ~777.

Off the critical path, still whole-library:

6. **Lint, 3.4 to 6.3 min**, over the whole library on its own runner. It does
   not lengthen the run, because dist is longer, but it is whole-library work
   for a one-device change. `build.sh --device` already supports
   `lint.py --device`.

Not whole-library, and negligible: runner queue (under 0.33 min), setup and
installs (pip is cached, under 0.2 min), artifact upload and download (under
0.3 min), `devicelock` (0.4 min) and the verdict job (0.3 min).

**Variance that is not about the change.** The VM a job lands on moves the dist
build between about 7.5 and 15 min and the summed suite between 31 and 53 min.
The fastest and slowest light runs (18.5 vs 28.7 min) differ mostly by this.

## Caveats

- The six shard logs used for collection timing come from three runs, not all
  37. The summed-seconds analysis uses 12 runs. Both phases recur in every log
  examined.
- Junit time per test includes fixture setup, so the "slowest tests" are
  largely the slowest fixtures (see above).
- The device and vendor classification is by name and is approximate. Topic
  files such as `test_mx_asr_fabric_boards` land in the "other" bucket.
- The VM-speed explanation is inferred: three tight clusters, same image, same
  tier, on both scheduled and PR runs. No CPU model is printed in the logs.

## Appendix: the 37 light PR runs (minutes; job run time excludes queue)

| run | created (UTC) | tier | wall | lint | dist | shard 1 | shard 2 | light suite |
|---|---|---|---:|---:|---:|---:|---:|---:|
| [44194593653](https://github.com/roc-ops/Portrayal/actions/runs/44194593653) | 2026-11-17 22:54 | light | 25.4 | 4.7 | 13.3 | 11.7 | 11.0 | 0.30 |
| [44197267691](https://github.com/roc-ops/Portrayal/actions/runs/44197267691) | 2026-11-17 23:12 | light | 24.0 | 3.8 | 10.9 | 12.7 | 10.1 | 0.30 |
| [44215112580](https://github.com/roc-ops/Portrayal/actions/runs/44215112580) | 2026-11-18 01:20 | light | 19.5 | 4.4 | 10.9 | 8.2 | 8.2 | 0.27 |
| [44222829546](https://github.com/roc-ops/Portrayal/actions/runs/44222829546) | 2026-11-18 02:22 | light | 21.3 | 4.7 | 8.6 | 11.0 | 12.3 | 0.27 |
| [44223047845](https://github.com/roc-ops/Portrayal/actions/runs/44223047845) | 2026-11-18 02:24 | light | 20.2 | 6.3 | 8.4 | 11.5 | 8.2 | 0.28 |
| [44229039757](https://github.com/roc-ops/Portrayal/actions/runs/44229039757) | 2026-11-18 03:14 | light | 27.6 | 3.9 | 15.6 | 11.6 | 9.3 | 0.35 |
| [44270553084](https://github.com/roc-ops/Portrayal/actions/runs/44270553084) | 2026-11-18 08:51 | light | 18.5 | 4.0 | 8.6 | 8.3 | 9.5 | 0.25 |
| [44270563760](https://github.com/roc-ops/Portrayal/actions/runs/44270563760) | 2026-11-18 08:51 | light | 26.4 | 6.1 | 15.5 | 10.4 | 8.4 | 0.38 |
| [44270629587](https://github.com/roc-ops/Portrayal/actions/runs/44270629587) | 2026-11-18 08:51 | light | 22.6 | 4.0 | 11.4 | 10.7 | 8.9 | 0.32 |
| [44323689118](https://github.com/roc-ops/Portrayal/actions/runs/44323689118) | 2026-11-18 14:23 | light | 23.9 | 3.9 | 11.4 | 12.0 | 11.7 | 0.37 |
| [44342191504](https://github.com/roc-ops/Portrayal/actions/runs/44342191504) | 2026-11-18 16:00 | light | 27.9 | 4.8 | 15.8 | 11.6 | 8.3 | 0.40 |
| [44385667032](https://github.com/roc-ops/Portrayal/actions/runs/44385667032) | 2026-11-18 19:56 | light | 20.7 | 6.2 | 11.1 | 7.1 | 9.1 | 0.40 |
| [44397638886](https://github.com/roc-ops/Portrayal/actions/runs/44397638886) | 2026-11-18 21:04 | light | 21.3 | 4.3 | 12.0 | 7.4 | 8.9 | 0.25 |
| [44411524956](https://github.com/roc-ops/Portrayal/actions/runs/44411524956) | 2026-11-18 22:26 | light | 19.6 | 6.2 | 10.9 | 8.3 | 7.7 | 0.32 |
| [44418016794](https://github.com/roc-ops/Portrayal/actions/runs/44418016794) | 2026-11-18 23:07 | light | 25.6 | 4.2 | 15.7 | 6.8 | 9.6 | 0.27 |
| [44548201713](https://github.com/roc-ops/Portrayal/actions/runs/44548201713) | 2026-11-19 14:50 | light | 23.6 | 4.3 | 11.1 | 7.7 | 11.7 | 0.38 |
| [44548715677](https://github.com/roc-ops/Portrayal/actions/runs/44548715677) | 2026-11-19 14:53 | light | 20.2 | 4.4 | 8.6 | 8.6 | 11.1 | 0.37 |
| [44549734218](https://github.com/roc-ops/Portrayal/actions/runs/44549734218) | 2026-11-19 14:59 | light | 22.2 | 4.3 | 11.2 | 8.6 | 10.3 | 0.58 |
| [44578467236](https://github.com/roc-ops/Portrayal/actions/runs/44578467236) | 2026-11-19 17:33 | light | 20.6 | 4.1 | 8.8 | 11.0 | 10.9 | 0.37 |
| [44617852354](https://github.com/roc-ops/Portrayal/actions/runs/44617852354) | 2026-11-19 21:20 | light | 27.8 | 4.3 | 15.9 | 10.4 | 11.5 | 0.33 |
| [44743945522](https://github.com/roc-ops/Portrayal/actions/runs/44743945522) | 2026-11-20 13:23 | light | 23.5 | 5.0 | 11.4 | 11.5 | 11.3 | 0.47 |
| [44754232503](https://github.com/roc-ops/Portrayal/actions/runs/44754232503) | 2026-11-20 14:31 | light | 24.6 | 6.4 | 12.5 | 10.8 | 11.6 | 0.37 |
| [44763124929](https://github.com/roc-ops/Portrayal/actions/runs/44763124929) | 2026-11-20 15:25 | light | 20.9 | 6.2 | 8.8 | 8.7 | 11.7 | 0.30 |
| [44783154130](https://github.com/roc-ops/Portrayal/actions/runs/44783154130) | 2026-11-20 17:25 | light | 27.9 | 4.1 | 16.0 | 7.5 | 11.5 | 0.27 |
| [44795199203](https://github.com/roc-ops/Portrayal/actions/runs/44795199203) | 2026-11-20 18:41 | light | 26.9 | 4.9 | 15.9 | 7.8 | 10.6 | 0.30 |
| [44796812583](https://github.com/roc-ops/Portrayal/actions/runs/44796812583) | 2026-11-20 18:52 | light | 20.2 | 4.3 | 11.0 | 8.0 | 8.7 | 0.43 |
| [44809079986](https://github.com/roc-ops/Portrayal/actions/runs/44809079986) | 2026-11-20 20:11 | light | 26.9 | 6.2 | 16.1 | 10.4 | 8.8 | 0.25 |
| [44839640280](https://github.com/roc-ops/Portrayal/actions/runs/44839640280) | 2026-11-20 23:50 | light | 23.1 | 6.1 | 12.3 | 7.4 | 10.4 | 0.33 |
| [44855072891](https://github.com/roc-ops/Portrayal/actions/runs/44855072891) | 2026-11-21 02:17 | light | 27.2 | 4.3 | 16.1 | 10.6 | 8.0 | 0.37 |
| [44860846045](https://github.com/roc-ops/Portrayal/actions/runs/44860846045) | 2026-11-21 03:23 | light | 20.2 | 4.2 | 8.8 | 7.8 | 11.0 | 0.25 |
| [44864802229](https://github.com/roc-ops/Portrayal/actions/runs/44864802229) | 2026-11-21 04:10 | light | 26.5 | 3.6 | 15.9 | 10.2 | 8.4 | 0.32 |
| [44913141911](https://github.com/roc-ops/Portrayal/actions/runs/44913141911) | 2026-11-21 14:17 | light | 27.8 | 4.3 | 15.9 | 11.6 | 10.6 | 0.27 |
| [44916529362](https://github.com/roc-ops/Portrayal/actions/runs/44916529362) | 2026-11-21 14:56 | light | 23.7 | 6.4 | 16.0 | 7.3 | 7.3 | 0.33 |
| [44931537400](https://github.com/roc-ops/Portrayal/actions/runs/44931537400) | 2026-11-21 17:42 | light | 24.2 | 6.2 | 16.0 | 7.8 | 7.6 | 0.35 |
| [44946299983](https://github.com/roc-ops/Portrayal/actions/runs/44946299983) | 2026-11-21 20:26 | light | 26.0 | 6.5 | 16.4 | 9.2 | 7.2 | 0.25 |
| [44965653177](https://github.com/roc-ops/Portrayal/actions/runs/44965653177) | 2026-11-22 00:14 | light | 23.1 | 6.1 | 11.6 | 11.0 | 9.8 | 0.42 |
| [46420777891](https://github.com/roc-ops/Portrayal/actions/runs/46420777891) | 2026-11-30 12:39 | light | 28.7 | 6.6 | 16.8 | 10.5 | 11.5 | 0.25 |
