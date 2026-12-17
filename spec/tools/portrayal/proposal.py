#!/usr/bin/env python3
"""A proposal linted against the library: the Python behind `lintProposal`
in `@portrayal/kit/proposal` (#1948).

A proposal is a file set, a list of `{box, path, text}`: a device box, a layout
box, and a contract box (and optionally a skin) per new vendor component. This
module writes the set out as an overlay library and runs the library's own
`lint.py` over it with `--only-root <proposal> --scoped` (#1947), at maturity
`modelled`, and turns what lint printed into findings tagged by box and line.
Nothing in lint is reimplemented: `lint.main()` runs with the argv the command
line gives it, which is what the parity test compares.

The same code runs in two places:

  - in Pyodide, in the visitor's browser, over the bundle proposal_bundle.py
    publishes. There the library is sparse: the kit asks `unresolved()` which
    components the proposal reaches that are not on disk yet, fetches those,
    and asks again until nothing new is missing. L62's vocabulary is computed
    from the shipped facts by `seed_vocabulary()`.
  - on a local server (proposal_server.py), the presenter's fallback, over a
    checkout's full library, one process per check:

        python3 -m portrayal.proposal --library library --schemas spec/schemas < files.json
"""
import argparse
import contextlib
import io
import json
import re
import sys
import tempfile
from pathlib import Path

import yaml

from portrayal import lint
from portrayal.manifest import load_yaml

MATURITY = "modelled"

# Where each box's file goes in the overlay, when its path does not say.
BOX_FOLDER = {"device": "devices", "layout": "devices", "component": "components", "skin": "components"}

# Why a scoped run skips each rule, in the words the page shows. L53 is the
# lock; every other skipped rule is a library-scope one.
LOCK_REASON = "the lock check compares every device in the library with its lock"
LIBRARY_REASON = "it reads the whole library, not only what the proposal names"

FINDING = re.compile(r"^(?P<path>.*?): \[(?P<rule>L\d+)\] (?P<message>.*)$", re.S)
SKIPPED_LINE = re.compile(r"^LINT: SCOPED RUN.*skipped, not passed: (.*)$", re.M)


def overlay_path(f):
    """Where a file of the set sits inside the overlay root. Call it only on a
    file `bad_path(f)` passed: it trusts the path."""
    path = str(f["path"])
    if path.split("/")[0] in ("devices", "components"):
        return path
    return f"{BOX_FOLDER.get(f.get('box'), 'devices')}/{path}"


# WHERE EACH BOX MAY GO (review of #1975). A path comes from a chat reply or a
# page anyone can post to, and becomes a file write: on the presenter's server,
# on their own disk. So it is checked before anything is written, and must sit
# where its box kind belongs, which also keeps a device box from bringing a
# shared contract in by its path.
SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
PLACE = {
    "device": re.compile(r"devices/[^/]+/[^/]+/device\.yaml\Z"),
    "layout": re.compile(r"devices/[^/]+/[^/]+/layout\.yaml\Z"),
    "component": re.compile(r"components/[a-z0-9-]+/[a-z0-9-]+/v\d+/contract\.yaml\Z"),
    "skin": re.compile(r"components/[a-z0-9-]+/[a-z0-9-]+/v\d+/skins/[^/]+\.svg\Z"),
}
WHERE = {
    "device": "<vendor>/<model>/device.yaml",
    "layout": "<vendor>/<model>/layout.yaml",
    "component": "<ns>/<name>/v<N>/contract.yaml",
    "skin": "<ns>/<name>/v<N>/skins/<skin>.svg",
}
BAD_PATH = ("a file's path must stay inside the proposal and sit where its box belongs",
            "give the box a plain relative path: a device box <vendor>/<model>/device.yaml, a layout box "
            "<vendor>/<model>/layout.yaml, a component box <ns>/<name>/v<N>/contract.yaml, a skin box "
            "<ns>/<name>/v<N>/skins/<skin>.svg (each may start with devices/ or components/)")


def bad_path(f, root):
    """Why the file `f` may not be written under `root`, or None when its
    path is fine: relative, normalised, no backslash or drive letter, inside
    `root`, and where its box kind belongs."""
    path, box = f.get("path"), f.get("box")
    if not isinstance(path, str) or not path:
        return "its path is not a string"
    if box not in PLACE:
        return f"{box!r} is not a box kind (device, layout, component, skin)"
    if path.startswith("/") or "\\" in path or re.match(r"[A-Za-z]:", path):
        return f"{path!r} is not a relative path with forward slashes"
    if not all(SEGMENT.match(seg) for seg in path.split("/")):
        return f"{path!r} is not a plain path: no '..', '.', empty or hidden parts"
    rel = overlay_path(f)
    if not PLACE[box].match(rel):
        return f"a {box} box goes at {WHERE[box]}, not {path!r}"
    real = Path(root).resolve() / rel
    if not real.resolve().is_relative_to(Path(root).resolve()):
        return f"{path!r} leads out of the proposal"
    return None


def at_modelled(text):
    """The device text as lint is asked to read it: at maturity `modelled`,
    whatever the proposal states, without moving any line."""
    if re.search(r"^maturity:", text, re.M):
        return re.sub(r"^maturity:.*$", f"maturity: {MATURITY}", text, count=1, flags=re.M)
    return text + ("" if text.endswith("\n") or not text else "\n") + f"maturity: {MATURITY}\n"


class Placed(dict):
    """{overlay path: the file it came from}, with what `write` set aside:
    `notes`, the problems on boxes it did not write (#1953), `skinless`,
    the contracts that came with no skin, {overlay path: contract}, and
    `modelled`, whether device files were written at maturity `modelled`
    (for lint) or as the visitor wrote them (for a drawing)."""

    def __init__(self, *args, notes=(), skinless=None, modelled=True, **kw):
        super().__init__(*args, **kw)
        self.notes = list(notes)
        self.skinless = dict(skinless or {})
        self.modelled = modelled


def unparsed(f):
    """Lint's L0 for a file of the set that does not parse as YAML, at the
    line YAML stops at, or None when it parses."""
    try:
        yaml.safe_load(f.get("text") or "")
    except yaml.YAMLError as exc:
        entry = lint.RULES.get("L0") or ("", "", "")
        return problem(f, "error", "L0", entry[1], entry[2],
                       f"will not parse: {str(exc).splitlines()[0]}", parse_error_line(f.get("text") or ""))
    return None


SKIN_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*\Z")


def bad_skin_name(f):
    """The first name in a contract's `skins:` that is not a plain file name,
    or None. The contract parses: `unparsed` is asked first."""
    data = yaml.safe_load(f.get("text") or "")
    skins = data.get("skins") if isinstance(data, dict) else None
    if skins is None:
        return None
    if not isinstance(skins, list):
        return skins
    return next((n for n in skins if not isinstance(n, str) or not SKIN_NAME.match(n)), None)


def write(files, root, lib_roots=(), modelled=True):
    """Write the set under `root`, less the component and skin boxes
    `proposal_components.screen` keeps out (a shared namespace, a ref one of
    `lib_roots` already has). A device box is written at maturity `modelled`,
    as lint reads a proposal, unless `modelled` is false: a drawing (and its
    source.json) says what the device states. Returns a `Placed`."""
    from portrayal import proposal_components

    root = Path(root)
    good, refused = [], []
    for f in files:
        why = bad_path(f, root)
        if why:
            refused.append(problem(f, "error", "bad-path", *BAD_PATH,
                                   f"{why}, so this {f.get('box')} file was not used"))
        elif f.get("box") == "component" and (broken := unparsed(f)):
            # lint's rules read contracts without a guard, so one that does
            # not parse is reported here, as lint's L0, and not written
            refused.append(broken)
        elif f.get("box") == "component" and (name := bad_skin_name(f)) is not None:
            # lint and render open `skins/<name>.svg` beside the contract, so a
            # name with a path in it would read a file from anywhere on the machine
            refused.append(problem(f, "error", "bad-path", *BAD_PATH,
                                   f"the skin name {str(name)[:60]!r} is not a plain name (lower-case letters, "
                                   f"digits and hyphens), so this component file was not used"))
        else:
            good.append(f)
    kept, notes, skinless = proposal_components.screen(good, [str(r) for r in lib_roots], overlay_path)
    placed = Placed(notes=refused + notes, skinless=skinless, modelled=modelled)
    for rel, f in kept:
        text = f.get("text") or ""
        if modelled and f.get("box") == "device" and rel.endswith("device.yaml"):
            text = at_modelled(text)
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(text)
        placed[rel] = f
    return placed


def unresolved(lib_roots, root):
    """The component refs the proposal at `root` reaches that no root holds:
    what a sparse library must fetch before lint runs. Walks what a scoped
    lint walks, the devices' dependencies and the proposal's own components
    with what they compose."""
    root = Path(root)
    refs = []
    for f in sorted(root.glob("devices/**/*.yaml")):
        try:
            dev = load_yaml(f)
        except yaml.YAMLError:
            # lint reports a device that does not parse as L0, and expansion a
            # layout (#1950); it reaches nothing until it parses
            continue
        if isinstance(dev, dict) and dev.get("kind", "device") == "device":
            refs += lint.component_refs(dev)
            refs += [k["ref"] for k in ((dev.get("chassis") or {}).get("kits") or [])
                     if isinstance(k, dict) and k.get("ref")]
            if f.name == "layout.yaml":
                # a layout's port blocks name parts expansion reads (#1950)
                from portrayal.proposal_layout import block_refs
                refs += block_refs(dev)
    for f in sorted(root.glob("components/**/contract.yaml")):
        try:
            spec = load_yaml(f)
        except yaml.YAMLError:
            continue    # lint reports it as L0
        if isinstance(spec, dict):
            refs += lint.drawn_refs(spec)
            if spec.get("kind") == "kit":
                refs += [a["ref"] for a in spec.get("accessories") or []
                         if isinstance(a, dict) and a.get("ref")]
    missing = set()
    lint._composed_files(refs, [str(r) for r in lib_roots], missing)
    return sorted(missing)


def seed_vocabulary(facts, lib_roots, root):
    """Give lint L62's vocabulary for `lib_roots` without the library on disk:
    the library's files from their shipped facts, the proposal's read from
    `root`, through lint's own computation."""
    files = []
    for section in ("components", "devices"):
        for i, (rel, row) in enumerate(facts.get(section) or []):
            sha = f"library:{section}:{i}"
            lint._ID_CORPUS_FACTS[(section, sha)] = tuple(row)
            files.append((section, 0, rel, f"{lib_roots[0]}/{section}/{rel}", b"", sha))
    files += [(s, 1, rel, f, d, h) for s, _n, rel, f, d, h in lint._id_corpus_files([root])]
    key = tuple(str(r) for r in lib_roots)
    lint._ID_VOCAB_CACHE[key] = lint._id_corpus_compute(files)


def reset():
    """Forget the last check. Lint's caches are keyed by ref and live for the
    process, and in a browser one process checks one proposal after another."""
    lint.reset_caches()


def id_line(text, word):
    """The 1-based line of `text` that gives an item the id `word`
    (`id: word`, quoted or not, in a flow or block mapping), or None."""
    pat = re.compile(rf"\bid:\s*['\"]?{re.escape(word)}['\"]?\s*(?:[,}}]|$)")
    for n, line in enumerate(text.splitlines(), 1):
        if pat.search(line):
            return n
    return None


def problem(f, severity, rule, meaning, hint, message, line=None):
    """One finding as `lintProposal` returns it, on the file `f` of the set
    (None: on no file of it)."""
    return {"box": f.get("box") if f else None, "path": f["path"] if f else None, "line": line,
            "severity": severity, "rule": rule, "meaning": meaning, "hint": hint, "message": message}


def line_of(text, message):
    """The 1-based line of `text` a finding is about, or None when the message
    names nothing that can be found in the file. A line the message states
    wins; otherwise the first line that holds a ref, id or quoted name the
    message mentions, ids first."""
    lines = text.splitlines()
    m = re.search(r"\bline (\d+)\b", message)
    if m and 1 <= int(m.group(1)) <= len(lines):
        return int(m.group(1))
    tokens = []
    for pat in (r"[a-z0-9-]+/[a-z0-9-]+@\d+", r"`([^`]+)`", r"'([^']+)'", r"\"([^\"]+)\"",
                r"\b[a-z]+/([a-z0-9]+(?:-[a-z0-9]+)+|[a-z]+-?\d+)\b"):
        for t in re.finditer(pat, message):
            tok = t.group(t.lastindex or 0)
            if tok and tok not in tokens:
                tokens.append(tok)
    for tok in tokens:
        n = id_line(text, tok)
        if n:
            return n
    for tok in tokens:
        for n, line in enumerate(lines, 1):
            if tok in line:
                return n
    return None


def parse_error_line(text):
    """The 1-based line YAML stops at in `text`, or None when it parses.
    Lint's L0 names the error but not where (#1975 review)."""
    try:
        yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None) or getattr(exc, "context_mark", None)
        return mark.line + 1 if mark else None
    return None


def findings(raw, severity, root, placed):
    root = str(Path(root))
    out = []
    for item in raw:
        m = FINDING.match(item)
        if not m:
            continue
        path, rule, message = m.group("path"), m.group("rule"), m.group("message")
        rel = path[len(root) + 1:] if path.startswith(root + "/") else None
        src = placed.get(rel) if rel else None
        line = line_of(src.get("text") or "", message) if src else None
        if rule == "L0" and src and line is None:
            line = parse_error_line(src.get("text") or "")
        shown = src["path"] if src else (rel or path)
        if rel and not src:
            # A FOLDER OF THE PROPOSAL, such as L55's vendor folder: the
            # finding belongs to the files under it, at no one line
            src = next((f for k, f in placed.items() if k.startswith(rel + "/")), None)
        entry = lint.RULES.get(rule) or ("", "", "")
        out.append(problem({"box": src.get("box") if src else None, "path": shown}, severity, rule,
                           entry[1], entry[2], message, line))
    return out


def skinless_l3(p, placed):
    """Lint's L3 on a contract that came with no skin box (#1953) stays an
    error, as in a checkout, but its hint says pasting the skin fixes it and
    what the drawing shows meanwhile, at the contract's `skins:` line."""
    from portrayal import proposal_components

    if p["rule"] != "L3":
        return p
    src = next((placed[rel] for rel in getattr(placed, "skinless", {})
                if rel in placed and placed[rel]["path"] == p["path"]), None)
    if src is None:
        return p
    return dict(p, hint=proposal_components.L3_HINT,
                line=p["line"] or proposal_components.skins_line(src.get("text") or ""))


def lint_files(files, lib_roots, schemas, root):
    """Write the set under `root` and lint it against `lib_roots`. Returns the
    result `lintProposal` hands back, less `library`."""
    return lint_written(write(files, root, lib_roots), lib_roots, schemas, root)


def lint_written(placed, lib_roots, schemas, root, facts=None):
    """Lint a set `write()` put under `root`. With `facts` (the bundle's
    id-corpus-facts.json), L62's vocabulary is seeded from them rather than
    read off a library that is not all on disk."""
    reset()
    roots = [str(r) for r in lib_roots] + [str(root)]
    if facts is not None:
        seed_vocabulary(facts, roots, root)
    argv = ["lint.py", "--schemas", str(schemas)]
    for r in roots:
        argv += ["--library", r]
    argv += ["--only-root", str(root), "--scoped"]
    out = io.StringIO()
    saved = sys.argv
    sys.argv = argv
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                lint.main()
            except SystemExit as e:
                if e.code not in (0, 1, None):
                    raise RuntimeError(f"lint stopped ({e.code}): {out.getvalue()[-2000:]}") from None
    finally:
        sys.argv = saved
    text = out.getvalue()
    m = SKIPPED_LINE.search(text)
    if not m:
        # a run that did not reach its closing line checked nothing; say so
        raise RuntimeError(f"lint did not finish a scoped run: {text[-2000:]}")
    skipped = [{"rule": c, "reason": LOCK_REASON if c == "L53" else LIBRARY_REASON}
               for c in m.group(1).split()]
    problems = list(getattr(placed, "notes", ())) + [
        skinless_l3(p, placed)
        for p in findings(lint.ERRORS, "error", root, placed) + findings(lint.WARNINGS, "warning", root, placed)]
    return {"problems": problems, "skipped": skipped, "maturity": MATURITY}


def main():
    ap = argparse.ArgumentParser(description="lint a proposal, read as JSON on stdin")
    ap.add_argument("--library", action="append", default=[])
    ap.add_argument("--schemas", default="spec/schemas")
    a = ap.parse_args()
    files = json.load(sys.stdin)
    with tempfile.TemporaryDirectory(prefix="proposal-") as tmp:
        result = lint_files(files, a.library or ["library"], a.schemas, Path(tmp) / "proposal")
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()
