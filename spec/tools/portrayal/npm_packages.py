#!/usr/bin/env python3
"""Split a published build into the npm packages it ships as (#528).

ONE PACKAGE PER DEVICE, because one package for the library cannot be: jsDelivr
serves a package of at most 50 MB and `library/dist` is several times that. A
vendor, or a vendor's family, is bounded by nothing - UfiSpace alone was 92 MB
and grows with every model - and a family package would have to be split and
renamed under its consumers the day it outgrew the limit. A device is bounded
by itself. So:

- `@portrayal/<vendor>-<device>` - one device: its `configs.json`, its
  `source.json` and each distinct face (#665) with its `.elements.json` (#727).
  The default-configuration copies (`<device>.<view>.svg` and its elements
  file) are left out; `configs.json` names the default and `files` finds its
  faces.
- `@portrayal/components-<namespace>` - the component skins of one namespace,
  which every device shares. One package for all of them had no ceiling: it
  was the largest package and grew with every component added, and it moved,
  whole, with any one skin. A namespace is bounded by its vendor.
- `@portrayal/racks-<vendor>-<name>` - one rack product (`kind: rack`, #935):
  the compiled product and the schema it was checked against. A rack is bounded
  by itself, as a device is. Every new one counts against npm's quota of new
  packages (see RATE_LIMIT_WAITS).
- `@portrayal/index` - the portfolio: the library-wide JSON (`devices.json`,
  `components.json`, `rack-products.json` and the rest, written without
  indentation and less `devices.lock.json`) and `packages.json`,
  which says which package and version holds each device, component namespace
  and rack, and a vendor -> family -> device tree to browse by. The vendor and
  family are how a reader finds a device, not how it ships.

EACH PACKAGE HAS ITS OWN VERSION, NOT THE DEVICE'S. devicelock deliberately does
not hash rendered output, so a toolchain change moves every face of every
device without moving a device version - and npm will not take new bytes under
a version it already holds. A package is versioned from what npm holds for it
now (`--from-registry`, read off each package's latest package.json - the only
record of what is out; nothing local is trusted to know): an unchanged digest
keeps the version and is not published again; a changed one bumps it by the
largest thing that changed:

- the dist `contract` - breaking;
- the device's own version - the same level as the device moved;
- anything else (a re-render, a new component, a regenerated index) - a fix,
  which is always a patch.

A breaking change is a minor below 1.0 and a major from it, as #449 promises
for the format. A package's first version is its device's version; the
components and the index start at 0.1.0.

Without `--from-registry` every package is versioned as if it had never been
published. That is what publish.sh runs, to lay the packages out and fail on
one over the size limit; it publishes nothing, and `--publish` refuses to run
without the registry's state.

Every package carries `LICENSE` and `NOTICE`: Apache-2.0 asks a redistribution
to carry the NOTICE, which is why build.sh copies both into dist.
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCOPE = "@portrayal"
REPO = "git+https://github.com/roc-ops/Portrayal.git"
LICENCE_FILES = ("LICENSE", "NOTICE")
# jsDelivr's documented package limit. A package over it is not served at all,
# so the build fails rather than ship one; WARN_MB is the headroom to notice.
LIMIT_MB = 50
WARN_MB = 25
FIRST = "0.1.0"
# the `portrayal` keys that carry the version of the one thing a package holds
VERSION_KEYS = ("device-version", "rack-version")
# the npm name rules a generated name has to meet (lowercase, url-safe, <=214)
_NPM_NAME = re.compile(r"^@portrayal/[a-z0-9][a-z0-9._-]*$")


# ---- versions --------------------------------------------------------------

def _parse(v):
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", str(v))
    if not m:
        raise ValueError(f"not a plain semver version: {v!r}")
    return tuple(int(x) for x in m.groups())


def moved(old, new):
    """How far a version moved: 'major', 'minor', 'patch', or None."""
    a, b = _parse(old), _parse(new)
    for level, x, y in zip(("major", "minor", "patch"), a, b):
        if x != y:
            return level
    return None


def bump(version, change):
    """`version` bumped for a change that is 'breaking', 'additive' or 'fix'.

    Below 1.0 a caret range pins the minor, so a breaking change moves the
    minor and everything else the patch. From 1.0 it is ordinary semver.
    """
    major, minor, patch = _parse(version)
    if major == 0:
        return f"0.{minor + 1}.0" if change == "breaking" else f"0.{minor}.{patch + 1}"
    if change == "breaking":
        return f"{major + 1}.0.0"
    if change == "additive":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


_RANK = {"fix": 0, "additive": 1, "breaking": 2}
_BY_LEVEL = {"major": "breaking", "minor": "additive", "patch": "fix", None: "fix"}


def next_version(prev, digest, contract, device_version=None, first=FIRST,
                 key="device-version"):
    """(version, changed) for a package against what it last published.

    `prev` is that package's entry in the previous state, or None if it has
    never been published. `device_version` is the version of the one thing the
    package holds - a device's, or a rack's (`key` is `rack-version` then).
    """
    if not prev:
        return (device_version or first), True
    if prev["digest"] == digest:
        return prev["version"], False
    change = "fix"
    if prev.get("contract") != contract:
        change = "breaking"
    if device_version and prev.get(key):
        dev = _BY_LEVEL[moved(prev[key], device_version)]
        change = max(change, dev, key=_RANK.get)
    return bump(prev["version"], change), True


# ---- content ---------------------------------------------------------------

def digest(files, meta=None):
    """One digest over a package's payload: each file's path and bytes, and
    the `portrayal` block of its package.json (the device's version, the
    contract), so a package whose description moved is republished even when
    no file did.

    The rest of package.json is not part of it - it carries the version, which
    is what the digest decides.
    """
    h = hashlib.sha256(json.dumps(meta or {}, sort_keys=True).encode())
    for rel, src in sorted(files.items()):
        h.update(rel.encode() + b"\0" + hashlib.sha256(Path(src).read_bytes()).digest())
    return h.hexdigest()


def device_files(dist, name):
    """{published path: source} for one device's package."""
    out = {f"{name}.configs.json": dist / f"{name}.configs.json",
           f"{name}.source.json": dist / f"{name}.source.json"}
    idx = json.loads((dist / f"{name}.configs.json").read_text())
    for c in idx["configs"]:
        for f in c.get("files", {}).values():
            out[f] = dist / f
            # each face's elements file travels with it (#727); a default
            # copy's is left out, as the default copy of the SVG is
            ej = f[:-len(".svg")] + ".elements.json"
            out[ej] = dist / ej
    missing = [k for k, v in out.items() if not v.exists()]
    if missing:
        raise SystemExit(f"{name}: configs.json names files dist does not have: {missing[:5]}")
    return out


def components_files(dist):
    """{namespace: {published path: source}} for the skin packages. A skin is
    `<ns>--<name>--<major>--<skin>.svg`, so its name says whose it is."""
    out = {}
    for p in sorted((Path(dist) / "components").glob("*")):
        if not p.is_file():
            continue
        ns, sep, _ = p.name.partition("--")
        if not sep or not ns:
            raise SystemExit(f"components/{p.name}: no namespace in the file name")
        out.setdefault(ns, {})[p.name] = p
    return out


def components_package(ns):
    return package_name("components", ns)


def rack_rows(dist):
    """The rack products of a build (`rack-products.json`), or none for a build
    that predates them."""
    f = Path(dist) / "rack-products.json"
    return json.loads(f.read_text())["racks"] if f.exists() else []


def rack_files(dist, row):
    """{published path: source} for one rack's package: the compiled product and
    the schema it was checked against."""
    own = Path(dist) / row["file"]
    schema = Path(dist) / "racks" / "rack-product.schema.json"
    out = {own.name: own, schema.name: schema}
    missing = [k for k, v in out.items() if not v.exists()]
    if missing:
        raise SystemExit(f"{row['ref']}: rack-products.json names files dist does not have: {missing}")
    return out


def rack_package(row):
    return package_name("racks", f"{row['vendor']}-{row['name']}")


# THE INDEX IS ONE PACKAGE, AND IT GROWS WITH THE LIBRARY. It reached 46.8 MB
# of the 50 MB limit on 2026-12-10, so it carries no file a reader does not
# fetch, and none of the build's indentation. `devices.lock.json` is the
# build's version lock: the kit reads the version from each package instead.
INDEX_LEFT_OUT = frozenset({"devices.lock.json"})


def index_files(dist, device_names, staging):
    """The library-wide files: every top-level JSON that is no one device's,
    less INDEX_LEFT_OUT, each written to `staging` without indentation."""
    own = re.compile(r"^(%s)\." % "|".join(map(re.escape, device_names)))
    out = {}
    for p in sorted(dist.glob("*.json")):
        if own.match(p.name) or p.name in INDEX_LEFT_OUT:
            continue
        compact = staging / p.name
        compact.write_text(json.dumps(json.loads(p.read_text()),
                                      separators=(",", ":"), ensure_ascii=False) + "\n")
        out[p.name] = compact
    return out


# ---- packages --------------------------------------------------------------

def package_name(ns, device):
    name = f"{SCOPE}/{ns}-{device}"
    if not _NPM_NAME.match(name) or len(name) > 214:
        raise SystemExit(f"{name!r} is not a valid npm package name")
    return name


def _readme(title, body):
    return f"# {title}\n\n{body}\n\nPart of [Portrayal](https://github.com/roc-ops/Portrayal). " \
           "Apache-2.0; see `NOTICE`.\n"


def _write(out, name, version, description, files, meta, readme):
    d = out / name.split("/", 1)[1]
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    for rel, src in files.items():
        shutil.copyfile(src, d / rel)
    (d / "README.md").write_text(readme)
    pkg = {"name": name, "version": version, "description": description,
           "license": "Apache-2.0",
           "repository": {"type": "git", "url": REPO, "directory": "library"},
           "publishConfig": {"access": "public"},
           "portrayal": meta}
    (d / "package.json").write_text(json.dumps(pkg, indent=2, sort_keys=False) + "\n")
    size = sum(p.stat().st_size for p in d.iterdir())
    return d, size


def build(dist, out, root, published=None, limit_mb=LIMIT_MB):
    """Write every package under `out`; return ({name: state}, {name: bytes}).

    `published` is what npm holds now (`registry_state`), or nothing. Nothing
    is written back: npm is the record of what is out, and a state file written
    here would claim versions that a dry run or a failed publish never sent.
    """
    dist, out, root = Path(dist), Path(out), Path(root)
    published = published or {}
    devices_json = json.loads((dist / "devices.json").read_text())
    contract = devices_json["contract"]
    licence = {f: root / f for f in LICENCE_FILES}
    out.mkdir(parents=True, exist_ok=True)
    state, sizes, tree, entries = {}, {}, {}, {}

    def add(name, version_of, description, files, meta, readme):
        if name in state:
            # `<vendor>-<device>` and `components-<namespace>` share one scope
            raise SystemExit(f"two packages are named {name}")
        files = {**files, **licence}
        meta = {**meta, "contract": contract}
        # the generated README and description are in the tarball too, so a
        # change to either is a change to the package
        dg = digest(files, {**meta, "description": description, "readme": readme})
        version, changed = version_of(published.get(name), dg)
        meta = {**meta, "digest": dg}
        d, size = _write(out, name, version, description, files, meta, readme)
        state[name] = {"version": version, "digest": dg, "contract": contract,
                       "changed": changed, "first": name not in published,
                       **{k: meta[k] for k in VERSION_KEYS if k in meta}}
        sizes[name] = size
        return version

    for dev in sorted(devices_json["devices"], key=lambda d: d["name"]):
        name, ns = dev["name"], dev["ns"]
        pkg = package_name(ns, name)
        family = (dev.get("portfolio") or {}).get("family") \
            or (dev.get("portfolio") or {}).get("series") or None
        who = f"{dev['manufacturer']} {dev['model']}"
        version = add(
            pkg,
            lambda prev, dg, v=dev["version"]: next_version(prev, dg, contract, v),
            f"Portrayal drawings of the {who}: every configuration's faces, its "
            f"configurations and its source manifest.",
            device_files(dist, name),
            {"device": name, "vendor": ns, "device-version": dev["version"]},
            _readme(f"{who} - Portrayal drawings",
                    f"`{name}.configs.json` lists the configurations; `configs[].files` "
                    f"names the SVG that draws each face, and the `.elements.json` "
                    f"beside it lists that face's elements. `{name}.source.json` is the "
                    f"source manifest."))
        # the skins a device is drawn with are most of them its own namespace's,
        # so a listed new device brings that package with it (PRIORITY_FILE)
        state[pkg]["brings"] = [components_package(ns)]
        entries[name] = {"package": pkg, "version": version, "vendor": ns,
                         "manufacturer": dev["manufacturer"], "model": dev["model"],
                         "family": family, "device-version": dev["version"]}
        tree.setdefault(ns, {}).setdefault(family or "", []).append(name)

    components = {}
    for ns, files in components_files(dist).items():
        pkg = components_package(ns)
        version = add(
            pkg,
            lambda prev, dg: next_version(prev, dg, contract),
            f"Portrayal component skins of the `{ns}` namespace: the SVG device "
            f"drawings' parts are made of.",
            files, {"namespace": ns},
            _readme(f"Portrayal components: {ns}",
                    "One SVG per component skin, `<ns>--<name>--<major>--<skin>.svg`; "
                    "`components.json` in `@portrayal/index` describes each."))
        components[ns] = {"package": pkg, "version": version}

    # ONE PACKAGE PER RACK PRODUCT (#935), for the reason a device has one: a
    # rack is bounded by itself. Each new rack package counts against npm's
    # quota of new packages (see RATE_LIMIT_WAITS).
    racks = {}
    for row in sorted(rack_rows(dist), key=lambda r: r["ref"]):
        pkg = rack_package(row)
        key = f"{row['vendor']}/{row['name']}"
        version = add(
            pkg,
            lambda prev, dg, v=row["version"]: next_version(prev, dg, contract, v,
                                                            key="rack-version"),
            f"Portrayal rack product: the {row['manufacturer']} {row['model']}, "
            f"as the library models it, with the schema it is checked against.",
            rack_files(dist, row),
            {"rack": key, "vendor": row["vendor"], "rack-version": row["version"]},
            _readme(f"{row['manufacturer']} {row['model']} - Portrayal rack product",
                    f"`{row['vendor']}--{row['name']}.rack.json` is the product "
                    f"(`kind: rack`, ref `{row['ref']}`); `rack-product.schema.json` is the "
                    f"schema it is checked against."))
        racks[key] = {"package": pkg, "version": version, "vendor": row["vendor"],
                      "manufacturer": row["manufacturer"], "model": row["model"],
                      "form": row["form"], "ru": row["ru"],
                      "rack-version": row["version"], "major": row["major"]}

    staging = out / ".index"
    staging.mkdir(exist_ok=True)
    (staging / "packages.json").write_text(json.dumps({
        "contract": contract,
        # namespace -> the package and version holding its skins
        "components": components,
        "devices": entries,
        # `<vendor>/<name>` -> the package and version holding the rack product
        "racks": racks,
        # vendor -> family -> devices; "" is a device whose manifest names none
        "tree": {v: {f: sorted(ds) for f, ds in sorted(fams.items())}
                 for v, fams in sorted(tree.items())},
    }, separators=(",", ":"), sort_keys=True) + "\n")
    add(f"{SCOPE}/index",
        lambda prev, dg: next_version(prev, dg, contract),
        "The Portrayal portfolio: every device and component, and which package holds each.",
        {**index_files(dist, list(entries), staging), "packages.json": staging / "packages.json"},
        {},
        _readme("Portrayal index",
                "`packages.json` maps each device to the package and version that "
                "holds its drawings, with a vendor -> family -> device tree. "
                "`devices.json` and `components.json` are the portfolio itself."))
    shutil.rmtree(staging)

    over = {n: s for n, s in sizes.items() if s > limit_mb * 1e6}
    if over:
        raise SystemExit("over the %d MB package limit: %s" % (
            limit_mb, ", ".join(f"{n} {s / 1e6:.1f} MB" for n, s in over.items())))
    for n, s in sizes.items():
        if s > WARN_MB * 1e6:
            print(f"warning: {n} is {s / 1e6:.1f} MB, over half the {limit_mb} MB limit",
                  file=sys.stderr)
    return state, sizes


# ---- the registry -----------------------------------------------------------

def package_names(dist):
    """Every package a build of `dist` would write, without writing any."""
    devices = json.loads((Path(dist) / "devices.json").read_text())["devices"]
    return [package_name(d["ns"], d["name"]) for d in devices] + \
        [components_package(ns) for ns in components_files(dist)] + \
        sorted(rack_package(r) for r in rack_rows(dist)) + [f"{SCOPE}/index"]


def registry_state(names, run=subprocess.run, workers=8):
    """What npm holds now, as `build` takes it: {name: state}.

    Read off each package's latest published package.json, whose `portrayal`
    block carries the digest and contract it was built with. A package npm
    has never seen is absent. Any other failure stops the run: publishing
    against a state we could not read would re-version everything.
    """
    def one(name):
        try:
            r = run(["npm", "view", f"{name}@latest", "--json"], capture_output=True,
                    text=True, timeout=120)
        except subprocess.TimeoutExpired:
            raise SystemExit(f"npm view {name}: no answer in 120 s")
        if r.returncode:
            if "E404" in (r.stdout + r.stderr):
                return name, None
            raise SystemExit(f"npm view {name}: {(r.stderr or r.stdout).strip()[-400:]}")
        pkg = json.loads(r.stdout)
        meta = pkg.get("portrayal") or {}
        if not meta.get("digest"):
            raise SystemExit(f"{name}@{pkg.get('version')} on npm carries no portrayal digest")
        entry = {"version": pkg["version"], "digest": meta["digest"],
                 "contract": meta.get("contract")}
        for k in VERSION_KEYS:
            if meta.get(k):
                entry[k] = meta[k]
        # when npm first held the package: what the daily quota counts
        created = (pkg.get("time") or {}).get("created")
        if created:
            entry["created"] = created
        return name, entry
    with ThreadPoolExecutor(workers) as pool:
        return {n: e for n, e in pool.map(one, names) if e}


def first_publishes(state):
    """The packages npm has never held. Trusted publishing is configured on a
    package that exists, so these are the ones a release needs a token for, and
    the ones to run `npm trust` on afterwards (docs/maintainers.md)."""
    return sorted(n for n, s in state.items() if s["first"])


# NEW PACKAGES ARE RATIONED: AT MOST 25 IN ANY 24 HOURS AND A MINUTE. npm
# refuses an account's new packages for hours once it has created about 25, and
# documents neither the number nor the window. A release runs after every merge
# and on a timer, so the packager counts the packages npm says it created in
# the window and sends only what is left of the 25. Updates are never rationed:
# npm does not count them. The minute is margin, so a slot is reused only once
# the 24 hours have certainly passed.
NEW_PER_WINDOW = 25
NEW_WINDOW = timedelta(hours=24, minutes=1)


def _when(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def new_package_allowance(published, now=None, per_window=NEW_PER_WINDOW,
                          window=NEW_WINDOW):
    """(how many new packages may be sent now, when the next slot frees or
    None), from the `created` time npm gave each package it holds."""
    now = now or datetime.now(timezone.utc)
    recent = sorted(t for t in (_when(e["created"]) for e in published.values()
                                if e.get("created")) if now - t < window)
    allowed = max(0, per_window - len(recent))
    # the oldest creation in the window is the next to leave it
    return allowed, (recent[0] + window if recent and not allowed else None)


# A PRIORITY LIST PUTS A NEEDED DEVICE AT THE FRONT OF THE NEW PACKAGES (#2004).
# Without it new packages go out in name order, so with a backlog of hundreds a
# device a consumer is waiting on can sit behind ten days of the ration. The
# list reorders new packages and nothing else: updates are never held, and a
# listed name npm already holds is left alone. It lives outside `library/`, so
# editing it needs no devicelock bump and no exports.
PRIORITY_FILE = ".github/npm-priority.txt"


def read_priority(path):
    """The package names listed in `path`, in order: one per line, `#` starts a
    comment. No file is an empty list."""
    path = Path(path)
    if not path.exists():
        return []
    names = []
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line and line not in names:
            names.append(line)
    return names


def priority_order(new, state, priority):
    """(new packages in sending order, the listed ones among them, warnings).

    The listed come first, in the order listed, each after the new packages it
    `brings` (its namespace's skins). The rest follow in name order. A listed
    name the build does not write (a typo, a device not merged yet) and one npm
    already holds are warned about and change nothing, so a planned device can
    be listed before it lands and the list is pruned once it is out."""
    pending, order, listed, warnings = set(new), [], set(), []
    for name in priority:
        if name not in state:
            warnings.append(f"priority: {name} is not a package of this build; skipped")
            continue
        if name not in pending and not state[name].get("first"):
            warnings.append(f"priority: {name} is already on npm; it can leave the list")
            continue
        for dep in state[name].get("brings", []) + [name]:
            if dep in pending and dep not in order:
                order.append(dep)
                listed.add(dep)
    order += sorted(n for n in pending if n not in order)
    return order, listed, warnings


# How long to wait, in seconds, each time npm answers the publish of a package
# it ALREADY HOLDS with E429: that is a rate, and a rate passes.
#
# A FIRST publish refused with E429 is not waited on, because that one is a
# quota. npm lets an account create about 25 new packages and then refuses the
# next for hours: the first release sent 25 in a minute and was refused the
# 26th, and a second run 110 minutes later was refused on its first request
# and on five more over the next 38 minutes. npm documents neither the number
# nor the window. Waiting inside a run cannot outlast it.
RATE_LIMIT_WAITS = (60, 120, 300)


def publish(out, state, run=subprocess.run, dry_run=False, sleep=time.sleep,
            allowance=None, priority=()):
    """`npm publish` every changed package: updates, then new packages, and
    the index LAST, so the index never names a version npm does not have yet.
    Returns the names published, in order.

    UPDATES GO FIRST because npm's quota counts only new packages, and the
    run stops on the first one it refuses. In name order an update that sorted
    after that package waited a day for nothing.

    E429 on a package npm already holds is waited on and tried again. E429 on
    a first publish is npm's quota of new packages and stops the run at once,
    as any other failure does.

    `allowance` is how many new packages may go out (`new_package_allowance`);
    None sends them all. The rest wait for a later run, and so does the index,
    which would name versions npm does not have yet.

    `priority` is the names listed in PRIORITY_FILE: those new packages take
    the allowance first (`priority_order`)."""
    index = f"{SCOPE}/index"
    changed = [n for n, s in sorted(state.items()) if s["changed"] and n != index]
    new = [n for n in changed if state[n].get("first")]
    new, listed, warnings = priority_order(new, state, priority)
    for w in warnings:
        print(w, flush=True)
    held = new[allowance:] if allowance is not None else []
    new = new[:len(new) - len(held)]
    order = [n for n in changed if not state[n].get("first")] + new + \
        ([index] if state.get(index, {}).get("changed") and not held else [])
    if held:
        mine = sum(n in listed for n in held)
        print(f"held {len(held)} new packages for npm's daily quota ({mine} listed in "
              f"{PRIORITY_FILE}, {len(held) - mine} the rest), and the index with them: "
              f"{allowance} may be sent now", flush=True)
    for name in order:
        cmd = ["npm", "publish"] + (["--dry-run"] if dry_run else [])
        for wait in RATE_LIMIT_WAITS + (None,):
            try:
                r = run(cmd, cwd=Path(out) / name.split("/", 1)[1], capture_output=True,
                        text=True, timeout=900)
            except subprocess.TimeoutExpired:
                raise SystemExit(f"npm publish {name}: no answer in 900 s")
            if not r.returncode or wait is None or "E429" not in (r.stdout + r.stderr):
                break
            if state[name].get("first") and not dry_run:
                left = len(order) - order.index(name)
                raise SystemExit(
                    f"npm publish {name}: E429 on a first publish. npm limits how many new "
                    f"packages an account creates (about 25, then none for hours). {left} "
                    f"packages are left; a later timed release sends them, it skips what is out.")
            print(f"rate limited at {name}; waiting {wait} s", flush=True)
            sleep(wait)
        if r.returncode:
            raise SystemExit(f"npm publish {name}: {(r.stderr or r.stdout).strip()[-400:]}")
        # said on the line itself, so the list to `npm trust` survives a run
        # that fails later: the next run finds these on npm and no longer
        # calls them first
        first = state[name].get("first")
        print(f"{'would publish' if dry_run else 'published'} {name}@{state[name]['version']}"
              f"{' (first publish' + (', priority' if name in listed else '') + ')' if first else ''}",
              flush=True)
    return order


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dist", default="library/dist")
    ap.add_argument("--out", default="library/packages")
    ap.add_argument("--root", default=".", help="where LICENSE and NOTICE are")
    ap.add_argument("--from-registry", action="store_true",
                    help="version against what npm holds now (required with --publish)")
    ap.add_argument("--publish", action="store_true", help="npm publish what changed")
    ap.add_argument("--dry-run", action="store_true", help="with --publish: npm publish --dry-run")
    ap.add_argument("--limit-mb", type=float, default=LIMIT_MB)
    ap.add_argument("--priority", default=None,
                    help=f"the new packages to send first (default: {PRIORITY_FILE} under --root)")
    args = ap.parse_args(argv)
    if args.publish and not args.from_registry:
        # with no baseline every package is priced as brand new; a dry run
        # passes, and the first real publish after the first collides
        ap.error("--publish needs --from-registry: npm is the only record of what is out")
    published = registry_state(package_names(args.dist)) if args.from_registry else {}
    state, sizes = build(args.dist, args.out, args.root, published, args.limit_mb)
    changed = sorted(n for n, s in state.items() if s["changed"])
    big = max(sizes, key=sizes.get)
    print(f"wrote {len(state)} packages -> {args.out} ({len(changed)} changed); "
          f"largest {big} {sizes[big] / 1e6:.1f} MB")
    if args.from_registry:
        # only against the registry: with no baseline every package looks new
        for n in first_publishes(state):
            print(f"first publish: {n}")
    if args.publish:
        allowed, frees = new_package_allowance(published)
        print(f"new packages: {allowed} of {NEW_PER_WINDOW} may be sent now"
              + (f"; the next slot frees at {frees:%Y-%m-%d %H:%M} UTC" if frees else ""),
              flush=True)
        publish(args.out, state, dry_run=args.dry_run, allowance=allowed,
                priority=read_priority(args.priority or Path(args.root) / PRIORITY_FILE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
