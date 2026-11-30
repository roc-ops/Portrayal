# What the full run catches that the light run misses

Research for #1964 (map #1961). Window: 2026-11-03, when the tiers landed in
#1398, to 2026-11-30. Every claim cites a `gates` workflow run id or a pull
request; all of it was read from the GitHub API (`gh run list`, the jobs API,
`gh run view --log-failed`, `gh pr view`) and from the test sources at each
failing run's head commit. No run was re-run or dispatched.

## Answer

- **20 full runs caught a real failure that the light runs of the same changes
  had passed.** All 20 are batch pull requests (the coordinator's merge sets,
  docs/merging.md). Every member of every one of those batches had a green
  `light suite` as its last verdict before the batch ran, and none of them
  (bar #1316, whose full run 40998317849 predates the tiers) had a full run of its own.
- **All 41 failing test cases in those 20 runs are marked `heavy`**, so the
  light tier (`-m "not heavy"`) never ran them. None of them is a flake: each
  is a deterministic assertion about the library (a census list, a lock
  version, a port record, a geometry bound). No failure is a timeout or a
  runner fault.
- **Nearly all of them are library-wide tests that fail on a changed path.**
  In 15 of the 20 runs every failure whose log names its subject names a
  device or component the batch added or changed. Two more fail on a changed
  non-library file (a test source, a doc). In three the log does not name the
  subject. None was shown to need two members together; every named subject
  belongs to one member.
- **So a change-scoped selection would have caught almost all of them, but
  only if "reachable from the changed paths" includes the library-wide walks.**
  Only the two `test_asr9000_4th_gen_se_seating` cases and
  `test_layout_in_step` are parametrised per device; a selection by file or
  parameter name would pick up those three and miss the rest. The censuses
  (`test_small_connector_plugs`, `test_dc_barrel_plug`, `test_silent_drops`,
  `test_port_usable_records`, `test_cards_by_interface`...) walk every device
  and compare against a hand-kept list, so they have to run whenever any
  device or component changes, or be rewritten to assert per device.
- **The nightly caught nothing.** 25 nightly runs passed; the 2 that failed
  (43694300431, 43833184724, both on main at 37541eb98) were infrastructure:
  the hosted runner had no Miniconda (`CONDA is not set`), so poppler did not
  install and no shard ran a test.
- **Three more full-run failures were budget only**: every test passed and
  `suite_budget.py` failed the summed seconds against `spec/test-budget.json`
  (41619239254 on #1398 itself, 9,965 s against 9,700 s; 42930717535 on batch
  #1741, 11,086 s against 11,000 s; 43036780041 on batch #1743, 11,642 s
  against 11,600 s). These are full-tier by construction and say nothing about
  correctness.

## How the tiers are chosen (gates.yml on origin/main)

- The `dist` job's first step sets `tier`: **full** for anything but a pull
  request, for a fork's pull request, or for a pull request labelled
  `full-gates`; **light** otherwise (the `tier` step, "THE TWO TIERS").
- The light tier runs `pytest -m "not heavy"` on two shards and reports
  `light suite`; the full tier runs everything on four shards and reports
  `build`, the check branch protection requires (`select=(-m "not heavy")`
  in the `tests` job).
- `heavy` is a marker written by `spec/tools/dev/mark_heavy.py`: a test
  function whose parameters sum to 5 s or more in a full run, widened to whole
  xdist groups and to files that inherit a shared fixture cost.
- A push to `main` runs lint only; the nightly (`17 8 * * *`) and
  `workflow_dispatch` run the full tier.
- docs/merging.md: a pull request is ready on `lint` and `light suite`;
  changes merge through a batch pull request whose full run's `build` stands
  for every head in it. That is why every full-only catch below is on a batch.

## Base rate

From the run list (1,000 most recent runs, back to 2026-11-04, plus the
failure list back to 2026-11-03):

- 125 failed `gates` runs: 122 pull request, 2 schedule, 1 dispatch. 96 were
  light runs and 26 full runs; 3 (42670803684, 42671403331, 42671530174, all
  2026-11-09 18:05-18:10Z) show no failed job at all, lint and dist green and
  no test job created. 138 more were cancelled, almost
  all superseded by a newer push to the same pull request (the concurrency
  group); a cancelled run has no verdict and is not counted here.
- 95 batch branches ran a full run; the first run failed on 23 of them (20
  real catches below, 2 budget-only, and one light run on
  `claude/batch-2026-11-04-dc-supplies`, 41846428168).
- Nightly: 25 success, 2 failure (infrastructure, above).

## The 20 runs

"Member" is the batch member whose changed files contain the failing subject,
matched by path from `GET /pulls/{n}/files`. "Scope" says what the failing
test walks: **lib** = every device or component in the library; **device** =
parametrised per device; **repo** = files outside `library/`.

| Run | Batch | Failing test (all `heavy`) | Subject | Member (by path) | Scope |
|---|---|---|---|---|---|
| 42135939317 | #1507 | test_terminal_lugs::test_the_screws_that_present_terminal_stud_... | common/hex-nut-stud@1 | #1468 | lib |
| 42173606208 | #1534 | test_cards_by_interface (2 tests) | lantronix/slc-8000 io bays | #1528 | lib |
| | | test_dc_barrel_plug::test_the_jack_is_placed_on_exactly_these_devices | opengear/cm8004, -c, cm8008, -c | #1515 | lib |
| | | test_small_connector_plugs::test_the_census_of_placed_jacks_on_device_views | slc-8000 modem jack | #1528 | lib |
| 42246886646 | #1539 | test_cage_accepts::test_no_shipped_device_seats_an_occupant; test_shipped_devices_are_bare::test_no_shipped_configuration_seats_an_optic | 300cb08 `populated-guards-off` | #1512 | lib |
| | | test_dc_barrel_plug::test_the_jack_is_placed_on_exactly_these_devices | readylinks/ipc-apwf6, apwf7 | #1463 | lib |
| | | test_a_raised_node_does_not_bury_its_face::test_no_raised_node_buries_art_drawn_inside_it | ufispace/psu-302-dc@2 | #1529 | lib |
| | | test_nested_slots_js::test_no_library_configuration_keys_a_slot_inside_a_slot | "16 nested occupants", not named | ? | lib |
| 42295998819 | #1571 | test_asr9000_4th_gen_se_seating::...[9010] | asr-9010 version 2.0.1, test pins 2.0.0 | #1565 | device |
| 42316199316 | #1578 | test_port_usable_records::test_the_port_records_hold_over_the_whole_library | casa/c100g C19 | #1568 | lib |
| | | test_dc_terminal_plugs::test_every_header_a_device_places_is_counted | common/terminal-header-508-2@3 | #1568 (c100g feed) | lib |
| | | test_layout_in_step (3 cases) | digi/connect-ez-16, -32 | #1537 | device |
| 42326864018 | #1581 | test_port_usable_records::test_the_port_records_hold_over_the_whole_library | digi/ez-psu-dc@1 C19 | #1537 | lib |
| 42383567598 | #1632 | test_asr9000_4th_gen_se_seating::...[9006] | asr-9006 version 3.4.0, test pins 3.3.6 | #1587 | device |
| | | test_rack_kit_js::test_rack_module[rack-dcim-import] | 1 of 58 node subtests; name cut from the log | ? | repo |
| 42671818277 | #1677 | test_libwalk::test_nothing_hand_rolls_the_walk_or_the_grammar_any_more | spec/tests/test_bay_seen_through.py | #1583 | repo |
| 43127637969 | #1807 | test_composed_lift_not_doubled::test_no_solid_has_negative_extent | vertiv/vra1000-ring, vra1001-ring | #1770 | lib |
| | | test_cards_by_interface (2 tests) | slc-8000 io-bay-1..3 | #1787 | lib |
| 43139124784 | #1810 | test_silent_drops::test_every_silent_port_is_named | servertech/pro1-dc-input-block, -output-block | #1779 | lib |
| | | test_small_connector_plugs::test_the_census_of_composed_jacks_and_every_one_is_a_slot | common/rj11-jack count 2 vs 1, device not named | ? | lib |
| | | test_lint_baseline_and_waivers::test_a_clean_tree_reports_no_change | baseline drift; changed entry cut from the log | ? | lib |
| 43414888646 | #1865 | test_built_faces_in_depth::test_every_built_face_... | cyberpower/pdu31116 usb bezel | #1856 | lib |
| 43425390283 | #1867 | test_small_connector_plugs::test_the_census_of_placed_jacks_on_device_views | raritan/dsxa-32, wti/dsm-8 | #1860, #1850 | lib |
| | | test_rj45_family::test_no_lamp_placement_still_declares_for_a_lamped_rj45 | raritan/dsxa-32 led-1 | #1860 | lib |
| 43474670011 | #1876 | test_quoted_prose::test_no_doc_or_other_yaml_quotes_a_long_passage | docs/cable-lay-design.md | #1842 | repo |
| 43561208368 | #1882 | test_small_connector_plugs (placed jacks); test_dcim_mgmt_ports::test_no_management_port_is_silently_dropped; test_silent_drops::test_every_silent_port_is_named | rittal/dk-7979-* | #1871 | lib |
| 43620710114 | #1887 | test_lint_baseline_and_waivers::test_a_clean_tree_reports_no_change | baseline drift; changed entry cut from the log | ? | lib |
| 44216174634 | #1906 | test_silent_drops::test_every_silent_port_is_named | perle/scg-sim-slot | #1901 | lib |
| | | test_built_faces_in_depth::test_every_built_face_... | raritan px3-5493 button cap | #1902 | lib |
| 44305440008 | #1910 | test_small_connector_plugs::test_the_census_of_composed_jacks_and_every_one_is_a_slot | common/rj11-jack count 3 vs 2, device not named | ? | lib |
| 44789347200 | #1926 | test_rack_side_solids_in_depth; test_built_faces_in_depth | apc/ar7721 | #1924 | lib |
| 44873137635 | #1939 | test_port_usable_records::test_the_port_records_hold_over_the_whole_library | opengear/om2224-24e-ddc, -10g-ddc C19 | #1922 | lib |
| 44932589497 | #1942 | test_cage_accepts::test_the_lift_census | a `ground` seat at -61.6 vs 3.4, device not named | ? | lib |

The light runs of the members, by batch (last light verdict before the batch
run; all `success`): #1507: 42108300530, 42101654514, 42075680966,
42121105628, 42095768734, 42110999114, 42115767556, 42125544997, 42097796834,
42098372016, 42099620040, 42119690731. #1534: 42131083638 ... 42162633118
(10 members). The full list for every batch is reproducible with
`gh run list --workflow gates.yml --branch <member head>`; no member light run
before any of the 20 batch runs had failed.

## Classification

| Class | Runs | Notes |
|---|---|---|
| Real, full-only (heavy test, members' light green) | 20 | all batch pull requests, 41 test cases, 22 distinct test files |
| Budget only | 3 | 41619239254, 42930717535, 43036780041 |
| Infrastructure | 2 | the nightly, 43694300431 and 43833184724 |
| Full failure a light run would have caught | 1 | #1400, 41661693851: `test_stroke_derive` is not heavy; the full run came first because the pull request was opened labelled, and the next light run (41667188954) failed only its own budget |

## Would a change-scoped selection have caught them?

Of the 20 runs:

- **15 runs**: every failure whose subject the log names is a device or
  component under `library/` that the batch changed. A selection that runs
  the library-wide heavy walks whenever `library/devices/` or
  `library/components/` changes would have caught all of these. A selection
  that only runs tests whose file or parameter names the changed device
  would have stopped 3 of them (#1571 and #1632 through their `asr9000`
  cases, #1578 through `test_layout_in_step`), each while missing the other
  failures in the same run, which would have surfaced one push later.
- **2 runs** fail on a changed file outside `library/`: #1677
  (`spec/tests/test_bay_seen_through.py`, caught by a meta-test that reads the
  test sources) and #1876 (`docs/cable-lay-design.md`, caught by a prose test
  over every doc). A path map would need entries for `spec/tests/**` and
  `docs/**`.
- **3 runs** (#1887, #1910, #1942) name no subject in the failed log, so
  whether the failing subject was in the changed paths is unproven; the tests
  are library-wide (lint baseline, jack census, lift census), so the scoping
  rule above would have run them anyway.

The pattern in short: the light tier misses things because the tests it
drops are the whole-library censuses and walks, and those are exactly the
tests a new device breaks. Over these four weeks, the two kinds of test that
caught the most were:

- **hand-kept census lists** (`test_small_connector_plugs`,
  `test_dc_barrel_plug`, `test_cards_by_interface`, `test_terminal_lugs`,
  `test_cage_accepts`): 14 cases. They fail because a new device adds a part
  the expected list does not name. A per-device form of these assertions
  would be both change-scopable and cheap.
- **"every port has a DCIM answer"** (`test_silent_drops`,
  `test_port_usable_records`, `test_dcim_mgmt_ports`): 7 cases, the same
  shape. They fail on a new port-class part with no export row.

## Limits

- Interaction between members was not ruled out by re-running members alone
  (no reruns were allowed); the claim is only that each named subject sits in
  one member's paths.
- A member's last light run is on its head before the batch; the coordinator
  can settle small edits in the batch itself, so the batch tree can differ a
  little from any member head.
- Some failed logs do not name the subject: the lint-baseline test prints
  only the last 800 characters of lint's output, the jack census and lift
  census assertions print counts or a seat id without the device, and the
  node TAP report for `rack-dcim-import` is cut to its tail. The junit
  artifacts were not downloaded.
- The run list for "all runs" stops at 1,000 runs (2026-11-04T05:30Z); the
  failure and cancelled lists cover the whole window.
