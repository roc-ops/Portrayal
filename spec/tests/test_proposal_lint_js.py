"""`lintProposal` from `@portrayal/kit/proposal`, called from Node as the Add a
device page calls it (#1948, seam 1 of #1946).

The kit runs the library's own lint in Pyodide, over the browser bundle the
build publishes in library/dist/proposal, and returns the findings tagged by
box and line, the rules it skipped, and the library it checked against. Node
runs the same module a browser does, so these tests drive the real path: the
bundle, the component fetches, the Python.

PYODIDE IS INSTALLED, NOT ASSUMED. The tests need the `pyodide` npm package. It
is taken from $PORTRAYAL_PYODIDE_DIR, else installed once with npm into the
portrayal cache. A failed install fails the tests: a missing Pyodide must not
read as a clean proposal. Every test also asserts the script ran and returned
a result.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "spec" / "tests" / "js" / "proposal-lint.mjs"
BUNDLE = ROOT / "library" / "dist" / "proposal"
FIXTURE = ROOT / "spec" / "tests" / "fixtures" / "overlay-example"
DEVICE_PATH = "devices/example/overlay-switch/device.yaml"
DEVICE_TEXT = (FIXTURE / DEVICE_PATH).read_text()
PYODIDE_VERSION = "0.28.3"

# The rules a scoped lint skips (#1947), written out so a change is a decision.
SKIPPED = ["L53", "L68", "L103", "L111", "L123", "L124"]

pytestmark = [
    pytest.mark.skipif(shutil.which("node") is None, reason="node not installed"),
    pytest.mark.skipif(not (BUNDLE / "tools.zip").is_file(), reason="library/dist not built"),
]


def pyodide_dir():
    """The `pyodide` npm package: $PORTRAYAL_PYODIDE_DIR, or the portrayal
    cache, installing it there with npm the first time.

    ONCE, UNDER A LOCK, PACKAGES INCLUDED. Every xdist worker calls this, and
    on a fresh cache (every CI run) they would all install at once. Node's
    Pyodide also downloads each wheel the engine loads on first use and writes
    it beside pyodide.mjs with a plain write, so processes started side by
    side race on those files: one read a half-written wheel and the first
    check of a module failed in CI only. So the install and the first load of
    the packages happen here, one process at a time, before any test runs."""
    env = os.environ.get("PORTRAYAL_PYODIDE_DIR")
    if env:
        return Path(env)
    import fcntl

    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "portrayal"
    prefix = cache / f"pyodide-{PYODIDE_VERSION}"
    pkg = prefix / "node_modules" / "pyodide"
    warmed = prefix / ".packages-loaded"
    if warmed.is_file() and (pkg / "pyodide.mjs").is_file():
        return pkg
    if shutil.which("npm") is None:
        pytest.skip("npm not installed")
    cache.mkdir(parents=True, exist_ok=True)
    with open(cache / f"pyodide-{PYODIDE_VERSION}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not (pkg / "pyodide.mjs").is_file():
            prefix.mkdir(parents=True, exist_ok=True)
            (prefix / "package.json").write_text('{"private": true}\n')
            subprocess.run(["npm", "install", "--no-audit", "--no-fund", f"pyodide@{PYODIDE_VERSION}"],
                           cwd=prefix, check=True, capture_output=True, timeout=600)
        assert (pkg / "pyodide.mjs").is_file(), f"pyodide did not install at {pkg}"
        if not warmed.is_file():
            p = subprocess.run(["node", str(ROOT / "spec" / "tests" / "js" / "pyodide-warm.mjs"),
                                str(pkg / "pyodide.mjs")], capture_output=True, text=True, timeout=600)
            assert p.returncode == 0 and '"ran":true' in p.stdout, p.stdout[-2000:] + p.stderr[-3000:]
            warmed.write_text("pyyaml jsonschema\n")
    return pkg


def run(cases, **options):
    """Every case through one Node process, in order. Returns {name: result}."""
    options.setdefault("pyodideUrl", (pyodide_dir() / "pyodide.mjs").as_uri())
    options.setdefault("bundleUrl", BUNDLE.as_uri() + "/")
    p = subprocess.run(["node", str(SCRIPT)], input=json.dumps({"options": options, "cases": cases}),
                       capture_output=True, text=True, cwd=ROOT, timeout=900)
    assert p.returncode == 0, p.stderr[-3000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    for name, r in out["results"].items():
        assert "error" not in r, f"{name}: {r['error']}"
        assert isinstance(r.get("problems"), list), (name, r)
    return out["results"]


def device(text=DEVICE_TEXT):
    return [{"box": "device", "path": DEVICE_PATH, "text": text}]


def line_of(text, needle):
    """The 1-based line `needle` is on, read off the fixture text."""
    i = text.index(needle)
    return text.count("\n", 0, i) + 1


# A broken YAML block is the common case from a chat assistant: an unclosed
# flow sequence at `views:`.
BROKEN = DEVICE_TEXT.replace("views:", "views: [unclosed\n  - : :", 1)
BROKEN_CONTRACT = {"box": "component", "path": "example/led-broken/v1/contract.yaml",
                   "text": "name: led-broken\nkind: component\nskins: [default\nsize: {w: 3\n"}


# HEAVY, EVERY TEST THAT READS IT: one Node process boots Pyodide (about 2.5 s)
# and lints four proposals, about 4 s in all, paid again on each worker that
# runs one of its tests. Only the browser path answers what lintProposal hands
# back; the server parity test below reuses it.
@pytest.fixture(scope="module")
def results():
    bad = DEVICE_TEXT.replace("ref: std/sfp@1,", "ref: std/no-such-part@7,", 1)
    return run({"clean": device(), "unknown-ref": device(bad), "broken-yaml": device(BROKEN),
                "broken-contract": device() + [BROKEN_CONTRACT]})


@pytest.mark.heavy
def test_an_all_in_library_device_has_no_errors_and_names_what_was_skipped(results):
    r = results["clean"]
    assert [p for p in r["problems"] if p["severity"] == "error"] == []
    assert [s["rule"] for s in r["skipped"]] == SKIPPED
    assert all(s["reason"] for s in r["skipped"])
    assert r["maturity"] == "modelled"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["library"]["date"])
    assert re.fullmatch(r"[0-9a-f]{7,40}", r["library"]["commit"])


@pytest.mark.heavy
def test_a_ref_in_neither_the_library_nor_the_proposal_is_l5_on_its_line(results):
    bad = DEVICE_TEXT.replace("ref: std/sfp@1,", "ref: std/no-such-part@7,", 1)
    l5 = [p for p in results["unknown-ref"]["problems"] if p["rule"] == "L5"]
    assert l5, results["unknown-ref"]["problems"]
    p = l5[0]
    assert p["severity"] == "error"
    assert p["box"] == "device"
    assert p["path"] == DEVICE_PATH
    assert p["line"] == line_of(bad, "std/no-such-part@7")
    assert p["meaning"] and p["hint"]


@pytest.mark.heavy
def test_a_device_that_does_not_parse_is_l0_on_its_line_not_a_crash(results):
    l0 = [p for p in results["broken-yaml"]["problems"] if p["rule"] == "L0"]
    assert [(p["severity"], p["box"], p["path"]) for p in l0] == [("error", "device", DEVICE_PATH)], \
        results["broken-yaml"]["problems"]
    assert l0[0]["line"] in (line_of(BROKEN, "views: [unclosed"), line_of(BROKEN, "views: [unclosed") + 1)


@pytest.mark.heavy
def test_a_contract_that_does_not_parse_is_l0_on_its_box_not_a_crash(results):
    l0 = [p for p in results["broken-contract"]["problems"] if p["rule"] == "L0"]
    assert [(p["box"], p["path"]) for p in l0] == [("component", BROKEN_CONTRACT["path"])], \
        results["broken-contract"]["problems"]


# ---- parity with the lint command line ---------------------------------------

def seeded_proposal(tmp_path):
    """The fixture at maturity `modelled`, with faults on its own files (the
    same seeds as test_overlay_lint_scoped.py): a new vendor component naming a
    skin it does not have (L3), another no device seats (L89), an id that names
    its connector (L62), a vendor no registry knows (L55)."""
    p = tmp_path / "proposal"
    shutil.copytree(FIXTURE, p)
    (p / DEVICE_PATH).with_name("device.lock.json").unlink()
    comp = p / "components" / "example" / "led-blob" / "v1"
    shutil.copytree(ROOT / "library" / "components" / "common" / "led-dot" / "v1", comp)
    c = comp / "contract.yaml"
    c.write_text(c.read_text().replace("name: led-dot", "name: led-blob", 1)
                 .replace("skins: [default]", "skins: [default, amber]", 1))
    shutil.copytree(comp, p / "components" / "example" / "led-spare" / "v1")
    s = p / "components" / "example" / "led-spare" / "v1" / "contract.yaml"
    s.write_text(s.read_text().replace("name: led-blob", "name: led-spare", 1)
                 .replace("skins: [default, amber]", "skins: [default]", 1))
    f = p / DEVICE_PATH
    f.write_text(f.read_text().replace("maturity: draft", "maturity: modelled", 1)
                 .replace("ref: common/led-dot@1, at: [26.25", "ref: example/led-blob@1, at: [26.25", 1)
                 .replace("id: port-4, ref: std/sfp@1", "id: sfp-port-4, ref: std/sfp@1", 1))
    return p


def file_set(p):
    """The proposal folder as the page would hand it over, one box per file."""
    out = []
    for f in sorted(q for q in p.rglob("*") if q.is_file()):
        rel = f.relative_to(p).as_posix()
        box = ("device" if rel.endswith("device.yaml") else "component" if rel.endswith("contract.yaml")
               else "skin" if rel.endswith(".svg") else None)
        if box:
            out.append({"box": box, "path": rel, "text": f.read_text()})
    return out


def cli_findings(p):
    """(rule, file, message) for every finding `lint.py --scoped` prints."""
    r = subprocess.run([sys.executable, str(ROOT / "spec" / "tools" / "portrayal" / "lint.py"),
                        "--schemas", str(ROOT / "spec" / "schemas"), "--library", str(ROOT / "library"),
                        "--library", str(p), "--only-root", str(p), "--scoped"],
                       capture_output=True, text=True, cwd=ROOT, timeout=600)
    assert re.search(r"^LINT: SCOPED RUN", r.stdout, re.M), r.stdout[-3000:] + r.stderr[-3000:]
    out = []
    for m in re.finditer(r"^\s+(\S[^\n]*?): \[(L\d+)\] ([^\n]*)", r.stdout, re.M):
        path = m.group(1)
        rel = Path(path).relative_to(p).as_posix() if path.startswith(str(p)) else path
        out.append((m.group(2), rel, m.group(3)))
    return sorted(out)


# HEAVY: it runs lint.py beside the kit, about 11 s together.
@pytest.mark.heavy
def test_lint_proposal_finds_what_the_lint_command_line_finds(tmp_path):
    p = seeded_proposal(tmp_path)
    expected = cli_findings(p)
    # the seeds are there, so this is not two empty lists agreeing
    assert {"L3", "L55", "L62", "L89"} <= {rule for rule, _, _ in expected}, expected
    r = run({"seeded": file_set(p)})["seeded"]
    got = sorted((q["rule"], q["path"], q["message"]) for q in r["problems"])
    assert got == expected


# ---- the presenter's fallback: the same call, pointed at a local server ------

@pytest.fixture(scope="module")
def server():
    """proposal_server.py on a free port, for the module; yields its URL."""
    env = dict(os.environ, PYTHONPATH=str(ROOT / "spec" / "tools"))
    p = subprocess.Popen([sys.executable, str(ROOT / "spec" / "tools" / "portrayal" / "proposal_server.py"),
                          "--port", "0"], cwd=ROOT, env=env, stdout=subprocess.PIPE, text=True)
    try:
        line = p.stdout.readline()
        m = re.search(r"(http://127\.0\.0\.1:\d+)/", line)
        assert m, f"the server said {line!r}"
        yield m.group(1)
    finally:
        p.terminate()
        p.wait(timeout=10)


# HEAVY: the server reads the whole library's L62 facts at start, about 8 s.
@pytest.mark.heavy
def test_the_same_call_against_a_local_server_returns_the_same_result(results, server):
    bad = DEVICE_TEXT.replace("ref: std/sfp@1,", "ref: std/no-such-part@7,", 1)
    via = run({"clean": device(), "unknown-ref": device(bad), "broken-yaml": device(BROKEN),
               "broken-contract": device() + [BROKEN_CONTRACT]}, tools={"server": server})
    for name in ("clean", "unknown-ref", "broken-yaml", "broken-contract"):
        assert via[name]["problems"] == results[name]["problems"], name
        assert via[name]["skipped"] == results[name]["skipped"]
        assert via[name]["maturity"] == "modelled"
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", via[name]["library"]["date"])
    assert any(q["rule"] == "L5" for q in via["unknown-ref"]["problems"])


# HEAVY: its own Node process boots Pyodide and lints three times, about 5 s.
# The cache it guards lives only in the browser's long-lived Python.
@pytest.mark.heavy
def test_a_re_check_sees_the_new_text_of_a_proposal_component(tmp_path):
    """Lint caches by ref for the life of a process, and the browser's Python
    checks one version of a proposal after another: a fixed component must not
    be answered from the first check."""
    files = file_set(seeded_proposal(tmp_path))
    fixed = [dict(f, text=f["text"].replace("skins: [default, amber]", "skins: [default]"))
             if f["path"].endswith("led-blob/v1/contract.yaml") else f for f in files]
    r = run({"first": files, "fixed": fixed, "again": files})
    l3 = {name: [q for q in r[name]["problems"] if q["rule"] == "L3"] for name in r}
    assert l3["first"] and l3["again"], r["first"]["problems"]
    assert all(q["box"] == "component" for q in l3["first"])
    assert l3["fixed"] == []


def test_a_failure_that_is_not_an_error_reaches_the_page_as_an_error_with_its_words():
    """Pyodide and a worker can reject with an object that is not an Error; it
    printed as "[object Object]" in CI. The kit hands the page an Error whose
    message carries what the object said, and the test drivers print every
    field of anything else. No Pyodide: the kit's own conversion, in Node."""
    script = """
import { asError } from './kit/proposal.js';
import { describeError } from './spec/tests/js/describe-error.mjs';
const plain = asError({ message: 'wheel integrity check failed', name: 'PythonError' }, 'lintProposal');
const bare = asError({ type: 'error', filename: 'pyodide.asm.wasm' }, 'lintProposal');
const kept = new TypeError('kept');
console.log(JSON.stringify({ ran: true, plain: [plain instanceof Error, plain.message],
  bare: [bare instanceof Error, bare.message], same: asError(kept, 'x') === kept,
  described: describeError({ type: 'error', filename: 'x.wasm' }) }));
"""
    p = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True,
                       cwd=ROOT, timeout=60)
    assert p.returncode == 0, p.stderr[-3000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    assert out["plain"] == [True, "lintProposal: wheel integrity check failed"]
    assert out["bare"][0] is True and "pyodide.asm.wasm" in out["bare"][1], out["bare"]
    assert out["same"] is True
    assert "[object Object]" in out["described"] and "x.wasm" in out["described"]
