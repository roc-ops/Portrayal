"""Run lint or render natively and print every file under the repo it opens.

THROWAWAY (#1956). The browser bundle is the set of files these two runs read,
so this answers "which components does the device need" by observation rather
than by trusting device_dependencies to cover render's reads too.
"""
import os, runpy, sys
from pathlib import Path

repo = Path(__file__).resolve().parents[2]
opened = set()

def hook(event, args):
    if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = Path(os.fsdecode(args[0])).resolve()
        if p.is_file() and repo in p.parents:
            opened.add(p.relative_to(repo))

tool, out_list, *argv = sys.argv[1:]
sys.path.insert(0, str(repo / "spec/tools"))
sys.argv = [tool] + argv
sys.addaudithook(hook)
os.chdir(repo)
try:
    runpy.run_path(str(repo / tool), run_name="__main__")
except SystemExit as e:
    if e.code not in (0, None):
        print("exit", e.code, file=sys.stderr)
finally:
    Path(out_list).write_text("\n".join(sorted(map(str, opened))) + "\n")
