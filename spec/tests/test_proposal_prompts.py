"""The two prompts of Add a device (#1952, spec #1946).

Prompt 1 is written by the build from the library and the modelling guide
(`proposal_prompts.py` -> `dist/proposal/prompt-1.txt` and `prompts.json`). It
asks a chat assistant for a parts list in the format `partsCheck` reads.

Prompt 2 is assembled by the kit from a parts answer (`promptTwo` in
`@portrayal/kit/proposal`), called from Node as the page calls it. It carries
the exact references of the answer, the device-writing rules, the port-block
rule, the six-face rule and the box headings `lintProposal` reads.

The fixture library (fixtures/parts-check/library.json) fixes what the prompts
say, so the expected values here come from that file, not from the library of
the day; the tests on library/dist check the real build. Every Node test
asserts the script ran and returned a prompt, so a missing Node cannot pass.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from portrayal import proposal_prompts

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "spec" / "tests" / "fixtures" / "parts-check" / "library.json"
GUIDE = ROOT / "docs" / "modelling-a-device.md"
GLOSSARY = ROOT / "GLOSSARY.md"
DIST = ROOT / "library" / "dist"
LIMIT = 8000
STAMP = {"date": "2026-11-30", "commit": "abc1234"}


def fixture_library():
    doc = json.loads(FIXTURE.read_text())
    return {"components": doc["components"], "vendors": doc["vendors"], "standards": doc["standards"]}


def fixture_prompts():
    return proposal_prompts.prompts(fixture_library(), GUIDE.read_text(), GLOSSARY.read_text(), STAMP)


# ---- prompt 1 -----------------------------------------------------------------

def test_prompt_one_lists_the_port_standards_the_library_has_parts_for():
    one = fixture_prompts()["one"]
    assert len(one) < LIMIT, len(one)
    listed = re.search(r"^Port standards: (.+)$", one, re.M).group(1)
    assert [s.strip() for s in listed.split(",")] == ["qsfp28", "qsfp56", "rj45", "sfp", "usb-a"]
    ganged = re.search(r"^Ganged forms exist for: (.+)$", one, re.M).group(1)
    assert [s.strip() for s in ganged.split(",")] == ["qsfp", "rj45", "sfp"]


REF = re.compile(r"(?<![\w/.-])([a-z0-9][a-z0-9-]*)/([a-z0-9][a-z0-9._-]*?)(?:@v?(\d+))?(?![\w/@-])")


def named_components(text, library):
    """Every `ns/name[@N]` in `text` whose namespace is one the library has or a
    shared one: what the prompt names as a component."""
    spaces = {e["ns"] for e in library["components"]} | {"std", "common", "generic"}
    return {(m.group(1), m.group(2), m.group(3)) for m in REF.finditer(text) if m.group(1) in spaces}


def unknown_components(text, library):
    have = {(e["ns"], e["name"]) for e in library["components"]}
    majors = {(e["ns"], e["name"], str(e["major"]).lstrip("v")) for e in library["components"]}
    return sorted(f"{ns}/{name}" + (f"@{major}" if major else "")
                  for ns, name, major in named_components(text, library)
                  if (ns, name) not in have or major and (ns, name, major) not in majors)


def test_the_component_finder_finds_what_a_prompt_names():
    # the finder the next test leans on, shown to find a real reference and a missing one
    lib = fixture_library()
    assert unknown_components("use std/sfp-ganged@1 or common/fan-80mm, not a/b", lib) == ["common/fan-80mm"]
    assert unknown_components("std/sfp@9", lib) == ["std/sfp@9"]
    assert unknown_components("plain words and `std/rj45-ganged`", lib) == []


def test_prompt_one_names_no_component_the_fixture_library_lacks():
    lib = fixture_library()
    one = fixture_prompts()["one"]
    assert named_components(one, lib), "the prompt names no component at all: the finder found nothing"
    assert unknown_components(one, lib) == []


def test_prompt_one_follows_the_library_it_is_built_from():
    # regenerated, not hand-kept: a standard the library gains is in the next prompt
    lib = fixture_library()
    lib["components"].append({"ns": "std", "name": "osfp", "class": "port", "major": "v1",
                              "conforms": "osfp", "superseded-by": None})
    lib["standards"]["standards"]["osfp"] = {"w": 22.6}
    one = proposal_prompts.prompts(lib, GUIDE.read_text(), GLOSSARY.read_text(), STAMP)["one"]
    assert "osfp" in re.search(r"^Port standards: (.+)$", one, re.M).group(1).split(", ")
    assert "osfp" not in re.search(r"^Port standards: (.+)$", fixture_prompts()["one"], re.M).group(1)


# ---- prompt 2 -----------------------------------------------------------------

SCRIPT = ROOT / "spec" / "tests" / "js" / "proposal-prompts.mjs"
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")

# The parts lists of the spec's fixtures, as an assistant would answer prompt 1.
CASES = {
    "all-in-library": """vendor: cisco
model: N9K-TEST
- port: rj45 | count: 4 | rows: 1 | form: single | face: front
- port: sfp | count: 4 | rows: 1 | form: single | face: front
- part: cisco/nxa-pac-1100w | count: 2 | face: rear
- part: common/fan-40mm | count: 4 | face: rear
""",
    "ganged-block": """vendor: cisco
model: N9K-BLOCK
- port: sfp | count: 48 | rows: 2 | form: ganged | face: front
- port: rj45 | count: 1 | rows: 1 | form: single | face: rear
""",
    "no-grouping": """vendor: cisco
model: N9K-ASK
- port: rj45 | count: 24 | rows: 2 | face: front
""",
    "pick-list": """vendor: fs
model: PANEL-24
- part: keystone insert | conforms: keystone-opening | count: 24 | face: front
""",
    "new-vendor-component": """vendor: cisco
model: N9K-NEW
- port: sfp | count: 4 | rows: 1 | form: single | face: front
- part: cisco/nxa-pac-3000w-hv | count: 2 | face: rear
""",
    "shared-candidate": """vendor: cisco
model: N9K-SHARED
- port: sfp | count: 4 | rows: 1 | form: single | face: front
- part: common/fan-120mm | count: 1 | face: rear
""",
    "new-standard": """vendor: cisco
model: N9K-OSFP
- port: osfp-xd | count: 8 | rows: 1 | form: single | face: front
""",
    "new-standard-part": """vendor: cisco
model: N9K-MCRPS
- port: sfp | count: 4 | rows: 1 | form: single | face: front
- part: cisco/psu-x | conforms: m-crps | count: 2 | face: rear
""",
    "unknown-vendor": """vendor: Acme Networks
model: AX-8
- port: rj45 | count: 8 | rows: 1 | form: ganged | face: front
- part: acme-networks/psu-150 | count: 1 | face: rear
""",
}


def run_two(cases=CASES, prompts=None):
    """Every case through checkParts and promptTwo in one Node process."""
    prompts = prompts or fixture_prompts()
    p = subprocess.run(["node", str(SCRIPT)],
                       input=json.dumps({"library": str(FIXTURE), "prompts": prompts,
                                         "cases": [{"name": k, "text": v} for k, v in cases.items()]}),
                       capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert p.returncode == 0, p.stderr[-3000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    assert set(out["results"]) == set(cases), "a case returned nothing"
    for name, r in out["results"].items():
        assert "error" not in r, f"{name}: {r['error']}"
        assert isinstance(r.get("prompt"), str) and r["prompt"].strip(), f"{name}: no prompt"
        assert r["answer"]["lines"], f"{name}: the parts list was not read"
    return out["results"]


def answer_refs(answer):
    """Every reference a parts answer gives: line refs, both forms, pick lists,
    the new vendor components (written at major 1) and the shared candidates."""
    refs = set()
    for l in answer["lines"]:
        if l["ref"]:
            refs.add(l["ref"])
        refs.update(f["ref"] for f in (l["forms"] or {}).values() if f and f.get("ref"))
        refs.update(l["candidates"])
    refs.update(f"{k}@1" for k in answer["newVendorComponents"])
    refs.update(c["ref"] for c in answer["sharedCandidates"])
    return refs


def prompt_refs(prompt):
    """Every `ns/name@N` the prompt writes."""
    return {f"{m.group(1)}/{m.group(2)}@{m.group(3)}" for m in REF.finditer(prompt) if m.group(3)}


@needs_node
def test_prompt_two_carries_every_reference_of_the_answer_and_no_other():
    results = run_two()
    for name, r in results.items():
        want = answer_refs(r["answer"])
        got = prompt_refs(r["prompt"])
        assert got == want, f"{name}: missing {sorted(want - got)}, extra {sorted(got - want)}"
    # the cases between them give every kind of reference, so the check above is not vacuous
    assert answer_refs(results["all-in-library"]["answer"]) == {
        "std/rj45@2", "std/sfp@1", "cisco/nxa-pac-1100w@1", "common/fan-40mm@1"}
    assert {"std/rj45@2", "std/rj45-ganged@2"} <= answer_refs(results["no-grouping"]["answer"])
    assert len(results["pick-list"]["answer"]["lines"][0]["candidates"]) > 1
    assert "cisco/nxa-pac-3000w-hv@1" in answer_refs(results["new-vendor-component"]["answer"])
    assert "cisco/fan-120mm@1" in answer_refs(results["shared-candidate"]["answer"])
    assert "cisco/osfp-xd@1" in answer_refs(results["new-standard"]["answer"])


@needs_node
def test_prompt_two_names_no_bare_component_beyond_the_answer():
    lib = fixture_library()
    for name, r in run_two().items():
        bare = {f"{ns}/{n}" for ns, n, major in named_components(r["prompt"], lib) if not major}
        # the shared part a candidate stands in for is named, without a major
        allowed = ({ref.split("@")[0] for ref in answer_refs(r["answer"])}
                   | {c["for"] for c in r["answer"]["sharedCandidates"]})
        assert bare <= allowed, f"{name}: {sorted(bare - allowed)}"


@needs_node
def test_a_shared_candidate_is_a_part_to_write_and_nothing_is_left_out():
    """ADR 0003: a missing shared part, a port of an unlisted standard and a
    part conforming to one are each written with the proposal, in the vendor
    namespace, and the prompt never tells the assistant to stop."""
    results = run_two()
    want = {"shared-candidate": ("cisco/fan-120mm", 4), "new-standard": ("cisco/osfp-xd", 3),
            "new-standard-part": ("cisco/psu-x", 4)}
    for name, (key, n) in want.items():
        t = results[name]["prompt"]
        ns, part = key.split("/")
        assert re.search(rf"^- line {n} .*shared candidate {re.escape(key)}@1", t, re.M), t
        assert f"### component box: {ns}/{part}/v1/contract.yaml" in t, name
        assert "STOP" not in t and "leave those parts out" not in t, name
        assert "needs its own pull request first" not in t, name
        # said once: the part may be redrawn after the proposal is submitted
        assert len(re.findall(r"may redraw", t)) == 1, name
    assert "in place of common/fan-120mm" in results["shared-candidate"]["prompt"]
    for name in ("new-standard", "new-standard-part"):
        line = re.search(r"^- line \d .*shared candidate.*$", results[name]["prompt"], re.M).group(0)
        assert "new standard needed" in line and "`other`" in line, line
    assert "new standard needed" not in results["shared-candidate"]["prompt"]
    for name in ("all-in-library", "new-vendor-component"):
        assert "shared candidate" not in results[name]["prompt"], name


@needs_node
def test_a_shared_candidate_is_never_given_a_box_in_a_shared_namespace():
    seen = 0
    for name, r in run_two().items():
        for box, path in HEADING.findall(r["prompt"]):
            seen += 1
            assert path.split("/")[0] not in ("std", "common", "generic"), (name, box, path)
    assert seen > len(CASES)


# A large parts list: 25 lines, every kind of line the check gives, as a big
# chassis would be described.
LARGE = "vendor: cisco\nmodel: N9K-BIG\n" + "".join(
    [f"- port: sfp | count: 48 | rows: 2 | form: ganged | face: front\n",
     f"- port: rj45 | count: 24 | rows: 2 | face: front\n",
     f"- part: keystone insert | conforms: keystone-opening | count: 24 | face: front\n",
     f"- part: common/fan-120mm | count: 1 | face: rear\n",
     f"- port: osfp-xd | count: 8 | rows: 1 | form: single | face: front\n"] * 2
    + [f"- part: cisco/nxa-pac-{w}w | count: 2 | face: rear\n" for w in range(1000, 1015)])


# Far past any real list: 60 parts, each its own pick list.
HUGE = "vendor: cisco\nmodel: N9K-HUGE\n" + "".join(
    f"- part: keystone insert | conforms: keystone-opening | count: {n} | face: front\n" for n in range(1, 61))


@needs_node
def test_a_list_too_long_to_carry_is_cut_and_the_prompt_says_so():
    r = run_two({"huge": HUGE})["huge"]
    t = r["prompt"]
    assert len(t) < LIMIT, len(t)
    assert "not listed, to keep this prompt under 8000 characters" in t
    assert "- line 3 " in t and "60" in t.split("not listed")[0].rsplit("- lines", 1)[1]


@needs_node
def test_each_prompt_two_is_under_8000_characters():
    results = run_two({**CASES, "large": LARGE})
    assert len(results["large"]["answer"]["lines"]) == 25
    for name, r in results.items():
        assert len(r["prompt"]) < LIMIT, (name, len(r["prompt"]))


def test_the_guide_is_quoted_as_plain_prose():
    # an assistant without the checkout cannot open a linked page, and bold
    # markers or a doubled term ("Modelled means: `modelled`:") read as noise
    p = fixture_prompts()
    texts = [p["one"]] + [r["text"] for r in p["two"]["rules"]]
    for t in texts:
        assert "**" not in t
        assert not re.search(r"\]\(|\b[\w-]+\.md\b", t), t
    writing = next(r["text"] for r in p["two"]["rules"] if r["id"] == "writing")
    assert "Modelled means: every face is sourced." in writing


@needs_node
def test_the_parts_list_prompt_one_shows_is_one_the_parts_check_reads():
    r = run_two({"example": None})["example"]["answer"]
    assert r["unread"] == []
    assert len(r["lines"]) == 4
    assert [l["kind"] for l in r["lines"]] == ["port", "port", "port", "part"]
    ports = r["lines"][:3]
    assert [l["group"] for l in ports] == ["in-library"] * 3
    assert [(l["count"], l["rows"], l["form"], l["face"]) for l in ports] == [
        (48, 2, "ganged", "front"), (4, 1, "single", "front"), (1, 1, "single", "rear")]


HEADING = re.compile(r"^### (\w+) box: (\S+)", re.M)


@needs_node
def test_prompt_two_heads_each_file_with_a_box_lint_proposal_reads():
    results = run_two()
    boxes = {name: HEADING.findall(r["prompt"]) for name, r in results.items()}
    for name, found in boxes.items():
        assert found, f"{name}: no box heading"
        assert {b for b, _ in found} <= {"device", "layout", "component", "skin"}, name
    # a run of 8 or more identical ports asks for a layout, else a device
    assert boxes["ganged-block"][0] == ("layout", "cisco/n9k-block/layout.yaml")
    assert boxes["no-grouping"][0] == ("layout", "cisco/n9k-ask/layout.yaml")
    assert boxes["all-in-library"] == [("device", "cisco/n9k-test/device.yaml")]
    # a new vendor component gets a contract box and an optional skin box
    assert boxes["new-vendor-component"][1:] == [
        ("component", "cisco/nxa-pac-3000w-hv/v1/contract.yaml"),
        ("skin", "cisco/nxa-pac-3000w-hv/v1/skins/default.svg")]
    # a shared candidate gets the same pair, under the vendor
    assert boxes["shared-candidate"][1:] == [
        ("component", "cisco/fan-120mm/v1/contract.yaml"),
        ("skin", "cisco/fan-120mm/v1/skins/default.svg")]
    assert boxes["new-standard"] == [
        ("layout", "cisco/n9k-osfp/layout.yaml"),
        ("component", "cisco/osfp-xd/v1/contract.yaml"),
        ("skin", "cisco/osfp-xd/v1/skins/default.svg")]
    # the unknown vendor's folder is the namespace the parts check gave it
    assert boxes["unknown-vendor"][0] == ("layout", "acme-networks/ax-8/layout.yaml")


@needs_node
def test_prompt_two_carries_the_writing_port_block_and_six_face_rules():
    results = run_two()
    for name, r in results.items():
        t = r["prompt"]
        assert "maturity: modelled" in t, name
        assert "8 or more identical ports" in t, name
        assert "front, rear, top, bottom, left, right" in t and "`empty:`" in t, name
        assert "Write each file as its own code block" in t, name
        assert "kind: device" in t, name          # the canonical shape, from the guide
    assert "components.blocks" in results["ganged-block"]["prompt"]
    assert "components.blocks" not in results["all-in-library"]["prompt"]
    # a run of an unlisted standard is still a run: its candidate goes in a port block
    assert "components.blocks" in results["new-standard"]["prompt"]


# ---- the build ----------------------------------------------------------------

built = pytest.mark.skipif(not (DIST / "proposal" / "prompts.json").is_file(),
                           reason="library/dist not built; run ./build.sh")


def dist_library():
    return {"components": json.loads((DIST / "components.json").read_text())["components"],
            "vendors": json.loads((DIST / "vendors.json").read_text()),
            "standards": json.loads((DIST / "standards.json").read_text())}


@built
def test_the_build_writes_prompt_one_as_this_tree_generates_it():
    # regenerated by the build, not kept: the file is what the generator makes of
    # the dist it sits in and the guide in this tree
    shipped = (DIST / "proposal" / "prompt-1.txt").read_text()
    doc = json.loads((DIST / "proposal" / "prompts.json").read_text())
    stamp = json.loads((DIST / "proposal" / "library.json").read_text())
    want = proposal_prompts.prompts(dist_library(), GUIDE.read_text(), GLOSSARY.read_text(),
                                    {"date": stamp["date"], "commit": stamp["commit"]})
    assert shipped == want["one"] == doc["one"]
    assert doc["two"] == want["two"]
    assert doc["library"] == {"date": stamp["date"], "commit": stamp["commit"]}


@built
def test_the_built_prompt_one_is_short_and_names_only_library_components():
    one = (DIST / "proposal" / "prompt-1.txt").read_text()
    lib = dist_library()
    assert len(one) < LIMIT, len(one)
    assert named_components(one, lib), "the finder found no component in the built prompt"
    assert unknown_components(one, lib) == []
    listed = re.search(r"^Port standards: (.+)$", one, re.M).group(1).split(", ")
    assert {"rj45", "sfp", "qsfp28", "usb-c"} <= set(listed)
    # generic/ holds the mating side (a lug, a plug), not a port a device presents
    assert not {"ring-lug", "two-hole-lug-1"} & set(listed)
