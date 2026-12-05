"""The project file (ui-ux.json at a project's root): what the check command
prints when a project names its kind of app, its design file and the lines it
changes. Made-up projects only, written to tmp_path.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
UIUX = HERE.parent
CHECK = UIUX / "check.py"
CHECKS = UIUX / "checks"
I2_BAD = HERE / "standins" / "i2" / "bad"


def run(*args):
    cmd = [sys.executable, "-I", str(CHECK), *map(str, args)]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180)


def project(tmp_path, data=None, css=".a { transition: all 1s; }\n", raw=None) -> Path:
    """A made-up project folder with one style sheet and, if given, a ui-ux.json."""
    folder = tmp_path / "project"
    folder.mkdir(exist_ok=True)
    (folder / "style.css").write_text(css, encoding="utf-8")
    if raw is not None:
        (folder / "ui-ux.json").write_text(raw, encoding="utf-8")
    elif data is not None:
        (folder / "ui-ux.json").write_text(json.dumps(data), encoding="utf-8")
    return folder


def feel(out: str) -> list[str]:
    rows = [ln for ln in out.splitlines() if ln.startswith("Feel:")]
    assert len(rows) == 1, out
    return rows[0][len("Feel: "):].split(" | ")


def checks_with(tmp_path, files: dict[str, str]) -> Path:
    folder = tmp_path / "checks"
    folder.mkdir()
    (folder / "i2.py").write_text((CHECKS / "i2.py").read_text(encoding="utf-8"), encoding="utf-8")
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder


# A made-up check for line J1 that reads the "space" scale through the helper.
J1 = (
    "import re\n"
    "from uiux_core import FAIL, Finding, scale\n"
    "FILES = ('.css',)\n"
    "def scan_file(path, text):\n"
    "    steps = scale('space')\n"
    "    for n, row in enumerate(text.splitlines(), 1):\n"
    "        for v in re.findall(r'(?:gap|padding): (\\d+)px', row):\n"
    "            if int(v) not in steps:\n"
    "                yield Finding('J1', FAIL, {'file': path, 'line': n}, v + ' px', 'on the space scale')\n"
)


# --- With no project file ------------------------------------------------------

def test_no_project_file_uses_house_lines_and_says_so(tmp_path):
    folder = project(tmp_path)
    res = run("--app", "phone", "--line", "I2", "--project", folder)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "no project file" in res.stdout.splitlines()[0]
    assert feel(res.stdout)[-1] == "no project file"
    assert "I2 warn" in res.stdout


def test_no_kind_of_app_anywhere_is_refused(tmp_path):
    folder = project(tmp_path, {"lines": {}})
    res = run("--line", "I2", "--project", folder)
    assert res.returncode == 2
    assert "no kind of app" in res.stderr


# --- The kind of app ------------------------------------------------------------

def test_kind_of_app_comes_from_the_project_file(tmp_path):
    folder = project(tmp_path, {"app": "desk"})
    res = run("--line", "I2", "--project", folder)
    assert res.returncode == 0, res.stdout + res.stderr
    first = res.stdout.splitlines()[0]
    assert "app desk" in first and "from ui-ux.json" in first, first


def test_app_on_the_command_line_wins_over_the_file(tmp_path):
    folder = project(tmp_path, {"app": "desk"})
    res = run("--app", "phone", "--line", "I2", "--project", folder)
    first = res.stdout.splitlines()[0]
    assert "app phone" in first and "from --app" in first, first


def test_a_project_file_named_on_the_command_line_is_read(tmp_path):
    folder = project(tmp_path)
    pf = tmp_path / "elsewhere.json"
    pf.write_text(json.dumps({"app": "phone"}), encoding="utf-8")
    res = run("--project-file", pf, "--line", "I2", "--project", folder)
    assert "app phone" in res.stdout.splitlines()[0], res.stdout + res.stderr


# --- Changed lines --------------------------------------------------------------

def test_a_line_moved_to_warn_takes_effect_and_the_summary_names_it(tmp_path):
    folder = project(tmp_path, {
        "app": "phone",
        "lines": {"I2": {"to": "warn", "reason": "A made-up legacy sheet; fixed next quarter."}},
    })
    res = run("--line", "I2", "--project", folder)
    assert res.returncode == 0, res.stdout + res.stderr
    assert any(ln.startswith("I2 warn: style.css:1") for ln in res.stdout.splitlines()), res.stdout
    parts = feel(res.stdout)
    assert parts[0] == "warn"
    assert "warn 1 (I2)" in parts and parts[-1] == "changed I2 to warn", parts


def test_a_line_moved_back_to_fail_stays_a_fail(tmp_path):
    folder = project(tmp_path, {
        "app": "phone",
        "lines": {"I2": {"to": "fail", "reason": "Made up: the house keeps this a fail."}},
    })
    res = run("--line", "I2", "--project", folder)
    assert res.returncode == 1
    assert feel(res.stdout)[-1] == "changed I2 to fail"


def test_a_project_file_with_no_changes_says_changed_none(tmp_path):
    folder = project(tmp_path, {"app": "phone"})
    res = run("--line", "I2", "--project", folder)
    assert feel(res.stdout)[-1] == "changed none"


def test_a_changed_line_with_no_reason_is_refused(tmp_path):
    for entry in ({"to": "warn"}, {"to": "warn", "reason": "   "}):
        folder = project(tmp_path, {"app": "phone", "lines": {"I2": entry}})
        res = run("--line", "I2", "--project", folder)
        assert res.returncode == 2, res.stdout
        assert "I2" in res.stderr and "reason" in res.stderr, res.stderr


def test_a_line_the_list_does_not_have_is_refused_and_named(tmp_path):
    folder = project(tmp_path, {"app": "phone", "lines": {"Z9": {"to": "warn", "reason": "made up"}}})
    res = run("--line", "I2", "--project", folder)
    assert res.returncode == 2
    assert "Z9" in res.stderr and "not in the list" in res.stderr, res.stderr


def test_a_change_other_than_warn_or_fail_is_refused(tmp_path):
    folder = project(tmp_path, {"app": "phone", "lines": {"I2": {"to": "off", "reason": "made up"}}})
    res = run("--line", "I2", "--project", folder)
    assert res.returncode == 2
    assert "I2" in res.stderr and "warn or fail" in res.stderr, res.stderr


def test_an_unknown_field_or_broken_file_is_refused(tmp_path):
    folder = project(tmp_path, {"app": "phone", "colour": "red"})
    res = run("--line", "I2", "--project", folder)
    assert res.returncode == 2 and "colour" in res.stderr, res.stderr
    folder = project(tmp_path, raw="{ not json")
    res = run("--line", "I2", "--project", folder)
    assert res.returncode == 2 and "ui-ux.json" in res.stderr, res.stderr


# --- The design file and its scales ---------------------------------------------

def test_with_no_design_file_a_line_that_needs_a_scale_is_not_measured(tmp_path):
    checks = checks_with(tmp_path, {"j1.py": J1})
    folder = project(tmp_path, {"app": "phone"}, css=".a { gap: 10px; }\n")
    res = run("--checks-dir", checks, "--line", "J1", "--project", folder)
    assert res.returncode == 1, res.stdout + res.stderr
    rows = [ln for ln in res.stdout.splitlines() if ln.startswith("J1 not measured")]
    assert rows and "not measured: no scale" in rows[0] and "space" in rows[0], res.stdout


def test_a_design_file_gives_the_scale_a_check_reads(tmp_path):
    checks = checks_with(tmp_path, {"j1.py": J1})
    folder = project(tmp_path, {"app": "phone", "design_file": "design/tokens.json"},
                     css=".a { gap: 8px; }\n.b { padding: 10px; }\n")
    (folder / "design").mkdir()
    (folder / "design" / "tokens.json").write_text(
        json.dumps({"scales": {"space": [4, 8, 12, 16, 24, 32]}}), encoding="utf-8")
    res = run("--checks-dir", checks, "--line", "J1", "--project", folder)
    rows = [ln for ln in res.stdout.splitlines() if ln.startswith("J1 fail")]
    assert len(rows) == 1 and "style.css:2" in rows[0] and "10 px" in rows[0], res.stdout


def test_a_design_file_without_the_scale_asked_is_no_scale(tmp_path):
    checks = checks_with(tmp_path, {"j1.py": J1})
    folder = project(tmp_path, {"app": "phone", "design_file": "tokens.json"}, css=".a { gap: 8px; }\n")
    (folder / "tokens.json").write_text(json.dumps({"scales": {"text": [12, 16]}}), encoding="utf-8")
    res = run("--checks-dir", checks, "--line", "J1", "--project", folder)
    rows = [ln for ln in res.stdout.splitlines() if ln.startswith("J1 not measured")]
    assert rows and "no scale" in rows[0] and "space" in rows[0], res.stdout


def test_a_missing_or_bad_design_file_is_refused(tmp_path):
    folder = project(tmp_path, {"app": "phone", "design_file": "nowhere.json"})
    res = run("--line", "I2", "--project", folder)
    assert res.returncode == 2 and "nowhere.json" in res.stderr, res.stderr
    folder = project(tmp_path, {"app": "phone", "design_file": "tokens.json"})
    (folder / "tokens.json").write_text(json.dumps({"scales": {"space": ["big"]}}), encoding="utf-8")
    res = run("--line", "I2", "--project", folder)
    assert res.returncode == 2 and "space" in res.stderr, res.stderr


# --- Icons, pictures, questions, and the JSON record ----------------------------

def test_the_project_record_is_in_the_json(tmp_path):
    folder = project(tmp_path, {
        "app": "phone",
        "design_file": "tokens.json",
        "icon_family": "Made-up Icons",
        "pictures": ["refs/home.png"],
        "questions": "review/questions.md",
        "lines": {"I2": {"to": "warn", "reason": "made up"}},
    })
    (folder / "tokens.json").write_text(json.dumps({"scales": {"space": [4, 8]}}), encoding="utf-8")
    (folder / "refs").mkdir()
    (folder / "refs" / "home.png").write_bytes(b"made up")
    (folder / "review").mkdir()
    (folder / "review" / "questions.md").write_text("- A made-up question?\n", encoding="utf-8")
    res = run("--line", "I2", "--project", folder, "--json")
    assert res.returncode == 0, res.stdout + res.stderr
    data = json.loads(res.stdout)
    pf = data["project_file"]
    assert pf["path"].endswith("ui-ux.json")
    assert pf["app"] == "phone" and pf["icon_family"] == "Made-up Icons"
    assert pf["design_file"].endswith("tokens.json") and pf["scales"] == {"space": [4, 8]}
    assert pf["pictures"][0].endswith("home.png") and pf["questions"].endswith("questions.md")
    assert pf["changed"] == {"I2": {"to": "warn", "reason": "made up"}}
    assert data["lines"]["I2"]["result"] == "warn"


def test_a_missing_picture_or_question_list_is_refused(tmp_path):
    folder = project(tmp_path, {"app": "phone", "pictures": ["refs/gone.png"]})
    res = run("--line", "I2", "--project", folder)
    assert res.returncode == 2 and "gone.png" in res.stderr, res.stderr
    folder = project(tmp_path, {"app": "phone", "questions": "gone.md"})
    res = run("--line", "I2", "--project", folder)
    assert res.returncode == 2 and "gone.md" in res.stderr, res.stderr


def test_a_check_that_catches_errors_still_reports_no_scale(tmp_path):
    checks = checks_with(tmp_path, {"j1.py": (
        "from uiux_core import scale\n"
        "FILES = ('.css',)\n"
        "def scan_file(path, text):\n"
        "    try:\n"
        "        scale('space')\n"
        "    except Exception:\n"
        "        return []\n"
        "    return []\n"
    )})
    folder = project(tmp_path, {"app": "phone"})
    res = run("--checks-dir", checks, "--line", "J1", "--project", folder)
    assert res.returncode == 1, res.stdout + res.stderr
    assert any(ln.startswith("J1 not measured: no scale") for ln in res.stdout.splitlines()), res.stdout


def test_a_scale_step_that_is_not_a_finite_number_is_refused(tmp_path):
    for raw in ('{"scales": {"space": [NaN, 4]}}', '{"scales": {"space": [Infinity]}}'):
        folder = project(tmp_path, {"app": "phone", "design_file": "d.json"})
        (folder / "d.json").write_text(raw, encoding="utf-8")
        res = run("--line", "I2", "--project", folder)
        assert res.returncode == 2 and "space" in res.stderr, res.stdout + res.stderr


# --- Jobs, for line A14 ------------------------------------------------------------

def test_a_project_file_from_before_jobs_still_loads(tmp_path):
    folder = project(tmp_path, {"app": "phone", "icon_family": "Made-up Icons",
                                "lines": {"I2": {"to": "warn", "reason": "made up"}}})
    res = run("--line", "I2", "--project", folder, "--json")
    assert res.returncode == 0, res.stdout + res.stderr
    assert json.loads(res.stdout)["project_file"]["jobs"] == []


def test_jobs_are_read_with_their_steps_and_the_spec_count(tmp_path):
    folder = project(tmp_path, {"app": "phone", "jobs": [
        {"name": "Buy socks", "steps": "walk/buy.json", "taps": 4},
        {"name": "Find a shop", "steps": "walk/find.json"},
        {"name": "Say hello", "steps": "walk/hello.json"},
    ]})
    (folder / "walk").mkdir()
    (folder / "walk" / "buy.json").write_text(json.dumps(
        {"steps": [{"do": "click", "role": "button", "name": "Add"}]}), encoding="utf-8")
    (folder / "walk" / "find.json").write_text(json.dumps(
        {"taps": 2, "steps": [{"do": "tap", "role": "link", "name": "Shops"}]}), encoding="utf-8")
    (folder / "walk" / "hello.json").write_text(json.dumps(
        [{"do": "fill", "role": "textbox", "name": "Note", "value": "hi"}]), encoding="utf-8")
    res = run("--line", "I2", "--project", folder, "--json")
    assert res.returncode == 0, res.stdout + res.stderr
    jobs = json.loads(res.stdout)["project_file"]["jobs"]
    assert [(j["name"], j["taps"]) for j in jobs] == [("Buy socks", 4), ("Find a shop", 2), ("Say hello", None)]
    assert jobs[0]["steps"].endswith("buy.json")


@pytest.mark.parametrize("job, steps, said", [
    ({"name": "Buy", "steps": "walk/none.json"}, None, "does not exist"),
    ({"name": "Buy", "steps": "walk/s.json", "taps": 0}, [{"do": "click", "text": "Add"}], "whole number"),
    ({"name": "Buy", "steps": "walk/s.json"}, [{"do": "fly"}], "step 1 must do"),
    ({"name": "Buy", "steps": "walk/s.json", "time": 3}, [{"do": "click", "text": "Add"}], "unknown field time"),
    ({"steps": "walk/s.json"}, [{"do": "click", "text": "Add"}], "has no name"),
])
def test_a_job_that_cannot_be_used_is_refused(tmp_path, job, steps, said):
    folder = project(tmp_path, {"app": "phone", "jobs": [job]})
    if steps is not None:
        (folder / "walk").mkdir()
        (folder / "walk" / "s.json").write_text(json.dumps({"steps": steps}), encoding="utf-8")
    res = run("--line", "I2", "--project", folder)
    assert res.returncode == 2 and said in res.stderr, res.stderr
