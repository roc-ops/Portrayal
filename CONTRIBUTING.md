# Contributing to Portrayal

Most contributions are a device: a YAML manifest that places components on the
faces of a piece of hardware, compiled into an SVG where every port, lamp, PSU
and bay is addressable. This page is the path from "I have a switch I want in
the library" to a merged pull request. It is written to fit in an afternoon for
a device whose components already exist, and to tell you early when yours will
take longer.

If you are here to change the compiler, the schemas or the kit instead, the same
gates apply; skip to [The gates](#the-gates).

## Before you start

You need Python 3.12, a POSIX shell and a browser. **macOS or Linux**: the build
gates are shell scripts, and `build.sh` runs one renderer per device under
`xargs -P`. Everything else is optional and only for intake (converting vendor
PDFs into figures), which the modelling guide covers.

```sh
git clone https://github.com/roc-ops/Portrayal.git
cd Portrayal
python3 -m venv .venv && . .venv/bin/activate   # a Homebrew or distro Python refuses a bare pip install
python3 -m pip install -e ".[test]"
./build.sh                       # lint, then compile every device into library/dist/
python3 tools/serve.py 8931      # then open http://localhost:8931/kit/index.html
```

**The editable install is not optional.** The tools are a package - `portrayal` -
and they import each other by name; before that they inserted their own directory
onto `sys.path` in fourteen spellings across 94 files. `pip install -e .` is what
makes `import portrayal` resolve, for `python -m portrayal lint` and for the
`python3 spec/tools/portrayal/....py` paths the rest of this file gives alike.
The extras are `[test]`, `[render]` (rasterising DCIM images), `[intake]` and
`[bench]`. `[render]` installs cairosvg, which needs the system cairo library
under it: `brew install cairo` on macOS, `apt install libcairo2` on Debian or
Ubuntu. Without it, `./publish.sh` stops at its first check; run
`./publish.sh --no-images` instead, which writes the exports without the
pictures.

`spec/tools/` is five directories and the split is what the gates run:

| | |
|---|---|
| `portrayal/` | the compiler - everything `build.sh`, `publish.sh` and CI reach, and nothing else |
| `dev/` | modelling probes, converters and one-offs; `python3 spec/tools/dev/<tool>.py --help` |
| `bench/` | measurement benchmarks, `pip install -e ".[bench]"` |
| `sweeps/` | corrective migrations, each paired with the lint rule that finds its work |
| `intake/` | vendor PDF, CAD and photo conversion, `pip install -e ".[intake]"` |

The dependency runs one way: the others may import the compiler and it imports
none of them, which a test asserts by walking the imports.

If you prefer a driver to a path, `python -m portrayal` wraps the gates:

```sh
python -m portrayal lint         # the library against the schemas
python -m portrayal lock         # what version bump your change needs
python -m portrayal build        # or `publish`, which adds the DCIM exports
python -m portrayal test         # the whole suite, as CI runs it; add -k <vendor>/<model> for yours
```

`./build.sh` is the check that your environment works. It lints the whole
library first and refuses to render anything if lint fails, so a clean build
means the tools and the data agree.

## The afternoon path

### 1. Claim the device

Open a [device request](https://github.com/roc-ops/Portrayal/issues/new?template=device-request.yml)
naming the vendor and model and saying you are modelling it. This is how two
people avoid building the same switch in the same week. Check
`library/devices/<vendor>/` first; if the model exists, you are improving it, not
adding it, and the request becomes a
[modelling defect](https://github.com/roc-ops/Portrayal/issues/new?template=modelling-defect.yml).

### 2. Stage the sources, outside the repository

Find the datasheet and the hardware installation guide, and any vendor gallery
images. Put them under `working/intake/<vendor>/<line>/`, which is gitignored,
and record each file and its URL in a `SOURCES.md` there. **Nothing vendor-made
is ever committed**: no PDF, CAD, stencil, photograph or figure. The manifest
carries the facts you read and cites where you read them; the documents stay on
your machine. If you have the hardware, the
[field-capture guide](docs/field-capture.md) says how to photograph and measure
it so the figures are usable.

### 3. Model it

The modelling guide is [`docs/modelling-a-device.md`](docs/modelling-a-device.md),
with [`docs/modelling-pitfalls.md`](docs/modelling-pitfalls.md) for when a figure
or a rule misbehaves. It walks the order the panel is
manufactured in: chassis and faces, then the holes punched in them, then the
printing, then the components seated in the holes; with a check at each stage.
Start from [`docs/device-template.yaml`](docs/device-template.yaml): copy it to
`library/devices/<vendor>/<model>/device.yaml` and replace every value. It has
each key a small fixed-port switch needs, with a comment saying what goes there,
and the test suite lints it so it stays valid.
The short version of what you will write:

- `chassis` dimensions and six `views`, each sized. A face with nothing on it
  says so in an `empty:` sentence rather than being left blank.
- `placements` of components from `library/components/` (`std/` for standard
  apertures, `common/` for parts shared across vendors, `<vendor>/` for the
  rest) and `bays` for anything field-replaceable, with what each bay `accepts`.
- `groups` that say what the ports, PSUs and fans are *for*, and `attrs` for
  the facts a DCIM wants.
- `provenance` for every figure: where it came from and how sure you are, using
  the vocabulary `datasheet`, `drawing`, `measured`, `photo-measured`,
  `registry`, `borrowed`, `estimated`, `known-wrong`. An `estimated` value is
  fine; an unlabelled one is not.
- `maturity`: `draft` while you work, `modelled` once every face is sourced,
  `verified` only when nothing in the assembly is estimated, components
  included. The linter holds you to the level you claim.
- `gaps`: what you could not find, with the reason. A gap you declare is a
  known unknown; one you leave silent looks like a finding.

### Reading what lint says

A clean tree reports a few thousand warnings. **That is the backlog, not your
change**, and its size is not the number to read. `library/lint-baseline.json`
records it, counted per file per rule, and every run ends with one of two lines:

```
LINT: no change against the baseline - every warning here was already in library/lint-baseline.json
LINT: 3 warnings NEW since the baseline (`--new-only` prints just the new ones; ...)
      +2   [L61] library/devices/acme/box/device.yaml
```

So the question "did I break something" is answered by the last line rather than
by running lint twice and diffing. `--new-only` prints just those warnings.

When you fix some, or add a device that legitimately brings its own, re-record:

```sh
python3 spec/tools/portrayal/lint.py --schemas spec/schemas --library library --update-baseline
```

and commit the result with your change. A baseline that has drifted from the tree
is worse than none - it reports phantom fixes and hides real additions - so a
test fails when the two disagree.

**A warning about a stock component is not yours either.** The parts under
`library/components/` that you place carry warnings of their own (an L97 on
the fan module, the PSU or an RJ45 jack, say), and lint names them when it
checks your device. If you did not edit the component, the warning was there
before you; the baseline line above says so. Fix it if you want to, as its own
change.

**A baseline is not a waiver.** It says "already true", not "decided". Where a
device genuinely will not satisfy a rule and somebody has worked out why, the
device says so and the reason is required:

```yaml
lint:
  waive:
    L44: >-
      the field is 100% buried in 2D and that is correct ... it is what punches
      the rear panel in 3D, which is what you see when a PEM is pulled.
```

Waived warnings are still counted and are printed with their reason under their
own heading - separated, never hidden. Reach for this only when the answer is
argued; the backlog belongs in the baseline where it stays visible.

### Which file you author

**`device.yaml`, unless the device already has a `layout.yaml` beside it.**

A face of 64 ports is four hundred lines that say the same thing sixty-four
times, so `spec/tools/portrayal/expand.py` can generate the placements, cutouts,
numerals and lamps of a regular block from a compact `layout.yaml` - about forty
lines for a face. Where a device has one, **the layout is the source and
`device.yaml` is generated**: edit the layout, re-run

```sh
python3 spec/tools/portrayal/expand.py library/devices/<vendor>/<model>/layout.yaml     --library library --schemas spec/schemas
```

and commit both. Editing the generated file instead is the one thing that breaks
this: `spec/tests/test_layout_in_step.py` re-expands every layout and fails if it
disagrees with the device beside it, because before that test existed both of the
library's layouts had silently drifted months behind - one still carrying a
registry figure the library removed, and one missing a key the schema had since
made required.

Thirty-five devices use one today, most of the Edgecore line. Adding a layout
to a device that has none is worthwhile where the face is regular and worth
nothing where it is not: expand.py passes longhand items through untouched
precisely so that an irregular block stays written out by hand.

A layout that has to reproduce a hand-written device byte for byte in its
compiled source says `whole-numbers: true` at its top level, because the
expander otherwise writes a position of 14 as `14.0` and the source hash moves
([modelling guide](docs/modelling-a-device.md)). `expand.py --check` cannot see
this, since it compares parsed values and `14` equals `14.0`.

Reuse before you build. Search `library/components/` for the part before
drawing it; a QSFP28 cage, an RJ45 jack or a C14 inlet almost certainly exists.
A new component needs a `contract.yaml` and a skin SVG drawn in millimetres;
the guide covers both, and the
[components README](library/components/README.md) says which namespace it goes
in and how it is named.

**Every port on a device must be usable: anything that takes a cable, cord,
plug, lug or pluggable is modelled as a connector part, and the library holds
something that plugs into it. The change that adds a connector adds its mate.
If no mate can exist, the connector says why in a sentence.**

The guide's [worked example](docs/modelling-a-device.md#every-port-is-usable)
shows a ground stud, its ring lug and the wire between them, and Gate 4b there
is the check.

### 4. Look at it

```sh
./build.sh --device <model>      # lint this device, render it, refresh the indexes
```

Open `http://localhost:8931/kit/index.html?device=<model>` beside your reference
at the same scale and say what you see. That page is the explorer: pick the
device, switch faces, and click a part to see what it is and where it came from.
It reads `library/dist/`, so `./build.sh --device <model>` above is what puts
your change in it. This sentence goes in the pull request: which figure you compared
against, at what scale, what agreed, what did not, and what you did about it.
"Looks right" is not the sentence; "front over the datasheet elevation at
2.2 px/mm, port pitch and PSU cut-out agree, the status lamp sits 0.6 mm low,
recorded as estimated" is.

A feature the reference shows is drawn. If no length, count or position is
printed, draw it from the picture and mark it estimated with the method (the
picture's scale, the count, how the position was read); that is how this library
states a stand-in. "Recorded as a gap" is not what you did about a feature the
reference shows. A face may draw less than its reference shows only where the
kit has no shape for the feature (say which shape is missing) or the picture is
too small to place it, and then the pull request asks the maintainer, in a
question, whether to leave it out; the answer is quoted in the pull request.

### 5. Run the gates

In this order, because the second one asks a question the third one erases:

```sh
./build.sh --device <model>                               # lint clean
python3 spec/tools/portrayal/devicelock.py --library library   # read what it says
```

The lock check compares your device to its own
`library/devices/<vendor>/<model>/device.lock.json` as committed and says what
version bump the change needs: a patch for wording and
provenance, a minor for something added, a major for geometry or ids that
moved. Bump `version:` in `device.yaml` accordingly, run the check again until
it reports zero findings, and only then:

```sh
python3 spec/tools/portrayal/devicelock.py --library library --update
./publish.sh --no-images                                  # build + DCIM exports
python3 -m pytest spec/tests -q -n auto -k <vendor>/<model>   # after publish; it skips without dist/
```

For a change that needs no rendered drawing (wording, provenance, metadata,
anything the exports carry that a picture does not show),
`python3 spec/tools/portrayal/preflight.py --write-exports` writes the same
exports in about a minute with no build, and deletes an export nothing writes
any more. It renders nothing, so look at the drawing with
`./build.sh --device <model>` as step 4 says, and it leaves the gitignored
pictures under `library/exports` as they are. CI's "exports are current" step is
still the gate: if it disagrees with the tool, `./publish.sh --no-images` is
right.

**Expect skips, and know which kind.** Most of the suite reads the build in
`library/dist/`, so on a tree that has not been built it skips several hundred
tests rather than failing them: run `./build.sh` (or `./publish.sh`) first. A
handful also skip on a built tree, each with its reason: most compare against
reference images that are not in this repository, and one or two look for a
part the library does not have yet. `-rs` prints the reasons. If most of what
you selected skipped, there is no build, not a clean run.

`-n auto` runs the suite on every core, as CI does. Serially it takes about
three times as long.

To run every library-wide sweep against **one** device - the equivalent of
`./build.sh --device` for the suite:

```sh
python3 -m pytest spec/tests -q -n auto -k juniper/mx204
```

The sweeps are parametrised over the library with the device's slug as the test
id (`libdata.each_device()`), so a failure names the device in the id and the
rule in the message rather than handing you a list of slugs and a test name.

**That, with every test file your change adds or edits, is the local run.**
The whole suite is CI's: the light tier runs on every push and the rest before
the merge ("The gates", below), and a local copy of it only repeats that
work, at twenty minutes or more on one machine.
The tests that count the whole library, such as a census a new device has to
join, answer there. For a component, select `-k <ns>/<part>` and every device
the lock check named, since those are the devices the change reaches:
`-k "<ns>/<part> or <vendor>/<model> or ..."`.

Commit the regenerated `device.lock.json` and `library/exports/` with your
change. CI fails on a stale export. The build also writes
`library/components/CATALOGUE.md`, the one-page list of every component; it is
gitignored and is not committed.

`--update` rewrites **only the devices whose fingerprint moved** - usually the
one you edited, plus any that seat a component you bumped - so `git status` is
the list of what changed rather than one 906 KB file you have to take on trust.
The one-file view is a build output at `library/dist/devices.lock.json`, for a
consumer outside the checkout; it is derived, so it cannot drift.

### 6. Open the pull request

One device per pull request. Run [preflight](#preflight-before-you-ask-for-review)
first. The
[template](.github/PULL_REQUEST_TEMPLATE.md) asks for the sources, the
maturity you claim, the matched-scale comparison sentence, the gates you ran,
and the merge danger. A reviewer reads that before the diff.

#### The changelog entry

A change that a consumer outside the repository could notice gets an entry,
and the entry goes in a **new file under [`changelog.d/`](changelog.d/README.md)**,
named after the branch or topic, not in `CHANGELOG.md`. The file holds the
entry under `### Added`, `### Changed`, `### Removed` or `### Fixed`, written
the way `CHANGELOG.md` writes its entries. Every pull request used to add its
entry at the same place in `CHANGELOG.md`, so any two conflicted; a file no
other pull request touches cannot. The fragments are folded into
`CHANGELOG.md` when a version is cut, and a test checks each one on every run:

```sh
python3 spec/tools/portrayal/changelog.py --check   # the fragments are well formed
python3 spec/tools/portrayal/changelog.py --show    # CHANGELOG.md with them folded in
```

#### Merge danger

Most changes here are **two-way doors**: if one turns out wrong, a revert puts
things back and nobody outside the repository has to do anything. A new device
in its own directory is the usual case. Those merge on green gates.

A few are **one-way doors**. Something outside the repository has already
acted on the change by the time anyone notices it was wrong, so a revert does
not undo it. The pull request says which it is, and a one-way door waits for
the maintainer to read it. It is one-way if any of these is true:

- **The lock asks for a major bump** on any device or component. A major means
  something a consumer may already hold has changed under it: an id, a bay or
  a ref has gone, or a slot has moved with its id unchanged.
- **A component is renamed or removed,** or a bay stops accepting a ref. A
  rename with no change to the drawing still costs a major on every device
  that seats the part.
- **A committed export is renamed or removed,** or a port name or interface
  type in one changes. A DCIM that has already imported the old document keeps
  the old data; its changelog entry marks it as breaking for data already
  imported.
- **The manifest format, a schema key or a lint code is removed, renamed or
  changes meaning.** [`docs/format-stability.md`](docs/format-stability.md)
  has the rules.
- **The change publishes something:** a kit release, a tag. A published
  version cannot be withdrawn from whoever installed it.
- **It changes how changes are checked or merged:** a workflow, the merge
  script, a repository setting.
- **It raises a number in `spec/test-budget.json`, or re-records
  `spec/test-budget-reference.json`.** The budget is what keeps a pull request
  push quick and the suite from growing unseen, and the reference is the run
  its numbers are read against. Changing either decides that every later
  change pays for the growth, so the maintainer makes that decision.

Beside the door, say the **blast radius**: who notices if it is wrong. One
device, every device that seats a part, DCIM data already imported, kit
consumers, CI only.

#### Review

A change is reviewed against
[`docs/review-standards.md`](docs/review-standards.md) before it merges. The
standards are the judgements no gate can make, and they are read at review,
not while building. The reviewer fixes what it finds and commits the fix; a
comment is for a question only the author or the maintainer can answer.

The maintainer merges once the `gates` check is green. Anything under
`library/exports/` or `library/dist/` is generated; a review comment on one of
those files is fixed in the source it came from.

How a merge happens now, which is a set of ready pull requests tested together
once on a `train/` branch before the maintainer merges them in order, is in
[`docs/merging.md`](docs/merging.md). Other maintainer notes are in
[`docs/maintainers.md`](docs/maintainers.md).

## Preflight, before you ask for review

Most second review rounds are sent back for something mechanical: exports not
regenerated, a new skip reason the allow-list does not carry, a local path in a
committed file. One command checks those against your diff in seconds, without
a build or the suite:

```sh
python3 spec/tools/portrayal/preflight.py              # against origin/main
python3 spec/tools/portrayal/preflight.py --base <ref> --json   # for an agent
```

It compares the working tree, untracked files included, with the merge base and
prints PASS or FAIL per check, with the command that fixes each failure. It
exits non-zero if any check fails. Two checks, `prose` and `conformance`, are
advice: they print PASS or WARN, and a WARN does not change the exit status.

When `exports` fails on a change that needs no rendered drawing,
`preflight.py --write-exports` writes the exports the check expects, without a
build; commit `library/exports` after it. It renders nothing, and CI's
"exports are current" step is still the gate.

| Check | Fails when |
|---|---|
| `exports` | the DCIM exports regenerated from your tree differ from `library/exports/`, or a regenerated export is not committed |
| `skips` | a `pytest.skip`, `skipif` or `importorskip` you added gives a reason [`spec/allowed-skips.txt`](spec/allowed-skips.txt) does not allow. The only other reasons accepted are, word for word, the few that name what CI always provides: `node not installed`, `npm not installed`, and `<output> not built` where `<output>` is `library/dist`, `library/exports`, `dist` or an index build.sh writes (`devices.json`, `components.json` and the rest), optionally followed by `- run ./build.sh` or `./publish.sh` and then `: <value>`. A runtime value as the subject (`f"{part} not built"`) is not accepted, because on CI it is a part name |
| `private` | a line you added has a machine path, a private address or a personal email: the patterns of `test_no_internal_hosts.py` |
| `changelog` | `library/`, `spec/` or `kit/` changed with no `changelog.d/` fragment, or a fragment is malformed |
| `devicelock` | `devicelock.py` has findings, or a lock you re-recorded no longer matches the bump against the lock on the base. CI's `lint` job runs that comparison on a pull request (`devicelock.py --library library --base <commit>`) |
| `lint` | lint on the devices you touched and every device that seats a component you touched, plus the library-wide rules a `--device` run skips (L89 when what reaches a component major can have changed), has an error or a warning `library/lint-baseline.json` does not carry |
| `kit` | `kit/` changed and `npm test` fails, or a `spec/tests/*_js.py` test that names a changed kit module fails |
| `prose` | never. It warns when a `device.yaml` or `contract.yaml` you changed has a sentence of more than 25 words that the merge base does not have, in a `description` (device, configuration or component) or a string under `attrs` |
| `conformance` | never. It warns when a device or component file you changed has no part conformance report from this tree: `library/dist/part-conformance.json`, which `spec/tests/test_part_conformance_report.py` writes after a build, is missing or older than the change |

**Do not bump the kit version in a pull request; add a changelog fragment. The
version is bumped when the kit is published.** Parallel pull requests that each
bumped `kit/package.json` collided on the same line. `docs/maintainers.md`
says how the publish bumps it.

**New prose follows Simplified Technical English.** A `description` and the
strings under `attrs` are copied into the DCIM exports, where someone who never
saw the drawing reads them. Write new and changed text in the manner of
ASD-STE100: one topic to a sentence, the active voice, and no sentence over 25
words. The `prose` check counts only the last of those. A sentence the base
already holds, word for word, is not reported, so nobody is asked to rewrite
the text that was there first. Words quoted from a vendor stay verbatim and
are not counted (L107 already limits a quotation to 25 words). Gap notes and
`provenance` are not read. The count is approximate. An abbreviation such as
"e.g." can end a sentence early, a block of lines with no full stops reads as
one sentence, and a renamed component reports again the text it copied.

A change lint cannot scope to devices (a schema, a listing, a lab, lint
itself) gets the full lint, which takes about a minute longer. Preflight is
not a gate and does not replace the steps below: CI still builds, publishes and
runs the suite.

## The gates

Every pull request, device or not, passes the same checks: `lint`, `publish`
(build + exports), the `devicelock` check, "exports are current", and `pytest`.
CI builds once and runs the suite in parallel shards against that build, and
it proves the shards between them ran every collected test exactly once.

**The suite has two tiers.** A push to a pull request runs the light tier,
every test not marked `heavy`, and its verdict is the check `light suite`.
Heavy tests are the few hundred functions a full run measured at five seconds
or more. The whole suite runs before a merge, when the maintainer or the
merge agent labels the pull request `full-gates` (`gh pr edit <number>
--add-label full-gates`; every later push runs it too), and every night
on `main`. Only that full run reports `build`,
the check branch protection requires, so a pull request shows `build` as
expected until it has had one. A pull request from a fork runs the whole
suite on every push, since nobody can start a run on a fork's branch. Both
tiers are held to `spec/test-budget.json`: a tier over its summed seconds, or
a new light-tier test function of five seconds or more, fails the run. A slow
test can be made cheaper, or marked `@pytest.mark.heavy`; it then still
counts against the full budget. Locally you run
the part of it your change reaches (above). CI runs the steps in that order because its lock check only has to confirm that the
lock you committed matches the tree. Locally the lock step comes earlier, as
step 5 shows: the check must see the lock *before* you regenerate it, or the
bump it would have asked for is lost, and publish comes *after* the bumps
because a version change alters the exports. Both orders end in the same
state, and CI verifies that they did.

After the suite, CI reports **what the tests cost**. The job summary lists the
slowest test files, and against the newest merged pull request's run it flags a
new test that takes five seconds or more, a file that slowed, and a suite that
grew by three per cent. A flag does not fail the run. It is a question for the
review: whether the test is worth its time, and whether a lint rule or a cheaper
fixture would answer the same thing. To see the same figures locally:

```sh
python3 -m pytest spec/tests -q -n auto --junitxml /tmp/junit.xml
python3 spec/tools/portrayal/suite_times.py /tmp/junit.xml
```

## An overlay library: your own devices without a fork

An overlay is a second library, kept in another folder (and another
repository), that is built on top of this one. A downstream project that keeps
devices of its own does not have to fork Portrayal for them. It keeps a folder
shaped like `library/` (`devices/<vendor>/<model>/`, and `components/` for any
part of its own), draws its devices from the public parts, and builds it with
this checkout's tools:

```sh
./build.sh --overlay-library ../my-library --overlay-out ../my-library-dist
```

The output folder is resolved through `python3`, so the build runs on macOS
with no GNU coreutils, and the folder need not exist yet.

The build lints the overlay's files, renders its devices against the public
components plus its own, and writes `devices.json`, `components.json`, each
device's `configs.json` and faces, and `rack.json` to `--overlay-out`. It reads
and writes nothing else: `library/dist` is the same bytes with and without an
overlay, and the overlay's dist holds only what the overlay adds.

An overlay adds and never replaces. A device name, a device folder, a part ref
or a listing that the public library already has is refused before anything is
drawn, with both files named. The overlay's lock (`device.lock.json`) counts
the public parts its devices seat, so a public part that moves asks for the
bump. `python3 spec/tools/portrayal/devicelock.py --library ../my-library
--below library` checks it, and `--update` records it.

To check one proposed device quickly, lint it as an overlay with `--scoped`:

```sh
python3 spec/tools/portrayal/lint.py --schemas spec/schemas --library library \
  --library ../proposal --only-root ../proposal --scoped
```

A scoped run looks up only the components the proposal names and what those
compose, by ref. It gives the proposal's files the same findings as the full
overlay lint, less the rules it skips. It skips the lock check (L53), which
hashes every component in the library, and the `library` rules in
`--list-rules` whose answer needs the rest of the library. Two `library` rules
still run, because they are about the proposal's own folder: L55 (its vendor
is registered) and L89 (each component it writes is seated). The output names
each rule it skipped. A skipped rule has not passed, so the build's overlay
lint is still the one that passes a library. Two reads still cover the whole
library: L62's vocabulary of connector words, and the accept list that a slot
or bay naming an `interface` is checked against (L6, L114), which is found by
reading every contract.

The kit loads the two dists side by side. Give `createShell`, `createViewer`,
`loadCatalog` and `loadSlots` a list, `[publicDist, overlayDist]`, where they
took one: a later root adds devices and parts, and an id in two roots is an
error naming both. In the explorer, `kit/index.html?overlay=<path to the
overlay's dist>` does the same. The example in
`spec/tests/fixtures/overlay-example/` is one made-up device
(`example/overlay-switch`) and what the tests build.

An overlay's own vendor folder warns L55 until `spec/schemas/vendors.yaml`
knows it. Only the devices, components and rack indexes are written to an
overlay's dist; the other indexes (labs, gaps, vendors, listings) and the DCIM
exports are not built for it.

## Commits

One sentence that says what is true after the change, optionally prefixed with
a scope: `mx204: the rear fans are three bays, not one placement`. The body
says why, when why is not obvious. Sign off every commit (`git commit -s`): the
project accepts contributions under the
[Developer Certificate of Origin](https://developercertificate.org/), and the
sign-off is your statement that you may submit the work under Apache-2.0. There
is no CLA.

## Lists many changes add to

A new maker, a new connector key or a part the exporter must name is one entry
in a list every such change edits: `spec/schemas/vendors.yaml`,
`spec/schemas/connectors.yaml` and the tables in
`spec/tools/portrayal/dcim_registers.py` (`NOT_A_DCIM_PORT`,
`MGMT_NOT_A_DCIM_PORT`, `PART_OUTLET`, `OUTLET_LABEL`, `POWER_LABEL`).
[`.gitattributes`](.gitattributes) marks those three files `merge=union`, so
two pull requests that each add an entry at the same place both keep theirs and
need no merge of main.

- Add the entry and change nothing around it: an edit to an existing entry that
  another pull request also touches is still an ordinary conflict, and a union
  merge of two edits of one entry leaves a duplicate that
  `spec/tests/test_shared_lists_merge.py` fails on.
- Put logic in `dcim_export.py`. `dcim_registers.py` holds `NAME = <literal>`
  tables only, because a union merge of two edits of one function would glue
  them together without a conflict.
- Write an entry once. A key written twice in any of the three files fails the
  same test.

## What will not be merged

- Vendor material in any form, including a figure "just for reference".
- A figure with no provenance, or a `verified` device with an `estimated`
  value anywhere in its assembly.
- Serial numbers, MAC addresses, IP addresses, hostnames or SNMP communities in
  a dump or a note. Dumps are committed sanitised, with those fields emptied.
- A pull request that touches a generated file by hand.

## Where to ask

Open an issue. There is a form for a device request, a modelling defect and a
tooling bug; anything else can be a blank issue. Design questions about the
format itself are welcome; look at the open issues under milestone
"2 · Format reconciliation" first, since the question may already be there.
