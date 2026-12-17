"""The presenter's fallback server refuses what a web page could slip past it
(review of #1975).

proposal_server.py writes each request's files to disk and runs lint over
them, on the presenter's machine. A page on any site the presenter has open
can POST to 127.0.0.1 without asking first, if the request is a "simple" one
(text/plain, a form). So the server takes only `application/json`, which a
browser must ask about first, answers that question only for a page served
from this machine (or an origin given with `--allow-origin`), refuses a Host
that is not this machine (DNS rebinding), caps the request size, and removes
each request's work folder when it has answered.
"""
import http.client
import json
import os
import re
import subprocess
import sys

import pytest

from test_proposal_lint_js import DEVICE_PATH, DEVICE_TEXT, ROOT

JSON = {"Content-Type": "application/json"}
BODY = json.dumps({"files": [{"box": "device", "path": DEVICE_PATH, "text": DEVICE_TEXT}]})


# HEAVY, EVERY TEST THAT READS IT: the server reads the whole library's L62
# facts at start, about 8 s, and each lint it answers is about 0.3 s. Only a
# running server answers how it treats a request.
@pytest.fixture(scope="module")
def server(tmp_path_factory):
    """proposal_server.py on a free port with its work folder where the test
    can look; yields (host, port, work)."""
    work = tmp_path_factory.mktemp("server-work")
    env = dict(os.environ, PYTHONPATH=str(ROOT / "spec" / "tools"))
    p = subprocess.Popen([sys.executable, str(ROOT / "spec" / "tools" / "portrayal" / "proposal_server.py"),
                          "--port", "0", "--work", str(work), "--max-bytes", "200000",
                          "--allow-origin", "https://presenter.example"],
                         cwd=ROOT, env=env, stdout=subprocess.PIPE, text=True)
    try:
        line = p.stdout.readline()
        m = re.search(r"http://(127\.0\.0\.1):(\d+)/", line)
        assert m, f"the server said {line!r}"
        yield m.group(1), int(m.group(2)), work
    finally:
        p.terminate()
        p.wait(timeout=10)


def post(server, body=BODY, headers=JSON, path="/lint", method="POST"):
    host, port, _ = server
    c = http.client.HTTPConnection(host, port, timeout=120)
    c.request(method, path, body=body, headers=headers)
    r = c.getresponse()
    data = r.read()
    c.close()
    return r.status, dict(r.getheaders()), data


@pytest.mark.heavy
def test_a_json_post_with_no_origin_is_answered(server):
    status, _, data = post(server)
    assert status == 200, data
    assert isinstance(json.loads(data)["problems"], list)


@pytest.mark.heavy
@pytest.mark.parametrize("ctype", ["text/plain", "application/x-www-form-urlencoded", "multipart/form-data; boundary=x", None])
def test_a_post_that_is_not_json_is_refused_and_not_run(server, ctype):
    """A simple request: a page can send it with no preflight."""
    headers = {"Content-Type": ctype} if ctype else {}
    status, _, data = post(server, headers=headers)
    assert status == 415, data
    assert "problems" not in json.loads(data)


@pytest.mark.heavy
def test_a_foreign_origin_is_refused_and_not_run(server):
    status, headers, data = post(server, headers={**JSON, "Origin": "https://evil.example"})
    assert status == 403, data
    assert "problems" not in json.loads(data)
    assert "Access-Control-Allow-Origin" not in headers


@pytest.mark.heavy
def test_a_foreign_origin_is_refused_at_its_preflight(server):
    status, headers, _ = post(server, body=None, method="OPTIONS",
                              headers={"Origin": "https://evil.example",
                                       "Access-Control-Request-Method": "POST"})
    assert status == 403
    assert "Access-Control-Allow-Origin" not in headers


@pytest.mark.heavy
@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:8080", "https://presenter.example"])
def test_a_page_on_this_machine_or_an_allowed_origin_is_answered(server, origin):
    status, headers, data = post(server, headers={**JSON, "Origin": origin})
    assert status == 200, data
    assert headers["Access-Control-Allow-Origin"] == origin
    status, headers, _ = post(server, body=None, method="OPTIONS",
                              headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
    assert status == 204
    assert headers["Access-Control-Allow-Origin"] == origin


@pytest.mark.heavy
def test_a_host_that_is_not_this_machine_is_refused(server):
    """DNS rebinding: a foreign name that resolves to 127.0.0.1 is same-origin
    to the page that owns the name."""
    _, port, _ = server
    status, _, data = post(server, headers={**JSON, "Host": f"evil.example:{port}"})
    assert status == 403, data


@pytest.mark.heavy
def test_a_request_over_the_size_limit_is_refused(server):
    big = json.dumps({"files": [{"box": "device", "path": DEVICE_PATH, "text": "x" * 300_000}]})
    status, _, data = post(server, body=big)
    assert status == 413, data


@pytest.mark.heavy
def test_the_reviewers_path_repro_is_a_bad_path_and_the_work_folder_is_left_empty(server):
    _, _, work = server
    body = json.dumps({"files": [{"box": "device", "path": "devices/x/../../../escaped.txt", "text": "x"}]})
    status, _, data = post(server, body=body)
    assert status == 200, data
    problems = json.loads(data)["problems"]
    assert [(p["rule"], p["severity"]) for p in problems] == [("bad-path", "error")]
    assert not any(work.parent.rglob("escaped.txt"))
    # every request's folder is gone once it has answered
    assert list(work.iterdir()) == []


def test_a_work_folder_the_presenter_already_uses_keeps_its_own_folders(tmp_path):
    """Second re-review of #1975: `--work` at a folder holding `p1` and
    `p1-dist` lost both to the first request's clean-up. Each request now gets
    a folder of its own making."""
    from portrayal.proposal_server import Checker
    mine = [tmp_path / "p1", tmp_path / "p1-dist"]
    for d in mine:
        d.mkdir()
        (d / "keep.txt").write_text("mine")
    checker = object.__new__(Checker)  # no library read: only the folder logic is under test
    checker.work, checker.n = tmp_path, 0
    root = checker._folder()
    assert root.parent == tmp_path and root not in mine
    (root.parent / f"{root.name}-dist").mkdir()
    checker.done(root)
    assert all((d / "keep.txt").read_text() == "mine" for d in mine)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["p1", "p1-dist"]


def test_the_work_folder_is_removed_before_the_answer_is_sent(tmp_path):
    """#2003: the answer was sent inside `try:` and the folder removed in
    `finally:`, so a client could list the work folder before it was gone. A
    slow `done` makes that race certain; the answer must still find it gone.
    Light: a stand-in checker, no library read."""
    import threading
    import time
    from http.server import HTTPServer

    from portrayal.proposal_server import Checker, handler

    class Slow(Checker):
        def __init__(self, work):          # no library read
            self.work, self.n, self.stamp = work, 0, {}

        def lint(self, root, files):
            (root / "x.txt").write_text("x")
            return {"problems": []}

        def done(self, root):
            time.sleep(0.3)
            super().done(root)

    work = tmp_path / "work"
    httpd = HTTPServer(("127.0.0.1", 0), handler(Slow(work)))
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        status, _, _ = post(("127.0.0.1", httpd.server_port, work), body=BODY)
        assert status == 200
        assert list(work.iterdir()) == []
    finally:
        httpd.shutdown()
        httpd.server_close()
