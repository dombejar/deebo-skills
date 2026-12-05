"""The probe from a project's own click tests (ticket 195).

A stand-in click test in another test tool (Node's test runner with
Playwright for JavaScript, in tests/clicktest/) signs in to a made-up shop,
then runs the same probe file, ui-ux/probe.py, on the page it reached. The
probe saves a result file. check.py --result reads it and gives the verdict a
probe run on the same page gives. A result file from an older probe is
refused.
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
UIUX = HERE.parent
CHECK = UIUX / "check.py"
PROBE = UIUX / "probe.py"
SHOP = HERE / "clicktest"
LINES = ["H1", "H2", "L3", "N1", "G2"]   # a probe fail, a probe warn, passes, and a scan-only line
sys.path.insert(0, str(UIUX))

import probe  # noqa: E402

NODE = shutil.which("node")


def run(*args, cmd=CHECK):
    return subprocess.run([sys.executable, "-I", str(cmd), *map(str, args)], capture_output=True, text=True, timeout=300)


def verdict(out: str) -> list[str]:
    """What a run says about the lines: each finding, the lines row and the Feel row."""
    return [ln for ln in out.splitlines() if not ln.startswith(("ui-ux check:", "probe:", "skipped:"))]


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def shop():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(SHOP)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/index.html"
    srv.shutdown()
    srv.server_close()


def click_test(shop_url: str, out: Path, lines=LINES):
    env = dict(os.environ, UIUX_PAGE=shop_url, UIUX_PROBE=str(PROBE), UIUX_OUT=str(out),
               UIUX_PYTHON=sys.executable, UIUX_LINES=" ".join(lines))
    return subprocess.run([NODE, "--test", str(SHOP / "shop.test.cjs")], capture_output=True, text=True,
                          timeout=600, env=env)


@pytest.fixture(scope="module")
def saved(shop, tmp_path_factory):
    """The click test's result file, and the storage it signed in with."""
    if not NODE:
        pytest.skip("no node: the stand-in click test runs in Node")
    if subprocess.run([NODE, "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("no Playwright for Node: the stand-in click test needs it")
    out = tmp_path_factory.mktemp("click") / "ui-ux-result.json"
    res = click_test(shop, out)
    assert res.returncode == 0, res.stdout + res.stderr
    return out


# --- The click test loads the probe and saves a result file -------------------

@pytest.mark.browser
def test_a_click_test_in_another_tool_loads_the_probe_and_saves_a_result_file(saved, shop):
    data = json.loads(saved.read_text(encoding="utf-8"))
    assert data["probe"] == {"format": probe.RESULT_FORMAT, "version": probe.probe_version()}
    assert data["app"] == "phone" and data["pages"] == [shop]
    assert data["lines"] == ["H1", "H2", "L3", "N1"]   # G2 is a scan line: the probe does not hold it
    assert data["state"] is True


@pytest.mark.browser
def test_the_check_reads_the_file_and_names_the_same_lines_as_a_probe_run_on_the_page(saved, shop, tmp_path):
    from_file = run("--result", saved)
    # The same page, opened by the probe straight, in the same signed-in state.
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"cookies": [], "origins": [
        {"origin": shop.rsplit("/", 1)[0], "localStorage": [{"name": "shop-user", "value": "sam"}]}]}), encoding="utf-8")
    direct = run("--app", "phone", "--page", shop, "--state", state, *[a for x in LINES[:4] for a in ("--line", x)])
    assert from_file.returncode == direct.returncode == 1, from_file.stdout + from_file.stderr
    assert verdict(from_file.stdout) == verdict(direct.stdout), (from_file.stdout, direct.stdout)
    assert any(ln.startswith("H1 fail:") and "button#leave" in ln for ln in from_file.stdout.splitlines()), from_file.stdout
    assert f"probe: result file {saved.name}" in from_file.stdout


@pytest.mark.browser
def test_the_probe_saw_the_page_the_click_test_reached(saved, shop):
    """Signed out, the shop has no small buttons: the H1 fail comes from the click test's state."""
    out = run("--app", "phone", "--page", shop, "--line", "H1")
    assert out.returncode == 0 and "H1 pass" in out.stdout, out.stdout
    assert "H1 fail" in run("--result", saved).stdout


@pytest.mark.browser
def test_the_project_file_and_house_rule_apply_when_the_file_is_read(saved, tmp_path):
    pf = tmp_path / "ui-ux.json"
    pf.write_text(json.dumps({"lines": {"H1": {"to": "warn", "reason": "A made-up reason to test the move."}}}),
                  encoding="utf-8")
    res = run("--result", saved, "--project-file", pf)
    rows = res.stdout.splitlines()
    assert "changed H1 to warn" in res.stdout and "lines: H1 warn," in res.stdout, res.stdout + res.stderr
    assert any(ln.startswith("H1 warn:") for ln in rows) and not any(ln.startswith("H1 fail") for ln in rows)
    assert res.returncode == 1   # L3 still fails: the file moves only H1


@pytest.mark.browser
def test_a_result_file_and_a_scan_run_together(saved, tmp_path):
    (tmp_path / "index.html").write_text('<img src="hero.jpg">\n', encoding="utf-8")
    res = run("--result", saved, "--project", tmp_path, "--line", "G2", "--line", "H1")
    assert "G2 fail" in res.stdout or "G2 warn" in res.stdout, res.stdout
    assert "H1 fail" in res.stdout and "scan yes | probe yes" in res.stdout, res.stdout


# --- What is refused -----------------------------------------------------------

def _file(tmp_path, **change) -> Path:
    data = {"probe": {"format": probe.RESULT_FORMAT, "version": probe.probe_version()}, "app": "phone",
            "pages": ["http://127.0.0.1:1/index.html"], "state": False, "lines": ["H1"], "unready": [],
            "findings": [{"line": "H1", "result": "fail", "part": {"page": "http://127.0.0.1:1/index.html",
                                                                   "element": 'button#x "x"'},
                          "value": "30 x 30 px", "limit": "44 x 44 px", "note": ""}],
            "failed_loads": [], "made": "2026-12-05T00:00:00Z",
            "project": {"safe_to_tap": [], "design_file": None, "jobs": []}}
    data.update(change)
    f = tmp_path / "result.json"
    f.write_text(json.dumps(data), encoding="utf-8")
    return f


def test_a_well_made_result_file_is_read_with_no_browser(tmp_path):
    res = run("--result", _file(tmp_path))
    assert res.returncode == 1 and 'H1 fail: button#x "x" on http://127.0.0.1:1/index.html: 30 x 30 px' in res.stdout, \
        res.stdout + res.stderr


def test_a_result_file_from_an_older_probe_is_refused_and_says_so(tmp_path):
    res = run("--result", _file(tmp_path, probe={"format": probe.RESULT_FORMAT, "version": "0123456789ab"}))
    assert res.returncode == 2 and not res.stdout, res.stdout
    assert "refused:" in res.stderr and "older probe" in res.stderr and "0123456789ab" in res.stderr, res.stderr
    assert probe.probe_version() in res.stderr and "Run the click test again" in res.stderr, res.stderr


def test_a_result_file_in_an_older_format_is_refused_and_says_so(tmp_path):
    f = _file(tmp_path)
    data = json.loads(f.read_text(encoding="utf-8"))
    del data["probe"]   # files from before the probe wrote its name
    f.write_text(json.dumps(data), encoding="utf-8")
    res = run("--result", f)
    assert res.returncode == 2 and "older probe" in res.stderr, res.stderr


@pytest.mark.parametrize("args,why", [
    (["--app", "desk"], "measured at phone size"),
    (["--line", "L3"], "did not probe line L3"),
    (["--page", "x.html"], "--result or --page"),
])
def test_a_result_file_with_the_wrong_ask_is_refused(tmp_path, args, why):
    res = run("--result", _file(tmp_path), *args)
    assert res.returncode == 2 and why in res.stderr, res.stderr


def test_a_broken_or_missing_result_file_is_refused(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert "not a result file" in run("--result", bad).stderr
    assert "no result file" in run("--result", tmp_path / "missing.json").stderr


def test_save_needs_a_page(tmp_path):
    res = run("--app", "phone", "--project", tmp_path, "--save", tmp_path / "r.json")
    assert res.returncode == 2 and "--save needs --page" in res.stderr, res.stderr


def test_the_probe_version_follows_the_probe_and_its_checks():
    v = probe.probe_version()
    assert len(v) == 12 and v == probe.probe_version()
    names = {p.name for p in probe.probe_files()}
    assert {"probe.py", "probelib.py", "probe_kit.py", "lines.jsonl", "h1.py"} <= names


def test_a_state_file_must_be_there_and_needs_a_page(tmp_path):
    res = run("--app", "phone", "--page", "x.html", "--state", tmp_path / "missing.json")
    assert res.returncode == 2 and "no storage file at" in res.stderr, res.stderr
    (tmp_path / "s.json").write_text('{"cookies": [], "origins": []}', encoding="utf-8")
    res = run("--app", "phone", "--project", tmp_path, "--state", tmp_path / "s.json")
    assert res.returncode == 2 and "--state needs --page" in res.stderr, res.stderr


def test_a_result_format_that_is_not_a_number_is_refused(tmp_path):
    res = run("--result", _file(tmp_path, probe={"format": "1", "version": probe.probe_version()}))
    assert res.returncode == 2 and "older probe" in res.stderr, res.stderr


@pytest.mark.parametrize("gone", ["app", "lines", "pages", "project"])
def test_a_result_file_with_a_part_missing_is_refused(tmp_path, gone):
    f = _file(tmp_path)
    data = json.loads(f.read_text(encoding="utf-8"))
    del data[gone]
    f.write_text(json.dumps(data), encoding="utf-8")
    res = run("--result", f)
    assert res.returncode == 2 and "not a result file" in res.stderr and "Traceback" not in res.stderr, res.stderr


def _project_file(tmp_path, data) -> Path:
    pf = tmp_path / "ui-ux.json"
    pf.write_text(json.dumps(data), encoding="utf-8")
    return pf


def test_a_project_file_the_probe_reads_while_measuring_must_match(tmp_path):
    """safe_to_tap and the design file's scales are read while the probe measures, so the reader cannot add them."""
    res = run("--result", _file(tmp_path), "--project-file", _project_file(tmp_path, {"safe_to_tap": ["button#d"]}))
    assert res.returncode == 2 and "The probe reads them while it measures" in res.stderr, res.stderr
    assert "--project-file" in res.stderr


def test_a_project_file_that_only_moves_lines_is_read_with_the_result(tmp_path):
    pf = _project_file(tmp_path, {"lines": {"H1": {"to": "warn", "reason": "A made-up reason to test the move."}}})
    res = run("--result", _file(tmp_path), "--project-file", pf)
    assert res.returncode == 0 and "H1 warn:" in res.stdout, res.stdout + res.stderr


def test_a_project_file_with_another_app_is_refused(tmp_path):
    res = run("--result", _file(tmp_path), "--project-file", _project_file(tmp_path, {"app": "desk"}))
    assert res.returncode == 2 and "measured at phone size" in res.stderr and "desk" in res.stderr, res.stderr
    pf = _project_file(tmp_path, {"app": "desk"})
    assert run("--result", _file(tmp_path), "--project-file", pf, "--app", "phone").returncode == 1


def test_save_to_a_missing_folder_and_a_broken_state_are_refused(tmp_path):
    res = run("--app", "phone", "--page", "x.html", "--save", tmp_path / "no" / "r.json")
    assert res.returncode == 2 and "no folder" in res.stderr, res.stderr
    bad = tmp_path / "s.json"
    bad.write_text("garbage", encoding="utf-8")
    res = run("--app", "phone", "--page", "x.html", "--state", bad)
    assert res.returncode == 2 and "not a storage file" in res.stderr, res.stderr


def test_the_probe_version_changes_with_any_file_the_checks_import(tmp_path, monkeypatch):
    copy = tmp_path / "ui-ux"
    shutil.copytree(UIUX, copy, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    monkeypatch.setattr(probe, "HERE", copy)
    before = probe.probe_version()
    (copy / "layoutlib.py").write_text((copy / "layoutlib.py").read_text(encoding="utf-8") + "\n# changed\n",
                                       encoding="utf-8")
    assert probe.probe_version() != before


@pytest.mark.browser
def test_a_check_that_does_not_load_stays_not_measured_in_the_result_file(tmp_path, shop):
    """A check with a scan and a probe half that does not load is saved as not measured, never read as a pass."""
    checks = tmp_path / "checks"
    shutil.copytree(UIUX / "checks", checks, ignore=shutil.ignore_patterns("__pycache__"))
    (checks / "g6.py").write_text((checks / "g6.py").read_text(encoding="utf-8") + "\ndef broken(:\n",
                                  encoding="utf-8")
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "index.html").write_text("<p>Made-up page</p>\n", encoding="utf-8")
    out = tmp_path / "r.json"
    made = run("--checks-dir", checks, "--app", "phone", "--project", proj, "--page", shop, "--line", "G6",
               "--save", out)
    assert "G6 not measured" in made.stdout, made.stdout + made.stderr
    for extra in ([], ["--project", proj]):
        res = run("--checks-dir", checks, "--result", out, "--line", "G6", *extra)
        assert "lines: G6 not measured" in res.stdout, res.stdout + res.stderr
        assert sum(ln.startswith("G6 not measured") for ln in res.stdout.splitlines()) == 1, res.stdout


def test_the_house_rule_of_a_probe_check_applies_when_the_file_is_read(tmp_path):
    """A probe line whose check sets HOUSE = WARN turns its saved fail to warn, as a direct run does."""
    checks = tmp_path / "checks"
    shutil.copytree(UIUX / "checks", checks, ignore=shutil.ignore_patterns("__pycache__"))
    (checks / "h1.py").write_text((checks / "h1.py").read_text(encoding="utf-8") + "\nHOUSE = 'warn'\n",
                                  encoding="utf-8")
    f = _file(tmp_path, probe={"format": probe.RESULT_FORMAT, "version": probe.probe_version(checks)})
    res = run("--checks-dir", checks, "--result", f)
    assert res.returncode == 0 and "H1 warn:" in res.stdout and "lines: H1 warn" in res.stdout, \
        res.stdout + res.stderr


@pytest.mark.parametrize("change", [{"pages": [1]}, {"failed_loads": None}, {"lines": [7]},
                                    {"findings": [{"line": "H1", "result": "fail", "part": "x", "value": "",
                                                   "limit": "", "note": ""}]}])
def test_a_result_file_with_a_part_of_the_wrong_kind_is_refused(tmp_path, change):
    res = run("--result", _file(tmp_path, **change))
    assert res.returncode == 2 and "not a result file" in res.stderr and "Traceback" not in res.stderr, res.stderr


def test_the_jobs_the_probe_replays_must_match(tmp_path):
    """Line A14 replays the project's jobs while the probe measures, so the reader cannot add them."""
    (tmp_path / "buy.json").write_text(json.dumps({"steps": [{"do": "click", "role": "button", "name": "Add"}]}),
                                       encoding="utf-8")
    pf = _project_file(tmp_path, {"jobs": [{"name": "Buy socks", "steps": "buy.json", "taps": 1}]})
    res = run("--result", _file(tmp_path), "--project-file", pf)
    assert res.returncode == 2 and "The probe reads them while it measures" in res.stderr, res.stderr
    import hashlib
    steps = hashlib.sha256(json.dumps([{"do": "click", "role": "button", "name": "Add"}], sort_keys=True)
                           .encode()).hexdigest()[:12]
    same = {"safe_to_tap": [], "design_file": None, "jobs": [{"name": "Buy socks", "taps": 1, "steps": steps}]}
    res = run("--result", _file(tmp_path, project=same), "--project-file", pf)
    assert res.returncode == 1 and "H1 fail:" in res.stdout, res.stdout + res.stderr


def _finding(**change) -> dict:
    f = {"line": "H1", "result": "fail", "part": {"page": "http://127.0.0.1:1/index.html", "element": 'button#x "x"'},
         "value": "30 x 30 px", "limit": "44 x 44 px", "note": ""}
    f.update(change)
    return f


@pytest.mark.parametrize("change,why", [
    ({"result": "ok"}, "'ok'"),
    ({"result": "warn"}, "'warn'"),
    ({"line": 7}, "line"),
    ({"limit": None}, "limit"),
])
def test_a_finding_a_check_could_not_give_is_refused(tmp_path, change, why):
    """The house rule and the project file decide fail or warn, never the file."""
    res = run("--result", _file(tmp_path, findings=[_finding(**change)]))
    assert res.returncode == 2 and "not a result file" in res.stderr and why in res.stderr, res.stderr
    assert "Traceback" not in res.stderr


def test_an_unknown_line_in_a_result_file_is_refused_and_named(tmp_path):
    res = run("--result", _file(tmp_path, lines=["H1", "ZZ9"]))
    assert res.returncode == 2 and "ZZ9" in res.stderr, res.stderr
    res = run("--result", _file(tmp_path, findings=[_finding(line="ZZ9")]))
    assert res.returncode == 2 and "ZZ9" in res.stderr, res.stderr
    res = run("--result", _file(tmp_path, findings=[_finding(line="H2")]))   # a known line the file did not probe
    assert res.returncode == 2 and "H2" in res.stderr, res.stderr


def test_save_to_a_folder_is_refused(tmp_path):
    res = run("--app", "phone", "--page", "x.html", "--save", tmp_path)
    assert res.returncode == 2 and "is a folder" in res.stderr and "Traceback" not in res.stderr, res.stderr


def test_typed_values_in_a_job_are_kept_as_a_hash(tmp_path):
    """A job's fill steps can carry made-up logins: the result file keeps a hash of the steps, never the words."""
    (tmp_path / "in.json").write_text(json.dumps({"steps": [
        {"do": "fill", "label": "Password", "value": "made-up-secret-42"},
        {"do": "click", "role": "button", "name": "Sign in"}]}), encoding="utf-8")
    pf = _project_file(tmp_path, {"jobs": [{"name": "Sign in", "steps": "in.json", "taps": 1}]})
    page = tmp_path / "index.html"
    page.write_text("<p>Made-up page</p>\n", encoding="utf-8")
    code = (f"import sys; sys.path.insert(0, {str(UIUX)!r}); import project, probe, uiux_core; "
            f"uiux_core.use_project(project.read(__import__('pathlib').Path({str(pf)!r}), uiux_core.load_lines())); "
            "import json; print(json.dumps(probe.project_inputs()))")
    got = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
    assert got.returncode == 0, got.stderr
    assert "made-up-secret-42" not in got.stdout
    inputs = json.loads(got.stdout)
    assert inputs["jobs"][0]["name"] == "Sign in" and len(inputs["jobs"][0]["steps"]) == 12
