"""The ui-ux check command (ui-ux/check.py): what it prints, on stand-in pages.

Each folder under standins/ breaks one line on purpose; its expect.json says
which line, which part and which value the output must name. clean/ breaks
nothing. Tests marked `browser` open Chromium; run the rest with
`python -m pytest -m "not browser"` on a machine with no browser.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
CHECK = HERE.parent / "check.py"
STANDINS = HERE / "standins"
CLEAN = HERE / "clean"
EMPTY = HERE / "empty"
# A printed finding: a line number, then a result that is not a pass.
FINDING = re.compile(r"[A-T][0-9]+ (fail|near|not measured):")

# Runs check.py with Playwright made impossible to import, as on a machine
# with no browser.
NO_BROWSER = (
    "import runpy, sys; sys.modules['playwright'] = None; "
    "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
)


def run(*args, no_browser=False):
    if no_browser:
        cmd = [sys.executable, "-I", "-c", NO_BROWSER, str(CHECK), *map(str, args)]
    else:
        cmd = [sys.executable, "-I", str(CHECK), *map(str, args)]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180)


def feel(out: str) -> str:
    lines = [ln for ln in out.splitlines() if ln.startswith("Feel:")]
    assert len(lines) == 1, out
    return lines[0]


def standin_cases():
    for d in sorted(STANDINS.iterdir()):
        if not (d / "expect.json").is_file():
            continue
        exp = json.loads((d / "expect.json").read_text(encoding="utf-8"))
        marks = [pytest.mark.browser] if exp["kind"] == "probe" else []
        yield pytest.param(d, exp, id=d.name, marks=marks)


@pytest.mark.parametrize("folder,exp", list(standin_cases()))
def test_standin_names_its_line_part_and_value(folder, exp):
    if exp["kind"] == "scan":
        res = run("--app", exp["app"], "--project", folder)
    else:
        res = run("--app", exp["app"], "--page", folder / "index.html")
    assert res.returncode == 1, res.stdout + res.stderr
    hits = [ln for ln in res.stdout.splitlines() if ln.startswith(exp["line"] + " fail")]
    assert hits, res.stdout
    assert any(exp["part"] in ln and exp["value"] in ln for ln in hits), res.stdout
    if "limit" in exp:
        assert any(exp["limit"] in ln for ln in hits), res.stdout
    f = feel(res.stdout)
    assert f.startswith("Feel: fail"), f
    assert exp["line"] in f, f


def test_every_check_is_found_by_its_line_and_has_a_standin():
    res = run("--list")
    assert res.returncode == 0, res.stdout + res.stderr
    rows = [ln.split() for ln in res.stdout.splitlines() if ln.strip()]
    found = {r[0]: r for r in rows}
    assert found["I2"][1:3] == ["transition_all", "scan"]
    assert found["H1"][1:3] == ["hit_area", "probe"]
    for r in rows:
        assert (STANDINS / r[1] / "expect.json").is_file(), r


def test_scan_of_clean_page_gives_no_finding_and_a_passing_line():
    res = run("--app", "phone", "--project", CLEAN)
    assert res.returncode == 0, res.stdout + res.stderr
    assert not [ln for ln in res.stdout.splitlines() if FINDING.match(ln)], res.stdout
    assert feel(res.stdout) == "Feel: pass | fail 0 | near 0 | not measured 0"
    assert "no project file" in res.stdout


@pytest.mark.browser
def test_clean_page_scan_and_probe_gives_no_finding():
    res = run("--app", "phone", "--project", CLEAN, "--page", CLEAN / "index.html")
    assert res.returncode == 0, res.stdout + res.stderr
    assert not [ln for ln in res.stdout.splitlines() if FINDING.match(ln)], res.stdout
    assert feel(res.stdout) == "Feel: pass | fail 0 | near 0 | not measured 0"
    assert "I2 pass" in res.stdout and "H1 pass" in res.stdout


def test_no_kind_of_app_is_refused():
    res = run("--project", CLEAN)
    assert res.returncode == 2
    assert "no kind of app" in (res.stdout + res.stderr)
    assert "Feel:" not in res.stdout


def test_nothing_to_check_is_refused():
    res = run("--app", "phone")
    assert res.returncode == 2
    assert "--project" in res.stderr and "--page" in res.stderr


@pytest.mark.browser
def test_empty_page_is_a_failed_load_not_a_clean_page():
    res = run("--app", "phone", "--page", EMPTY / "index.html")
    assert res.returncode == 1, res.stdout + res.stderr
    assert "failed load" in res.stdout
    assert "H1 not measured" in res.stdout
    f = feel(res.stdout)
    assert not f.startswith("Feel: pass") and "not measured 1" in f, f


@pytest.mark.browser
def test_missing_page_is_a_failed_load(tmp_path):
    res = run("--app", "phone", "--page", tmp_path / "nothing-here.html")
    assert res.returncode == 1, res.stdout + res.stderr
    assert "failed load" in res.stdout
    assert "H1 not measured" in res.stdout


def test_scan_runs_with_no_browser():
    res = run("--app", "phone", "--project", STANDINS / "transition_all", no_browser=True)
    assert res.returncode == 1, res.stdout + res.stderr
    assert "I2 fail" in res.stdout and "style.css:4" in res.stdout


def test_probe_with_no_browser_is_not_measured_and_the_scan_still_runs():
    folder = STANDINS / "transition_all"
    res = run("--app", "phone", "--project", folder, "--page", folder / "index.html",
              no_browser=True)
    assert res.returncode == 1, res.stdout + res.stderr
    assert "I2 fail" in res.stdout and "style.css:4" in res.stdout
    nm = [ln for ln in res.stdout.splitlines() if ln.startswith("H1 not measured")]
    assert nm and "playwright" in nm[0].lower(), res.stdout
    assert "not measured 1" in feel(res.stdout)


def test_other_kind_of_app_says_what_was_skipped():
    res = run("--app", "watch", "--project", STANDINS / "transition_all")
    assert res.returncode == 1, res.stdout + res.stderr
    assert "I2 fail" in res.stdout  # I2 fits All
    assert "skipped" in res.stdout and "Phone" in res.stdout and "Desk" in res.stdout


@pytest.mark.browser
def test_other_kind_of_app_has_no_hit_area_limit():
    res = run("--app", "watch", "--page", CLEAN / "index.html")
    assert res.returncode == 1, res.stdout + res.stderr
    nm = [ln for ln in res.stdout.splitlines() if ln.startswith("H1 not measured")]
    assert nm and "watch" in nm[0], res.stdout


@pytest.mark.browser
def test_hit_area_limit_is_24_on_a_desktop_tool():
    res = run("--app", "desk", "--page", STANDINS / "hit_area" / "index.html")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "H1 pass" in res.stdout


@pytest.mark.browser
def test_a_value_just_under_the_limit_is_near_not_fail(tmp_path):
    page = tmp_path / "index.html"
    page.write_text(
        "<!doctype html><html><head><meta name='viewport' content='width=device-width'>"
        "<style>#ok{width:43px;height:43px;padding:0;box-sizing:border-box}</style></head>"
        "<body><p>A made-up page.</p><button id='ok'>Go</button></body></html>",
        encoding="utf-8",
    )
    res = run("--app", "phone", "--page", page)
    assert res.returncode == 0, res.stdout + res.stderr
    assert any(ln.startswith("H1 near") and "button#ok" in ln and "43" in ln
               for ln in res.stdout.splitlines()), res.stdout
    assert feel(res.stdout) == "Feel: near | fail 0 | near 1 | not measured 0"


def test_json_finding_shape():
    res = run("--app", "phone", "--project", STANDINS / "transition_all", "--json")
    assert res.returncode == 1, res.stdout + res.stderr
    data = json.loads(res.stdout)
    assert data["project_file"] is None
    assert data["feel"].startswith("Feel: fail")
    (f,) = [f for f in data["findings"] if f["line"] == "I2"]
    assert f["result"] == "fail"
    assert f["part"] == {"file": "style.css", "line": 4}
    assert f["value"] == "transition: all 200ms ease"
    assert f["limit"]


def test_a_file_too_big_to_search_is_not_measured_never_a_pass(tmp_path):
    big = tmp_path / "huge.css"
    big.write_text(".a { color: red; }\n" * 600_000, encoding="utf-8")  # over 10 MB
    (tmp_path / "small.css").write_text(".b { transition: opacity 1s; }\n", encoding="utf-8")
    res = run("--app", "phone", "--project", tmp_path)
    assert res.returncode == 1, res.stdout + res.stderr
    nm = [ln for ln in res.stdout.splitlines() if ln.startswith("I2 not measured")]
    assert nm and "huge.css" in nm[0] and "too big" in nm[0], res.stdout
    assert feel(res.stdout).startswith("Feel: not measured")


def test_tailwind_class_in_markup_is_found_and_a_style_sheet_rule_is_not(tmp_path):
    (tmp_path / "index.html").write_text(
        "<!doctype html>\n<p>A made-up page.</p>\n<button class=\"px-4 transition-all\">Go</button>\n",
        encoding="utf-8")
    (tmp_path / "tw.css").write_text(".transition-all { transition-property: opacity; }\n",
                                     encoding="utf-8")
    res = run("--app", "phone", "--project", tmp_path)
    hits = [ln for ln in res.stdout.splitlines() if ln.startswith("I2 fail")]
    assert len(hits) == 1 and "index.html:3" in hits[0], res.stdout


def test_transition_all_in_every_written_form_and_not_in_comments(tmp_path):
    (tmp_path / "a.css").write_text(
        ".a { transition: opacity 1s,\n   all 1s; }\n"
        ".b { transition: 0.3s ease all; }\n"
        "/* .c { transition: all 1s; } */\n"
        ".d { transition: opacity 1s; }\n",
        encoding="utf-8")
    (tmp_path / "b.js").write_text("const s = {\n  transition: `0.3s all`,\n};\n", encoding="utf-8")
    res = run("--app", "phone", "--project", tmp_path)
    hits = [ln for ln in res.stdout.splitlines() if ln.startswith("I2 fail")]
    places = sorted(ln.split(": ")[1] for ln in hits)
    assert places == ["a.css:1", "a.css:3", "b.js:2"], res.stdout


@pytest.mark.browser
def test_a_redirecting_page_spoils_no_other_page(tmp_path):
    (tmp_path / "target.html").write_text("<p>A made-up target.</p>", encoding="utf-8")
    redir = tmp_path / "redir.html"
    redir.write_text("<meta http-equiv='refresh' content='0;url=target.html'><p>hi</p>",
                     encoding="utf-8")
    bad = STANDINS / "hit_area" / "index.html"
    res = run("--app", "phone", "--page", redir, "--page", bad)
    assert any(ln.startswith("H1 fail") and "button#close" in ln
               for ln in res.stdout.splitlines()), res.stdout
    assert "browser failed" not in res.stdout
