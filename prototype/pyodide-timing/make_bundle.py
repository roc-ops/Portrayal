"""Build the browser bundle for the #1956 timing prototype. THROWAWAY.

Runs the real lint and render natively, once, on the fixture device, and
records every repository file they open. The bundle is those files plus the
tools and schemas, zipped with their repository paths, so the browser sees the
same tree shape the native run did, only smaller.

TWO LIBRARY-WIDE READS ARE LEFT OUT, and each is handled differently:

* lint's L62 vocabulary (`_id_corpus`) parses every contract and device
  manifest in the library, about 3,600 files. It already has a JSON cache
  format, so the answer is computed here and shipped as `id-corpus.json`, and
  the page seeds `lint._ID_VOCAB_CACHE` with it. #1947 has to decide how a
  proposal's own words join that vocabulary.
* render's `_pluggable_candidates` reads every contract only to find the ~170
  that declare `mates:`. Those candidates are opened afterwards through
  `load_yaml`, so the trace keeps them; the walk itself then runs in the
  browser against the bundle and finds the same candidates.

Usage, from the repository root (the second argument, a Python 3.13, also
writes bundle-pyc.zip with precompiled bytecode):
    python3 prototype/pyodide-timing/make_bundle.py prototype/pyodide-timing/site \
        "$(uv python find 3.13)"
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_check import LINT_ARGV, OVERLAY, render_argv  # noqa: E402  the timed run's own argv

ROOTS = ["library", OVERLAY]
SKIP_STACKS = ("_id_corpus_files", "_candidates_files")


def main(out_dir, py313=None):
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    os.chdir(REPO)
    sys.path.insert(0, str(REPO / "spec/tools"))
    from portrayal import lint, render

    t0 = time.monotonic()
    words, preferred, whole = lint._id_corpus(ROOTS)
    vocab = {
        "roots": ROOTS,
        "words": sorted(words),
        "preferred": [[k, n, lead] for k, (n, lead) in preferred.items()],
        "whole": sorted(whole),
    }
    print(f"L62 vocabulary: {len(words)} words, {len(preferred)} preferred, "
          f"{time.monotonic() - t0:.1f}s natively")

    opened = set()
    in_hook = False

    def skipped_caller():
        f = sys._getframe(2)
        while f is not None:
            if f.f_code.co_name in SKIP_STACKS:
                return True
            f = f.f_back
        return False

    def hook(event, args):
        nonlocal in_hook
        if in_hook or event != "open" or not args or not isinstance(args[0], (str, os.PathLike)):
            return
        in_hook = True          # the frame walk and stat below must not re-enter
        try:
            record(args[0])
        finally:
            in_hook = False

    def record(arg):
        if skipped_caller():
            return
        p = Path(os.fsdecode(arg))
        p = (REPO / p) if not p.is_absolute() else p
        try:
            rel = p.resolve().relative_to(REPO)
        except ValueError:
            return
        if not p.is_file():
            return
        opened.add(rel.as_posix())

    sys.addaudithook(hook)
    scratch = Path(tempfile.mkdtemp(prefix="pyodide-timing-"))
    for argv, fn in ((LINT_ARGV, lint.main), (render_argv(scratch), render._cli)):
        sys.argv = list(argv)
        try:
            code = fn()
        except SystemExit as e:
            code = e.code
        if code not in (0, None):
            raise SystemExit(f"{argv[0]} failed natively ({code}); the bundle would be wrong")

    # `files` is taken from `opened` now, so the hook (which cannot be removed)
    # recording the zip writes below changes nothing
    # the whole tool package and schema folder, not only the modules touched:
    # the browser imports by package, and a lazily imported module the native
    # run happened not to reach must still be there
    files = set(opened)
    files |= {p.relative_to(REPO).as_posix() for p in (REPO / "spec/tools/portrayal").glob("*.py")}
    files |= {p.relative_to(REPO).as_posix() for p in (REPO / "spec/schemas").rglob("*") if p.is_file()}
    files = sorted(f for f in files if not f.startswith("prototype/"))

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(REPO / f, f)
        z.writestr("id-corpus.json", json.dumps(vocab, separators=(",", ":")))
        z.write(Path(__file__).with_name("run_check.py"), "run_check.py")
    (out_dir / "bundle.zip").write_bytes(buf.getvalue())

    # THE SAME BUNDLE WITH BYTECODE, if a Python 3.13 is given (Pyodide 0.28's
    # version; every 3.13 release shares one magic number). Unchecked-hash
    # .pyc files, because unpacking the zip does not keep the sources' mtimes
    # and a timestamp .pyc would be thrown away and compiled again. The .py
    # files stay: lint and render read their own source at import.
    pyc_bytes = None
    if py313:
        work = Path(tempfile.mkdtemp(prefix="pyodide-pyc-"))
        for f in files + ["run_check.py"]:
            src = REPO / f if f != "run_check.py" else Path(__file__).with_name(f)
            (work / f).parent.mkdir(parents=True, exist_ok=True)
            (work / f).write_bytes(src.read_bytes())
        subprocess.run([py313, "-m", "compileall", "-q", "--invalidation-mode",
                        "unchecked-hash", str(work / "spec/tools"), str(work / "run_check.py")],
                       check=True)
        (work / "id-corpus.json").write_text(json.dumps(vocab, separators=(",", ":")))
        pyc_buf = io.BytesIO()
        with zipfile.ZipFile(pyc_buf, "w", zipfile.ZIP_DEFLATED) as z:
            for q in sorted(work.rglob("*")):
                if q.is_file():
                    z.write(q, q.relative_to(work).as_posix())
        pyc_bytes = len(pyc_buf.getvalue())
        (out_dir / "bundle-pyc.zip").write_bytes(pyc_buf.getvalue())

    lib = [f for f in files if f.startswith("library/")]
    summary = {
        "files": len(files),
        "library_files": len(lib),
        "contracts": sum(f.endswith("contract.yaml") for f in lib),
        "skins": sum(f.endswith(".svg") for f in lib),
        "tool_modules": sum(f.startswith("spec/tools/") for f in files),
        "schema_files": sum(f.startswith("spec/schemas/") for f in files),
        "zip_bytes": len(buf.getvalue()),
        "pyc_zip_bytes": pyc_bytes,
    }
    (out_dir / "bundle-manifest.json").write_text(
        json.dumps({"summary": summary, "files": files}, indent=1) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    # make_bundle.py OUT_DIR [PYTHON3.13]
    main(sys.argv[1] if len(sys.argv) > 1 else "prototype/pyodide-timing/site",
         sys.argv[2] if len(sys.argv) > 2 else None)
