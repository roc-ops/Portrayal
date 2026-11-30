#!/usr/bin/env python3
"""The presenter's fallback for the Add a device page (#1948, #1949): the same
lint and drawing a visitor's browser runs in Pyodide, served from a checkout on
this machine.

    python3 spec/tools/portrayal/proposal_server.py [--port 8770]

and on the page, `lintProposal(files, {tools: {server: 'http://127.0.0.1:8770'}})`
(and `renderProposal` with the same option).

It runs exactly what the browser runs, `proposal.lint_written` (and
`proposal_render.render_files`) over the file set, with L62's vocabulary seeded from the library's facts once at start, but
against the checkout's whole library, so nothing is fetched. One check at a
time, in one process, as in the browser.

LOCAL ONLY. It binds 127.0.0.1 and never another address: the page's promise
is that a visitor's files are not sent anywhere, and this is for a live demo
from the presenter's own build, not a service.

    POST /lint   {"files": [{box, path, text}, ...]}  ->  the lintProposal result
    POST /expand {"files": [...]}                      ->  the expandLayout result (#1950)
    POST /render {"files": [...], "config": name|null} ->  the renderProposal result (#1949)
    GET  /       {"library": {date, commit}}           a liveness check
"""
import argparse
import json
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from portrayal import proposal, proposal_layout, proposal_render
from portrayal.proposal_bundle import library_stamp, vocabulary_facts


class Checker:
    def __init__(self, library, schemas):
        self.library, self.schemas = str(library), str(schemas)
        self.facts = vocabulary_facts(self.library)
        self.stamp = {k: v for k, v in library_stamp(self.library).items() if k in ("date", "commit")}
        self.work = Path(tempfile.mkdtemp(prefix="proposal-server-"))
        self.n = 0

    def _prepare(self, files):
        # a fresh folder per check, as the browser does: lint caches by path
        self.n += 1
        root = self.work / f"p{self.n}"
        placed = proposal.write(files, root, [self.library])
        ex = proposal_layout.expand_written(placed, [self.library], self.schemas, root)
        return root, placed, ex

    def lint(self, files):
        root, placed, ex = self._prepare(files)
        out = proposal.lint_written(placed, [self.library], self.schemas, root, self.facts)
        return {**proposal_layout.point_back(out, ex), "library": self.stamp}

    def expand(self, files):
        _root, _placed, ex = self._prepare(files)
        return {**proposal_layout.public(ex), "library": self.stamp}

    def render(self, files, config=None):
        # the drawing the browser makes, proposal_render over the set (a
        # layout expanded first, as for lint)
        self.n += 1
        root = self.work / f"p{self.n}"
        out = proposal_render.render_files(files, [self.library], root, config, self.schemas)
        return {**out, "library": self.stamp}


def handler(checker):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            # the page is served from another local origin (the site's dev
            # server), and a JSON POST asks first
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "content-type")
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_OPTIONS(self):
            self._send(204, {})

        def do_GET(self):
            self._send(200, {"library": checker.stamp})

        def do_POST(self):
            route = {"/lint": checker.lint, "/expand": checker.expand,
                     "/render": checker.render}.get(self.path.rstrip("/"))
            if route is None:
                return self._send(404, {"error": f"no such route {self.path}; POST /lint, /expand or /render"})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
                files = body["files"]
                assert isinstance(files, list)
                config = body.get("config")
                assert config is None or isinstance(config, str)
            except Exception:
                return self._send(400, {"error": "send {\"files\": [{box, path, text}, ...]}"})
            try:
                if route == checker.render:
                    return self._send(200, route(files, config))
                self._send(200, route(files))
            except Exception as e:     # a crash is reported, never a clean result
                self._send(500, {"error": f"{type(e).__name__}: {e}"})

        def log_message(self, fmt, *args):
            sys.stderr.write(f"proposal_server: {fmt % args}\n")

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--port", type=int, default=8770, help="0 picks a free one")
    ap.add_argument("--library", default="library")
    ap.add_argument("--schemas", default="spec/schemas")
    a = ap.parse_args()
    checker = Checker(a.library, a.schemas)
    httpd = HTTPServer(("127.0.0.1", a.port), handler(checker))
    print(f"proposal server: http://127.0.0.1:{httpd.server_port}/ checking against "
          f"{a.library} as of {checker.stamp['date']}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
