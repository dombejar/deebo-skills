"""The ui-ux check command (ui-ux/check.py): what it prints, on stand-in pages.

Each check `checks/<name>.py` has a folder `standins/<name>/`. Each `bad*`
folder breaks the line on purpose, and its expect.json says which part and
value the output must name. Each `clean*` folder breaks nothing. The tests
find these folders and the check files on their own: a builder who adds a
check edits no shared file. Tests marked `browser` open Chromium; run the
rest with `python -m pytest -m "not browser"` on a machine with no browser.
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import shutil
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
UIUX = HERE.parent
CHECK = UIUX / "check.py"
CHECKS = UIUX / "checks"
STANDINS = HERE / "standins"
EMPTY = HERE / "empty"
# A printed finding: a line number, then a result that is not a pass.
FINDING = re.compile(r"[A-T][0-9]+ (fail|near|warn|not measured):")
HEADS = ("pass", "near", "warn", "not measured", "fail")
EXTRA_CHECKS_ENV = "UIUX_TEST_CHECKS_DIR"

# Runs check.py with Playwright made impossible to import, as on a machine
# with no browser.
NO_BROWSER = (
    "import runpy, sys; sys.modules['playwright'] = None; "
    "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
)


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def start_server(root: Path):
    """A standard-library web server for `root`, on a free port. Pages served
    over http let a probe check hold a request with page.route()."""
    srv = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(_Quiet, directory=str(root)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


@pytest.fixture(scope="session")
def site():
    """The URL of a file under ui-ux/tests: stand-in folders are found and served on their own."""
    srv, base = start_server(HERE)
    yield lambda path: f"{base}/{Path(path).relative_to(HERE).as_posix()}"
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def serve(tmp_path):
    """The URL of a file under this test's tmp_path."""
    srv, base = start_server(tmp_path)
    yield lambda name: f"{base}/{name}"
    srv.shutdown()
    srv.server_close()


def run(*args, no_browser=False):
    # The meta test below points every run at a copy of checks/ with more checks in it.
    if "--checks-dir" not in args and os.environ.get(EXTRA_CHECKS_ENV):
        args = ("--checks-dir", os.environ[EXTRA_CHECKS_ENV], *args)
    if no_browser:
        cmd = [sys.executable, "-I", "-c", NO_BROWSER, str(CHECK), *map(str, args)]
    else:
        cmd = [sys.executable, "-I", str(CHECK), *map(str, args)]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180)


def feel(out: str) -> dict:
    """The one Feel: line, split on ' | ', with its head and counts checked to agree."""
    rows = [ln for ln in out.splitlines() if ln.startswith("Feel:")]
    assert len(rows) == 1, out
    parts = rows[0][len("Feel: "):].split(" | ")
    assert len(parts) == 8, rows[0]
    head, scan, probe, fail, near, nm, warn, project = parts
    assert head in HEADS and scan in ("scan yes", "scan no") and probe in ("probe yes", "probe no"), rows[0]
    n_fail = int(re.fullmatch(r"fail (\d+)( \(.+\))?", fail).group(1))
    n_near = int(re.fullmatch(r"near (\d+)", near).group(1))
    n_nm = int(re.fullmatch(r"not measured (\d+)", nm).group(1))
    n_warn = int(re.fullmatch(r"warn (\d+)( \(.+\))?", warn).group(1))
    assert project == "no project file" or project.startswith("changed "), rows[0]
    worst = ("fail" if n_fail else "not measured" if n_nm else "warn" if n_warn
             else "near" if n_near else "pass")
    assert head == worst, rows[0]
    return {"line": rows[0], "head": head, "scan": scan == "scan yes", "probe": probe == "probe yes",
            "fail": n_fail, "near": n_near, "nm": n_nm, "failed": fail, "warned": warn}


def findings(out: str, prefix: str) -> list[str]:
    return [ln for ln in out.splitlines() if ln.startswith(prefix)]


def built_checks() -> dict[str, dict]:
    """From `check.py --list`: each check file, the line it holds, its parts and fit."""
    res = run("--list")
    assert res.returncode == 0, res.stdout + res.stderr
    out = {}
    for row in res.stdout.splitlines():
        line, name, parts, fits = row.split()[:4]
        out[name] = {"line": line, "parts": parts.split("+"), "fits": fits}
    return out


BUILT = built_checks()


def apps_for(fits: str) -> list[str]:
    return ["phone", "desk"] if fits == "All" else [fits.lower()]


def bad_cases():
    for exp_file in sorted(STANDINS.glob("*/bad*/expect.json")):
        folder = exp_file.parent
        exp = json.loads(exp_file.read_text(encoding="utf-8"))
        marks = [pytest.mark.browser] if exp["kind"] == "probe" else []
        yield pytest.param(folder, exp, id=f"{folder.parent.name}/{folder.name}", marks=marks)


def clean_cases():
    for folder in sorted(p for p in STANDINS.glob("*/clean*") if p.is_dir()):
        name = folder.parent.name
        info = BUILT.get(name, {"parts": [], "fits": "All"})
        for part in info["parts"]:
            if part not in ("scan", "probe"):  # "broken" or "none": nothing to run
                continue
            # A line with both parts runs its probe only on its clean-page folders.
            if part == "probe" and "scan" in info["parts"] and not folder.name.startswith("clean-page"):
                continue
            for app in apps_for(info["fits"]):
                marks = [pytest.mark.browser] if part == "probe" else []
                yield pytest.param(folder, part, app, id=f"{name}/{folder.name}/{part}/{app}", marks=marks)


def page_project_file(folder: Path, part: str) -> tuple:
    """A page stand-in that holds a project file (to name a design file and its scales) is run with it.
    A scan finds the project file in its folder on its own."""
    pf = folder / "ui-ux.json"
    return ("--project-file", pf) if part == "probe" and pf.is_file() else ()


@pytest.mark.parametrize("folder,exp", list(bad_cases()))
def test_bad_standin_names_its_line_part_and_value(folder, exp, site):
    line = folder.parent.name.upper()
    result = exp.get("result", "fail")  # "warn" for a line whose check sets HOUSE = WARN
    where = ("--project", folder) if exp["kind"] == "scan" else ("--page", site(folder / "index.html"))
    res = run("--app", exp["app"], "--line", line, *where, *page_project_file(folder, exp["kind"]))
    assert res.returncode == (1 if result == "fail" else 0), res.stdout + res.stderr
    hits = findings(res.stdout, f"{line} {result}")
    assert any(exp["part"] in ln and exp["value"] in ln for ln in hits), res.stdout
    if "limit" in exp:
        assert any(exp["limit"] in ln for ln in hits), res.stdout
    f = feel(res.stdout)
    assert f["head"] == result and line in f["failed" if result == "fail" else "warned"], f["line"]


@pytest.mark.parametrize("folder,part,app", list(clean_cases()))
def test_clean_standin_gives_no_finding_and_a_passing_line(folder, part, app, site):
    line = folder.parent.name.upper()
    where = ("--project", folder) if part == "scan" else ("--page", site(folder / "index.html"))
    res = run("--app", app, "--line", line, *where, *page_project_file(folder, part))
    assert res.returncode == 0, res.stdout + res.stderr
    assert not [ln for ln in res.stdout.splitlines() if FINDING.match(ln)], res.stdout
    assert f"{line} pass" in res.stdout
    assert feel(res.stdout)["head"] == "pass"


def test_every_check_file_has_a_bad_and_a_clean_standin():
    assert {"i2", "h1"} <= set(BUILT)
    for name in BUILT:
        assert list((STANDINS / name).glob("bad*/expect.json")), name
        assert [p for p in (STANDINS / name).glob("clean*") if p.is_dir()], name


def test_list_names_each_check_by_its_line():
    assert BUILT["i2"] == {"line": "I2", "parts": ["scan"], "fits": "All"}
    assert BUILT["h1"] == {"line": "H1", "parts": ["probe"], "fits": "All"}


def test_every_scan_or_probe_line_names_its_check_by_its_number():
    recs = [json.loads(r) for r in (UIUX / "lines.jsonl").read_text(encoding="utf-8").splitlines() if r]
    held = [r for r in recs if {"Scan", "Probe"} & set(r["kinds"])]
    # 172 less 7 that ticket 201 moved: T4 and T5 to Report check; E3, L18, M1, M5 and M13 to Eye.
    assert len(held) == 165
    assert all(r.get("check") == r["id"].lower() for r in held)
    assert not [r for r in recs if "check" in r and r not in held]


# --- What the command refuses -------------------------------------------------

def test_no_kind_of_app_is_refused():
    res = run("--project", STANDINS / "i2" / "clean")
    assert res.returncode == 2
    assert "no kind of app" in res.stderr
    assert "Feel:" not in res.stdout


def test_nothing_to_check_is_refused():
    res = run("--app", "phone")
    assert res.returncode == 2
    assert "--project" in res.stderr and "--page" in res.stderr


# --- The Feel line ------------------------------------------------------------

def test_feel_line_says_which_parts_ran():
    res = run("--app", "phone", "--line", "I2", "--project", STANDINS / "i2" / "clean")
    assert res.returncode == 0, res.stdout + res.stderr
    f = feel(res.stdout)
    assert f["line"] == "Feel: pass | scan yes | probe no | fail 0 | near 0 | not measured 0 | warn 0 | no project file"
    assert "no project file" in res.stdout.splitlines()[0]


@pytest.mark.browser
def test_feel_line_after_scan_and_probe(site):
    res = run("--app", "phone", "--line", "I2", "--line", "H1", "--project", STANDINS / "i2" / "clean",
              "--page", site(STANDINS / "h1" / "clean" / "index.html"))
    assert res.returncode == 0, res.stdout + res.stderr
    assert feel(res.stdout)["line"] == "Feel: pass | scan yes | probe yes | fail 0 | near 0 | not measured 0 | warn 0 | no project file"
    assert "I2 pass" in res.stdout and "H1 pass" in res.stdout


# --- Nothing measured is never a pass -----------------------------------------

def test_empty_project_folder_is_not_measured(tmp_path):
    res = run("--app", "phone", "--line", "I2", "--project", tmp_path)
    assert res.returncode == 1, res.stdout + res.stderr
    nm = findings(res.stdout, "I2 not measured")
    assert nm and "no files to scan" in nm[0], res.stdout
    f = feel(res.stdout)
    assert f["head"] == "not measured" and f["nm"] >= 1


def test_project_with_no_file_a_scan_reads_is_not_measured(tmp_path):
    (tmp_path / "notes.txt").write_text("transition: all 1s\n", encoding="utf-8")
    res = run("--app", "phone", "--line", "I2", "--project", tmp_path)
    assert res.returncode == 1, res.stdout + res.stderr
    assert "no files to scan" in res.stdout
    assert feel(res.stdout)["head"] == "not measured"


def test_a_file_too_big_to_search_is_not_measured_never_a_pass(tmp_path):
    (tmp_path / "huge.css").write_text(".a { color: red; }\n" * 600_000, encoding="utf-8")  # over 10 MB
    (tmp_path / "small.css").write_text(".b { transition: opacity 1s; }\n", encoding="utf-8")
    res = run("--app", "phone", "--line", "I2", "--project", tmp_path)
    assert res.returncode == 1, res.stdout + res.stderr
    nm = findings(res.stdout, "I2 not measured")
    assert nm and "huge.css" in nm[0] and "too big" in nm[0], res.stdout
    assert feel(res.stdout)["head"] == "not measured"


@pytest.mark.browser
def test_empty_page_is_a_failed_load_not_a_clean_page(site):
    res = run("--app", "phone", "--line", "H1", "--page", site(EMPTY / "index.html"))
    assert res.returncode == 1, res.stdout + res.stderr
    assert "failed load" in res.stdout
    assert findings(res.stdout, "H1 not measured"), res.stdout
    f = feel(res.stdout)
    assert f["head"] == "not measured" and f["nm"] >= 1


@pytest.mark.browser
def test_missing_page_is_a_failed_load(tmp_path, site):
    res = run("--app", "phone", "--line", "H1", "--page", tmp_path / "nothing-here.html")
    assert res.returncode == 1, res.stdout + res.stderr
    assert "failed load" in res.stdout
    res = run("--app", "phone", "--line", "H1", "--page", site(EMPTY) + "/nothing-here.html")
    assert res.returncode == 1, res.stdout + res.stderr
    assert "failed load" in res.stdout and "HTTP 404" in res.stdout
    f = feel(res.stdout)
    assert f["head"] == "not measured" and f["nm"] >= 1


@pytest.mark.browser
def test_a_redirecting_page_spoils_no_other_page(tmp_path, site, serve):
    (tmp_path / "target.html").write_text("<p>A made-up target.</p>", encoding="utf-8")
    redir = tmp_path / "redir.html"
    redir.write_text("<meta http-equiv='refresh' content='0;url=target.html'><p>hi</p>",
                     encoding="utf-8")
    res = run("--app", "phone", "--line", "H1", "--page", serve("redir.html"),
              "--page", site(STANDINS / "h1" / "bad" / "index.html"))
    assert any("button#close" in ln for ln in findings(res.stdout, "H1 fail")), res.stdout
    assert "browser failed" not in res.stdout


# --- No browser ---------------------------------------------------------------

def test_scan_runs_with_no_browser():
    res = run("--app", "phone", "--line", "I2", "--project", STANDINS / "i2" / "bad", no_browser=True)
    assert res.returncode == 0, res.stdout + res.stderr
    assert any("style.css:4" in ln for ln in findings(res.stdout, "I2 warn")), res.stdout


def test_probe_with_no_browser_is_not_measured_and_the_scan_still_runs():
    folder = STANDINS / "i2" / "bad"
    res = run("--app", "phone", "--line", "I2", "--line", "H1", "--project", folder, "--page", folder / "index.html",
              no_browser=True)
    assert res.returncode == 1, res.stdout + res.stderr
    assert any("style.css:4" in ln for ln in findings(res.stdout, "I2 warn")), res.stdout
    nm = findings(res.stdout, "H1 not measured")
    assert nm and "playwright" in nm[0].lower(), res.stdout
    f = feel(res.stdout)
    assert f["nm"] == 1 and f["scan"] and f["probe"]


# --- Other kinds of app -------------------------------------------------------

def test_other_kind_of_app_is_named_in_the_first_line():
    res = run("--app", "phon", "--line", "I2", "--project", STANDINS / "i2" / "bad")
    assert res.returncode == 0, res.stdout + res.stderr
    first = res.stdout.splitlines()[0]
    assert '"phon"' in first and "only the lines that fit All" in first, first
    assert findings(res.stdout, "I2 warn")  # I2 fits All


@pytest.mark.browser
def test_other_kind_of_app_has_no_hit_area_limit(site):
    res = run("--app", "watch", "--line", "H1", "--page", site(STANDINS / "h1" / "clean" / "index.html"))
    assert res.returncode == 1, res.stdout + res.stderr
    nm = findings(res.stdout, "H1 not measured")
    assert nm and "watch" in nm[0], res.stdout


@pytest.mark.browser
def test_hit_area_limit_is_24_on_a_desktop_tool(site):
    res = run("--app", "desk", "--line", "H1", "--page", site(STANDINS / "h1" / "bad" / "index.html"))
    assert res.returncode == 0, res.stdout + res.stderr
    assert "H1 pass" in res.stdout


@pytest.mark.browser
def test_a_value_just_under_the_limit_is_near_not_fail(tmp_path, serve):
    page = tmp_path / "index.html"
    page.write_text(
        "<!doctype html><html><head><meta name='viewport' content='width=device-width'>"
        "<style>#ok{width:43px;height:43px;padding:0;box-sizing:border-box}</style></head>"
        "<body><p>A made-up page.</p><button id='ok'>Go</button></body></html>",
        encoding="utf-8",
    )
    res = run("--app", "phone", "--line", "H1", "--page", serve("index.html"))
    assert res.returncode == 0, res.stdout + res.stderr
    assert any("button#ok" in ln and "43" in ln for ln in findings(res.stdout, "H1 near")), res.stdout
    assert feel(res.stdout)["line"] == "Feel: near | scan no | probe yes | fail 0 | near 1 | not measured 0 | warn 0 | no project file"


# --- I2 written forms ---------------------------------------------------------

def test_transition_all_in_every_written_form_and_not_in_comments(tmp_path):
    (tmp_path / "a.css").write_text(
        ".a { transition: opacity 1s,\n   all 1s; }\n"
        ".b { transition: 0.3s ease all; }\n"
        "/* .c { transition: all 1s; } */\n"
        ".d { transition: opacity 1s; }\n",
        encoding="utf-8")
    (tmp_path / "b.js").write_text("const s = {\n  transition: `0.3s all`,\n};\n", encoding="utf-8")
    res = run("--app", "phone", "--line", "I2", "--project", tmp_path)
    places = sorted(ln.split(": ")[1] for ln in findings(res.stdout, "I2 warn"))
    assert places == ["a.css:1", "a.css:3", "b.js:2"], res.stdout


def test_tailwind_class_in_markup_is_found_and_a_style_sheet_rule_is_not(tmp_path):
    (tmp_path / "index.html").write_text(
        "<!doctype html>\n<p>A made-up page.</p>\n<button class=\"px-4 transition-all\">Go</button>\n",
        encoding="utf-8")
    (tmp_path / "tw.css").write_text(".transition-all { transition-property: opacity; }\n",
                                     encoding="utf-8")
    res = run("--app", "phone", "--line", "I2", "--project", tmp_path)
    hits = findings(res.stdout, "I2 warn")
    assert len(hits) == 1 and "index.html:3" in hits[0], res.stdout


def test_json_finding_shape():
    res = run("--app", "phone", "--line", "I2", "--project", STANDINS / "i2" / "bad", "--json")
    assert res.returncode == 0, res.stdout + res.stderr
    data = json.loads(res.stdout)
    assert data["project_file"] is None
    assert data["feel"].startswith("Feel: warn | scan yes | probe no")
    i2 = data["lines"]["I2"]
    assert i2["result"] == "warn"   # I2's text has no number, so the house rule makes it warn
    (f,) = i2["findings"]
    assert f["result"] == "warn"
    assert f["part"] == {"file": "style.css", "line": 4}
    assert f["value"] == "transition: all 200ms ease"
    assert f["limit"]


def test_json_gives_a_passing_line_with_no_findings():
    res = run("--app", "phone", "--line", "I2", "--project", STANDINS / "i2" / "clean", "--json")
    assert res.returncode == 0, res.stdout + res.stderr
    assert json.loads(res.stdout)["lines"] == {"I2": {"result": "pass", "findings": []}}


# --- The shape of a check file, with made-up checks ---------------------------

def made_up_checks(tmp_path, files: dict[str, str], keep=("i2", "h1")) -> Path:
    """A checks folder with the real checks named in `keep` and the made-up files given."""
    folder = tmp_path / "checks"
    folder.mkdir()
    for name in keep:
        (folder / f"{name}.py").write_text((CHECKS / f"{name}.py").read_text(encoding="utf-8"),
                                           encoding="utf-8")
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder


def test_a_broken_check_or_one_with_no_files_is_not_measured_and_the_rest_run(tmp_path):
    checks = made_up_checks(tmp_path, {
        "c12.py": "this is not python(\n",
        "c13.py": "def scan_file(path, text):\n    return []\n",
    })
    res = run("--checks-dir", checks, "--app", "phone", "--project", STANDINS / "i2" / "bad")
    assert res.returncode == 1, res.stdout + res.stderr
    assert any("style.css:4" in ln for ln in findings(res.stdout, "I2 warn")), res.stdout
    c12 = findings(res.stdout, "C12 not measured")
    assert c12 and "does not load" in c12[0], res.stdout
    c13 = findings(res.stdout, "C13 not measured")
    assert c13 and "FILES" in c13[0], res.stdout


def test_a_probe_that_imports_playwright_at_the_top_does_not_break_the_scan(tmp_path):
    checks = made_up_checks(tmp_path, {
        "c17.py": "from playwright.sync_api import Page\n\ndef measure(page, run):\n    return []\n",
    })
    folder = STANDINS / "i2" / "bad"
    res = run("--checks-dir", checks, "--app", "phone", "--project", folder, no_browser=True)
    assert any("style.css:4" in ln for ln in findings(res.stdout, "I2 warn")), res.stdout
    assert "C17" not in res.stdout  # a probe line is not loaded for a scan
    res = run("--checks-dir", checks, "--app", "phone", "--project", folder,
              "--page", folder / "index.html", no_browser=True)
    assert any("style.css:4" in ln for ln in findings(res.stdout, "I2 warn")), res.stdout
    assert findings(res.stdout, "C17 not measured"), res.stdout


def test_a_scan_may_read_every_file_of_the_project_at_once(tmp_path):
    checks = made_up_checks(tmp_path, {
        "k10.py": (
            "from uiux_core import FAIL, Finding\n"
            "def scan_project(files):\n"
            "    names = sorted(path for path, text in files)\n"
            "    yield Finding('K10', FAIL, {'file': names[0]}, f'{len(names)} files: ' + ','.join(names), 'made up')\n"
        ),
    }, keep=())
    project = tmp_path / "project"
    project.mkdir()
    for name in ("a.css", "b.html", "c.txt"):
        (project / name).write_text("made up\n", encoding="utf-8")
    res = run("--checks-dir", checks, "--app", "phone", "--project", project)
    hits = findings(res.stdout, "K10 fail")
    assert hits and "3 files: a.css,b.html,c.txt" in hits[0], res.stdout


def test_a_check_no_line_names_is_left_out_and_said(tmp_path):
    checks = made_up_checks(tmp_path, {"zz_helper.py": "X = 1\n"})
    res = run("--checks-dir", checks, "--app", "phone", "--project", STANDINS / "i2" / "bad")
    assert "zz_helper.py" in res.stdout and "no line" in res.stdout
    assert findings(res.stdout, "I2 warn"), res.stdout


@pytest.mark.browser
def test_one_file_may_hold_a_scan_and_a_probe_and_both_run(tmp_path, site):
    checks = made_up_checks(tmp_path, {
        "i1.py": (
            "from uiux_core import FAIL, Finding\n"
            "FILES = ('.css',)\n"
            "def scan_file(path, text):\n"
            "    yield Finding('I1', FAIL, {'file': path, 'line': 1}, 'scan ran', 'made up')\n"
            "def measure(page, run):\n"
            "    title = page.title()\n"
            "    yield Finding('I1', FAIL, {'page': run.label, 'element': 'title'}, 'probe ran on ' + title, 'made up')\n"
        ),
    }, keep=())
    folder = STANDINS / "i2" / "bad"
    res = run("--checks-dir", checks, "--app", "phone", "--project", folder, "--page", site(folder / "index.html"))
    hits = findings(res.stdout, "I1 fail")
    assert any("scan ran" in ln for ln in hits), res.stdout
    assert any("probe ran on I2 stand-in" in ln for ln in hits), res.stdout


@pytest.mark.browser
def test_each_probe_check_gets_a_fresh_page_of_its_own(tmp_path, site):
    spoil = (
        "def measure(page, run):\n"
        "    page.evaluate(\"() => { window.__spoiled = true; document.body.innerHTML = ''; }\")\n"
        "    page.emulate_media(reduced_motion='reduce')\n"
        "    return []\n"
    )
    look = (
        "from uiux_core import NEAR, Finding\n"
        "def measure(page, run):\n"
        "    state = page.evaluate(\"() => [!!window.__spoiled, document.body.innerText.length > 0, "
        "matchMedia('(prefers-reduced-motion: reduce)').matches]\")\n"
        "    page.reload()\n"
        "    page.wait_for_selector('h1')\n"
        "    yield Finding('C15', NEAR, {'page': run.label, 'element': 'body'}, 'state ' + repr(state), 'made up')\n"
    )
    checks = made_up_checks(tmp_path, {"b9.py": spoil, "c15.py": look}, keep=())
    page = site(STANDINS / "h1" / "clean" / "index.html")
    res = run("--checks-dir", checks, "--app", "phone", "--page", page)
    hits = findings(res.stdout, "C15 near")
    assert hits and "state [False, True, False]" in hits[0], res.stdout


def test_a_check_with_a_dataclass_loads(tmp_path):
    checks = made_up_checks(tmp_path, {
        "c12.py": (
            "from __future__ import annotations\n"
            "from dataclasses import dataclass\n"
            "from uiux_core import FAIL, Finding\n"
            "FILES = ('.css',)\n"
            "@dataclass\n"
            "class Rule:\n"
            "    name: str\n"
            "def scan_file(path, text):\n"
            "    yield Finding('C12', FAIL, {'file': path, 'line': 1}, Rule('made up').name, 'made up')\n"
        ),
    }, keep=())
    res = run("--checks-dir", checks, "--app", "phone", "--project", STANDINS / "i2" / "bad")
    assert any("made up" in ln for ln in findings(res.stdout, "C12 fail")), res.stdout + res.stderr


def test_a_bad_finding_makes_its_line_not_measured_and_the_rest_run(tmp_path):
    scan = "FILES = ('.css',)\ndef scan_file(path, text):\n    yield {}\n"
    checks = made_up_checks(tmp_path, {
        "c12.py": "from uiux_core import Finding\n" + scan.format(
            "Finding('C12', 'warn', {'file': path, 'line': 1}, 'v', 'l')"),
        "c13.py": scan.format("'not a finding'"),
        "c16.py": "from uiux_core import FAIL, Finding\n" + scan.format(
            "Finding('I2', FAIL, {'file': path, 'line': 1}, 'v', 'l')"),
        "c19.py": "from uiux_core import FAIL, Finding\n" + scan.format(
            "Finding('C19', FAIL, {'file': path, 'line': {1}}, {3}, None)"),
    })
    res = run("--checks-dir", checks, "--app", "phone", "--project", STANDINS / "i2" / "bad")
    assert res.returncode == 1, res.stdout + res.stderr
    assert any("style.css:4" in ln for ln in findings(res.stdout, "I2 warn")), res.stdout
    for line, why in (("C12", "warn"), ("C13", "not a Finding"), ("C16", "I2"), ("C19", "part")):
        nm = findings(res.stdout, f"{line} not measured")
        assert nm and why in nm[0], res.stdout
    f = feel(res.stdout)
    assert f["fail"] == 0 and f["warned"] == "warn 1 (I2)" and f["nm"] == 4
    res = run("--checks-dir", checks, "--app", "phone", "--project", STANDINS / "i2" / "bad", "--json")
    data = json.loads(res.stdout)
    assert data["lines"]["C19"]["result"] == "not measured"


def test_a_scan_that_breaks_keeps_the_faults_it_gave(tmp_path):
    checks = made_up_checks(tmp_path, {
        "c12.py": (
            "from uiux_core import FAIL, Finding\n"
            "FILES = ('.css',)\n"
            "def scan_file(path, text):\n"
            "    yield Finding('C12', FAIL, {'file': path, 'line': 1}, 'found first', 'made up')\n"
            "    raise ValueError('made-up break')\n"
        ),
    }, keep=())
    res = run("--checks-dir", checks, "--app", "phone", "--project", STANDINS / "i2" / "bad")
    assert any("found first" in ln for ln in findings(res.stdout, "C12 fail")), res.stdout
    nm = findings(res.stdout, "C12 not measured")
    assert nm and "made-up break" in nm[0], res.stdout
    assert "lines: C12 fail" in res.stdout


@pytest.mark.browser
def test_a_probe_that_breaks_keeps_the_faults_it_gave(tmp_path, site):
    checks = made_up_checks(tmp_path, {
        "c15.py": (
            "from uiux_core import FAIL, Finding\n"
            "def measure(page, run):\n"
            "    yield Finding('C15', FAIL, {'page': run.label, 'element': 'body'}, 'found first', 'made up')\n"
            "    raise ValueError('made-up break')\n"
        ),
    }, keep=())
    res = run("--checks-dir", checks, "--app", "phone", "--page", site(STANDINS / "h1" / "clean" / "index.html"))
    assert any("found first" in ln for ln in findings(res.stdout, "C15 fail")), res.stdout
    nm = findings(res.stdout, "C15 not measured")
    assert nm and "made-up break" in nm[0], res.stdout
    assert "lines: C15 fail" in res.stdout


@pytest.mark.browser
def test_a_probe_can_hold_a_request_on_a_served_page(tmp_path, serve):
    (tmp_path / "data.txt").write_text("real", encoding="utf-8")
    (tmp_path / "index.html").write_text(
        "<!doctype html><p id='out'>waiting</p>"
        "<script>fetch('data.txt').then(r => r.text()).then(t => {"
        "document.getElementById('out').textContent = t; });</script>",
        encoding="utf-8")
    checks = made_up_checks(tmp_path, {
        "c15.py": (
            "from uiux_core import NEAR, Finding\n"
            "def measure(page, run):\n"
            "    page.route('**/data.txt', lambda route: route.fulfill(body='held'))\n"
            "    page.reload()\n"
            "    page.wait_for_function(\"document.getElementById('out').textContent !== 'waiting'\")\n"
            "    text = page.text_content('#out')\n"
            "    yield Finding('C15', NEAR, {'page': run.label, 'element': 'p#out'}, text, 'made up')\n"
        ),
    }, keep=())
    res = run("--checks-dir", checks, "--app", "phone", "--page", serve("index.html"))
    hits = findings(res.stdout, "C15 near")
    assert hits and hits[0].endswith(": held (limit: made up)"), res.stdout


def test_a_check_that_calls_exit_does_not_stop_the_run(tmp_path):
    checks = made_up_checks(tmp_path, {
        "c13.py": "import sys\nFILES = ('.css',)\ndef scan_file(path, text):\n    sys.exit(3)\n    yield\n",
    })
    res = run("--checks-dir", checks, "--app", "phone", "--project", STANDINS / "i2" / "bad")
    assert any("style.css:4" in ln for ln in findings(res.stdout, "I2 warn")), res.stdout + res.stderr
    nm = findings(res.stdout, "C13 not measured")
    assert nm and "SystemExit" in nm[0], res.stdout
    assert "Feel:" in res.stdout


def made_up_line(kind: str) -> tuple[str, bool]:
    """(a line of this one kind, Scan or Probe, for a made-up check; whether a real check is replaced).
    The first line with no check file yet, while there is one. Once every line has a check (ticket 201),
    the last line of the kind that no test in this file names: its own stand-in cases are left out then."""
    rows = [json.loads(raw) for raw in (UIUX / "lines.jsonl").read_text(encoding="utf-8").splitlines() if raw.strip()]
    mine = [r for r in rows if r["kinds"] == [kind]]
    for rec in mine:
        if not (CHECKS / f"{rec['check']}.py").exists():
            return rec["id"], False
    src = Path(__file__).read_text(encoding="utf-8")
    for rec in reversed(mine):
        name = rec["check"]
        if not re.search(rf"\b{rec['id']}\b|[\"'/]{name}[\"'/]", src):
            return rec["id"], True
    raise AssertionError(f"no {kind} line is free for a made-up check")


@pytest.mark.browser
def test_other_checks_change_nothing_in_these_tests(tmp_path):
    """A later builder's checks must not break these tests. Copy checks/, add a
    made-up scan and a made-up probe that fail on everything, and run this file again."""
    extra = tmp_path / "checks"
    shutil.copytree(CHECKS, extra, ignore=shutil.ignore_patterns("__pycache__"))
    # The made-up lines are ones no check is built for yet, or, once every line has one, lines no test here names.
    (scan, scan_real), (probe, probe_real) = made_up_line("Scan"), made_up_line("Probe")
    (extra / f"{scan.lower()}.py").write_text(
        "from uiux_core import FAIL, Finding\n"
        "FILES = ('.css', '.html', '.js', '.txt')\n"
        "def scan_file(path, text):\n"
        f"    yield Finding('{scan}', FAIL, {{'file': path, 'line': 1}}, 'made up', 'made up')\n",
        encoding="utf-8")
    (extra / f"{probe.lower()}.py").write_text(
        "from uiux_core import FAIL, Finding\n"
        "def measure(page, run):\n"
        f"    yield Finding('{probe}', FAIL, {{'page': run.label, 'element': 'body'}}, 'made up', 'made up')\n",
        encoding="utf-8")
    env = {**os.environ, EXTRA_CHECKS_ENV: str(extra)}
    # The stand-in rule is left out: the made-up checks have no stand-ins on purpose.
    skip = "not test_other_checks_change_nothing and not test_every_check_file_has_a_bad_and_a_clean_standin"
    args = [sys.executable, "-m", "pytest", str(Path(__file__)), "-q", "-p", "no:cacheprovider", "-k", skip]
    # A real check a made-up one replaced: its own stand-ins expect the real check, so their cases are left out.
    replaced = [lid.lower() for lid, real in ((scan, scan_real), (probe, probe_real)) if real]
    if replaced:
        got = subprocess.run(args + ["--collect-only"], capture_output=True, text=True, timeout=300, env=env,
                             cwd=str(UIUX.parent))
        ids = [ln.strip() for ln in got.stdout.splitlines() if any(f"[{n}/" in ln for n in replaced)]
        assert ids, got.stdout[-2000:]
        args += [a for i in ids for a in ("--deselect", i)]
    res = subprocess.run(args, capture_output=True, text=True, timeout=1200, env=env,
                         cwd=str(UIUX.parent))   # the file ran 594 s at ea27965
    assert res.returncode == 0, res.stdout[-3000:] + res.stderr[-2000:]
