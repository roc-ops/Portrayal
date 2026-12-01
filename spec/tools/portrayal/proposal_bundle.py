#!/usr/bin/env python3
"""The browser bundle of the Python tools, for `@portrayal/kit/proposal` (#1948).

The Add a device page lints a proposal with the library's own lint, run in
Pyodide in the visitor's browser (ADR 0001). This writes what that needs, next
to the rest of the build, so the tools always match the library they ship with:

  proposal/tools.zip         spec/tools/portrayal and spec/schemas, as laid out
                             in the repository, plus `id-corpus-facts.json`
  proposal/library.json      the library's date and commit: "library as of"
  proposal/components/<ns>/<name>/v<major>.json
                             every file of one component version, by its path
                             inside the version folder. The kit fetches only
                             the components a proposal names and what those
                             compose, one file each, never the whole tree.

L62'S VOCABULARY IS SHIPPED AS FACTS, NOT AS AN ANSWER. Lint reads it off every
contract and device in the library and the proposal together, and the answer
is not a union: an id the library uses in three devices stops being a word.
So the bundle carries what each library file contributes (`_id_corpus_facts`),
and the kit computes the vocabulary with the proposal's own files folded in,
through lint's own `_id_corpus_compute`.

Usage: proposal_bundle.py --library library --schemas spec/schemas --out library/dist
"""
import argparse
import base64
import datetime
import hashlib
import io
import json
import subprocess
import zipfile
from pathlib import Path

from portrayal import lint

REPO = Path(__file__).resolve().parents[3]
TOOLS = REPO / "spec" / "tools" / "portrayal"


def library_stamp(library):
    """{date, commit} of the last commit that touched the library: what the page
    calls "library as of". Today and "unknown" outside a git checkout."""
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%cs %h", "--", "."],
                             cwd=library, capture_output=True, text=True, check=True).stdout.split()
        if len(out) == 2:
            return {"date": out[0], "commit": out[1]}
    except (OSError, subprocess.CalledProcessError):
        pass
    return {"date": datetime.date.today().isoformat(), "commit": "unknown"}


def vocabulary_facts(library):
    """What each library file gives L62's vocabulary, by section: the rows of
    `_id_corpus_files` with their facts and without their bytes. Files that
    give nothing are left out; they change no answer."""
    out = {"components": [], "devices": []}
    for section, _n, rel, _f, data, sha in lint._id_corpus_files([library]):
        facts = lint._id_corpus_facts(section, data, sha)
        if facts:
            out[section].append([rel, list(facts)])
    return out


def tools_zip(library, schemas):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(TOOLS.glob("*.py")):
            z.write(f, f"spec/tools/portrayal/{f.name}")
        for f in sorted(Path(schemas).rglob("*")):
            if f.is_file():
                z.write(f, f"spec/schemas/{f.relative_to(schemas).as_posix()}")
        z.writestr("id-corpus-facts.json",
                   json.dumps(vocabulary_facts(library), separators=(",", ":")))
    return buf.getvalue()


def component_file(folder):
    """One component version's files as {path: text}, or {path: {"base64": ...}}
    for one that is not UTF-8."""
    files = {}
    for f in sorted(folder.rglob("*")):
        if not f.is_file():
            continue
        data = f.read_bytes()
        try:
            files[f.relative_to(folder).as_posix()] = data.decode("utf-8")
        except UnicodeDecodeError:
            files[f.relative_to(folder).as_posix()] = {"base64": base64.b64encode(data).decode()}
    return {"files": files}


def build(library, schemas, out):
    library, out = Path(library), Path(out) / "proposal"
    out.mkdir(parents=True, exist_ok=True)
    (out / "tools.zip").write_bytes(tools_zip(library, schemas))
    stamp = library_stamp(library)
    n = 0
    for contract in sorted((library / "components").glob("*/*/v*/contract.yaml")):
        folder = contract.parent
        ns, name, major = folder.relative_to(library / "components").parts
        dst = out / "components" / ns / name / f"{major}.json"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(component_file(folder), separators=(",", ":")))
        n += 1
    stamp["tools"] = hashlib.sha256((out / "tools.zip").read_bytes()).hexdigest()[:16]
    (out / "library.json").write_text(json.dumps(stamp, indent=1) + "\n")
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--library", default="library")
    ap.add_argument("--schemas", default="spec/schemas")
    ap.add_argument("--out", default="library/dist")
    a = ap.parse_args()
    n = build(a.library, a.schemas, a.out)
    print(f"proposal bundle: tools.zip and {n} component file(s) -> {Path(a.out) / 'proposal'}")


if __name__ == "__main__":
    main()
