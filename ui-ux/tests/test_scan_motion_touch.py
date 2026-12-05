"""The code search for the motion, touch and "nothing jumps" lines: the Scan
lines of groups G, H and I, and the house rule that says which fail and which warn.

The stand-in tests in test_check.py run each check on its bad and clean folders.
These tests hold what is true of the whole group.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
UIUX = HERE.parent
CHECK = UIUX / "check.py"
STANDINS = HERE / "standins"
sys.path.insert(0, str(UIUX))

from scanlib import house_result  # noqa: E402
from uiux_core import load_lines  # noqa: E402

LINES = load_lines()
GROUP = [r for r in LINES.values() if r["group"] in "GHI" and "Scan" in r["kinds"]]
PROBED = {"H4", "I1", "I3", "I8", "I10", "G6"}   # probe halves: ticket 190, and G6 from ticket 189
BUILT_BEFORE = {"I2"}  # ticket 180 built I2 and its stand-ins; it now sets HOUSE and warns


def run(*args):
    cmd = [sys.executable, "-I", str(CHECK), *map(str, args)]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180)


def module(name: str):
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"t185_{name}", UIUX / "checks" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_the_group_is_sixteen_scan_lines():
    by = {g: [r["id"] for r in GROUP if r["group"] == g] for g in "GHI"}
    assert {g: len(v) for g, v in by.items()} == {"G": 3, "H": 4, "I": 9}, by


@pytest.mark.parametrize("rec", GROUP, ids=lambda r: r["id"])
def test_the_data_file_names_the_check_and_the_check_is_a_scan(rec):
    name = rec["id"].lower()
    assert rec["check"] == name
    mod = module(name)
    assert hasattr(mod, "scan_file") or hasattr(mod, "scan_project"), name
    if "Probe" not in rec["kinds"]:
        assert not hasattr(mod, "measure"), name
    elif rec["id"] in PROBED:
        assert hasattr(mod, "measure"), "ticket 190 gave this line its probe half"
    assert getattr(mod, "LINE", rec["id"]) == rec["id"]


@pytest.mark.parametrize("rec", [r for r in GROUP if r["id"] not in BUILT_BEFORE], ids=lambda r: r["id"])
def test_each_check_holds_its_line_as_the_house_rule_says(rec):
    sure = set(rec["sure"])
    checked = bool(sure & {"C", "R"}) and not sure & {"E", "H"}
    want = "fail" if checked and re.search(r"\d", rec["text"]) else "warn"
    assert house_result(rec["id"]) == want
    assert module(rec["id"].lower()).HOUSE == want
    for exp in (STANDINS / rec["id"].lower()).glob("bad*/expect.json"):
        assert json.loads(exp.read_text(encoding="utf-8")).get("result", "fail") == want, exp


def test_the_house_rule_on_its_own_words():
    assert [r["id"] for r in GROUP if house_result(r["id"]) == "fail"] == ["H4", "I3", "I5"]
    assert house_result("H4") == "fail"    # R alone: read in full, and 0.97 and 100 to 160 ms
    assert house_result("H1") == "fail"    # R and C, and 44
    assert house_result("H5") == "warn"    # C and E: a part was not checked
    assert house_result("I2") == "warn"    # C, but no number
    assert module("i2").HOUSE == "warn"
    assert house_result("I12") == "warn"   # F: found once, not checked
    assert house_result("F1") == "warn"    # H: a house number
    assert house_result("C3") == "warn"    # R and H: a house line, though R and a number
    assert house_result("C5") == "warn"    # R and H, and 15


def test_an_r_line_with_a_number_fails_and_blocks():
    res = run("--app", "phone", "--line", "H4", "--project", STANDINS / "h4" / "bad")
    assert res.returncode == 1, res.stdout + res.stderr
    assert any(ln.startswith("H4 fail:") for ln in res.stdout.splitlines()), res.stdout


@pytest.mark.parametrize("rec", [r for r in GROUP if r["id"] not in BUILT_BEFORE], ids=lambda r: r["id"])
def test_each_line_has_a_bad_and_a_clean_standin(rec):
    folder = STANDINS / rec["id"].lower()
    assert len(list(folder.glob("bad*/expect.json"))) >= 2, folder
    assert len([p for p in folder.glob("clean*") if p.is_dir()]) >= 2, folder


def test_a_warn_line_warns_shows_its_finding_and_does_not_block():
    res = run("--app", "phone", "--line", "G2", "--project", STANDINS / "g2" / "bad")
    assert res.returncode == 0, res.stdout + res.stderr
    assert any(ln.startswith("G2 warn:") for ln in res.stdout.splitlines()), res.stdout
    assert "Feel: warn |" in res.stdout and "warn 1 (G2)" in res.stdout


def test_a_fail_line_blocks():
    res = run("--app", "phone", "--line", "I5", "--project", STANDINS / "i5" / "bad")
    assert res.returncode == 1, res.stdout + res.stderr
    assert any(ln.startswith("I5 fail:") for ln in res.stdout.splitlines()), res.stdout


def _with_project_file(tmp_path, standin, lines):
    folder = tmp_path / "app"
    shutil.copytree(STANDINS / standin / "bad", folder)
    (folder / "expect.json").unlink()
    (folder / "ui-ux.json").write_text(json.dumps({"lines": lines}), encoding="utf-8")
    return folder


def test_a_project_file_can_make_a_warn_line_fail(tmp_path):
    folder = _with_project_file(tmp_path, "g2", {"G2": {"to": "fail", "reason": "Pictures jump on this shop's slow pages."}})
    res = run("--app", "phone", "--line", "G2", "--project", folder)
    assert res.returncode == 1, res.stdout + res.stderr
    assert any(ln.startswith("G2 fail:") for ln in res.stdout.splitlines()), res.stdout
    assert "changed G2 to fail" in res.stdout


def test_a_project_file_can_make_a_fail_line_warn(tmp_path):
    folder = _with_project_file(tmp_path, "i5", {"I5": {"to": "warn", "reason": "A made-up reason to test the move."}})
    res = run("--app", "phone", "--line", "I5", "--project", folder)
    assert res.returncode == 0, res.stdout + res.stderr
    assert any(ln.startswith("I5 warn:") for ln in res.stdout.splitlines()), res.stdout


def test_every_check_runs_on_every_standin_without_breaking():
    """All sixteen lines over every stand-in folder at once: each gives a
    result, and none breaks or reads nothing."""
    args = []
    for r in GROUP:
        args += ["--line", r["id"]]
    for app in ("phone", "desk"):
        res = run("--app", app, *args, "--project", STANDINS)
        out = res.stdout + res.stderr
        assert "broke" not in out and "not measured" not in out.replace("not measured 0", ""), out[-3000:]
        assert res.stdout.splitlines()[-1].startswith("Feel: fail"), out[-2000:]


@pytest.mark.browser
def test_a_scan_and_probe_line_runs_both_halves():
    folder = STANDINS / "i1" / "clean-page"
    res = run("--app", "phone", "--line", "I1", "--project", folder, "--page", folder / "index.html")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "I1 pass" in res.stdout and "Feel: pass | scan yes | probe yes" in res.stdout, res.stdout
