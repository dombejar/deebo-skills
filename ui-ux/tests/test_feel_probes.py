"""Probes of groups F and G (speed, waiting, nothing jumps): the timing cases
the stand-in folders cannot say alone. Each page is made up and served over
http on a free port. All tests here open Chromium.
"""
from __future__ import annotations

import functools
import http.server
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.browser

HERE = Path(__file__).resolve().parent
CHECK = HERE.parent / "check.py"
STANDINS = HERE / "standins"


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        # A made-up slow server: /slow-save answers after 1.5 s.
        if self.path.startswith("/slow-save"):
            time.sleep(1.5)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"note": "Saved"}')
            return
        super().do_GET()


@pytest.fixture(scope="module")
def site():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(HERE)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    yield lambda path: f"{base}/{Path(path).relative_to(HERE).as_posix()}"
    srv.shutdown()
    srv.server_close()


def run(*args):
    cmd = [sys.executable, "-I", str(CHECK), *map(str, args)]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=300)


def rows(out: str, prefix: str) -> list[str]:
    return [ln for ln in out.splitlines() if ln.startswith(prefix)]


def ms_in(row: str) -> int:
    return int(re.search(r": (\d+) ms, middle of 3 runs", row).group(1))


def tap_page(tmp_path, name: str, script: str) -> Path:
    """A made-up page in tmp_path: one button, one answer."""
    (tmp_path / name).write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<style>button{min-width:48px;min-height:48px}</style></head><body>"
        "<h1>Sample shop</h1><p>A made-up page.</p>"
        "<button id='add'>Add to cart</button><p id='out'></p>"
        f"<script>const out = document.getElementById('out');{script}</script></body></html>",
        encoding="utf-8")
    return tmp_path / name


@pytest.fixture
def serve(tmp_path):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(tmp_path)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield lambda name: f"http://127.0.0.1:{srv.server_address[1]}/{name}"
    srv.shutdown()
    srv.server_close()


def test_a_slow_tap_names_the_button_and_the_time(site):
    res = run("--app", "phone", "--line", "F1", "--page", site(STANDINS / "f1" / "bad" / "index.html"))
    hits = rows(res.stdout, "F1 fail")
    assert len(hits) == 1, res.stdout
    row = hits[0]
    assert "button#slow" in row and "(limit: 400 ms)" in row, res.stdout
    assert 850 <= ms_in(row) <= 1100, row


def test_a_tap_just_over_the_limit_is_near(tmp_path, serve):
    tap_page(tmp_path, "index.html",
             "document.getElementById('add').addEventListener('click', () => "
             "setTimeout(() => { out.textContent = 'Added'; }, 430));")
    res = run("--app", "phone", "--line", "F1", "--page", serve("index.html"))
    assert res.returncode == 0, res.stdout + res.stderr
    near = rows(res.stdout, "F1 near")
    assert near and "button#add" in near[0], res.stdout
    assert 400 < ms_in(near[0]) <= 500, near[0]


@pytest.mark.parametrize("slow_runs,result", [((1,), "pass"), ((1, 2), "fail")])
def test_a_time_is_the_middle_of_three_runs(tmp_path, serve, slow_runs, result):
    # The page counts its taps across reloads; only the runs in slow_runs answer late.
    tap_page(tmp_path, "index.html",
             "document.getElementById('add').addEventListener('click', () => {"
             " const n = Number(localStorage.getItem('madeUpTaps') || 0) + 1;"
             " localStorage.setItem('madeUpTaps', n);"
             f" const late = {list(slow_runs)}.includes(n) ? 900 : 0;"
             " setTimeout(() => { out.textContent = 'Added'; }, late); });")
    res = run("--app", "phone", "--line", "F1", "--page", serve("index.html"))
    assert f"lines: F1 {result}" in res.stdout, res.stdout + res.stderr


def test_a_late_picture_with_no_size_is_named_with_the_button_it_pushes(site):
    page = site(STANDINS / "g3" / "bad" / "index.html")
    res = run("--app", "phone", "--line", "G1", "--line", "G3", "--page", page)
    assert any("button#buy" in r and "moved" in r for r in rows(res.stdout, "G1 fail")), res.stdout
    assert any("img#hero" in r and "no space kept" in r for r in rows(res.stdout, "G3 warn")), res.stdout


def test_a_loader_shown_for_100_ms_is_a_flicker(site):
    res = run("--app", "phone", "--line", "F5", "--page", site(STANDINS / "f5" / "bad" / "index.html"))
    flick = [r for r in rows(res.stdout, "F5 fail") if "flicker" in r]
    assert flick and "p#spinner" in flick[0], res.stdout
    shown = int(re.search(r"shown (\d+) ms", flick[0]).group(1))
    assert 50 <= shown <= 250, flick[0]


def test_a_tap_that_opens_another_page_does_not_spoil_the_next_button(tmp_path, serve):
    (tmp_path / "other.html").write_text("<!doctype html><h1>Another made-up page</h1>", encoding="utf-8")
    tap_page(tmp_path, "index.html",
             "const go = document.createElement('button'); go.id = 'go'; go.textContent = 'Open';"
             " go.onclick = () => { location.href = 'other.html'; };"
             " document.body.insertBefore(go, document.getElementById('add'));"
             " document.getElementById('add').addEventListener('click', () => "
             "setTimeout(() => { out.textContent = 'Added'; }, 900));")
    res = run("--app", "phone", "--line", "F1", "--page", serve("index.html"))
    hits = rows(res.stdout, "F1 fail")
    assert any("button#add" in r for r in hits), res.stdout
    assert not any("button#go" in r for r in hits), res.stdout


def test_a_button_that_changes_nothing_on_the_page_is_not_measured_not_failed(tmp_path, serve):
    tap_page(tmp_path, "index.html",
             "document.getElementById('add').addEventListener('click', () => { window.madeUpCopied = true; });")
    res = run("--app", "phone", "--line", "F1", "--page", serve("index.html"))
    assert not rows(res.stdout, "F1 fail"), res.stdout
    nm = rows(res.stdout, "F1 not measured")
    assert nm and "button#add" in nm[0] and "no change" in nm[0], res.stdout


def test_a_meter_that_never_hides_is_not_a_loader(tmp_path, serve):
    (tmp_path / "index.html").write_text(
        "<!doctype html><h1>Sample course</h1><p>A made-up page.</p>"
        "<progress id='done' value='60' max='100'></progress>"
        "<div class='uploading-list'>Two made-up files</div>", encoding="utf-8")
    res = run("--app", "phone", "--line", "F5", "--page", serve("index.html"))
    assert "lines: F5 pass" in res.stdout, res.stdout


def test_a_save_that_waits_on_a_slow_answer_fails_even_after_a_quick_first_change(tmp_path, serve):
    tap_page(tmp_path, "index.html",
             "document.getElementById('add').textContent = 'Save';"
             " document.getElementById('add').addEventListener('click', async () => {"
             " out.textContent = 'Saving';"
             " const r = await fetch('slow-save', {cache: 'no-store'}); out.textContent = (await r.json()).note; });")
    res = run("--app", "desk", "--line", "F3", "--page", serve("index.html"))
    hits = rows(res.stdout, "F3 fail")
    assert hits and "button#add" in hits[0], res.stdout
    assert 1400 <= ms_in(hits[0]) <= 2500, hits[0]


def test_a_url_with_a_fragment_is_really_opened_again_for_each_run(tmp_path, serve):
    # Slow on the first tap in the page's life only: a run that is not a fresh page is fast.
    tap_page(tmp_path, "index.html",
             "let taps = 0; document.getElementById('add').addEventListener('click', () => {"
             " taps++; setTimeout(() => { out.textContent = 'Added ' + taps; }, taps === 1 ? 900 : 0); });")
    res = run("--app", "phone", "--line", "F1", "--page", serve("index.html") + "#/cart")
    assert "lines: F1 fail" in res.stdout, res.stdout


def test_a_page_of_pictures_only_is_not_a_blank_second_visit(tmp_path, serve):
    (tmp_path / "index.html").write_text(
        "<!doctype html><img alt='' width='40' height='40' src='data:image/svg+xml;utf8,"
        "<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%2240%22 height=%2240%22/>'>", encoding="utf-8")
    res = run("--app", "phone", "--line", "F10", "--page", serve("index.html"))
    assert "lines: F10 pass" in res.stdout, res.stdout
