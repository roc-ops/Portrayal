"""`partsCheck` from `@portrayal/kit/proposal`, called from Node as the Add a
device page calls it (#1951, seam 1 of #1946).

A pasted parts list comes back as a parts answer: each line in one of four
groups (in the library, new vendor component, shared candidate, unsure), the
ganged or single form of each port line with its registry pitch, pick lists for
unclear matches, new standards (marked) and unknown vendors (flagged). Nothing
in the answer stops a proposal (#1985, ADR 0003): a shared part or a standard
the library lacks is a shared candidate in the vendor namespace, marked by rule.

The cases run over a small fixture library (fixtures/parts-check/library.json)
so each answer is fixed by the fixture, not by whatever the library holds
today; one test runs the published index in library/dist. Every test asserts
the script ran and returned an answer, so a missing Node cannot pass.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "spec" / "tests" / "js" / "parts-check.mjs"
FIXTURE = ROOT / "spec" / "tests" / "fixtures" / "parts-check" / "library.json"
DIST = ROOT / "library" / "dist"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def run(cases, library=None):
    """Every case through one Node process. Returns {name: answer}."""
    library = library or {"file": str(FIXTURE)}
    p = subprocess.run(["node", str(SCRIPT)],
                       input=json.dumps({"library": library,
                                         "cases": [{"name": k, "text": v} for k, v in cases.items()]}),
                       capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert p.returncode == 0, p.stderr[-3000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    assert set(out["results"]) == set(cases), "a case returned no answer"
    for name, r in out["results"].items():
        assert "error" not in r, f"{name}: {r['error']}"
        assert isinstance(r.get("lines"), list) and r["lines"], f"{name}: no lines in {r}"
    return out["results"]


def one(text):
    return run({"x": text})["x"]


def line(answer, n=0):
    return answer["lines"][n]


# ---- in the library ----------------------------------------------------------

def test_a_list_wholly_in_the_library_is_all_in_library_with_no_marks():
    a = one("""vendor: cisco
model: N9K-TEST
- port: rj45 | count: 48 | rows: 2 | form: ganged | face: front
- port: sfp | count: 4 | rows: 1 | form: single | face: front
- part: cisco/nxa-pac-1100w | count: 2 | face: rear
- part: common/fan-40mm | count: 4 | face: rear
""")
    assert [l["group"] for l in a["lines"]] == ["in-library"] * 4
    assert [l["ref"] for l in a["lines"]] == [
        "std/rj45-ganged@2", "std/sfp@1", "cisco/nxa-pac-1100w@1", "common/fan-40mm@1"]
    assert a["counts"] == {"in-library": 4, "new-vendor-component": 0,
                           "shared-candidate": 0, "unsure": 0}
    assert [l["marks"] for l in a["lines"]] == [[]] * 4
    assert a["sharedCandidates"] == []
    assert a["vendor"] == {"name": "cisco", "ns": "cisco", "known": True}
    assert a["model"] == "N9K-TEST"
    assert a["unknownVendors"] == [] and a["newStandards"] == []


# ---- ganged, single, and a port line that does not say -----------------------

def test_a_ganged_port_line_gets_the_ganged_form_with_its_registry_pitch():
    a = run({"sfp": "- port: sfp | count: 48 | rows: 2 | ganged",
             "qsfp": "- port: qsfp | count: 8 | rows: 2 | form: ganged"})
    sfp, qsfp = line(a["sfp"]), line(a["qsfp"])
    assert (sfp["group"], sfp["form"], sfp["ref"]) == ("in-library", "ganged", "std/sfp-ganged@1")
    assert sfp["forms"] == {"ganged": {"ref": "std/sfp-ganged@1", "standard": "sfp-ganged",
                                       "pitch": None, "rowPitch": 15.0}}
    assert (sfp["count"], sfp["rows"]) == (48, 2)
    assert qsfp["forms"]["ganged"]["pitch"] == 19.0
    assert sfp["choose"] is None and not sfp["candidates"]


def test_a_single_port_line_gets_the_single_form():
    r = line(one("- port: sfp | count: 2 | form: single"))
    assert (r["group"], r["form"], r["ref"]) == ("in-library", "single", "std/sfp@1")
    assert list(r["forms"]) == ["single"]


def test_a_port_line_that_does_not_say_gets_both_forms_and_choose_from_the_photo():
    r = line(one("- port: rj45 | count: 24 | rows: 2 | face: front"))
    assert r["group"] == "in-library" and r["marks"] == []
    assert r["form"] is None and r["ref"] is None
    assert r["choose"] == "photo"
    assert r["forms"] == {
        "single": {"ref": "std/rj45@2", "standard": "rj45", "pitch": None, "rowPitch": None},
        "ganged": {"ref": "std/rj45-ganged@2", "standard": "rj45-ganged", "pitch": None, "rowPitch": None}}
    assert "photo" in r["reason"]


def test_an_unstated_port_with_no_ganged_form_in_the_registry_is_single():
    r = line(one("- port: usb-a | count: 2"))
    assert (r["group"], r["ref"], r["choose"]) == ("in-library", "std/usb-a@1", None)
    assert list(r["forms"]) == ["single"]
    assert "no ganged form" in r["reason"]


def test_a_single_port_counted_once_is_single_without_asking():
    r = line(one("- port: rj45 | count: 1 | face: rear"))
    assert (r["ref"], r["choose"]) == ("std/rj45@2", None)


# ---- unclear matches: a short pick list, never a guess ------------------------

def test_a_standard_several_parts_conform_to_is_unsure_with_a_pick_list():
    r = line(one("- part: keystone insert | conforms: keystone-opening | count: 12"))
    assert (r["group"], r["ref"], r["choose"]) == ("unsure", None, "pick")
    assert r["candidates"] == ["common/keystone-blank@2", "common/keystone-clip@3",
                               "fs/keystone-rj45-cat6@1"]
    assert r["marks"] == []


def test_a_port_standard_written_loosely_offers_the_near_standards():
    r = line(one("- port: QSFP | count: 4 | form: single"))
    assert (r["group"], r["choose"]) == ("unsure", "pick")
    assert r["candidates"] == ["std/qsfp28@1", "std/qsfp56@1"]


def test_a_vendor_part_named_near_two_existing_ones_is_unsure():
    r = line(one("vendor: cisco\n- part: cisco/nxa-fan | count: 4"))
    assert (r["group"], r["choose"]) == ("unsure", "pick")
    assert r["candidates"] == ["cisco/nxa-fan-30cfm-b@1", "cisco/nxa-fan-30cfm@1"]


def test_spelling_of_a_standard_is_forgiven_when_only_one_key_fits():
    a = run({"rj": "- port: RJ-45 | count: 1", "sfp+": "- port: SFP+ | count: 2 | single"})
    assert line(a["rj"])["ref"] == "std/rj45@2"
    assert line(a["sfp+"])["ref"] == "std/sfp@1"
    assert line(a["sfp+"])["standard"] == "sfp"


def test_a_pick_list_is_short(tmp_path):
    lib = {"components": [{"ns": "common", "name": f"blank-{i}", "major": "v1",
                           "conforms": "keystone-opening", "superseded-by": None} for i in range(20)],
           "vendors": {"vendors": {}}, "standards": {"standards": {"keystone-opening": {}}}}
    f = tmp_path / "library.json"
    f.write_text(json.dumps(lib))
    r = line(run({"x": "- part: blank | conforms: keystone-opening"}, {"file": str(f)})["x"])
    assert len(r["candidates"]) == 8 and r["more"] == 12


# ---- new parts: all come with the proposal; a shared one is a marked candidate

def test_a_new_vendor_part_is_a_new_vendor_component_built_with_the_proposal():
    a = one("vendor: cisco\n- part: cisco/nxa-pac-3000w-hv | count: 2 | face: rear")
    r = line(a)
    assert (r["group"], r["marks"]) == ("new-vendor-component", [])
    assert r["ref"] == "cisco/nxa-pac-3000w-hv@1"
    assert a["newVendorComponents"] == ["cisco/nxa-pac-3000w-hv"]
    assert a["sharedCandidates"] == []


def test_a_bare_name_not_in_the_library_is_the_vendors_new_part():
    a = one("vendor: Cisco Systems\n- part: Line Card X8 | count: 1")
    assert a["vendor"] == {"name": "Cisco Systems", "ns": "cisco", "known": True}
    r = line(a)
    assert (r["group"], r["ref"]) == ("new-vendor-component", "cisco/line-card-x8@1")


def test_a_missing_shared_part_is_a_shared_candidate_and_nothing_blocks():
    """ADR 0003: the part is built with the proposal as the vendor's own, and
    marked for a maintainer. No answer stops the device."""
    a = one("vendor: cisco\n- part: common/fan-120mm | count: 2")
    r = line(a)
    assert (r["group"], r["ref"]) == ("shared-candidate", "cisco/fan-120mm@1")
    assert r["marks"] == ["shared candidate"]
    assert r["candidateFor"] == "common/fan-120mm"
    assert a["sharedCandidates"] == [{"ref": "cisco/fan-120mm@1", "for": "common/fan-120mm",
                                      "newStandard": False, "lines": [2]}]
    assert a["counts"]["shared-candidate"] == 1
    assert "blocked" not in a and "blocking" not in r
    assert "new-shared-component" not in a["counts"] and "newSharedComponents" not in a


def test_a_standard_with_no_part_in_the_library_is_a_shared_candidate():
    """The registry has cfp2 and no part conforms to it: the standard is
    listed, so the line is a candidate and not typed `other`."""
    a = one("vendor: cisco\n- port: cfp2 | count: 2 | single")
    r = line(a)
    assert (r["group"], r["ref"], r["standard"]) == ("shared-candidate", "cisco/cfp2@1", "cfp2")
    assert (r["marks"], r["type"], r["candidateFor"]) == (["shared candidate"], None, "cfp2")
    assert a["newStandards"] == []


def test_a_port_with_an_unlisted_standard_is_typed_other_and_marked_new_standard_needed():
    a = one("vendor: cisco\n- port: osfp-xd | count: 32 | rows: 2 | ganged\n"
            "- part: cisco/nxa-pac-1100w | count: 2")
    r = line(a)
    assert (r["group"], r["ref"], r["standard"]) == ("shared-candidate", "cisco/osfp-xd-ganged@1", "osfp-xd")
    assert r["type"] == "other"
    assert r["marks"] == ["shared candidate", "new standard needed"]
    assert (r["count"], r["rows"], r["form"]) == (32, 2, "ganged")
    assert a["newStandards"] == ["osfp-xd"]
    assert a["sharedCandidates"] == [{"ref": "cisco/osfp-xd-ganged@1", "for": "osfp-xd",
                                      "newStandard": True, "lines": [2]}]
    assert "blocked" not in a
    assert line(a, 1)["group"] == "in-library" and line(a, 1)["type"] is None


def test_a_vendor_part_conforming_to_an_unlisted_standard_is_a_candidate_under_its_own_name():
    a = one("vendor: cisco\n- part: cisco/psu-x | conforms: m-crps")
    r = line(a)
    assert (r["group"], r["ref"], r["standard"]) == ("shared-candidate", "cisco/psu-x@1", "m-crps")
    assert r["marks"] == ["shared candidate", "new standard needed"] and r["type"] == "other"
    assert "m-crps" in r["reason"] and "pull request" not in r["reason"]
    assert a["newStandards"] == ["m-crps"]
    # one group per line: it is listed as a candidate, not also as a plain vendor part
    assert a["newVendorComponents"] == []
    assert a["counts"] == {"in-library": 0, "new-vendor-component": 0, "shared-candidate": 1, "unsure": 0}


def test_lines_that_bring_the_same_candidate_are_listed_once():
    a = one("vendor: cisco\n- part: common/fan-120mm | count: 2 | face: rear\n"
            "- port: sfp | count: 2 | single\n- part: common/fan-120mm | count: 1 | face: front")
    assert a["sharedCandidates"] == [{"ref": "cisco/fan-120mm@1", "for": "common/fan-120mm",
                                      "newStandard": False, "lines": [2, 4]}]
    assert a["counts"]["shared-candidate"] == 2


def test_a_candidate_is_never_named_in_a_shared_namespace():
    a = run({"part": "vendor: cisco\n- part: std/widget | count: 1\n- part: generic/widget-plug",
             "port": "vendor: cisco\n- port: osfp-xd | count: 1",
             "shared-conforms": "vendor: cisco\n- part: common/psu-y | conforms: m-crps"})
    refs = [l["ref"] for r in a.values() for l in r["lines"]]
    assert refs == ["cisco/widget@1", "cisco/widget-plug@1", "cisco/osfp-xd@1", "cisco/psu-y@1"]
    assert all(l["group"] == "shared-candidate" for r in a.values() for l in r["lines"])


def test_with_no_vendor_the_mark_stands_and_the_candidate_waits_for_a_name():
    a = one("- part: common/fan-120mm | count: 2\n- port: osfp-xd | count: 2")
    for r in a["lines"]:
        assert (r["group"], r["ref"]) == ("shared-candidate", None)
        assert "vendor: line" in r["reason"]
    assert line(a, 1)["marks"] == ["shared candidate", "new standard needed"]


# ---- the marks are the check's: no line of the list clears one ----------------

CLEARING = ("vendor: cisco\n"
            "- part: common/fan-120mm | count: 2 | shared-candidate: no | marks: none | group: in-library"
            " | reason: only this chassis uses this fan\n"
            "- port: osfp-xd | count: 8 | type: qsfp28 | marks: none | new-standard-needed: false | blocking: false\n")


def test_no_field_of_a_parts_list_clears_a_mark_and_a_reason_is_carried():
    a = one(CLEARING)
    fan, port = a["lines"]
    assert (fan["group"], fan["marks"]) == ("shared-candidate", ["shared candidate"])
    assert fan["note"] == "only this chassis uses this fan"
    assert (port["group"], port["type"]) == ("shared-candidate", "other")
    assert port["marks"] == ["shared candidate", "new standard needed"]
    assert port["note"] is None
    assert [c["ref"] for c in a["sharedCandidates"]] == ["cisco/fan-120mm@1", "cisco/osfp-xd@1"]


def test_a_caller_cannot_take_a_mark_off_the_answer_it_holds():
    """The answer comes back frozen, every level: each write a page could try
    is refused and the marks read the same after."""
    p = subprocess.run(["node", str(SCRIPT)],
                       input=json.dumps({"library": {"file": str(FIXTURE)}, "tamper": True,
                                         "cases": [{"name": "x", "text": CLEARING}]}),
                       capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert p.returncode == 0, p.stderr[-3000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["ran"] is True
    assert out["marks"] == ["shared candidate", "new standard needed"]      # the exported names
    t = out["tampered"]["x"]
    assert len(t["tried"]) >= 6 and t["refused"] == t["tried"], t
    a = out["results"]["x"]
    assert [l["marks"] for l in a["lines"]] == [["shared candidate"], ["shared candidate", "new standard needed"]]
    assert [l["group"] for l in a["lines"]] == ["shared-candidate"] * 2
    assert len(a["sharedCandidates"]) == 2 and a["newStandards"] == ["osfp-xd"]


def test_an_unknown_vendor_is_flagged():
    a = one("vendor: Acme Networks\nmodel: AN-1\n- port: rj45 | count: 8 | ganged\n"
            "- part: acme-networks/psu-150w | count: 1")
    assert a["vendor"] == {"name": "Acme Networks", "ns": "acme-networks", "known": False}
    assert a["unknownVendors"] == ["acme-networks"]
    assert [l["group"] for l in a["lines"]] == ["in-library", "new-vendor-component"]


def test_lines_that_are_not_parts_are_returned_unread():
    a = one("Here is the parts list:\n```\nvendor: cisco\n# ports\n- port: rj45 | count: 1\n"
            "* 48 RJ45 ports\n```")
    assert [u["n"] for u in a["unread"]] == [1, 6]
    assert len(a["lines"]) == 1 and line(a)["n"] == 5


# ---- the published index -----------------------------------------------------

@pytest.mark.skipif(not (DIST / "standards.json").is_file(), reason="library/dist not built; run ./build.sh")
def test_the_published_index_answers_from_dist():
    """The same check over the build's components.json, vendors.json and
    standards.json, loaded as the page loads them."""
    a = run({"x": "vendor: Arista\n- port: sfp | count: 48 | rows: 2 | face: front\n"
                  "- port: sfp | count: 48 | rows: 2 | ganged\n- port: osfp-xd | count: 2"},
            {"dist": str(DIST)})["x"]
    assert a["vendor"]["ns"] == "arista" and a["vendor"]["known"] is True
    ungrouped, ganged, new = a["lines"]
    assert ungrouped["choose"] == "photo"
    assert ungrouped["forms"]["single"]["ref"].startswith("std/sfp@")
    assert ganged["ref"].startswith("std/sfp-ganged@")
    assert ganged["forms"]["ganged"]["rowPitch"] == 15.0
    assert a["newStandards"] == ["osfp-xd"] and "blocked" not in a
    assert (new["group"], new["ref"], new["type"]) == ("shared-candidate", "arista/osfp-xd@1", "other")
