"""Reverse lint.device_dependencies: how many devices a change to each
component contract reaches. Run with PYTHONPATH=spec/tools from the repo."""
import collections
import json
import pathlib
import sys
import time

from portrayal import libwalk, lint

lib = pathlib.Path("library").resolve()
t0 = time.time()
rev = collections.defaultdict(set)
devs = list(libwalk.iter_devices([lib]))
for dev in devs:
    for f in lint.device_dependencies(dev, [str(lib)]):
        f = pathlib.Path(f).resolve()
        if f.name == "contract.yaml":
            rev[str(f.relative_to(lib).parent)].add(str(dev.parent.relative_to(lib)))
walk = time.time() - t0
contracts = sorted(lib.glob("components/*/*/v*/contract.yaml"))
n = len(devs)
fan = {str(c.relative_to(lib).parent): len(rev.get(str(c.relative_to(lib).parent), ())) for c in contracts}
vals = sorted(fan.values())
print(f"devices {n}, contracts {len(contracts)}, walk {walk:.1f}s")
print("reached by no device:", sum(v == 0 for v in vals))
for q in (0.5, 0.9, 0.99):
    print(f"p{int(q*100)} devices reached:", vals[int(q * (len(vals) - 1))])
for thr in (10, 50, 100, 200):
    print(f"contracts reaching >= {thr} devices:", sum(v >= thr for v in vals))
print("widest:")
for k, v in sorted(fan.items(), key=lambda x: -x[1])[:12]:
    print(f"  {v:4d} ({100*v/n:4.1f}%) {k}")
json.dump(fan, open(sys.argv[1], "w"))
