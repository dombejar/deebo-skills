"""The page checks for color, depth, corners, icons and dark mode: the Probe
lines of groups L to O and R (ticket 192), and the readers they share in
probelib.py.

The stand-in tests in test_check.py run each check on its bad and clean
pages. These tests hold the acceptance cases and what probelib must do.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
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

LINES = load_lines()
BUILT = ["L2", "L3", "L4", "L5", "L8", "L9", "L10", "L11", "L12", "L14", "L17",
         "M6", "M8", "M10", "M11",
         "N1", "N3", "N4", "N5", "N6", "N7", "N8",
         "O3", "O7",
         "R2", "R3", "R5"]
BOTH = ["L7", "N2", "O8"]   # lines with a scan half and a probe half


def run(*args):
    cmd = [sys.executable, "-I", str(CHECK), *map(str, args)]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180)


def rows(out: str, prefix: str) -> list[str]:
    return [ln for ln in out.splitlines() if ln.startswith(prefix)]


def check(line: str, folder: str, app: str = "phone"):
    return run("--app", app, "--line", line, "--page", STANDINS / folder / "index.html")


def module(name: str):
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"t192_{name}", UIUX / "checks" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


# --- The readers, with no browser --------------------------------------------

def test_a_ratio_is_cut_never_rounded_up():
    assert probelib.ratio_text(4.4999) == "4.49 to 1"
    assert probelib.ratio_text(4.5) == "4.5 to 1"
    assert probelib.ratio_text(4.415) == "4.41 to 1"
    assert probelib.ratio_text(21) == "21 to 1"


def test_large_text_is_24_px_or_bold_at_18_66():
    assert probelib.large_text(24, 400)
    assert probelib.large_text(18.66, 700)
    assert not probelib.large_text(18.66, 400)
    assert not probelib.large_text(18, 700)


# --- What each check holds ---------------------------------------------------

@pytest.mark.parametrize("line", BUILT)
def test_each_check_is_a_probe_of_its_line_and_follows_the_house_rule(line):
    mod = module(line.lower())
    assert mod.LINE == line and hasattr(mod, "measure")
    assert not hasattr(mod, "scan_file") and not hasattr(mod, "scan_project")
    assert "Probe" in LINES[line]["kinds"] and "Scan" not in LINES[line]["kinds"]
    assert mod.HOUSE == house_result(line)
    for exp in (STANDINS / line.lower()).glob("bad*/expect.json"):
        assert json.loads(exp.read_text(encoding="utf-8")).get("result", "fail") == mod.HOUSE, exp


@pytest.mark.parametrize("line", BUILT)
def test_each_line_has_a_bad_and_a_clean_page(line):
    folder = STANDINS / line.lower()
    assert list(folder.glob("bad*/expect.json")), folder
    assert [p for p in folder.glob("clean*") if p.is_dir()], folder


# --- The acceptance cases, in a browser --------------------------------------

@pytest.mark.browser
def test_text_at_4_4_to_1_fails():
    res = check("L3", "l3/bad")
    assert res.returncode == 1, res.stdout + res.stderr
    hit = rows(res.stdout, "L3 fail:")
    assert any("p#note" in r and "4.41 to 1" in r and "#787878 on #ffffff" in r for r in hit), res.stdout


@pytest.mark.browser
def test_text_at_4_49_to_1_is_not_rounded_up_to_4_5():
    res = check("L3", "l3/bad-not-rounded")
    assert res.returncode == 1, res.stdout + res.stderr
    assert any("4.49 to 1" in r and "never rounded up" in r for r in rows(res.stdout, "L3 fail:")), res.stdout


@pytest.mark.browser
def test_text_on_a_picture_is_read_against_the_picture():
    res = check("L3", "l3/bad-on-picture")
    hit = rows(res.stdout, "L3 fail:")
    assert any("p#over" in r and "on #4b5563" in r for r in hit), res.stdout


@pytest.mark.browser
def test_an_inner_corner_that_is_not_outer_minus_padding_names_both_numbers():
    res = check("N1", "n1/bad")
    assert res.returncode == 0, res.stdout + res.stderr  # a house line: it warns
    hit = rows(res.stdout, "N1 warn:")
    assert any("div#inner" in r and "div#card" in r and "inner 12 px, outer 16 px, gap 8 px" in r
               and "inner = outer - gap = 8 px" in r for r in hit), res.stdout


@pytest.mark.browser
def test_a_pill_on_a_part_with_two_lines_is_named():
    hit = rows(check("N4", "n4/bad").stdout, "N4 warn:")
    assert any("span#note" in r and re.search(r"pill corner \(999px\) on [2-9] lines", r) for r in hit), hit


@pytest.mark.browser
def test_a_round_corner_at_the_screen_edge_is_named():
    hit = rows(check("N6", "n6/bad").stdout, "N6 warn:")
    assert any("div#banner" in r and "12 px top-left corner at the left edge" in r for r in hit), hit
    hit = rows(check("N6", "n6/bad-sheet").stdout, "N6 warn:")
    assert any("div#sheet" in r and "16 px bottom-right corner at the bottom edge" in r for r in hit), hit


@pytest.mark.browser
def test_a_docked_sheet_round_on_top_and_square_below_passes():
    res = check("N6", "n6/clean")
    assert res.returncode == 0 and not rows(res.stdout, "N6 warn:"), res.stdout


@pytest.mark.browser
def test_a_square_picture_corner_showing_through_a_round_card_is_named():
    hit = rows(check("N8", "n8/bad").stdout, "N8 warn:")
    assert any("img#shoe" in r and "square corner shows through a 16 px card corner" in r for r in hit), hit


@pytest.mark.browser
@pytest.mark.parametrize("folder", ["n8/clean", "n8/clean-set-in"])
def test_a_clipped_or_set_in_picture_passes(folder):
    res = check("N8", folder)
    assert res.returncode == 0 and not rows(res.stdout, "N8 warn:"), res.stdout


@pytest.mark.browser
def test_a_project_file_can_make_a_house_corner_line_fail(tmp_path):
    pf = tmp_path / "ui-ux.json"
    pf.write_text(json.dumps({"lines": {"N1": {"to": "fail", "reason": "Corners matter here."}}}), encoding="utf-8")
    res = run("--app", "phone", "--line", "N1", "--project-file", pf, "--page", STANDINS / "n1" / "bad" / "index.html")
    assert res.returncode == 1, res.stdout + res.stderr
    assert rows(res.stdout, "N1 fail:") and "changed N1 to fail" in res.stdout


@pytest.mark.browser
@pytest.mark.parametrize("folder,want", [
    ("l10/near", 'div#card "Order 1024 Shipped" on '),
    ("l17/near", 'button#send "Send" on '),
])
def test_just_past_a_limit_is_near(folder, want):
    line = folder.split("/")[0].upper()
    res = check(line, folder)
    assert res.returncode == 0, res.stdout + res.stderr
    hit = rows(res.stdout, f"{line} near:")
    assert any(want in r for r in hit), res.stdout
    assert any(("7.8% brighter" in r and "at most 7%" in r) or ("shown at 41%" in r and "38%" in r) for r in hit), hit


# --- O1: a scan of the icons' stroke weights ---------------------------------

def test_o1_is_a_scan_that_fails_by_the_house_rule():
    mod = module("o1")
    assert mod.LINE == "O1" and hasattr(mod, "scan_file") and not hasattr(mod, "measure")
    assert LINES["O1"]["kinds"] == ["Scan"] and mod.HOUSE == house_result("O1") == "fail"


@pytest.mark.parametrize("folder,part,weights", [
    ("bad", "index.html:5", "2 and 1.5"),
    ("bad-jsx", "Toolbar.jsx:7", "2 and 1.25"),
    ("bad-css", "icons.css:2", "2 and 1"),
])
def test_two_icon_stroke_weights_on_one_screen_are_named(folder, part, weights):
    res = run("--app", "phone", "--line", "O1", "--project", STANDINS / "o1" / folder)
    assert res.returncode == 1, res.stdout + res.stderr
    assert any(part in r and f"stroke weights {weights} on one screen" in r for r in rows(res.stdout, "O1 fail:")), res.stdout


def test_o1_reads_three_weights_and_leaves_out_charts_and_variables():
    o1 = module("o1")
    page = ('<svg width="24" height="24" stroke-width="2"></svg>\n<svg viewBox="0 0 24 24"><path stroke-width="1.5"/></svg>\n'
            '<Icon strokeWidth={1} />\n<Icon strokeWidth={weight} />\n'
            '<svg width="600" height="300"><path stroke-width="3"/></svg>\n')
    got = list(o1.scan_file("page.html", page))
    assert len(got) == 1 and got[0].value == "stroke weights 2, 1.5 and 1 on one screen", got
    assert got[0].part["line"] == 2
    assert not list(o1.scan_file("one.html", '<svg width="24" stroke-width="2"></svg><svg width="24" stroke-width="2px"></svg>'))


# --- Depth and dark ----------------------------------------------------------

@pytest.mark.parametrize("line", ["M8", "M10"])
def test_the_hover_and_flat_card_lines_fit_the_desk_only(line):
    assert LINES[line]["fits"] == "Desk"
    assert json.loads((STANDINS / line.lower() / "bad" / "expect.json").read_text(encoding="utf-8"))["app"] == "desk"


@pytest.mark.browser
@pytest.mark.parametrize("line", ["R2", "R3"])
def test_a_page_with_no_dark_form_is_not_measured_for_a_dark_line(line):
    res = check(line, "l3/clean")
    assert res.returncode == 1, res.stdout + res.stderr
    assert any("the page has no dark form" in r for r in rows(res.stdout, f"{line} not measured:")), res.stdout


@pytest.mark.browser
def test_contrast_is_read_in_light_and_again_in_dark():
    dark = rows(check("R5", "r5/bad").stdout, "R5 fail:")
    assert any("in dark, 2.51 to 1" in r for r in dark) and not any("in light" in r for r in dark), dark
    light = rows(check("R5", "r5/bad-light").stdout, "R5 fail:")
    assert any("in light, 2.84 to 1" in r for r in light), light


@pytest.mark.browser
def test_a_raised_part_darker_than_its_page_is_named_in_dark_too():
    hit = rows(check("M6", "m6/bad-dark").stdout, "M6 warn:")
    assert any("div#card" in r and r.split(": ", 2)[-1].startswith("in dark") for r in hit), hit


def test_white_over_a_dark_background():
    r3 = module("r3")
    assert r3.white_over("#e0e0e0", "#121212") == pytest.approx(0.869, abs=0.002)
    assert r3.white_over("#a0a0a0", "#121212") == pytest.approx(0.599, abs=0.002)
    assert r3.white_over("#1d4ed8", "#121212") is None     # a color of its own
    assert r3.white_over("#000000", "#121212") is None     # darker than what is under it


# --- Lines with a scan half and a probe half: L7, N2, O8 ----------------------

@pytest.mark.parametrize("line", BOTH)
def test_a_scan_and_probe_line_holds_both_halves(line):
    mod = module(line.lower())
    assert LINES[line]["kinds"] == ["Scan", "Probe"]
    assert (hasattr(mod, "scan_file") or hasattr(mod, "scan_project")) and hasattr(mod, "measure")
    assert mod.HOUSE == house_result(line) == "warn"
    folder = STANDINS / line.lower()
    kinds = {json.loads(e.read_text(encoding="utf-8"))["kind"] for e in folder.glob("bad*/expect.json")}
    assert kinds == {"scan", "probe"}, kinds
    for e in folder.glob("bad*/expect.json"):
        assert (json.loads(e.read_text(encoding="utf-8"))["kind"] == "probe") == e.parent.name.startswith("bad-page"), e
    assert (folder / "clean-page").is_dir() and (folder / "clean").is_dir()


@pytest.mark.browser
def test_a_broken_picture_is_named():
    res = check("O8", "o8/bad-page")
    assert res.returncode == 0, res.stdout + res.stderr   # a house line: it warns
    assert any("img#shoe" in r and 'did not load: "made-up-missing.png"' in r for r in rows(res.stdout, "O8 warn:")), res.stdout


def _project(tmp_path, scales: dict):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "tokens.json").write_text(json.dumps({"scales": scales}), encoding="utf-8")
    pf = tmp_path / "ui-ux.json"
    pf.write_text(json.dumps({"design_file": "tokens.json"}), encoding="utf-8")
    return pf


@pytest.mark.browser
def test_the_probe_reads_corners_against_the_project_radius_scale(tmp_path):
    page = STANDINS / "n2" / "off-scale-page" / "index.html"
    plain = run("--app", "phone", "--line", "N2", "--page", page)
    assert plain.returncode == 0 and not rows(plain.stdout, "N2 warn:"), plain.stdout  # no scale: only chips and dialogs
    res = run("--app", "phone", "--line", "N2", "--page", page, "--project-file", _project(tmp_path, {"radius": [4, 8, 16]}))
    assert any("div#card" in r and "10 px corner" in r and "on the radius scale: 4, 8, 16" in r
               for r in rows(res.stdout, "N2 warn:")), res.stdout
    ok = run("--app", "phone", "--line", "N2", "--page", page, "--project-file", _project(tmp_path / "b", {"radius": [10]}))
    assert ok.returncode == 0 and not rows(ok.stdout, "N2 warn:"), ok.stdout


@pytest.mark.browser
def test_a_picture_off_the_project_picture_scale_is_named(tmp_path):
    pf = _project(tmp_path, {"picture": [100, 200]})
    res = run("--app", "phone", "--line", "O8", "--project-file", pf,
              "--page", STANDINS / "o8" / "clean-page" / "index.html")
    hit = rows(res.stdout, "O8 warn:")
    assert any("img#shoe" in r and "300 px wide" in r and "picture scale" in r for r in hit), res.stdout
    assert any("img#square" in r and "150 px wide" in r for r in hit), res.stdout


def test_a_ramp_that_turns_back_is_named_and_short_ramps_are_left_out():
    l7 = module("l7")
    got = list(l7.scan_file("t.css", ":root { --blue-100: #dbeafe; --blue-200: #bfdbfe; --blue-300: #93c5fd; "
                                     "--blue-400: #60a5fa; --blue-500: #a5c8ff; --red-1: #fff; --red-2: #000; --red-3: #fff; }"))
    assert len(got) == 1 and got[0].value == "--blue-500 #a5c8ff is lighter than --blue-400 #60a5fa", got


@pytest.mark.browser
def test_a_page_dark_in_both_modes_is_read_once(tmp_path):
    f = tmp_path / "index.html"
    f.write_text("<!doctype html><html lang='en'><head><meta charset='utf-8'><title>t</title>"
                 "<style>body { background: #121212; } p { color: #555555; }</style></head>"
                 "<body><p id='note'>Your changes are saved.</p></body></html>\n", encoding="utf-8")
    hit = rows(run("--app", "phone", "--line", "R5", "--page", f).stdout, "R5 fail:")
    assert len(hit) == 1 and "in light, 2.51 to 1" in hit[0], hit


def test_a_picture_rule_is_the_picture_itself_not_its_wrapper():
    o8 = module("o8")
    for sel in ["img", ".card img", ".avatar", ".card__image", ".avatar--lg", "a > .thumb", ".x, video"]:
        assert o8.is_picture(sel), sel
    for sel in [".video-wrapper", ".avatar-group", ".photo-container", "input[type=range]::-webkit-slider-thumb", ".imgs-list"]:
        assert not o8.is_picture(sel), sel


def test_a_chart_series_palette_is_not_a_ramp():
    l7 = module("l7")
    css = ":root { --series-1: #e41a1c; --series-2: #377eb8; --series-3: #4daf4a; --series-4: #984ea3; --series-5: #ff7f00; }"
    assert not list(l7.scan_file("t.css", css))


# --- Fix round: L8 never presses a risky button, and says what it could not press

def _served(folder: Path):
    """Serves a folder and keeps each path asked for, as a made-up server."""
    import functools
    import http.server
    import threading
    asked = []

    class Keep(http.server.SimpleHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            if "made-up" in self.path:
                self.send_response(204)
                self.end_headers()
                return
            super().do_GET()

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Keep, directory=str(folder)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/index.html", asked


@pytest.mark.browser
@pytest.mark.parametrize("app", ["phone", "desk"])
def test_l8_never_presses_a_risky_button_and_blocks_clicks_while_it_holds_one(app):
    srv, url, asked = _served(STANDINS / "l8" / "risky-delete")
    try:
        res = run("--app", app, "--line", "L8", "--page", url)
    finally:
        srv.shutdown()
        srv.server_close()
    out = res.stdout
    assert any('button#delete "Delete"' in r and "risky control" in r and "its words say delete" in r
               for r in rows(out, "L8 not measured:")), out
    assert any('button#save "Save"' in r for r in rows(out, "L8 warn:")), out   # the safe button is still pressed
    assert not [p for p in asked if "made-up" in p], asked                     # no pointerdown, no click reached the page


@pytest.mark.browser
def test_a_risky_button_listed_as_safe_to_tap_is_pressed(tmp_path):
    pf = tmp_path / "ui-ux.json"
    pf.write_text(json.dumps({"safe_to_tap": ['button#delete "Delete"']}), encoding="utf-8")
    srv, url, asked = _served(STANDINS / "l8" / "risky-delete")
    try:
        res = run("--app", "desk", "--line", "L8", "--page", url, "--project-file", pf)
    finally:
        srv.shutdown()
        srv.server_close()
    assert not rows(res.stdout, "L8 not measured:"), res.stdout
    assert any('button#delete "Delete"' in r for r in rows(res.stdout, "L8 warn:")), res.stdout


@pytest.mark.browser
@pytest.mark.parametrize("line", ["L8", "M8"])
def test_a_button_that_cannot_be_hovered_is_not_measured_with_the_reason(line):
    res = run("--app", "desk", "--line", line, "--page", STANDINS / "l8" / "covered" / "index.html")
    hit = rows(res.stdout, f"{line} not measured:")
    assert any('button#save "Save"' in r and "could not hover or press it" in r for r in hit), res.stdout


# --- The owner's ruling of 12/4: L2, L17, R2 and R3 warn by default -----------

def test_l2_l17_r2_and_r3_warn_by_default_and_contrast_still_fails():
    assert {line: house_result(line) for line in ("L2", "L17", "R2", "R3")} == dict.fromkeys(
        ("L2", "L17", "R2", "R3"), "warn")
    assert house_result("L3") == house_result("R5") == "fail"


@pytest.mark.browser
def test_a_project_file_turns_l2_back_to_fail(tmp_path):
    page = STANDINS / "l2" / "bad" / "index.html"
    res = run("--app", "phone", "--line", "L2", "--page", page)
    assert res.returncode == 0 and rows(res.stdout, "L2 warn:"), res.stdout + res.stderr
    pf = tmp_path / "ui-ux.json"
    pf.write_text(json.dumps({"lines": {"L2": {"to": "fail", "reason": "This made-up project keeps one grey family."}}}),
                  encoding="utf-8")
    res = run("--app", "phone", "--line", "L2", "--page", page, "--project-file", pf)
    assert res.returncode == 1 and rows(res.stdout, "L2 fail:"), res.stdout + res.stderr
