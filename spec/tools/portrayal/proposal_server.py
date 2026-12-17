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

AND ONLY FOR PAGES ON THIS MACHINE (review of #1975). Each request's files are
written to disk here, so a web page the presenter happens to have open must
not be able to send one:

  - a POST must be `Content-Type: application/json` (415 otherwise). A
    browser sends that only after asking first (a CORS preflight), so a
    plain form or text/plain POST from any site is refused unread;
  - a request with an `Origin` is answered only for a page served from this
    machine (http(s)://localhost, 127.0.0.1 or [::1], any port) or an origin
    given with `--allow-origin`; any other gets 403, and so does its preflight;
  - the `Host` must be this machine (127.0.0.1, localhost or [::1]), against
    DNS rebinding;
  - a body over `--max-bytes` (default 4 MB) is refused (413);
  - every path in the set is checked before it is written (`proposal.write`,
    rule `bad-path`), and each request's work folder is removed once answered.

    POST /lint   {"files": [{box, path, text}, ...]}  ->  the lintProposal result
    POST /expand {"files": [...]}                      ->  the expandLayout result (#1950)
    POST /render {"files": [...], "config": name|null} ->  the renderProposal result (#1949)
    GET  /       {"library": {date, commit}}           a liveness check
"""
import argparse
import json
import shutil
import signal
import sys
import tempfile
from urllib.parse import urlsplit
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from portrayal import proposal, proposal_layout, proposal_render
from portrayal.proposal_bundle import library_stamp, vocabulary_facts


MAX_BYTES = 4 * 1024 * 1024
LOOPBACK = ("127.0.0.1", "localhost", "::1")


class Checker:
    def __init__(self, library, schemas, work=None):
        self.library, self.schemas = str(library), str(schemas)
        self.facts = vocabulary_facts(self.library)
        self.stamp = {k: v for k, v in library_stamp(self.library).items() if k in ("date", "commit")}
        self.work = Path(work) if work else Path(tempfile.mkdtemp(prefix="proposal-server-"))
        self.n = 0

    def _folder(self):
        # a fresh folder per check, as the browser does: lint caches by path. Made
        # by mkdtemp, so a `--work` folder the presenter already uses never has
        # one of its own folders (or their `-dist` twins) taken and then removed
        self.n += 1
        self.work.mkdir(parents=True, exist_ok=True)
        return Path(tempfile.mkdtemp(prefix=f"p{self.n}-", dir=self.work))

    def done(self, root):
        """Remove a request's work: the set and render's `-dist` beside it."""
        for d in (root, root.parent / f"{root.name}-dist"):
            shutil.rmtree(d, ignore_errors=True)

    def _prepare(self, root, files):
        placed = proposal.write(files, root, [self.library])
        ex = proposal_layout.expand_written(placed, [self.library], self.schemas, root)
        return placed, ex

    def lint(self, root, files):
        placed, ex = self._prepare(root, files)
        out = proposal.lint_written(placed, [self.library], self.schemas, root, self.facts)
        return {**proposal_layout.point_back(out, ex), "library": self.stamp}

    def expand(self, root, files):
        _placed, ex = self._prepare(root, files)
        return {**proposal_layout.public(ex), "library": self.stamp}

    def render(self, root, files, config=None):
        # the drawing the browser makes, proposal_render over the set (a
        # layout expanded first, as for lint)
        out = proposal_render.render_files(files, [self.library], root, config, self.schemas)
        return {**out, "library": self.stamp}


def local_origin(origin, allowed=()):
    """Whether a page at `origin` may call the server: one served from this
    machine, or one the presenter named."""
    if origin in allowed:
        return True
    try:
        u = urlsplit(origin)
    except ValueError:
        return False
    return u.scheme in ("http", "https") and u.hostname in LOOPBACK


def local_host(host):
    """Whether a Host header names this machine."""
    if not host:
        return False
    try:
        return urlsplit(f"//{host}").hostname in LOOPBACK
    except ValueError:
        return False


def handler(checker, allowed=(), max_bytes=MAX_BYTES):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            # the page may be served from another local origin (the site's dev
            # server); only such an origin is named back, never `*`
            origin = self.headers.get("Origin")
            if origin and local_origin(origin, allowed):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "content-type")
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _refused(self):
            """The 403 for a request from somewhere else, or None."""
            if not local_host(self.headers.get("Host")):
                return "this server answers only requests addressed to 127.0.0.1 or localhost"
            origin = self.headers.get("Origin")
            if origin is not None and not local_origin(origin, allowed):
                return (f"a page at {origin} may not call this server; it answers pages served from this "
                        "machine, or an origin given with --allow-origin")
            return None

        def do_OPTIONS(self):
            why = self._refused()
            self._send(403, {"error": why}) if why else self._send(204, {})

        def do_GET(self):
            why = self._refused()
            self._send(403, {"error": why}) if why else self._send(200, {"library": checker.stamp})

        def do_POST(self):
            why = self._refused()
            if why:
                return self._send(403, {"error": why})
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype != "application/json":
                return self._send(415, {"error": "send Content-Type: application/json"})
            route = {"/lint": checker.lint, "/expand": checker.expand,
                     "/render": checker.render}.get(self.path.rstrip("/"))
            if route is None:
                return self._send(404, {"error": f"no such route {self.path}; POST /lint, /expand or /render"})
            try:
                size = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                size = -1
            if size < 0:
                return self._send(400, {"error": "send a Content-Length"})
            if size > max_bytes:
                self.close_connection = True
                return self._send(413, {"error": f"the request is over {max_bytes} bytes"})
            try:
                body = json.loads(self.rfile.read(size))
                files = body["files"]
                assert isinstance(files, list)
                config = body.get("config")
                assert config is None or isinstance(config, str)
            except Exception:
                return self._send(400, {"error": "send {\"files\": [{box, path, text}, ...]}"})
            root = checker._folder()
            # THE FOLDER GOES BEFORE THE ANSWER (#2003). Answered first, a client
            # could read the work folder while `done` had yet to run, and find
            # the request's folder still there.
            try:
                if route == checker.render:
                    code, answer = 200, route(root, files, config)
                else:
                    code, answer = 200, route(root, files)
            except Exception as e:     # a crash is reported, never a clean result
                code, answer = 500, {"error": f"{type(e).__name__}: {e}"}
            finally:
                checker.done(root)
            self._send(code, answer)

        def log_message(self, fmt, *args):
            sys.stderr.write(f"proposal_server: {fmt % args}\n")

    return Handler


def _stop(*_):
    raise KeyboardInterrupt


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--port", type=int, default=8770, help="0 picks a free one")
    ap.add_argument("--library", default="library")
    ap.add_argument("--schemas", default="spec/schemas")
    ap.add_argument("--allow-origin", action="append", default=[],
                    help="a page origin besides this machine's that may call the server")
    ap.add_argument("--max-bytes", type=int, default=MAX_BYTES, help="the largest request body taken")
    ap.add_argument("--work", help="the folder for each request's files (default: a temporary one, "
                                   "removed at exit)")
    a = ap.parse_args()
    checker = Checker(a.library, a.schemas, a.work)
    httpd = HTTPServer(("127.0.0.1", a.port), handler(checker, tuple(a.allow_origin), a.max_bytes))
    print(f"proposal server: http://127.0.0.1:{httpd.server_port}/ checking against "
          f"{a.library} as of {checker.stamp['date']}", flush=True)
    try:
        signal.signal(signal.SIGTERM, _stop)     # a terminate cleans up as Ctrl-C does
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        if not a.work:
            shutil.rmtree(checker.work, ignore_errors=True)


if __name__ == "__main__":
    main()
