#!/usr/bin/env bash
# Build what the tests, the linter and the viewer read: rendered device SVGs
# and the JSON indexes. NOT the DCIM exports - see publish.sh.
set -euo pipefail
# the caller's folder, for the overlay paths below: they are given relative to
# where the caller stands, and this script moves to the checkout next
CALLER_PWD="$PWD"
cd "$(dirname "$0")"
# Every stage below runs a tool by path, and by path the tools import whichever
# checkout was pip-installed, not this one. This pins them here and stops the
# build if anything still resolves elsewhere (#561).
. spec/tools/toolchain.sh
# `--fast` renders only what changed. FULL IS THE DEFAULT and stays that way:
# a staleness check that is wrong produces a drawing that looks fresh and is
# believed, which is worse than a slow build, so the gate does not depend on it.
# The dependency walk errs the other way - all of a component's skins count,
# and so does the renderer itself - so `--fast` rebuilds more than it must.
#
# `--device NAME` is the edit-check loop: lint that device against only the
# components it reaches, re-render just it, and refresh the indexes so the
# viewer is consistent. Repeatable.
#
# `--overlay-library DIR --overlay-out DIR` builds an OVERLAY instead of the
# public library: a second library, in another folder, whose devices use this
# one's parts (spec/tools/portrayal/overlay.py says why it can only add). See
# the overlay branch below.
FAST=0
DEVSEL=()
OVERLAY=""
OVERLAY_OUT=""
abs() { case "$1" in /*) printf '%s\n' "${1%/}" ;; *) printf '%s\n' "${CALLER_PWD%/}/${1%/}" ;; esac; }
while [ $# -gt 0 ]; do
  case "$1" in
    --fast|-f) FAST=1; shift ;;
    --device) DEVSEL+=("$2"); FAST=1; shift 2 ;;
    --overlay-library) OVERLAY="$(abs "$2")"; shift 2 ;;
    --overlay-out) OVERLAY_OUT="$(abs "$2")"; shift 2 ;;
    --) shift; break ;;
    *) break ;;
  esac
done

# THE OVERLAY BUILD REPLACES THE PUBLIC ONE, IT DOES NOT FOLLOW IT. It lints the
# overlay (only its files; the public library has its own run), renders the
# overlay's devices against the public parts plus the overlay's own, and writes
# the overlay's indexes - devices.json, components.json, each device's
# configs.json, rack.json - to --overlay-out and nowhere else. library/dist is
# never read or written, so it is the same bytes with and without an overlay;
# the kit reads the two dists side by side (kit/dist.js).
if [ -n "$OVERLAY" ] || [ -n "$OVERLAY_OUT" ]; then
  if [ -z "$OVERLAY" ] || [ -z "$OVERLAY_OUT" ]; then
    echo "--overlay-library and --overlay-out go together" >&2; exit 2
  fi
  if [ $# -gt 0 ] || [ "$FAST" = 1 ]; then
    echo "an overlay build is always whole and writes only --overlay-out: no --fast, --device or out folder" >&2
    exit 2
  fi
  if [ ! -d "$OVERLAY" ]; then echo "--overlay-library $OVERLAY is not a folder" >&2; exit 2; fi
  here="$(pwd -P)"
  # python3, not `realpath -m`: -m (a folder that does not exist yet) is GNU only
  real_out="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$OVERLAY_OUT")"
  real_ov="$(realpath "$OVERLAY")"
  if [ "$real_out" = "$real_ov" ] || [ "$real_out" = "$here" ] \
     || [[ "$real_out/" == "$here/library/"* ]] || [[ "$real_ov/" == "$real_out/"* ]] \
     || [[ "$here/" == "$real_out/"* ]]; then
    echo "--overlay-out $OVERLAY_OUT must be a folder of its own: not the overlay, not inside library/, not a parent of either" >&2
    exit 2
  fi
  python3 spec/tools/portrayal/overlay.py check --library library --overlay "$OVERLAY"
  if [ "${NO_LINT:-0}" != 1 ]; then
    python3 spec/tools/portrayal/lint.py --schemas spec/schemas --library library \
      --library "$OVERLAY" --only-root "$OVERLAY"
  fi
  # a previous overlay build is replaced; any other folder is not ours to empty
  if [ -e "$OVERLAY_OUT" ] && [ -n "$(ls -A "$OVERLAY_OUT")" ] && [ ! -f "$OVERLAY_OUT/.overlay-build" ]; then
    echo "--overlay-out $OVERLAY_OUT is not empty and holds no earlier overlay build; refusing to empty it" >&2
    exit 2
  fi
  rm -rf "$OVERLAY_OUT"
  mkdir -p "$OVERLAY_OUT"
  JOBS="${JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)}"
  python3 -c "
import sys
from portrayal import lint, render
lint._id_corpus(sys.argv[1:])
render._pluggable_candidates(sys.argv[1:])
" library "$OVERLAY"
  if compgen -G "$OVERLAY/devices/*/*/device.yaml" >/dev/null; then
    ls "$OVERLAY"/devices/*/*/device.yaml \
      | xargs -P "$JOBS" -I{} python3 spec/tools/portrayal/render.py {} \
          --library library --library "$OVERLAY" --out "$OVERLAY_OUT" >/dev/null
  fi
  pids=()
  python3 spec/tools/portrayal/devices_index.py --library library --library "$OVERLAY" \
    --only-root "$OVERLAY" --out "$OVERLAY_OUT" &
  pids+=("$!")
  python3 spec/tools/portrayal/components_index.py --library library --library "$OVERLAY" \
    --only-root "$OVERLAY" --out "$OVERLAY_OUT" &
  pids+=("$!")
  for pid in "${pids[@]}"; do wait "$pid"; done
  python3 spec/tools/portrayal/rack_index.py --dist "$OVERLAY_OUT"
  cp LICENSE NOTICE "$OVERLAY_OUT"/
  # the mark that this folder is an overlay build, so a rebuild may replace it
  echo "built by build.sh --overlay-library" > "$OVERLAY_OUT/.overlay-build"
  echo "built overlay $OVERLAY: $(ls "$OVERLAY_OUT" | wc -l | tr -d ' ') files -> $OVERLAY_OUT"
  exit 0
fi
OUT="${1:-library/dist}"

# Lint first. A broken manifest used to render as an empty or partial dist that
# looked like a successful build - failing here instead means that cannot happen.
#
# `--no-lint` IS FOR ONE CALLER AND IT SAYS SO. CI runs lint as its own job
# before this one starts, so linting again here is the same answer bought twice
# at 27s a time, and a third time inside `test_lint_green` (#183). Nothing else
# should pass it: locally the whole point is that a bad manifest never reaches
# the renderer, and skipping the check to save half a minute is how the partial
# dist that looked successful came back.
if [ "${NO_LINT:-0}" != 1 ]; then
  LINTSEL=()
  for d in ${DEVSEL+"${DEVSEL[@]}"}; do LINTSEL+=(--device "$d"); done
  python3 spec/tools/portrayal/lint.py --schemas spec/schemas --library library \
    ${LINTSEL+"${LINTSEL[@]}"}
fi
STALE=()
if [ "$FAST" = 1 ]; then
  STALE=(--if-stale)
else
  rm -rf "$OUT"
fi
# ONE PROCESS PER DEVICE, RUN IN PARALLEL. Each device renders from its own
# manifest and writes its own files, so nothing here shares state and the loop
# was serial only because it was written as one. 21 devices went 9.3s -> 1.5s on
# a 12-core box; the gap widens with every device added.
#
# `-P 0` would use as many workers as there is work, which on a few hundred
# devices means a few hundred interpreters at once. Capped at the core count.
JOBS="${JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)}"
device_list() {
  if [ ${#DEVSEL[@]} -eq 0 ]; then
    ls library/devices/*/*/device.yaml
  else
    for d in "${DEVSEL[@]}"; do ls library/devices/*/*/device.yaml | grep -- "$d"; done
  fi
}
# WARM THE RENDERS' SHARED CACHES ONCE, BEFORE THE PARALLEL WAVE (#544). Every
# render reads L62's vocabulary (#542) and the pluggable candidate selection
# (#543) from a disk cache keyed by the library's content. From an empty cache -
# CI's, every run, since NO_LINT=1 skips the lint pass that would otherwise
# have filled it - the first $JOBS renders all start before any of them has
# written an entry, so each computes the same answer. This computes it once,
# with the functions the renders call and on the roots they are given. It
# changes no output: a warm cache answers exactly what a cold one computes,
# and if the cache cannot be written the renders simply compute as before.
python3 -c "
import sys
from portrayal import lint, render
lint._id_corpus(sys.argv[1:])
render._pluggable_candidates(sys.argv[1:])
" library
device_list \
  | xargs -P "$JOBS" -I{} python3 spec/tools/portrayal/render.py {} \
      --library library --out "$OUT" ${STALE+"${STALE[@]}"} >/dev/null
# The six index passes each walk the whole library and each writes its own
# file - devices.json, components.json, labs.json, gaps.json, comparable-facts.json, and
# vendors.json + listings.json - and none reads another's output, so they were serial
# only by habit. Together they were 8.5s of a 17.8s build, the largest single
# block once lint was fixed.
#
# `wait` without a guard would report success even if one of them failed, so
# each pid is waited on by hand and the first non-zero exit stops the build.
pids=()
for ix in devices_index components_index labs_index gaps_index registry_index comparable_index; do
  python3 "spec/tools/portrayal/$ix.py" --library library --out "$OUT" &
  pids+=("$!")
done
# THE COMPONENT CATALOGUE, beside the indexes because it is one more walk of the
# library that reads nothing they write. It goes to library/components/, where
# the components README sends a contributor, and not into "$OUT": it is a page
# for whoever is about to draw a part, not something a consumer of the dist
# reads. Gitignored, so a build is what keeps it current.
python3 spec/tools/portrayal/components_catalogue.py --library library \
  --out library/components/CATALOGUE.md &
pids+=("$!")
# THE CABLE TYPES, from spec/schemas/cable-types.yaml: no library walk at all,
# so it runs beside the others and reads nothing they write.
python3 spec/tools/portrayal/cable_types_index.py --schemas spec/schemas --out "$OUT" &
pids+=("$!")
# THE DIN RAIL PROFILES, from spec/schemas/din-rails.yaml: the same, no library walk.
python3 spec/tools/portrayal/din_rails_index.py --schemas spec/schemas --out "$OUT" &
pids+=("$!")
# THE BROWSER BUNDLE OF THE TOOLS, for `@portrayal/kit/proposal` (#1948): the
# tools, the schemas and one file per component, which the Add a device page's
# Pyodide fetches as a proposal names them. Built here so the tools a visitor
# runs are the ones this library shipped with. Reads the library, writes only
# "$OUT/proposal".
python3 spec/tools/portrayal/proposal_bundle.py --library library --schemas spec/schemas --out "$OUT" &
pids+=("$!")
# THE LINT RULES, from lint.py's own rule table: code, scope, rule, why, fix
# and severity, for the site's rule page. No library walk either.
python3 spec/tools/portrayal/lint.py --list-rules --json --out "$OUT/lint-rules.json" &
pids+=("$!")
for pid in "${pids[@]}"; do wait "$pid"; done
# THE TWO PROMPTS OF ADD A DEVICE (#1952) read components.json, vendors.json,
# standards.json and the bundle's library.json, so they run after all four exist:
# proposal/prompt-1.txt and proposal/prompts.json, from the library and the
# modelling guide, never kept by hand.
python3 spec/tools/portrayal/proposal_prompts.py --dist "$OUT"
# THE BUILD STAGES OF ADD A DEVICE (#1986): proposal/stages.json, from
# spec/schemas/build-stages.yaml and the modelling guide's stage sections, for
# the kit's staged build. The checkout command reads the same two files.
python3 spec/tools/portrayal/proposal_stages.py --out "$OUT"
# THE RACK CATALOGUE reads devices.json and the compiled faces, so it runs
# after both exist: rack.json, which the kit's rack/catalog.js loads.
python3 spec/tools/portrayal/rack_index.py --dist "$OUT"
# THE LOCK, ASSEMBLED. Each device carries its own `device.lock.json` beside its
# manifest (#182); this is the one-file view, for a consumer outside the
# checkout that wants the whole picture in one fetch - the same reason
# devices.json is here. Derived, so it cannot drift from the sources.
python3 -c "
import pathlib, sys
from portrayal import devicelock
devicelock.aggregate(pathlib.Path('library'), pathlib.Path(sys.argv[1]) / 'devices.lock.json')
" "$OUT"
# THE DCIM EXPORT IS NOT PART OF THIS BUILD, and used to be half of it: 39
# seconds against 41 for everything else, on a stage whose output exactly one
# test reads and nothing on the page does. `./publish.sh` is this plus the
# exports, and is what runs when the artifacts are published.
# The dist is the artifact set a consumer takes without a checkout, and
# Apache-2.0 asks a redistribution to carry the NOTICE. So it travels with it.
cp LICENSE NOTICE "$OUT"/
echo "built $(ls "$OUT" | wc -l | tr -d ' ') files -> $OUT"
