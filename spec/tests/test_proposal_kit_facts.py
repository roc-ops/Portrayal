"""Facts the page and a checkout both take from the kit (spec #1984, ADR 0004).

The Add a device page and `spec/tools/stage.mjs` follow one definition. What
both need is in the kit or beside the stage definitions, once: how a citation
is worded, when the library already holds a device, and the rules every
connection gives its AI.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from portrayal import proposal_stages

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = Path(__file__).resolve().parent / "js" / "proposal-kit-facts.test.mjs"
SOURCE = ROOT / "spec" / "schemas" / "build-stages.yaml"
GUIDE = ROOT / "docs" / "modelling-a-device.md"


def test_the_kit_holds_the_citation_wording_the_library_match_and_the_agent_rules():
    if shutil.which("node") is None:
        pytest.skip("node not installed")
    p = subprocess.run(["node", "--test", "--test-reporter=tap", str(SCRIPT)], capture_output=True, text=True,
                       cwd=str(SCRIPT.parent), timeout=300)
    assert p.returncode == 0, p.stdout[-4000:] + p.stderr[-2000:]
    # the file ran and held its tests: a script that loaded nothing also exits 0
    assert int(re.search(r"^# pass (\d+)", p.stdout, re.M).group(1)) >= 4, p.stdout[-2000:]


def test_the_agent_rules_are_packaged_with_the_stage_definitions():
    doc = proposal_stages.stages(SOURCE.read_text(), GUIDE.read_text())
    agent = doc["agent"]
    assert [r["id"] for r in agent["rules"]] == ["sizes", "answer"]
    assert all(r["says"].strip() for r in agent["rules"]) and agent["rear"].strip()
    # a connection may put a rule inside a quoted shell argument, so none holds a quote mark
    for said in [*(r["says"] for r in agent["rules"]), agent["rear"]]:
        assert not re.search(r"['\"`\n]", said), said


def test_stage_definitions_without_whole_agent_rules_are_refused():
    guide = GUIDE.read_text()
    raw = yaml.safe_load(SOURCE.read_text())

    def refused(change, match):
        doc = yaml.safe_load(yaml.safe_dump(raw))
        change(doc)
        with pytest.raises(ValueError, match=match):
            proposal_stages.stages(yaml.safe_dump(doc), guide)

    refused(lambda d: d.pop("agent"), "agent")
    refused(lambda d: d["agent"].pop("rear"), "rear")
    refused(lambda d: d["agent"]["rules"][0].pop("says"), "id and says")
    refused(lambda d: d["agent"]["rules"].append(dict(d["agent"]["rules"][0])), "twice")
    refused(lambda d: d["agent"]["rules"][0].update(says="Use the person's words."), "quote mark")
