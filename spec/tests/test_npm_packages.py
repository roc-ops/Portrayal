"""The npm packages a build ships as, and how each is versioned (#528).

One package per device, one per namespace of component skins, one index. A package
carries its own version, bumped from what it last published: devicelock does
not hash rendered output, so a re-render moves a device's bytes without moving
its version, and npm will not take new bytes under a version it already holds.

Most of this runs on a small dist built here, so each rule can be moved one at
a time; the last test reads the real build for the one thing only it can show -
that every device fits.
"""
import json
from datetime import datetime, timedelta, timezone
import pathlib

import pytest

from portrayal import npm_packages as P

ROOT = pathlib.Path(__file__).resolve().parents[2]
DIST = ROOT / "library" / "dist"


# ---- versions ----------------------------------------------------------------

@pytest.mark.parametrize("version,change,want", [
    ("0.5.12", "fix", "0.5.13"),
    ("0.5.12", "additive", "0.5.13"),     # below 1.0 a caret pins the minor
    ("0.5.12", "breaking", "0.6.0"),
    ("3.0.0", "fix", "3.0.1"),
    ("3.0.0", "additive", "3.1.0"),
    ("3.2.1", "breaking", "4.0.0"),
])
def test_bump(version, change, want):
    assert P.bump(version, change) == want


def test_an_unpublished_package_starts_at_its_devices_version():
    assert P.next_version(None, "d1", 2, "24.0.0") == ("24.0.0", True)
    assert P.next_version(None, "d1", 2) == (P.FIRST, True)


def test_an_unchanged_package_keeps_its_version_and_is_not_published():
    prev = {"version": "24.0.3", "digest": "d1", "contract": 2, "device-version": "24.0.0"}
    assert P.next_version(prev, "d1", 2, "24.0.0") == ("24.0.3", False)


def test_a_rerender_alone_is_a_fix():
    """The case that rules out using the device's version: same device, new bytes."""
    prev = {"version": "24.0.0", "digest": "d1", "contract": 2, "device-version": "24.0.0"}
    assert P.next_version(prev, "d2", 2, "24.0.0") == ("24.0.1", True)


def test_the_device_moving_moves_the_package_as_far():
    prev = {"version": "24.0.1", "digest": "d1", "contract": 2, "device-version": "24.0.0"}
    assert P.next_version(prev, "d2", 2, "24.1.0") == ("24.1.0", True)
    assert P.next_version(prev, "d2", 2, "25.0.0") == ("25.0.0", True)


def test_a_contract_change_is_breaking():
    prev = {"version": "0.1.4", "digest": "d1", "contract": 1}
    assert P.next_version(prev, "d2", 2) == ("0.2.0", True)


# ---- a small build -----------------------------------------------------------

def _dist(tmp, device_version="1.2.0", contract=2, rear=b"<svg>rear</svg>"):
    dist = tmp / "dist"
    (dist / "components").mkdir(parents=True, exist_ok=True)
    (dist / "devices.json").write_text(json.dumps({"contract": contract, "devices": [
        {"name": "box-1", "ns": "acme", "manufacturer": "Acme", "model": "Box 1",
         "version": device_version, "portfolio": {"family": "Boxes"}},
        {"name": "box-2", "ns": "acme", "manufacturer": "Acme", "model": "Box 2",
         "version": "0.1.0", "portfolio": {}},
    ]}))
    (dist / "components.json").write_text('{"components": []}')
    (dist / "components" / "acme--knob--v1--default.svg").write_text("<svg>knob</svg>")
    for name in ("box-1", "box-2"):
        (dist / f"{name}.source.json").write_text('{"name": "%s"}' % name)
        (dist / f"{name}.a.front.svg").write_text("<svg>front</svg>")
        (dist / f"{name}.a.rear.svg").write_bytes(rear)
        (dist / f"{name}.front.svg").write_text("<svg>front</svg>")   # the default's copy
        # config b shares a's front and draws its own rear
        (dist / f"{name}.b.rear.svg").write_text("<svg>rear b</svg>")
        # every face has its elements file beside it (#727), the copy included
        for face in ("a.front", "a.rear", "front", "b.rear"):
            (dist / f"{name}.{face}.elements.json").write_text('{"elements": []}')
        (dist / f"{name}.configs.json").write_text(json.dumps({"device": name, "configs": [
            {"name": "a", "files": {"front": f"{name}.a.front.svg", "rear": f"{name}.a.rear.svg"}},
            {"name": "b", "files": {"front": f"{name}.a.front.svg", "rear": f"{name}.b.rear.svg"}},
        ]}))
    for f in P.LICENCE_FILES:
        (tmp / f).write_text(f)
    return dist


def _build(tmp, dist, published=None, **kw):
    return P.build(dist, tmp / "out", tmp, published, **kw)


def test_one_package_per_device_holding_what_its_configurations_draw(tmp_path):
    state, _ = _build(tmp_path, _dist(tmp_path))
    assert set(state) == {"@portrayal/acme-box-1", "@portrayal/acme-box-2",
                          "@portrayal/components-acme", "@portrayal/index"}
    got = sorted(p.name for p in (tmp_path / "out" / "acme-box-1").iterdir())
    assert got == ["LICENSE", "NOTICE", "README.md",
                   "box-1.a.front.elements.json", "box-1.a.front.svg",
                   "box-1.a.rear.elements.json", "box-1.a.rear.svg",
                   "box-1.b.rear.elements.json", "box-1.b.rear.svg",
                   "box-1.configs.json", "box-1.source.json",
                   "package.json"], "the default's copy is left out; everything drawn is in"
    pkg = json.loads((tmp_path / "out" / "acme-box-1" / "package.json").read_text())
    assert pkg["name"] == "@portrayal/acme-box-1" and pkg["version"] == "1.2.0"
    assert pkg["license"] == "Apache-2.0" and pkg["publishConfig"] == {"access": "public"}
    assert pkg["portrayal"]["device-version"] == "1.2.0"


def test_the_index_says_where_each_device_is_and_groups_them(tmp_path):
    _build(tmp_path, _dist(tmp_path))
    idx = tmp_path / "out" / "index"
    assert (idx / "devices.json").exists() and (idx / "components.json").exists()
    assert not list(idx.glob("box-*")), "a device's own files went into the index"
    pk = json.loads((idx / "packages.json").read_text())
    assert pk["devices"]["box-1"]["package"] == "@portrayal/acme-box-1"
    assert pk["devices"]["box-1"]["version"] == "1.2.0"
    assert pk["tree"] == {"acme": {"": ["box-2"], "Boxes": ["box-1"]}}
    assert pk["components"] == {"acme": {"package": "@portrayal/components-acme",
                                         "version": "0.1.0"}}


def test_the_index_leaves_out_the_lock_and_the_indentation(tmp_path):
    """The index is one package under the 50 MB limit and grows with the
    library: the build's lock is not shipped, and no JSON in it is indented."""
    dist = _dist(tmp_path)
    (dist / "devices.lock.json").write_text(json.dumps({"devices": {}}, indent=1))
    (dist / "gaps.json").write_text(json.dumps({"a": [1, 2], "b": "\u00e9"}, indent=1))
    _build(tmp_path, dist)
    idx = tmp_path / "out" / "index"
    assert not (idx / "devices.lock.json").exists()
    assert (idx / "gaps.json").read_text() == '{"a":[1,2],"b":"\u00e9"}\n'
    jsons = sorted(idx.glob("*.json"))
    assert len(jsons) >= 3, "measured too few index files to mean anything"
    for f in jsons:
        if f.name == "package.json":
            continue
        assert "\n " not in f.read_text(), f"{f.name} is indented"


def test_every_package_carries_the_licence_and_the_notice(tmp_path):
    _build(tmp_path, _dist(tmp_path))
    for d in (tmp_path / "out").iterdir():
        if d.is_dir():
            assert (d / "LICENSE").exists() and (d / "NOTICE").exists(), d.name


def test_a_second_run_publishes_nothing_that_did_not_change(tmp_path):
    first, _ = _build(tmp_path, _dist(tmp_path))
    again, _ = _build(tmp_path, _dist(tmp_path), first)
    assert not [n for n, s in again.items() if s["changed"]]
    assert {n: s["version"] for n, s in again.items()} == \
           {n: s["version"] for n, s in first.items()}


def test_one_redrawn_face_bumps_its_device_and_the_index_only(tmp_path):
    first, _ = _build(tmp_path, _dist(tmp_path))
    again, _ = _build(tmp_path, _dist(tmp_path, rear=b"<svg>rear, redrawn</svg>"), first)
    changed = sorted(n for n, s in again.items() if s["changed"])
    # both devices share the fixture's rear bytes, so both redraw
    assert changed == ["@portrayal/acme-box-1", "@portrayal/acme-box-2", "@portrayal/index"]
    assert again["@portrayal/acme-box-1"]["version"] == "1.2.1"
    assert again["@portrayal/components-acme"]["version"] == \
        first["@portrayal/components-acme"]["version"]


def test_a_package_over_the_limit_fails_the_run(tmp_path):
    with pytest.raises(SystemExit, match="over the"):
        _build(tmp_path, _dist(tmp_path), limit_mb=0.000001)


# ---- the real build ----------------------------------------------------------

@pytest.mark.heavy
def test_every_device_in_the_library_fits_in_a_package(tmp_path):
    if not (DIST / "devices.json").exists():
        pytest.skip("library/dist not built - run ./build.sh")
    state, sizes = P.build(DIST, tmp_path / "out", ROOT)
    devices = json.loads((DIST / "devices.json").read_text())["devices"]
    namespaces = {p.name.split("--")[0] for p in (DIST / "components").iterdir()}
    assert len(namespaces) > 10, "measured almost no skins; the build is not the library"
    racks = json.loads((DIST / "rack-products.json").read_text())["racks"]
    assert len(state) == len(devices) + len(namespaces) + len(racks) + 1
    assert max(sizes.values()) < P.LIMIT_MB * 1e6


# ---- the registry, with npm stood in for -------------------------------------

class _Npm:
    """Answers `npm view` from a dict and records `npm publish`."""
    def __init__(self, held):
        self.held, self.published = held, []

    def __call__(self, cmd, cwd=None, **_):
        class R:
            returncode, stdout, stderr = 0, "", ""
        r = R()
        if cmd[1] == "view":
            name = cmd[2].rsplit("@", 1)[0]
            if name in self.held:
                r.stdout = json.dumps(self.held[name])
            else:
                r.returncode, r.stdout = 1, '{"error": {"code": "E404"}}'
        else:
            self.published.append(json.loads((pathlib.Path(cwd) / "package.json").read_text())["name"])
        return r


def test_the_registry_state_is_read_off_each_packages_published_json(tmp_path):
    npm = _Npm({"@portrayal/acme-box-1": {"version": "1.2.3", "portrayal": {
        "digest": "d1", "contract": 2, "device-version": "1.2.0"}}})
    got = P.registry_state(["@portrayal/acme-box-1", "@portrayal/acme-box-2"], run=npm)
    assert got == {"@portrayal/acme-box-1": {"version": "1.2.3", "digest": "d1",
                                             "contract": 2, "device-version": "1.2.0"}}


def test_a_registry_error_that_is_not_a_miss_stops_the_run():
    def broken(cmd, **_):
        class R:
            returncode, stdout, stderr = 1, "", "npm ERR! code ETIMEDOUT"
        return R()
    with pytest.raises(SystemExit, match="ETIMEDOUT"):
        P.registry_state(["@portrayal/acme-box-1"], run=broken)


def test_publish_sends_only_what_changed_and_the_index_last(tmp_path):
    first, _ = _build(tmp_path, _dist(tmp_path))
    npm = _Npm({})
    order = P.publish(tmp_path / "out", first, run=npm)
    assert order == npm.published
    assert order[-1] == "@portrayal/index" and len(order) == 4
    again, _ = _build(tmp_path, _dist(tmp_path, device_version="1.3.0"), first)
    npm = _Npm({})
    assert P.publish(tmp_path / "out", again, run=npm) == \
        ["@portrayal/acme-box-1", "@portrayal/index"]


# ---- what the merge-queue review of #688 found ----------------------------------

def test_a_run_writes_no_state_that_could_claim_an_unpublished_version(tmp_path):
    """A dry run, or a publish that failed partway, must not leave behind a
    record the next run would read as "already out". npm is the record."""
    _build(tmp_path, _dist(tmp_path))
    assert not list((tmp_path / "out").glob("*.json")), \
        "the packager wrote a state file beside the packages"


def test_publish_refuses_to_run_without_the_registrys_state(tmp_path, capsys):
    """With no baseline every package is priced as new: a dry run passes and
    the second real release collides with the first on its first name."""
    dist = _dist(tmp_path)
    with pytest.raises(SystemExit):
        P.main(["--dist", str(dist), "--out", str(tmp_path / "out"),
                "--root", str(tmp_path), "--publish", "--dry-run"])
    assert "--from-registry" in capsys.readouterr().err


def test_a_changed_readme_is_a_changed_package(tmp_path, monkeypatch):
    first, _ = _build(tmp_path, _dist(tmp_path))
    monkeypatch.setattr(P, "_readme", lambda title, body: f"# {title}\n\nreworded\n")
    again, _ = _build(tmp_path, _dist(tmp_path), first)
    assert again["@portrayal/acme-box-1"]["changed"]


# ---- a first publish is not like the others (#526) -------------------------------

def test_a_package_npm_has_never_held_is_marked_as_a_first_publish(tmp_path):
    """npm's trusted publishing is set up per package and only on a package
    that exists, so a first publish needs a token and every later one does
    not. The run has to say which are which."""
    first, _ = _build(tmp_path, _dist(tmp_path))
    assert all(s["first"] for s in first.values())
    held = {k: v for k, v in first.items() if k != "@portrayal/acme-box-2"}
    again, _ = _build(tmp_path, _dist(tmp_path), held)
    assert P.first_publishes(again) == ["@portrayal/acme-box-2"]


def test_a_registry_run_names_its_first_publishes(tmp_path, capsys, monkeypatch):
    dist = _dist(tmp_path)
    first, _ = _build(tmp_path, dist)
    held = {k: v for k, v in first.items() if k != "@portrayal/acme-box-2"}
    monkeypatch.setattr(P, "registry_state", lambda names: held)
    P.main(["--dist", str(dist), "--out", str(tmp_path / "out"),
            "--root", str(tmp_path), "--from-registry"])
    out = capsys.readouterr().out
    assert "first publish: @portrayal/acme-box-2" in out
    assert "first publish: @portrayal/acme-box-1" not in out


def test_a_run_without_the_registry_claims_no_first_publish(tmp_path, capsys):
    """publish.sh runs with no baseline, where every package looks new. Saying
    so there would be 180 lines of noise on every build."""
    dist = _dist(tmp_path)
    P.main(["--dist", str(dist), "--out", str(tmp_path / "out"), "--root", str(tmp_path)])
    assert "first publish" not in capsys.readouterr().out


def test_a_first_publish_is_named_on_the_line_that_sent_it(tmp_path, capsys):
    """A run that fails partway has sent some new packages. The next run finds
    them on npm and calls none of them first, so the line that published one
    is the only place that says it still needs trusting."""
    first, _ = _build(tmp_path, _dist(tmp_path))
    held = {k: v for k, v in first.items() if k != "@portrayal/acme-box-2"}
    again, _ = _build(tmp_path, _dist(tmp_path, device_version="1.3.0"), held)
    P.publish(tmp_path / "out", again, run=_Npm({}))
    out = capsys.readouterr().out.splitlines()
    assert "published @portrayal/acme-box-2@0.1.0 (first publish)" in out
    assert "published @portrayal/acme-box-1@1.3.0" in out


# ---- the registry limits how fast packages arrive (#526) --------------------------

class _Limited(_Npm):
    """An npm that answers the first `refuse` publishes with E429."""
    def __init__(self, refuse):
        super().__init__({})
        self.refuse = refuse

    def __call__(self, cmd, cwd=None, **kw):
        if cmd[1] == "publish" and self.refuse:
            self.refuse -= 1

            class R:
                returncode, stdout = 1, ""
                stderr = "npm error code E429\nnpm error 429 Too Many Requests - PUT ..."
            return R()
        return super().__call__(cmd, cwd=cwd, **kw)


def _held(state):
    """`state` as a later run sees it: npm holds every package, each has moved."""
    return {n: {**s, "first": False, "changed": True} for n, s in state.items()}


def test_a_rate_limited_update_waits_and_is_tried_again(tmp_path):
    """E429 on a package npm already holds is a rate, and a rate passes."""
    first, _ = _build(tmp_path, _dist(tmp_path))
    npm, slept = _Limited(2), []
    order = P.publish(tmp_path / "out", _held(first), run=npm, sleep=slept.append)
    assert npm.published == order and len(order) == 4
    assert slept == list(P.RATE_LIMIT_WAITS[:2]), "two refusals, two waits, each longer"


def test_an_update_npm_never_relents_on_stops_the_run(tmp_path):
    first, _ = _build(tmp_path, _dist(tmp_path))
    npm, slept = _Limited(10 ** 6), []
    with pytest.raises(SystemExit, match="E429"):
        P.publish(tmp_path / "out", _held(first), run=npm, sleep=slept.append)
    assert slept == list(P.RATE_LIMIT_WAITS) and not npm.published


def test_a_refused_first_publish_is_a_quota_and_is_not_waited_on(tmp_path):
    """npm lets an account create about 25 packages, then none for hours. The
    second release waited 33 minutes on one package and was refused six times;
    no wait inside a run outlasts it, so the run says so and stops."""
    first, _ = _build(tmp_path, _dist(tmp_path))
    npm, slept = _Limited(10 ** 6), []
    with pytest.raises(SystemExit, match=r"first publish.*4 packages are left.*later timed release"):
        P.publish(tmp_path / "out", first, run=npm, sleep=slept.append)
    assert not slept and not npm.published


def test_any_other_publish_failure_is_not_waited_on(tmp_path):
    first, _ = _build(tmp_path, _dist(tmp_path))

    def forbidden(cmd, **_):
        class R:
            returncode, stdout, stderr = 1, "", "npm error code E403"
        return R()
    slept = []
    with pytest.raises(SystemExit, match="E403"):
        P.publish(tmp_path / "out", first, run=forbidden, sleep=slept.append)
    assert not slept


# ---- the skins, one package per namespace (#526) ---------------------------------

def _two_namespaces(tmp, knob="<svg>knob</svg>"):
    dist = _dist(tmp)
    (dist / "components" / "acme--knob--v1--default.svg").write_text(knob)
    (dist / "components" / "generic--led--v1--default.svg").write_text("<svg>led</svg>")
    (dist / "components" / "generic--led--v1--body-top.svg").write_text("<svg>top</svg>")
    return dist


def test_the_skins_ship_one_package_per_namespace(tmp_path):
    """One package for every skin had no ceiling: it was the largest package
    and grew with every component anyone added. A namespace is bounded by its
    vendor, and a skin's file name already starts with it."""
    state, _ = _build(tmp_path, _two_namespaces(tmp_path))
    assert "@portrayal/components" not in state
    out = tmp_path / "out"
    assert sorted(p.name for p in (out / "components-generic").glob("*.svg")) == \
        ["generic--led--v1--body-top.svg", "generic--led--v1--default.svg"]
    assert [p.name for p in (out / "components-acme").glob("*.svg")] == \
        ["acme--knob--v1--default.svg"]
    pk = json.loads((out / "index" / "packages.json").read_text())
    assert pk["components"] == {
        "acme": {"package": "@portrayal/components-acme", "version": "0.1.0"},
        "generic": {"package": "@portrayal/components-generic", "version": "0.1.0"}}
    meta = json.loads((out / "components-generic" / "package.json").read_text())["portrayal"]
    assert meta["namespace"] == "generic"


def test_a_new_skin_moves_its_own_namespace_and_the_index_only(tmp_path):
    first, _ = _build(tmp_path, _two_namespaces(tmp_path))
    again, _ = _build(tmp_path, _two_namespaces(tmp_path, knob="<svg>knob, redrawn</svg>"), first)
    assert sorted(n for n, s in again.items() if s["changed"]) == \
        ["@portrayal/components-acme", "@portrayal/index"]


def test_the_registry_is_asked_about_every_namespaces_package(tmp_path):
    names = P.package_names(_two_namespaces(tmp_path))
    assert names[-3:] == ["@portrayal/components-acme", "@portrayal/components-generic",
                          "@portrayal/index"]


def test_a_skin_with_no_namespace_in_its_name_fails_the_run(tmp_path):
    dist = _dist(tmp_path)
    (dist / "components" / "stray.svg").write_text("<svg/>")
    with pytest.raises(SystemExit, match="stray.svg"):
        _build(tmp_path, dist)


def test_a_vendor_cannot_take_the_names_the_skins_use(tmp_path):
    """A device package is `<vendor>-<device>` and a skin package is
    `components-<namespace>`: a vendor called `components` could publish a
    device over a namespace's skins."""
    dist = _dist(tmp_path)
    d = json.loads((dist / "devices.json").read_text())
    d["devices"][1].update(ns="components", name="acme")
    (dist / "devices.json").write_text(json.dumps(d))
    for f in list(dist.glob("box-2.*")):
        f.rename(dist / f.name.replace("box-2", "acme", 1))
    cfg = dist / "acme.configs.json"
    cfg.write_text(cfg.read_text().replace("box-2", "acme"))
    with pytest.raises(SystemExit, match="two packages are named @portrayal/components-acme"):
        _build(tmp_path, dist)


# ---- an update never waits behind npm's quota of new packages (#526) -------------

class _Quota(_Npm):
    """An npm that takes any update and refuses every package it does not hold."""
    def __init__(self, held):
        super().__init__(held)

    def __call__(self, cmd, cwd=None, **kw):
        if cmd[1] == "publish":
            name = json.loads((pathlib.Path(cwd) / "package.json").read_text())["name"]
            if name not in self.held:
                class R:
                    returncode, stdout, stderr = 1, "", "npm error code E429"
                return R()
        return super().__call__(cmd, cwd=cwd, **kw)


def test_updates_are_published_before_any_new_package(tmp_path):
    """In name order, 13 updates sat behind the new package the quota refused
    on 6 October and went out a day late. npm does not count an update, so
    every update goes first and only new packages are left to wait."""
    first, _ = _build(tmp_path, _dist(tmp_path))
    # npm holds box-2 only; box-2 then moves, and sorts AFTER the new box-1
    held = {"@portrayal/acme-box-2": first["@portrayal/acme-box-2"]}
    dist = _dist(tmp_path)
    (dist / "box-2.b.rear.svg").write_text("<svg>rear b, redrawn</svg>")
    again, _ = _build(tmp_path, dist, held)
    npm = _Quota(held)
    with pytest.raises(SystemExit, match="E429 on a first publish"):
        P.publish(tmp_path / "out", again, run=npm, sleep=lambda s: None)
    assert npm.published == ["@portrayal/acme-box-2"]


def test_the_index_follows_the_new_packages_though_npm_holds_it(tmp_path):
    """The index names every package's version, so it follows them all. It is
    placed by name: once npm holds it, it is an update like any other, and
    would go out with the updates, ahead of the new package it names."""
    first, _ = _build(tmp_path, _dist(tmp_path))
    held = {n: s for n, s in first.items() if n != "@portrayal/acme-box-1"}
    # box-2 moves, and box-1 arrives at a new version for the index to carry
    dist = _dist(tmp_path, device_version="1.3.0")
    (dist / "box-2.b.rear.svg").write_text("<svg>rear b, redrawn</svg>")
    again, _ = _build(tmp_path, dist, held)
    assert not again["@portrayal/index"]["first"]
    assert P.publish(tmp_path / "out", again, run=_Npm({})) == \
        ["@portrayal/acme-box-2", "@portrayal/acme-box-1", "@portrayal/index"]


# ---- new packages are rationed, 25 in any 24 hours and a minute (#526) ------------

_NOW = datetime(2026, 12, 11, 14, 0, tzinfo=timezone.utc)


def _created(*ages):
    """A registry state of packages npm created `ages` ago."""
    return {f"@portrayal/p{i}": {"version": "0.1.0", "digest": "d",
                                 "created": (_NOW - a).isoformat().replace("+00:00", "Z")}
            for i, a in enumerate(ages)}


def test_the_allowance_counts_what_npm_created_in_the_window():
    """A package npm created inside the window takes a slot; one older than
    24 hours and a minute does not, and one with no `created` time does not."""
    recent = [timedelta(hours=1)] * 10
    old = [timedelta(hours=24, minutes=2)] * 30
    published = _created(*recent, *old)
    published["@portrayal/undated"] = {"version": "1.0.0", "digest": "d"}
    assert P.new_package_allowance(published, now=_NOW) == (15, None)


def test_a_slot_frees_a_minute_after_the_24_hours():
    """npm's window is about 24 hours; the minute is margin. At 24 h the slot is
    still taken, and the full allowance says when the oldest leaves."""
    published = _created(*[timedelta(hours=24)] * 25)
    allowed, frees = P.new_package_allowance(published, now=_NOW)
    assert allowed == 0 and frees == _NOW + timedelta(minutes=1)
    later = P.new_package_allowance(published, now=_NOW + timedelta(minutes=1))
    assert later == (25, None)


def test_the_registry_state_keeps_when_npm_created_each_package():
    npm = _Npm({"@portrayal/acme-box-1": {
        "version": "1.2.3", "time": {"created": "2026-12-10T14:15:16.522Z"},
        "portrayal": {"digest": "d1", "contract": 2}}})
    got = P.registry_state(["@portrayal/acme-box-1"], run=npm)
    assert got["@portrayal/acme-box-1"]["created"] == "2026-12-10T14:15:16.522Z"


def test_new_packages_past_the_allowance_wait_and_the_index_with_them(tmp_path, capsys):
    """Updates are never rationed. New packages past the allowance wait for a
    later run, and so does the index, which would name versions npm lacks."""
    first, _ = _build(tmp_path, _dist(tmp_path))
    # npm holds box-2 and the index, both moved; box-1 and the skins are new
    held = {n: s for n, s in first.items()
            if n in ("@portrayal/acme-box-2", "@portrayal/index")}
    dist = _dist(tmp_path)
    (dist / "box-2.b.rear.svg").write_text("<svg>rear b, redrawn</svg>")
    again, _ = _build(tmp_path, dist, held)
    new = sorted(n for n, s in again.items() if s["first"] and s["changed"])
    assert len(new) == 2, new
    npm = _Npm(held)
    order = P.publish(tmp_path / "out", again, run=npm, allowance=1)
    assert order == ["@portrayal/acme-box-2", new[0]]
    assert npm.published == order
    assert "held 1 new packages" in capsys.readouterr().out


def test_with_no_allowance_left_only_updates_go_out(tmp_path):
    first, _ = _build(tmp_path, _dist(tmp_path))
    held = {"@portrayal/acme-box-2": first["@portrayal/acme-box-2"]}
    dist = _dist(tmp_path)
    (dist / "box-2.b.rear.svg").write_text("<svg>rear b, redrawn</svg>")
    again, _ = _build(tmp_path, dist, held)
    npm = _Npm(held)
    assert P.publish(tmp_path / "out", again, run=npm, allowance=0) == ["@portrayal/acme-box-2"]


def test_an_allowance_that_covers_every_new_package_holds_nothing_back(tmp_path):
    first, _ = _build(tmp_path, _dist(tmp_path))
    npm = _Npm({})
    order = P.publish(tmp_path / "out", first, run=npm, allowance=25)
    assert order[-1] == "@portrayal/index" and len(order) == len(first)


# ---- a priority list sends a needed device first (#2004) -----------------------

def _skins_held(tmp_path):
    """A first build, and npm holding only the skins package: both devices new."""
    first, _ = _build(tmp_path, _dist(tmp_path))
    held = {"@portrayal/components-acme": first["@portrayal/components-acme"]}
    again, _ = _build(tmp_path, _dist(tmp_path), held)
    return again, held


def test_a_listed_device_takes_the_allowance_though_it_sorts_second(tmp_path, capsys):
    state, held = _skins_held(tmp_path)
    order = P.publish(tmp_path / "out", state, run=_Npm(held), allowance=1,
                      priority=["@portrayal/acme-box-2"])
    assert order == ["@portrayal/acme-box-2"]
    out = capsys.readouterr().out
    assert "published @portrayal/acme-box-2@0.1.0 (first publish, priority)" in out
    assert "held 1 new packages for npm's daily quota (0 listed" in out


def test_a_listed_device_brings_its_new_skins_package_ahead_of_itself(tmp_path):
    """Its faces are drawn with its namespace's skins, so they go first, and
    both count against the allowance."""
    first, _ = _build(tmp_path, _dist(tmp_path))
    order = P.publish(tmp_path / "out", first, run=_Npm({}), allowance=2,
                      priority=["@portrayal/acme-box-2"])
    assert order == ["@portrayal/components-acme", "@portrayal/acme-box-2"]


def test_a_name_that_is_not_a_package_warns_and_changes_nothing(tmp_path, capsys):
    state, held = _skins_held(tmp_path)
    order = P.publish(tmp_path / "out", state, run=_Npm(held), allowance=1,
                      priority=["@portrayal/acme-box-9", "@portrayal/components-acme"])
    assert order == ["@portrayal/acme-box-1"]
    out = capsys.readouterr().out
    assert "priority: @portrayal/acme-box-9 is not a package of this build; skipped" in out
    assert "priority: @portrayal/components-acme is already on npm" in out


def test_with_no_list_the_order_is_by_name(tmp_path):
    state, held = _skins_held(tmp_path)
    assert P.publish(tmp_path / "out", state, run=_Npm(held), allowance=1) == \
        ["@portrayal/acme-box-1"]


def test_the_priority_file_is_one_name_a_line_with_comments(tmp_path):
    f = tmp_path / "npm-priority.txt"
    assert P.read_priority(f) == []
    f.write_text("# RocStack\n@portrayal/acme-box-2  # wanted first\n\n"
                 "@portrayal/acme-box-1\n@portrayal/acme-box-2\n")
    assert P.read_priority(f) == ["@portrayal/acme-box-2", "@portrayal/acme-box-1"]


def test_the_list_lives_where_the_release_reads_it():
    """main reads PRIORITY_FILE under --root, which the release leaves at the
    checkout. The file is outside `library/`, so editing it bumps nothing."""
    assert not P.PRIORITY_FILE.startswith("library/")
    assert (ROOT / P.PRIORITY_FILE).exists()
