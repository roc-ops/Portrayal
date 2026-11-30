"""How much of spec/tools/portrayal the build's entry points import, using
preflight's own _portrayal_imports walk. Run with PYTHONPATH=spec/tools."""
import pathlib

from portrayal import preflight

P = pathlib.Path("spec/tools/portrayal")
mods = sorted(p.name for p in P.glob("*.py") if p.name != "__init__.py")
build = set()
for entry in ("render.py", "lint.py", "devices_index.py", "components_index.py",
              "rack_index.py", "components_catalogue.py", "overlay.py"):
    got = {entry} | preflight._portrayal_imports(P / entry)
    build |= got
    print(f"{entry:26s} imports {len(got):3d} of {len(mods)} portrayal modules")
print(f"union of the build's entry points: {len(build)} of {len(mods)}")
print("not on the build path:", ", ".join(sorted(set(mods) - build)))
