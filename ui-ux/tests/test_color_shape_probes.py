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
         "N1", "N3", "N4", "N5", "N6", "N7", "N8"]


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
