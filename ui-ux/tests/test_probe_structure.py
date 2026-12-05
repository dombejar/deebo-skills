"""Ticket 194: the page checks that count a screen's structure, and the ones
that act on a page (tap, follow a link, type, send a form) behind the guard.

All pages here are made up. Run from the repo root: python -m pytest ui-ux/tests.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
UIUX = HERE.parent
CHECK = UIUX / "check.py"
STANDINS = HERE / "standins"
sys.path.insert(0, str(UIUX))

import probelib  # noqa: E402
from scanlib import house_result  # noqa: E402
from uiux_core import load_lines  # noqa: E402

LINES = ("A7", "A12", "A14", "A15", "B3", "B7", "B8", "B9", "C10", "C14", "C15", "C17", "C18", "C20")
ACTING = ("A7", "A14", "B9", "C10", "C17", "C18")   # these tap, type or follow links


def run(*args):
    cmd = [sys.executable, "-I", str(CHECK), *map(str, args)]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=240)


def lines_of(out: str, prefix: str) -> list[str]:
    return [ln for ln in out.splitlines() if ln.startswith(prefix)]


def page(folder: Path, body: str, name: str = "index.html") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / name
    f.write_text('<!doctype html><html lang="en"><head><meta charset="utf-8">'
                 '<meta name="viewport" content="width=device-width, initial-scale=1"><title>Made up</title>'
                 '<style>body { font-family: sans-serif; margin: 16px; } button { min-height: 44px; }</style>'
                 f"</head><body><main><h1>Sample shop</h1>{body}</main></body></html>", encoding="utf-8")
    return f


def project_file(folder: Path, data: dict, steps: dict[str, object] | None = None) -> Path:
    for rel, content in (steps or {}).items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_text(json.dumps(content), encoding="utf-8")
    pf = folder / "ui-ux.json"
    pf.write_text(json.dumps(data), encoding="utf-8")
    return pf


# --- The group -------------------------------------------------------------------

def test_each_line_is_a_probe_line_of_groups_a_to_c_with_its_check():
    lines = load_lines()
    for lid in LINES:
        assert lid[0] in "ABC" and "Probe" in lines[lid]["kinds"], lid
        assert (UIUX / "checks" / f"{lid.lower()}.py").is_file(), lid


@pytest.mark.parametrize("line", [lid for lid in LINES if lid != "A14"])
def test_each_line_has_a_bad_and_a_clean_page(line):
    folder = STANDINS / line.lower()
    assert any(p.name.startswith("bad") for p in folder.iterdir()), line
    assert any(p.name.startswith("clean") for p in folder.iterdir()), line
    for exp in folder.glob("bad*/expect.json"):
        want = json.loads(exp.read_text(encoding="utf-8")).get("result", "fail")
        assert want == house_result(line), f"{exp}: {want}, house {house_result(line)}"


@pytest.mark.parametrize("line", ACTING)
def test_each_check_that_acts_asks_the_guard_and_stops_writes(line):
    text = (UIUX / "checks" / f"{line.lower()}.py").read_text(encoding="utf-8")
    assert "probelib.block_writes(page)" in text, line
    if line != "C17":   # typing taps nothing
        assert "probelib.guard(" in text and "risky_finding" in text, line


def test_there_is_one_guard_list_and_it_is_189s():
    text = (UIUX / "probelib.py").read_text(encoding="utf-8")
    assert "from probe_kit import NAME_JS, RISKY_JS" in text
    assert "unsubscribe" not in text and "checkout" not in text


# --- The fences ------------------------------------------------------------------

@pytest.fixture(scope="module")
def served(tmp_path_factory):
    """A made-up site on 127.0.0.1, so requests are real ones."""
    root = tmp_path_factory.mktemp("site")
    (root / "index.html").write_text("<!doctype html><title>Made up</title><p>Hello</p>", encoding="utf-8")
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    handler.log_message = lambda *a, **k: None
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()


@pytest.mark.browser
def test_block_writes_stops_a_post_and_lets_a_get_through(served):
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            pg = browser.new_page()
            pg.goto(served)
            probelib.block_writes(pg)
            got = pg.evaluate("""async (u) => {
              const get = await fetch(u).then(r => r.status, () => 'stopped');
              const post = await fetch(u, {method: 'POST', body: 'x'}).then(r => r.status, () => 'stopped');
              return [get, post];
            }""", served)
        finally:
            browser.close()
    assert got == [200, "stopped"]


@pytest.mark.browser
def test_a_risky_part_in_a_sheet_is_not_tapped(tmp_path):
    f = page(tmp_path, '<button id="basket-open" type="button">Basket</button>'
             '<div id="sheet" role="dialog" style="display:none; position:fixed; inset:40% 0 0 0; background:#fff">'
             '<p>Your basket.</p><button id="del" type="button">Delete the basket</button></div>'
             '<div id="gone" role="dialog" style="display:none; position:fixed; inset:50% 0 0 0; background:#eef">'
             '<p>The basket is empty.</p></div>'
             "<script>document.getElementById('basket-open').onclick = () => sheet.style.display = 'block';"
             "del.onclick = () => gone.style.display = 'block';</script>")
    res = run("--app", "phone", "--line", "A7", "--page", f)
    nm = lines_of(res.stdout, "A7 not measured")
    assert nm and 'button#del "Delete the basket"' in nm[0] and "risky control" in nm[0], res.stdout + res.stderr
    assert "safe_to_tap" in nm[0]
    assert not lines_of(res.stdout, "A7 warn"), res.stdout


@pytest.mark.browser
def test_a_form_whose_button_says_order_is_not_sent(tmp_path):
    f = page(tmp_path, '<form id="buy" novalidate><label for="n">Name</label><input id="n" required>'
                       '<button id="go">Place the order</button></form>')
    res = run("--app", "desk", "--line", "C18", "--page", f)
    nm = lines_of(res.stdout, "C18 not measured")
    assert nm and "button#go" in nm[0] and "its words say order" in nm[0], res.stdout + res.stderr


# --- A14: taps for each main job ---------------------------------------------------

SHOP = ('<button id="add" type="button">Add socks</button>'
        '<button id="basket" type="button">Basket</button>'
        '<button id="pay" type="button">Pay now</button><p id="done" hidden>Thank you</p>'
        "<script>pay.onclick = () => done.hidden = false;</script>")
STEPS = {"steps": [{"do": "click", "role": "button", "name": "Add socks"},
                   {"do": "click", "role": "button", "name": "Basket"},
                   {"do": "tap", "text": "Pay now"},
                   {"do": "expect", "text": "Thank you"}]}


@pytest.mark.browser
def test_the_tap_count_is_printed_beside_the_spec_and_a_higher_count_is_named(tmp_path):
    f = page(tmp_path, SHOP)
    pf = project_file(tmp_path, {"safe_to_tap": ['button#pay "Pay now"'], "jobs": [
        {"name": "Buy socks", "steps": "walk/buy.json", "taps": 2},
        {"name": "Buy socks again", "steps": "walk/buy.json", "taps": 3},
    ]}, {"walk/buy.json": STEPS})
    res = run("--app", "phone", "--line", "A14", "--page", f, "--project-file", pf)
    warned = lines_of(res.stdout, "A14 warn")
    assert len(warned) == 1 and "Buy socks on" in warned[0] and "3 taps, spec 2" in warned[0], res.stdout + res.stderr
    passed = lines_of(res.stdout, "A14 pass")
    assert len(passed) == 1 and "Buy socks again" in passed[0] and "3 taps, spec 3" in passed[0], res.stdout


@pytest.mark.browser
def test_the_spec_count_may_come_from_the_steps_file(tmp_path):
    f = page(tmp_path, SHOP)
    pf = project_file(tmp_path, {"safe_to_tap": ['button#pay "Pay now"'],
                                 "jobs": [{"name": "Buy socks", "steps": "walk/buy.json"}]},
                      {"walk/buy.json": dict(STEPS, taps=4)})
    res = run("--app", "phone", "--line", "A14", "--page", f, "--project-file", pf)
    assert any("3 taps, spec 4" in ln for ln in lines_of(res.stdout, "A14 pass")), res.stdout + res.stderr


@pytest.mark.browser
def test_a_job_with_no_spec_count_is_not_measured_and_gives_its_own_count(tmp_path):
    f = page(tmp_path, SHOP)
    pf = project_file(tmp_path, {"safe_to_tap": ['button#pay "Pay now"'],
                                 "jobs": [{"name": "Buy socks", "steps": "walk/buy.json"}]},
                      {"walk/buy.json": STEPS})
    res = run("--app", "phone", "--line", "A14", "--page", f, "--project-file", pf)
    nm = lines_of(res.stdout, "A14 not measured")
    assert nm and "no spec count" in nm[0] and "3 taps" in nm[0], res.stdout + res.stderr


@pytest.mark.browser
def test_with_no_jobs_a14_is_not_measured(tmp_path):
    f = page(tmp_path, SHOP)
    res = run("--app", "phone", "--line", "A14", "--page", f)
    assert "no project file" in "".join(lines_of(res.stdout, "A14 not measured")), res.stdout + res.stderr
    pf = project_file(tmp_path, {"app": "phone"})
    res = run("--line", "A14", "--page", f, "--project-file", pf)
    assert "no jobs in the project file" in "".join(lines_of(res.stdout, "A14 not measured")), res.stdout


@pytest.mark.browser
def test_a_job_stops_at_a_risky_step_unless_the_project_lists_it_safe(tmp_path):
    f = page(tmp_path, SHOP)
    pf = project_file(tmp_path, {"jobs": [{"name": "Buy socks", "steps": "walk/buy.json", "taps": 3}]},
                      {"walk/buy.json": STEPS})
    res = run("--app", "phone", "--line", "A14", "--page", f, "--project-file", pf)
    nm = lines_of(res.stdout, "A14 not measured")
    assert nm and 'button#pay "Pay now"' in nm[0] and "step 3" in nm[0] and "its words say pay" in nm[0], \
        res.stdout + res.stderr


@pytest.mark.browser
def test_a_step_that_finds_nothing_names_the_job_and_the_step(tmp_path):
    f = page(tmp_path, SHOP)
    pf = project_file(tmp_path, {"jobs": [{"name": "Find a shop", "steps": "walk/find.json", "taps": 1}]},
                      {"walk/find.json": {"steps": [{"do": "click", "role": "link", "name": "Shops"}]}})
    res = run("--app", "phone", "--line", "A14", "--page", f, "--project-file", pf)
    nm = lines_of(res.stdout, "A14 not measured")
    assert nm and "Find a shop" in nm[0] and "step 1 (click) found nothing to tap" in nm[0], res.stdout + res.stderr


# --- The acceptance criteria that are page checks ----------------------------------------

@pytest.mark.browser
def test_a_sheet_that_opens_over_a_sheet_is_named():
    res = run("--app", "phone", "--line", "A7", "--page", STANDINS / "a7" / "bad" / "index.html")
    warned = lines_of(res.stdout, "A7 warn")
    assert warned and "div#sort over div#filters" in warned[0], res.stdout + res.stderr


@pytest.mark.browser
def test_back_to_a_list_at_a_new_scroll_place_is_named():
    res = run("--app", "phone", "--line", "B9", "--page", STANDINS / "b9" / "bad" / "index.html")
    warned = lines_of(res.stdout, "B9 warn")
    assert warned and "back at scroll 0 px, was" in warned[0], res.stdout + res.stderr


@pytest.mark.browser
def test_back_that_keeps_the_scroll_place_passes():
    res = run("--app", "phone", "--line", "B9", "--page", STANDINS / "b9" / "clean" / "index.html")
    assert res.returncode == 0 and not lines_of(res.stdout, "B9 warn"), res.stdout + res.stderr


@pytest.mark.browser
def test_a_tap_step_on_desk_is_a_click_and_one_tap_is_said_in_the_singular(tmp_path):
    f = page(tmp_path, SHOP)
    pf = project_file(tmp_path, {"jobs": [{"name": "Add socks", "steps": "walk/add.json", "taps": 1}]},
                      {"walk/add.json": {"steps": [{"do": "tap", "role": "button", "name": "Add socks"}]}})
    res = run("--app", "desk", "--line", "A14", "--page", f, "--project-file", pf)
    passed = lines_of(res.stdout, "A14 pass")
    assert passed and "1 tap, spec 1 (limit: at most 1 tap," in passed[0], res.stdout + res.stderr


@pytest.mark.browser
def test_enter_in_a_form_with_an_action_and_a_goto_off_the_site_are_not_done(tmp_path):
    f = page(tmp_path, '<form action="/send"><label for="q">Name</label><input id="q"></form>')
    pf = project_file(tmp_path, {"jobs": [
        {"name": "Send a name", "steps": "walk/send.json", "taps": 1},
        {"name": "Leave", "steps": "walk/leave.json", "taps": 1},
    ]}, {"walk/send.json": {"steps": [{"do": "fill", "role": "textbox", "name": "Name", "value": "Sam"},
                                      {"do": "press", "key": "Enter"}]},
         "walk/leave.json": {"steps": [{"do": "goto", "url": "https://example.com/"}]}})
    res = run("--app", "phone", "--line", "A14", "--page", f, "--project-file", pf)
    nm = lines_of(res.stdout, "A14 not measured")
    assert any("input#q" in ln and "Enter in it sends a form with an action" in ln for ln in nm), res.stdout + res.stderr
    assert any("Leave" in ln and "step 1 (goto) leaves the app's own site" in ln for ln in nm), res.stdout
