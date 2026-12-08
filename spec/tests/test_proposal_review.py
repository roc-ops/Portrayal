"""What a stage review shows, and the local review page (#1993, spec #1984).

At a stage review the modelling skill writes a local page and waits for the
answer in the chat. The page is drawn by the code the site uses:
`reviewContent` and `stagePicture` in `@portrayal/kit/proposal` put the
library's own drawing of the proposal over the source underlay. The Node tests
drive those; the tests below them drive `spec/tools/stage.mjs`.
"""
import json
import re
import shutil
import struct
import subprocess
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "spec" / "tests" / "js" / "proposal-review.test.mjs"
COMMAND = ROOT / "spec" / "tools" / "stage.mjs"

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


@needs_node
def test_a_stage_review_shows_the_model_over_the_underlay_and_the_stages_figures():
    p = subprocess.run(["node", "--test", "--test-reporter=tap", str(SCRIPT)], capture_output=True, text=True,
                       cwd=str(SCRIPT.parent), timeout=300)
    assert p.returncode == 0, p.stdout[-4000:] + p.stderr[-2000:]
    # the file ran and held its tests: a script that loaded nothing also exits 0
    assert int(re.search(r"^# pass (\d+)", p.stdout, re.M).group(1)) >= 6, p.stdout[-2000:]


# ---- the local review page, written by the checkout command ---------------------

def command(*args, ok=True):
    p = subprocess.run(["node", str(COMMAND), *map(str, args)], capture_output=True, text=True, cwd=ROOT, timeout=300)
    if not ok:
        assert p.returncode == 2, p.stdout
        return p.stderr
    assert p.returncode == 0, p.stderr[-3000:]
    return json.loads(p.stdout)


def png(path, width, height):
    """A grey PNG of that size: the figure a source page was rendered to."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = (b"\x00" + b"\x80" * width) * height
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    return path


PANEL = {"width": 440, "height": 43.6, "depth": 300, "ru": 1,
         "source": "datasheet page 3, the dimensions row: 440 x 43.6 x 300 mm"}
LEGEND = ("    silkscreen:\n      - {at: [425.0, 8.0], text: EX-1U, font-size: 2.0, anchor: middle, "
          "fill: '#e8eaec', for: chassis}\n")
# the figure: a 440 x 43.6 mm panel at 10 px/mm with its top-left corner at pixel (100, 50)
SCALE = {"fit": [{"a": {"x": 100, "y": 50}, "b": {"x": 4500, "y": 50}, "mm": 440}],
         "proof": {"a": {"x": 100, "y": 50}, "b": {"x": 100, "y": 486}, "mm": 43.6}}


@needs_node
def test_at_a_stage_review_the_skill_writes_a_local_page_with_the_panel_over_the_scaled_figure(tmp_path):
    rec = ("--record", tmp_path / "record.json")
    lib = tmp_path / "library"
    device = lib / "devices" / "example" / "sw-48" / "device.yaml"
    page = tmp_path / "review.html"
    command("start", *rec, "--vendor", "example", "--name", "sw-48", "--manufacturer", "Example", "--model", "SW-48")
    command("call", *rec, "set_panel", json.dumps(PANEL))
    assert "no stage review is open" in command("review", *rec, "--out", page, ok=False)
    # the skill's own edit: a narrower panel, and a legend the panel review must leave out
    command("files", *rec, "--out", lib)
    text = device.read_text()
    assert "width: 440\n" in text and "size: {w: 440," in text
    device.write_text(text.replace("width: 440\n", "width: 438\n").replace("size: {w: 440,", "size: {w: 438,") + LEGEND)
    assert command("submit", *rec, "--from", lib)["passed"] is True

    # the source underlay: scaled on one known size, proved on a second, its corner placed
    fig = png(tmp_path / "front figure.png", 4700, 700)
    state = ("--state", tmp_path / "underlay.json")
    scaled = command("underlay", *state, "--figure", fig, "setScale", json.dumps(SCALE))
    assert scaled["ok"] is True and scaled["pxPerMm"] == 10 and scaled["proof"]["ok"] is True
    assert command("underlay", *state, "setOrigin", json.dumps({"x": 100, "y": 50}))["placement"]["x"] == -10
    status = command("underlay", *state)
    assert (status["width"], status["height"], status["measurable"]) == (4700, 700, True)

    out = command("review", *rec, "--out", page, "--underlay", tmp_path / "underlay.json")
    assert out["page"] == str(page) and out["stage"] == "panel" and out["passed"] is True
    assert [(s["id"], s.get("figure")) for s in out["shows"]] == [("panel-over-underlay", "under"), ("panel-figures", None)]
    assert "verdict" in out["next"]
    html = page.read_text()
    # the model, drawn by the library's renderer, over the figure where the underlay places it
    assert 'class="stage-picture" data-frame="mm"' in html
    assert f'<image href="{fig.as_uri()}" x="-10" y="-5" width="470" height="70"' in html
    assert html.index('class="source-underlay"') < html.index('class="stage-model"') < html.index('id="chassis-faceplate"')
    assert re.search(r'<rect id="chassis-faceplate"[^>]* width="438" height="43.6"', html)
    assert "EX-1U" not in html                       # silkscreen is left out of the panel comparison
    # the figures, the sentences the definition gives, and how to answer
    for says in ("The bare panel over the source underlay, with silkscreen left out.",
                 "The chassis width, height and depth, the rack units and the source they come from."):
        assert says in html
    assert "<td>438 mm</td>" in html and "datasheet page 3, the dimensions row" in html
    assert "Answer in the chat" in html
    # a local page: it loads nothing from anywhere else
    assert not re.search(r'(src|href)="https?:', html)
    # writing the page is not a verdict: the review is still waiting
    assert command("status", *rec)["stage"]["state"] == "review"

    # with no figure the model is shown alone and marked
    bare = command("review", *rec, "--out", page)
    assert bare["shows"][0]["figure"] == "none"
    assert "Not checked against a drawing: no source underlay was given." in page.read_text()
    assert 'class="source-underlay"' not in page.read_text() and 'class="stage-model"' in page.read_text()


def test_a_proposal_is_drawn_with_its_silkscreen_left_out_only_when_that_is_asked(tmp_path):
    from portrayal import proposal_render
    text = ("format: 1\nkind: device\nname: sw-48\nversion: 0.1.0\nmaturity: draft\nmanufacturer: Example\n"
            "model: SW-48\nprofile: networking\nchassis: {width: 440, height: 43.6, depth: 300, ru: 1}\n"
            "views:\n  front:\n    size: {w: 440, h: 43.6}\n" + LEGEND)
    files = [{"box": "device", "path": "example/sw-48/device.yaml", "text": text}]
    library = [str(ROOT / "library")]
    printed = proposal_render.render_files(files, library, tmp_path / "a" / "proposal")
    bare = proposal_render.render_files(files, library, tmp_path / "b" / "proposal", without=["silkscreen"])
    assert "EX-1U" in printed["faces"]["front"]
    assert "EX-1U" not in bare["faces"]["front"] and 'id="chassis-faceplate"' in bare["faces"]["front"]
    with pytest.raises(ValueError, match="no layer 'paint'"):
        proposal_render.render_files(files, library, tmp_path / "c" / "proposal", without=["paint"])
