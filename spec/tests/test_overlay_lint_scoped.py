"""Scoped overlay lint: a proposal linted against the library, checking only
what the proposal names (#1947, for the Add a device page, #1946).

`lint.py --library library --library P --only-root P --scoped` is the overlay
lint of test_overlay_library.py with the whole-library walks taken out. What is
held here, with the fixture in spec/tests/fixtures/overlay-example:

  - the proposal's own files get the same findings as the full overlay walk,
    less the rules a scoped run skips;
  - the rules that need the whole library, and the lock check L53, are named as
    skipped in the output, never silently passed;
  - a ref in neither the library nor the proposal is still error L5.

Every test asserts lint ran over the proposal's files, so a run that checked
nothing cannot pass.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "spec" / "tests" / "fixtures" / "overlay-example"
LINT = ROOT / "spec" / "tools" / "portrayal" / "lint.py"
DEVICE = Path("devices") / "example" / "overlay-switch" / "device.yaml"

# The rules a scoped run skips, written out rather than read from lint.RULES,
# so a rule that changes scope shows up here as a decision. L55 and L89 are
# library rules too, but they answer about the proposal's own folder and run.
SKIPPED = ["L53", "L68", "L103", "L111", "L123", "L124"]


def lint(proposal, scoped=True):
    args = [sys.executable, str(LINT), "--schemas", str(ROOT / "spec" / "schemas"),
            "--library", str(ROOT / "library"), "--library", str(proposal),
            "--only-root", str(proposal)]
    if scoped:
        args.append("--scoped")
    return subprocess.run(args, capture_output=True, text=True, cwd=ROOT, timeout=600)


def checked(r):
    """How many files the run linted, from its closing line; fails the test if
    the run printed no such line."""
    m = re.search(r"LINT: (?:ok \(|\d+ error\(s\) across )(\d+) file", r.stdout)
    assert m, r.stdout[-3000:] + r.stderr[-3000:]
    return int(m.group(1))


def findings(r):
    """Every finding printed, as (rule, the whole line), whatever its severity.
    The whole line, so two runs agree on the message and not only the file."""
    return sorted((m.group(1), m.group(0).strip())
                  for m in re.finditer(r"^\s+\S[^\n]*?: \[(L\d+)\][^\n]*", r.stdout, re.M))


def warning_counts(r):
    """{rule: how many warnings}, from each rule's count line. Lint prints five
    warnings of a rule and tallies the rest by file, so the lines alone would
    let a sixth go missing unnoticed."""
    return {m.group(2): int(m.group(1))
            for m in re.finditer(r"^LINT: (\d+) warning\(s\) \[(L\d+)\]", r.stdout, re.M)}


def proposal(tmp_path):
    dst = tmp_path / "proposal"
    shutil.copytree(FIXTURE, dst)
    return dst


def test_a_scoped_run_names_the_rules_it_skipped():
    r = lint(FIXTURE)
    assert checked(r) >= 1
    m = re.search(r"^LINT: SCOPED RUN.*skipped, not passed: (.*)$", r.stdout, re.M)
    assert m, r.stdout[-3000:]
    assert m.group(1).split() == SKIPPED
    # and none of them was reported anyway
    assert not [f for f in findings(r) if f[0] in SKIPPED], findings(r)


def seeded_proposal(tmp_path):
    """The fixture with faults on its own files: a new vendor component that
    names a skin it does not have (L3), another that no device seats (L89), an
    id that names its connector (L62, read against the whole library's
    vocabulary), and a vendor no registry knows (L55)."""
    p = proposal(tmp_path)
    comp = p / "components" / "example" / "led-blob" / "v1"
    shutil.copytree(ROOT / "library" / "components" / "common" / "led-dot" / "v1", comp)
    c = comp / "contract.yaml"
    c.write_text(c.read_text().replace("name: led-dot", "name: led-blob", 1)
                 .replace("skins: [default]", "skins: [default, amber]", 1))
    shutil.copytree(comp, p / "components" / "example" / "led-spare" / "v1")
    s = p / "components" / "example" / "led-spare" / "v1" / "contract.yaml"
    s.write_text(s.read_text().replace("name: led-blob", "name: led-spare", 1)
                 .replace("skins: [default, amber]", "skins: [default]", 1))
    f = p / DEVICE
    f.write_text(f.read_text()
                 .replace("ref: common/led-dot@1, at: [26.25", "ref: example/led-blob@1, at: [26.25", 1)
                 .replace("id: port-4, ref: std/sfp@1", "id: sfp-port-4, ref: std/sfp@1", 1))
    return p


# HEAVY: it runs the full overlay lint, the one that reads the whole library,
# beside the scoped one; that alone is most of the five-second light budget.
@pytest.mark.heavy
def test_a_scoped_run_finds_what_the_full_overlay_run_finds_on_the_proposal(tmp_path):
    p = seeded_proposal(tmp_path)
    scoped, full = lint(p), lint(p, scoped=False)
    assert checked(scoped) == checked(full) >= 2
    expected = [f for f in findings(full) if f[0] not in SKIPPED]
    # the seeded faults are there, so the comparison is not of two empty lists
    assert {"L3", "L55", "L62", "L89"} <= {code for code, _ in expected}, findings(full)
    assert any("led-blob" in line for _, line in expected), findings(full)
    assert findings(scoped) == expected
    assert warning_counts(scoped) == {c: n for c, n in warning_counts(full).items()
                                      if c not in SKIPPED}
    assert scoped.returncode == full.returncode


def test_a_ref_in_neither_the_library_nor_the_proposal_is_still_l5(tmp_path):
    p = proposal(tmp_path)
    f = p / DEVICE
    f.write_text(f.read_text().replace("ref: std/sfp@1,", "ref: std/no-such-part@7,", 1))
    r = lint(p)
    assert checked(r) >= 1
    assert r.returncode == 1, r.stdout[-3000:]
    l5 = [line for code, line in findings(r) if code == "L5"]
    assert any("std/no-such-part@7" in line for line in l5), r.stdout[-3000:]
    assert re.search(r"^LINT: SCOPED RUN", r.stdout, re.M), r.stdout[-3000:]


def test_every_library_rule_is_either_run_or_skipped_by_a_scoped_run():
    """A library-scope rule added to the catalogue has to be placed: run over the
    proposal (SCOPED_RUNS) or skipped and named (SCOPED_SKIPS). Unplaced, the
    output could name it as skipped while it still ran, or say nothing."""
    from portrayal import lint as lint_mod
    library = {c for c, v in lint_mod.RULES.items() if v[0] == "library"}
    runs, skips = set(lint_mod.SCOPED_RUNS), set(lint_mod.SCOPED_SKIPS)
    assert len(library) >= 7
    assert not runs & skips
    assert library == runs | (skips - {"L53"}), sorted(library ^ (runs | skips - {"L53"}))
    assert list(lint_mod.SCOPED_SKIPS) == SKIPPED
