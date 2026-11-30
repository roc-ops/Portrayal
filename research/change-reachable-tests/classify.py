"""Classify every test function in spec/tests by what its inputs are, and sum
per-test seconds from a CI test-times.json artifact.

usage: python3 -I classify.py <repo> <test-times.json> <out.json>
"""
import ast
import collections
import json
import pathlib
import re
import sys

REPO = pathlib.Path(sys.argv[1])
TIMES = json.load(open(sys.argv[2]))["tests"]
OUT = sys.argv[3]
TESTS = REPO / "spec" / "tests"
LIB = REPO / "library"

dev_slugs = {f"{p.parent.parent.name}/{p.parent.name}" for p in LIB.glob("devices/*/*/device.yaml")}
dev_models = collections.Counter(s.split("/")[1] for s in dev_slugs)
comp_refs = {f"{p.parent.parent.parent.name}/{p.parent.parent.name}"
             for p in LIB.glob("components/*/*/v*/contract.yaml")}
tool_mods = {p.stem for p in (REPO / "spec/tools/portrayal").glob("*.py")}

F = {  # feature -> regex over the closure's source
    "sweep_param": re.compile(r"each_device\(|each_component\(|parametrize\([^)]*(libdata\.(library|devices|components)\(|iter_devices|iter_components|_devices\(\)|DEVICES|COMPONENTS)", re.S),
    "lib_walk": re.compile(r"libdata\.(library|devices|components)\(|iter_devices\(|iter_components\(|iter_contracts\(|LIB\s*/\s*\"(devices|components)\"\s*\)?\s*\.r?glob|\.r?glob\(\s*f?\"(devices|components)/|glob\(\"\*/\*/(v\*/)?(device|contract)\.yaml|in devices\.items\(\)|in devices\b|for [\w, ]+ in (library|components)\b"),
    "onebuild": re.compile(r"onebuild\.(full_lint|components_index)\("),
    "full_lint_proc": re.compile(r"lint\.py[\"'],\s*[\"']--schemas[^\]\n]*--library[^\]\n]*\](?<!--device)"),
    "real_lib": re.compile(r"\b(LIB|LIBRARY)\b(?!\s*/\s*\"(devices|components)\"\s*/\s*\")|ROOT\s*/\s*\"library\"(?!\s*/)|\"library\"\s*\]|\brun\(\s*\"--new-only|devicelock\.check\("),
    "dist_glob": re.compile(r"(DIST|dist)[\w\s/\"\(\)]*\.(r?glob|iterdir)\(|_dist_names\(|os\.listdir\([^)]*dist"),
    "dist": re.compile(r"\bdist\b|library/dist|\"dist\""),
    "exports": re.compile(r"library/exports|\"exports\""),
    "build_proc": re.compile(r"build\.sh|publish\.sh|compile_svg|warmrender|render_device|build_one"),
    "docs": re.compile(r"\"docs\"|docs/[\w./-]+\.md|DESIGN\.md|CONTRIBUTING\.md|AGENTS\.md|README\.md|changelog\.d|CATALOGUE"),
    "workflows": re.compile(r"\.github|workflows"),
    "git_repo": re.compile(r"ls-files|git\",\s*\"(diff|log|show)|rglob\(\"\*\"\)|ROOT\.rglob|os\.walk\(ROOT"),
    "node": re.compile(r"\bnode\b|kit/|site/|\.js\b|\.mjs\b"),
    "network": re.compile(r"urlopen|requests\.|fetch-base|gh api"),
}

DEV_PATH = re.compile(r"devices[\"'/ ]+\s*/?\s*[\"']?([a-z0-9-]+)[\"']?\s*/\s*[\"']([a-z0-9][a-z0-9._-]+)[\"']|library/devices/([a-z0-9-]+)/([a-z0-9._-]+)")
STR = re.compile(r"[\"']([A-Za-z0-9][A-Za-z0-9._/@-]{2,80})[\"']")
REF = re.compile(r"([a-z0-9-]+/[a-z0-9._-]+)@\d+")


def literals(src):
    devs, comps = set(), set()
    for m in DEV_PATH.finditer(src):
        v, mo = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        if f"{v}/{mo}" in dev_slugs:
            devs.add(f"{v}/{mo}")
    for m in REF.finditer(src):
        if m.group(1) in comp_refs:
            comps.add(m.group(1))
    for m in STR.finditer(src):
        s = m.group(1)
        if s in dev_slugs:
            devs.add(s)
        elif s in comp_refs:
            comps.add(s)
        elif len(s) >= 5 and dev_models.get(s) == 1:
            devs.add(next(d for d in dev_slugs if d.endswith("/" + s)))
    return devs, comps


def analyse(path):
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    defs, consts, fixtures, imports = {}, {}, set(), set()
    module_level = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defs[node.name] = node
            for d in node.decorator_list:
                if "fixture" in ast.get_source_segment(text, d):
                    fixtures.add(node.name)
        elif isinstance(node, ast.ClassDef):
            defs[node.name] = node
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    defs[f"{node.name}::{sub.name}"] = sub
                    defs.setdefault(sub.name, sub)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                for n in ast.walk(t):
                    if isinstance(n, ast.Name):
                        consts[n.id] = node
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module)
            for a in node.names:
                imports.add(a.name)
        else:
            module_level.append(node)
    autouse = [n for n in fixtures if "autouse=True" in ast.get_source_segment(
        text, defs[n]).split("def ")[0]]

    def closure(node):
        seen, todo, src = set(), [node], []
        while todo:
            n = todo.pop()
            if id(n) in seen:
                continue
            seen.add(id(n))
            src.append(ast.get_source_segment(text, n) or "")
            names = {x.id for x in ast.walk(n) if isinstance(x, ast.Name)}
            names |= {x.attr for x in ast.walk(n) if isinstance(x, ast.Attribute)}
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names |= {a.arg for a in n.args.args}
                for d in n.decorator_list:
                    names |= {x.id for x in ast.walk(d) if isinstance(x, ast.Name)}
                    src.append(ast.get_source_segment(text, d) or "")
            for nm in names:
                if nm in defs:
                    todo.append(defs[nm])
                if nm in consts:
                    todo.append(consts[nm])
        return "\n".join(src), names_args(node)

    def names_args(n):
        return {a.arg for a in getattr(getattr(n, "args", None), "args", [])}

    out = {}
    for key, node in defs.items():
        nm = key.split("::")[-1]
        if not nm.startswith("test"):
            continue
        src, args = closure(node)
        for a in autouse:
            src += "\n" + closure(defs[a])[0]
        feats = {k for k, r in F.items() if r.search(src)}
        lib_fixture = bool(args & {"library", "devices", "components"})
        devs, comps = literals(src)
        mods = {m.split(".", 1)[1] for m in imports if m.startswith("portrayal.")}
        mods |= {a for a in tool_mods if re.search(rf"\b{a}\.\w", src) and "portrayal" in text}
        sibling = {m for m in imports if m.startswith("test_")}
        out[key] = dict(feats=sorted(feats), devs=sorted(devs), comps=sorted(comps),
                        tool_mods=sorted(mods & tool_mods), lib_fixture=lib_fixture, sibling_imports=sorted(sibling))
    return out


def category(f, mod):
    s = set(f["feats"])
    if "git_repo" in s:
        return "repo-wide scan"
    if mod.endswith("_js") or ("node" in s and not (f["devs"] or f["comps"]) and "lib_walk" not in s):
        return "js (kit/site)"
    if "onebuild" in s or "full_lint_proc" in s:
        return "library-wide: shared whole-library run"
    if "sweep_param" in s:
        return "library-wide: one item per test"
    if "dist_glob" in s and not (f["devs"] or f["comps"]):
        return "library-wide: aggregate"
    if "lib_walk" in s:
        return "library-wide: aggregate"
    if f["devs"] or f["comps"]:
        return "named devices/components"
    if f.get("lib_fixture"):
        return "library-wide: aggregate"
    if "docs" in s or "workflows" in s:
        return "docs/workflow text"
    if "real_lib" in s:
        return "tools, run over the real library"
    return "tools only (fixtures, tmp trees)"


def item_of(pid):
    for cand in re.findall(r"[a-z0-9-]+/[a-z0-9._-]+?(?=@|$|-(?:netbox|nautobot|spec|front|rear))", pid) + [pid]:
        if cand in dev_slugs:
            return "device:" + cand
        if cand in comp_refs:
            return "component:" + cand
    for tok in re.split(r"[\[\],]|::", pid):
        bits = tok.split("-")
        for i in range(len(bits), 0, -1):
            c = "-".join(bits[:i])
            if dev_models.get(c) == 1:
                return "device:" + c
            if "/" in c and c in dev_slugs:
                return "device:" + c
    return None


results, unmatched = {}, collections.Counter()
for p in sorted(TESTS.glob("test_*.py")):
    try:
        results[p.stem] = analyse(p)
    except SyntaxError:
        unmatched["syntax:" + p.stem] += 1

rows = []
for tid, secs in TIMES.items():
    base = re.sub(r"@[\w.-]+$", "", tid)
    m = re.match(r"([^:]+)::([^\[]+)(?:\[(.*)\])?$", base, re.S)
    mod, fn, pid = m.group(1), m.group(2).replace(".", "::"), m.group(3) or ""
    fns = results.get(mod, {})
    f = fns.get(fn) or fns.get(fn.split("::")[-1])
    if f is None:
        unmatched[mod] += 1
        continue
    item = item_of(pid)
    cat = category(f, mod)
    if item and ("lib_walk" in f["feats"] or "sweep_param" in f["feats"]) and cat.startswith("library-wide"):
        cat = "library-wide: one item per test"
    rows.append(dict(id=tid, mod=mod, fn=fn, pid=pid, item=item, secs=secs, cat=cat, **f))

json.dump(dict(rows=rows, unmatched=unmatched, n_dev=len(dev_slugs), n_comp=len(comp_refs)),
          open(OUT, "w"))
tot = sum(r["secs"] for r in rows)
print("rows", len(rows), "secs", round(tot), "unmatched", sum(unmatched.values()), unmatched.most_common(8))
by = collections.defaultdict(lambda: [0, 0.0, set(), set()])
for r in rows:
    b = by[r["cat"]]
    b[0] += 1; b[1] += r["secs"]; b[2].add(r["mod"]); b[3].add(r["mod"] + "::" + r["fn"])
for c, (n, s, m, fn) in sorted(by.items(), key=lambda x: -x[1][1]):
    print(f"{c:42s} tests {n:6d} funcs {len(fn):5d} mods {len(m):4d} secs {s:8.0f} {100*s/tot:5.1f}%")
