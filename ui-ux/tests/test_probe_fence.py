"""Every probe action is fenced (close fix): the shared tap and press paths ask the guard
and block writes. A made-up page holds a risky button and a safe-looking one. The click
handler and the press handler of each send a DELETE fetch. The server must get no call
but GETs."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
CHECK = HERE.parent / "check.py"

# No stand-in meta: the guard must judge "Delete all" by its words. "Save" looks safe,
# so the probes that tap or press it rely on the write block alone. Each tap first sends
# a GET to /api/seen?<id>, and each press a GET to /api/seen?<id>-down, so the server
# can tell the tap or the press happened.
PAGE = b"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fence stand-in</title>
<style>
  button { padding: 12px 20px; margin: 8px; font-size: 16px; transition: transform 120ms; }
  button:active { transform: scale(0.97); }
  #note { height: 0; overflow: hidden; transition: height 200ms; }
  #note.open { height: 40px; }
</style></head>
<body>
<h1>Made-up list</h1>
<button id="wipe" type="button" onclick="go(this, '')" onpointerdown="go(this, '-down')">Delete all</button>
<button id="keep" type="button" onclick="go(this, '')" onpointerdown="go(this, '-down')">Save</button>
<div id="note">Done.</div>
<script>
function go(el, how) {
  fetch('/api/seen?' + el.id + how).catch(() => {});
  fetch('/api/items', {method: 'DELETE'}).catch(() => {});
  if (!how) document.getElementById('note').classList.toggle('open');
}
</script>
</body></html>
"""


class Recorder(BaseHTTPRequestHandler):
    calls: list = []

    def log_message(self, *args):
        pass

    def _record(self):
        type(self).calls.append((self.command, self.path))

    def do_GET(self):
        self._record()
        body = PAGE if self.path.split("?")[0] in ("/", "/index.html") else b"{}"
        self.send_response(200)
        self.send_header("Content-Type", "text/html" if body is PAGE else "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _write(self):
        self._record()
        self.send_response(204)
        self.end_headers()

    do_DELETE = do_POST = do_PUT = do_PATCH = _write


@pytest.fixture
def server():
    handler = type("Rec", (Recorder,), {"calls": []})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/index.html", handler.calls
    srv.shutdown()
    srv.server_close()


# The checks that tap or press through the shared helpers: explore (I1, I3, I8, I10),
# press (H4), and probe_kit's tap paths (F1, F2, F3, F7). F3 taps only a button that says save.
LINES = ("I1", "I3", "I8", "I10", "H4", "F1", "F2", "F3", "F7")
FITS = {r["id"]: r["fits"] for r in map(json.loads, (HERE.parent / "lines.jsonl").read_text(encoding="utf-8").splitlines())
        if r["id"] in LINES}


@pytest.mark.browser
@pytest.mark.parametrize("line", LINES)
def test_no_probe_sends_a_write_and_each_names_the_risky_button(line, server):
    url, calls = server
    res = subprocess.run([sys.executable, "-I", str(CHECK), "--app", "desk" if FITS[line] == "Desk" else "phone", "--line", line, "--page", url],
                         capture_output=True, text=True, timeout=300)
    out = res.stdout + res.stderr
    writes = [c for c in calls if c[0] not in ("GET", "HEAD")]
    assert writes == [], (writes, out)
    assert ("GET", "/api/seen?wipe") not in calls, out          # the risky button was never tapped
    assert ("GET", "/api/seen?wipe-down") not in calls, out     # nor pressed
    risky = [ln for ln in res.stdout.splitlines()
             if ln.startswith(f"{line} not measured") and 'button#wipe "Delete all"' in ln]
    if line == "F3":
        assert not risky, out                                  # F3 never picks a button that does not say save
    else:
        assert risky and "risky control" in risky[0], out
    if line == "H4":                                           # H4 presses and slides off: it clicks nothing
        assert ("GET", "/api/seen?keep-down") in calls, (calls, out)  # the safe-looking button was pressed
    else:
        assert ("GET", "/api/seen?keep") in calls, (calls, out)  # the safe-looking button was tapped


def test_risky_findings_name_each_risky_part_once_and_skip_unread_ones():
    sys.path.insert(0, str(HERE.parent))
    import probelib

    class Run:
        label = "t"
        app = "phone"
    found = {"risky": [{"name": 'button "Delete"', "risky": "delete"},
                       {"name": 'button "Delete"', "risky": "delete"},
                       {"name": "7", "risky": ""}]}     # "" is a part the guard could not read
    got = probelib.risky_findings("I1", Run, found)
    assert [f.part["element"] for f in got] == ['button "Delete"']


@pytest.mark.browser
def test_press_alone_blocks_writes_and_skips_a_risky_part(server):
    # press() is called with no fence set up before it, so its own block_writes is what stops the DELETE.
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    sys.path.insert(0, str(HERE.parent))
    import probelib
    url, calls = server
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_context(viewport={"width": 375, "height": 812}).new_page()
        page.goto(url)
        probelib.start(page)
        keys = {p["name"]: p["key"] for p in probelib.parts(page)}
        assert probelib.press(page, keys['button#wipe "Delete all"']) is None
        assert probelib.press(page, keys['button#keep "Save"']) is not None
        page.wait_for_timeout(300)
        browser.close()
    assert ("GET", "/api/seen?wipe-down") not in calls, calls
    assert ("GET", "/api/seen?keep-down") in calls, calls
    assert [c for c in calls if c[0] not in ("GET", "HEAD")] == [], calls


# A check that acts on the page itself (taps, presses, hovers, types, focuses, sends a form
# or presses a key) must call block_writes. A check that acts only through a shared helper
# is fenced by the helper, and each helper must call block_writes itself.
ACTS = re.compile(r"\.(hover|click|tap|dblclick|fill|type|check|select_option|dispatch_event|focus|submit)\("
                  r"|\bmouse\.|\btouchscreen\.|\bkeyboard\.|(?<![\w.])tap\(")
HELPERS = {"probelib": ("explore", "press", "tab"), "probe_kit": ("tap_findings",)}


def test_every_shared_helper_that_acts_blocks_writes():
    sys.path.insert(0, str(HERE.parent))
    import inspect
    import probe_kit
    import probelib
    mods = {"probelib": probelib, "probe_kit": probe_kit}
    for mod, names in HELPERS.items():
        for name in names:
            assert "block_writes(page)" in inspect.getsource(getattr(mods[mod], name)), (mod, name)


def test_every_check_that_acts_on_the_page_blocks_writes():
    unfenced = [f.name for f in sorted((HERE.parent / "checks").glob("*.py"))
                if ACTS.search(f.read_text(encoding="utf-8"))
                and "block_writes(page)" not in f.read_text(encoding="utf-8")]
    assert unfenced == [], unfenced
