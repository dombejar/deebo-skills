"""Checks for 8 lines no ticket built (ticket 205): the probes D6, E2, E4 and E7, and the scans F12, O6, S7 and S9.

The stand-in tests in test_check.py run each check on its bad and clean folders,
and those folders hold the acceptance cases. These tests hold the rest: each line
keeps its kind, sets its result by the house rule, and the probes fence writes.
"""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
UIUX = HERE.parent
sys.path.insert(0, str(UIUX))
sys.path.insert(0, str(UIUX / "checks"))
from scanlib import house_result  # noqa: E402
from uiux_core import FAIL, WARN  # noqa: E402

KINDS = {"D6": ["Probe"], "E2": ["Probe"], "E4": ["Probe"], "E7": ["Probe"],
         "F12": ["Scan"], "O6": ["Scan"], "S7": ["Scan", "Eye"], "S9": ["Scan"]}
PROBES = ("D6", "E2", "E4", "E7")
SCANS = ("F12", "O6", "S7", "S9")
STANDINS = HERE / "standins"


def records():
    return {r["id"]: r for r in (json.loads(x) for x in (UIUX / "lines.jsonl").read_text(encoding="utf-8").splitlines()
                                 if x.strip())}


def test_no_line_changes_its_kind():
    rows = records()
    assert {line: rows[line]["kinds"] for line in KINDS} == KINDS


@pytest.mark.parametrize("line", PROBES)
def test_each_probe_line_has_a_probe(line):
    mod = importlib.import_module(line.lower())
    assert callable(getattr(mod, "measure", None)), line
    assert not hasattr(mod, "scan_file") and not hasattr(mod, "scan_project"), line


@pytest.mark.parametrize("line", SCANS)
def test_each_scan_line_has_a_scan(line):
    mod = importlib.import_module(line.lower())
    assert callable(getattr(mod, "scan_file", None)) or callable(getattr(mod, "scan_project", None)), line
    assert not hasattr(mod, "measure"), line


@pytest.mark.parametrize("line,result", [("D6", FAIL), ("F12", FAIL), ("E2", WARN), ("E4", WARN), ("E7", WARN),
                                         ("O6", WARN), ("S7", WARN), ("S9", WARN)])
def test_each_check_takes_its_result_from_the_house_rule(line, result):
    mod = importlib.import_module(line.lower())
    assert house_result(line) == result
    assert mod.HOUSE == result
    src = (UIUX / "checks" / (line.lower() + ".py")).read_text(encoding="utf-8")
    assert "house_result(LINE)" in src, line


@pytest.mark.parametrize("line", PROBES)
def test_each_probe_blocks_writes_and_imports_no_playwright(line):
    src = (UIUX / "checks" / (line.lower() + ".py")).read_text(encoding="utf-8")
    assert "block_writes(page)" in src, line
    if line == "E2":  # E2 holds the scripts' requests itself, and hands every other one on to block_writes
        assert "route.fallback()" in src
    else:
        assert "page.route(" not in src, line
    assert "import playwright" not in src and "from playwright" not in src, line


def test_e7_and_o8_read_pictures_through_one_helper():
    for name in ("e7", "o8"):
        src = (UIUX / "checks" / (name + ".py")).read_text(encoding="utf-8")
        assert "pictures(page)" in src, name
        assert "naturalWidth" not in src, name  # the reading lives in probelib.pictures


@pytest.mark.parametrize("line", KINDS)
def test_each_line_has_bad_and_clean_standins_named_in_the_finding(line):
    folders = sorted(p.name for p in (STANDINS / line.lower()).iterdir() if p.is_dir())
    assert any(f.startswith("bad") for f in folders) and any(f.startswith("clean") for f in folders), folders
    for f in folders:
        if f.startswith("bad"):
            exp = json.loads((STANDINS / line.lower() / f / "expect.json").read_text(encoding="utf-8"))
            assert exp["kind"] == ("probe" if line in PROBES else "scan")
            assert exp["part"] and exp["value"]


WRITES_AT_LOAD = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Made-up board</title></head><body>
<h1>Made-up board</h1><ul id="notes"></ul><script>fetch('made-up-write', {method: 'POST', body: 'made-up'}).catch(() => {});
fetch('data.json').then(r => r.json()).then(d => { document.getElementById('notes').textContent = d.n; }).catch(() => {});</script>
</body></html>"""


def _served_run(tmp_path, line, html):
    """Runs one line on a served page. Returns how many writes reached the made-up server."""
    import functools
    import http.server
    import subprocess
    import threading

    (tmp_path / "index.html").write_text(html, encoding="utf-8")
    (tmp_path / "data.json").write_text('{"n": "Made-up note"}', encoding="utf-8")
    writes = []

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):  # a made-up server that counts every write it is sent
            writes.append(self.path)
            self.send_response(200)
            self.end_headers()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(tmp_path)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        res = subprocess.run([sys.executable, str(UIUX / "check.py"), "--app", "desk", "--line", line,
                              "--page", "http://127.0.0.1:%d/index.html" % srv.server_address[1]],
                             capture_output=True, text=True)
        return len(writes), res.stdout + res.stderr
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.browser
@pytest.mark.parametrize("line", ["E2", "E7"])
def test_a_probe_that_opens_the_page_again_sends_no_write(tmp_path, line):
    count, out = _served_run(tmp_path, line, WRITES_AT_LOAD)
    # The command's own first load sends one; the check opens the page again with writes blocked.
    assert count <= 1, (count, out)
    assert "%s not measured" % line not in out and "Traceback" not in out, out
    assert "ERR_FAILED" not in out, out  # the error a blocked write logs is the probe's, not the page's


@pytest.mark.browser
def test_e7_names_a_broken_picture_once(tmp_path):
    import subprocess
    res = subprocess.run([sys.executable, str(UIUX / "check.py"), "--app", "desk", "--line", "E7",
                          "--page", str(STANDINS / "e7" / "bad" / "index.html")], capture_output=True, text=True)
    hits = [ln for ln in res.stdout.splitlines() if ln.startswith("E7 warn:")]
    assert len(hits) == 1 and "did not load" in hits[0], res.stdout


@pytest.mark.browser
def test_e7_leaves_out_the_error_a_blocked_write_throws(tmp_path):
    html = WRITES_AT_LOAD.replace("fetch('made-up-write', {method: 'POST', body: 'made-up'}).catch(() => {});",
                                  "fetch('made-up-write', {method: 'POST', body: 'made-up'});")
    count, out = _served_run(tmp_path, "E7", html)
    assert count <= 1, (count, out)
    assert "E7 warn" not in out, out


@pytest.mark.browser
def test_e2_lives_through_a_page_that_opens_itself_again(tmp_path):
    html = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Made-up board</title></head><body>
<h1>Made-up board</h1>
<p id="state" role="status">Loading the made-up notes</p><script>
fetch('data.json').then(r => r.json()).then(() => { document.getElementById('state').textContent = ''; })
.catch(() => { const n = Number(sessionStorage.getItem('n') || 0); sessionStorage.setItem('n', n + 1);
  if (n < 6) setTimeout(() => location.reload(), 50); });</script></body></html>"""
    count, out = _served_run(tmp_path, "E2", html)
    assert "E2 not measured" not in out and "Traceback" not in out, out
