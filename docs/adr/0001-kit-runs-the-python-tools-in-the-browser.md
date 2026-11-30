---
status: accepted
---

# The kit runs the real Python lint and render in the browser

The Add a device page checks and draws device files that a visitor pastes, without installing anything or sending the files anywhere. The kit gains a `proposal` module: a parts check written in JavaScript over `components.json`, plus layout expansion, lint and render, which run the library's own Python tools in a Pyodide worker. The page in portrayal-site only calls those functions, so any other tool built on the kit gets the same checks.

## Considered options

- **Port lint and render to JavaScript.** Rejected: there are about 235 rules in 16,000 lines, and two copies would drift apart.
- **A server that runs the tools.** Rejected: files would leave the visitor's machine, someone would have to host it, and an earlier server measured 23 to 26 s a call.
- **Page-only code in portrayal-site.** Rejected: roadmap item 4 (Submit) and other tools built on the kit would have to rebuild it.

## Consequences

- `build.sh` publishes a browser bundle of `spec/tools` and `spec/schemas` next to the other build output.
- Lint must be able to check only the components a proposal names, rather than walking the whole library.
- Accepted on the timed prototype (#1956), against targets of under 10 s for the first check, including starting Python, and under 3 s for each re-check. Re-checks met the target everywhere: 0.3 s, and at most 1.5 s with the CPU slowed four times over. The first check met it (2.3 s) except when a slow computer was also on a slow line (11 s at 4x CPU and 20 Mbit/s). So the bundle ships precompiled bytecode, and the page starts Python when it opens rather than at the first paste. The evidence is on the unmerged branch `prototype/pyodide-timing`.
