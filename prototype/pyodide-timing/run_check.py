"""One check of the fixture device: the real lint, then the real render.
THROWAWAY (#1956). Shipped inside the bundle and called by the page; also run
natively against an unpacked bundle to prove the slice answers like the whole
library does.

Each stage is timed here, in Python, so the browser and native numbers mean
the same thing. Nothing in lint or render is changed or reimplemented: their
`main()` functions run with the argv build.sh gives them.
"""
import contextlib
import io
import json
import sys
import time
from pathlib import Path

OVERLAY = "spec/tests/fixtures/overlay-example"
DEVICE = f"{OVERLAY}/devices/example/overlay-switch/device.yaml"
OUT = "out"
LINT_ARGV = ["lint.py", "--schemas", "spec/schemas", "--library", "library",
             "--library", OVERLAY, "--only-root", OVERLAY, "--device", "overlay-switch"]


def render_argv(out=OUT):
    return ["render.py", DEVICE, "--library", "library", "--library", OVERLAY, "--out", str(out)]


def setup(root="."):
    """Import the tools and seed L62's vocabulary. Returns the import time."""
    import os
    os.chdir(root)
    if "spec/tools" not in sys.path:
        sys.path.insert(0, "spec/tools")
    t0 = time.perf_counter()
    from portrayal import lint, render  # noqa: F401
    t1 = time.perf_counter()
    v = json.loads(Path("id-corpus.json").read_text())
    lint._ID_VOCAB_CACHE[tuple(v["roots"])] = (
        set(v["words"]),
        {k: (n, lead) for k, n, lead in v["preferred"]},
        set(v["whole"]),
    )
    import yaml
    return {"import_s": t1 - t0, "libyaml": bool(getattr(yaml, "__with_libyaml__", False))}


def _run(fn, argv):
    sys.argv = argv
    buf_out, buf_err = io.StringIO(), io.StringIO()
    code = 0
    with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
        try:
            code = fn() or 0
        except SystemExit as e:
            code = e.code or 0
    return code, buf_out.getvalue() + buf_err.getvalue()


def check():
    """Lint then render, each timed. Returns a JSON string."""
    from portrayal import lint, render
    lint.ERRORS.clear()
    lint.WARNINGS.clear()
    t0 = time.perf_counter()
    lint_code, lint_out = _run(lint.main, LINT_ARGV)
    t1 = time.perf_counter()
    render_code, render_out = _run(render._cli, render_argv())
    t2 = time.perf_counter()
    svgs = sorted(p.name for p in Path(OUT).glob("*.svg"))
    return json.dumps({
        "lint_s": t1 - t0, "render_s": t2 - t1,
        "lint_exit": lint_code, "render_exit": render_code,
        "errors": list(lint.ERRORS), "warnings": list(lint.WARNINGS),
        "lint_tail": lint_out.strip().splitlines()[-1:] if lint_out.strip() else [],
        "render_tail": render_out.strip().splitlines()[-2:],
        "svgs": len(svgs),
    })


def edit(old, new):
    """The one-line edit the re-check times: replace `old` with `new` once."""
    p = Path(DEVICE)
    s = p.read_text()
    assert s.count(old) == 1, f"{old!r} occurs {s.count(old)} times"
    p.write_text(s.replace(old, new))


def front_svg():
    return Path(OUT, "overlay-switch.front.svg").read_text()


if __name__ == "__main__":
    # native: python3 run_check.py <unpacked bundle dir>
    print(json.dumps(setup(sys.argv[1])))
    print(check())
    edit("text: OVL-SW,", "text: OVL-SW2,")
    print(check())
