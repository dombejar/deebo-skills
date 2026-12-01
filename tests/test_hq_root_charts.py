"""HQ_ROOT / CHARTS_HOME / cwd-walk-up resolution for plugin scripts that locate HQ files."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SKILLS = REPO / "skills"
PAGE = SKILLS / "coordinate" / "page.py"
FRICTION = SKILLS / "coordinate" / "friction.py"
DRAFT_CHECK = SKILLS / "draft-chart" / "check.py"
VERIFY = SKILLS / "verify-model" / "verify.py"
ACCOUNTS_CHECK = SKILLS / "claude-accounts" / "check.py"
DRIVER = SKILLS / "walkthrough" / "driver.py"
MACHINES_CHECK = SKILLS / "claude-accounts" / "machines" / "check.py"
FIXTURE_CHART = REPO / "tests" / "fixtures" / "charts" / "ticket.chart.json"
PYTHON = sys.executable

SENTINEL = "DEEBO_HQ_CHECK_SENTINEL = True\n"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def hq_paths():
    return _load("hq_paths", SKILLS / "hq_paths.py")


def ticket_chart_text():
    return FIXTURE_CHART.read_text(encoding="utf-8")


def make_hq(tmp_path, *, with_check=False, with_accounts=True, with_machines=True):
    hq = tmp_path / "hq"
    charts = hq / "charts"
    charts.mkdir(parents=True)
    (charts / "ticket.chart.json").write_text(ticket_chart_text(), encoding="utf-8")
    (charts / "registry.json").write_text('{"charts": []}\n', encoding="utf-8")
    if with_accounts:
        (hq / "accounts").mkdir()
    if with_machines:
        (hq / "machines").mkdir()
        (hq / "machines" / "studio.md").write_text(
            "# studio\n\n## How to reach it\n\n| SSH alias | `studio` |\n",
            encoding="utf-8",
        )
    if with_check:
        # A tiny stub the tests can recognize; not a full checker.
        (charts / "check.py").write_text(SENTINEL + "def iter_charts(root):\n    return []\n", encoding="utf-8")
    return hq


def make_charts_only(tmp_path, *, with_check=False):
    charts = tmp_path / "just-charts"
    charts.mkdir()
    (charts / "ticket.chart.json").write_text(ticket_chart_text(), encoding="utf-8")
    if with_check:
        (charts / "check.py").write_text(SENTINEL + "def iter_charts(root):\n    return []\n", encoding="utf-8")
    return charts


def test_hq_root_set(tmp_path, monkeypatch, hq_paths):
    hq = make_hq(tmp_path, with_check=True)
    monkeypatch.setenv("HQ_ROOT", str(hq))
    monkeypatch.delenv("CHARTS_HOME", raising=False)
    monkeypatch.delenv("TARGET_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)  # not inside the HQ tree
    assert hq_paths.hq_root() == hq.resolve()
    assert hq_paths.charts_dir() == (hq / "charts").resolve()
    assert hq_paths.charts_file("ticket.chart.json") == (hq / "charts" / "ticket.chart.json").resolve()
    check = hq_paths.hq_script("charts", "check.py", vendored=hq_paths.vendored_charts_check())
    assert check == (hq / "charts" / "check.py").resolve()
    data = json.loads(hq_paths.charts_file("ticket.chart.json").read_text(encoding="utf-8"))
    assert data["id"] == "ticket"

    page = _load("page_hq_root", PAGE)
    page.reset_ticket_states()
    assert page.house_chart("ticket") == (hq / "charts" / "ticket.chart.json").resolve()
    assert "to_build" in page.ticket_states()


def test_charts_home_set(tmp_path, monkeypatch, hq_paths):
    charts = make_charts_only(tmp_path, with_check=True)
    monkeypatch.setenv("CHARTS_HOME", str(charts))
    monkeypatch.delenv("HQ_ROOT", raising=False)
    monkeypatch.delenv("TARGET_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)
    assert hq_paths.charts_dir() == charts.resolve()
    assert hq_paths.charts_file("ticket.chart.json").name == "ticket.chart.json"
    check = hq_paths.hq_script("charts", "check.py", vendored=hq_paths.vendored_charts_check())
    assert check == (charts / "check.py").resolve()
    # no HQ_ROOT and cwd is not an HQ tree: hq_root should error, charts_dir should not
    with pytest.raises(hq_paths.HQPathError, match="HQ_ROOT"):
        hq_paths.hq_root()

    page = _load("page_charts_home", PAGE)
    page.reset_ticket_states()
    assert page.house_chart("ticket") == (charts / "ticket.chart.json").resolve()


def test_walk_up_from_inside_tree(tmp_path, monkeypatch, hq_paths):
    hq = make_hq(tmp_path, with_check=True)
    monkeypatch.delenv("CHARTS_HOME", raising=False)
    monkeypatch.delenv("HQ_ROOT", raising=False)
    monkeypatch.delenv("TARGET_ROOT", raising=False)
    inner = hq / "docs" / "notes"
    inner.mkdir(parents=True)
    monkeypatch.chdir(inner)
    assert hq_paths.hq_root() == hq.resolve()
    assert hq_paths.charts_dir() == (hq / "charts").resolve()
    # also from the charts folder itself
    monkeypatch.chdir(hq / "charts")
    assert hq_paths.hq_root() == hq.resolve()

    page = _load("page_walk_up", PAGE)
    page.reset_ticket_states()
    assert page.house_chart("ticket") == (hq / "charts" / "ticket.chart.json").resolve()


@pytest.mark.no_hq_env
def test_error_names_hq_root(tmp_path, monkeypatch, hq_paths):
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.chdir(empty)
    monkeypatch.delenv("CHARTS_HOME", raising=False)
    monkeypatch.delenv("HQ_ROOT", raising=False)
    monkeypatch.delenv("TARGET_ROOT", raising=False)
    with pytest.raises(hq_paths.HQPathError, match="HQ_ROOT"):
        hq_paths.charts_dir()
    with pytest.raises(hq_paths.HQPathError, match="HQ_ROOT"):
        hq_paths.hq_root()

    state = empty / "state.json"
    state.write_text(json.dumps({
        "run": {"title": "T"},
        "tickets": [{"id": "a-1", "title": "First", "state": "to_build"}],
        "log": [{"time": "09:00", "text": "Run started."}],
    }), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("CHARTS_HOME", "HQ_ROOT", "TARGET_ROOT")}
    r = subprocess.run(
        [PYTHON, "-I", str(PAGE), "build", "--state", str(state), "--out", str(empty / "out.html")],
        cwd=empty,
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode != 0
    said = r.stderr + r.stdout
    assert "HQ_ROOT" in said


def test_page_build_with_hq_root(tmp_path, monkeypatch):
    hq = make_hq(tmp_path)
    state = {
        "run": {"title": "T"},
        "tickets": [{"id": "a-1", "title": "First", "state": "to_build"}],
        "log": [{"time": "09:00", "text": "Run started."}],
    }
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    out = tmp_path / "page.html"
    env = {k: v for k, v in os.environ.items() if k not in ("CHARTS_HOME", "TARGET_ROOT")}
    env["HQ_ROOT"] = str(hq)
    r = subprocess.run(
        [PYTHON, "-I", str(PAGE), "build", "--state", str(state_path), "--out", str(out)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    assert out.is_file()
    assert "Tickets" in out.read_text(encoding="utf-8")


def test_chartline_and_friction_find_check_py(tmp_path, monkeypatch, hq_paths):
    hq = make_hq(tmp_path, with_check=True)
    monkeypatch.setenv("HQ_ROOT", str(hq))
    monkeypatch.delenv("CHARTS_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    chartline = _load("chartline_hq", SKILLS / "coordinate" / "chartline.py")
    chartline._MOD = None
    mod = chartline.charts_mod()
    assert getattr(mod, "DEEBO_HQ_CHECK_SENTINEL", False) is True
    assert Path(mod.__file__).resolve() == (hq / "charts" / "check.py").resolve()
    found = chartline.load_charts(hq / "charts")
    assert list(found) == []
    friction = _load("friction_hq", SKILLS / "coordinate" / "friction.py")
    friction._CHARTS = None
    fmod = friction.charts()
    assert getattr(fmod, "DEEBO_HQ_CHECK_SENTINEL", False) is True


def _clean_env(*drop):
    skip = set(drop) | {"CHARTS_HOME", "HQ_ROOT", "TARGET_ROOT"}
    return {k: v for k, v in os.environ.items() if k not in skip}


def test_target_root_alias(tmp_path, monkeypatch, hq_paths):
    hq = make_hq(tmp_path)
    monkeypatch.setenv("TARGET_ROOT", str(hq))
    monkeypatch.delenv("HQ_ROOT", raising=False)
    monkeypatch.delenv("CHARTS_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    assert hq_paths.hq_root() == hq.resolve()
    assert hq_paths.charts_dir() == (hq / "charts").resolve()
    page = _load("page_target_root", PAGE)
    page.reset_ticket_states()
    assert page.house_chart("ticket") == (hq / "charts" / "ticket.chart.json").resolve()


def test_charts_home_beats_hq_root(tmp_path, monkeypatch, hq_paths):
    hq = make_hq(tmp_path)
    other = tmp_path / "other" / "charts"
    other.mkdir(parents=True)
    (other / "ticket.chart.json").write_text(
        ticket_chart_text().replace('"id": "ticket"', '"id": "other_ticket"', 1)
        if '"id": "ticket"' in ticket_chart_text()
        else ticket_chart_text(),
        encoding="utf-8",
    )
    monkeypatch.setenv("HQ_ROOT", str(hq))
    monkeypatch.setenv("CHARTS_HOME", str(other))
    monkeypatch.delenv("TARGET_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)
    assert hq_paths.charts_dir() == other.resolve()
    assert hq_paths.charts_file("ticket.chart.json") == (other / "ticket.chart.json").resolve()
    # CHARTS_HOME does not change hq_root; it only wins for charts files
    assert hq_paths.hq_root() == hq.resolve()
    page = _load("page_charts_wins", PAGE)
    page.reset_ticket_states()
    assert page.house_chart("ticket") == (other / "ticket.chart.json").resolve()


def test_friction_main_registry_from_charts_home(tmp_path):
    """friction.py main() follows charts_dir(), so CHARTS_HOME is enough."""
    alt = tmp_path / "alt-hq"
    charts = alt / "charts"
    charts.mkdir(parents=True)
    (charts / "registry.json").write_text('{"charts": []}\n', encoding="utf-8")
    claude = tmp_path / "emptyclaude"
    claude.mkdir()
    env = _clean_env()
    env["CHARTS_HOME"] = str(charts)
    r = subprocess.run(
        [PYTHON, "-I", str(FRICTION), "--root", str(claude)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    assert "Chart staleness" in r.stdout
    assert "no HQ checkout found" not in (r.stderr + r.stdout)


def test_friction_main_registry_from_hq_root(tmp_path):
    hq = make_hq(tmp_path)
    claude = tmp_path / "emptyclaude"
    claude.mkdir()
    env = _clean_env()
    env["HQ_ROOT"] = str(hq)
    r = subprocess.run(
        [PYTHON, "-I", str(FRICTION), "--root", str(claude)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    assert "Chart staleness" in r.stdout


@pytest.mark.no_hq_env
@pytest.mark.parametrize(
    "script,args,label",
    [
        (DRAFT_CHECK, ["lint"], "check.py:"),
        (DRAFT_CHECK, ["registry"], "check.py:"),
        (VERIFY, [], "verify.py:"),
        (ACCOUNTS_CHECK, ["lint"], "check.py:"),
        (MACHINES_CHECK, ["lint"], "check.py:"),
    ],
)
def test_hq_path_error_is_one_line(tmp_path, script, args, label):
    empty = tmp_path / "empty"
    empty.mkdir()
    env = _clean_env()
    r = subprocess.run(
        [PYTHON, "-I", str(script), *args],
        cwd=empty,
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode != 0
    said = r.stderr
    assert "Traceback" not in said
    assert "HQ_ROOT" in said
    lines = [ln for ln in said.splitlines() if ln.strip()]
    assert len(lines) == 1, said
    assert lines[0].startswith(label)


def test_draft_chart_registry_from_charts_home(tmp_path):
    """check.py registry follows charts_dir(), so CHARTS_HOME is enough."""
    alt = tmp_path / "alt-hq"
    charts = alt / "charts"
    charts.mkdir(parents=True)
    (charts / "registry.json").write_text('{"charts": []}\n', encoding="utf-8")
    env = _clean_env()
    env["CHARTS_HOME"] = str(charts)
    r = subprocess.run(
        [PYTHON, "-I", str(DRAFT_CHECK), "registry"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr + r.stdout
    said = r.stderr + r.stdout
    assert "no HQ checkout found" not in said
    assert "registry" in said.lower()


def test_registry_from_charts_home_not_named_charts(tmp_path):
    """CHARTS_HOME may be any folder; the registry is read from that folder, not a sibling named charts/."""
    home = tmp_path / "mycharts"
    home.mkdir()
    (home / "registry.json").write_text('{"charts": []}\n', encoding="utf-8")
    env = _clean_env()
    env["CHARTS_HOME"] = str(home)
    r = subprocess.run(
        [PYTHON, "-I", str(DRAFT_CHECK), "registry"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    said = r.stderr + r.stdout
    assert r.returncode == 0, said
    assert "no registry at" not in said
    assert "no HQ checkout found" not in said
    claude = tmp_path / "emptyclaude"
    claude.mkdir()
    r2 = subprocess.run(
        [PYTHON, "-I", str(FRICTION), "--root", str(claude)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    said2 = r2.stderr + r2.stdout
    assert r2.returncode == 0, said2
    assert "Chart staleness" in r2.stdout
    assert "registry not read" not in r2.stdout
    assert "no HQ checkout found" not in said2


def test_friction_missing_registry_still_prints_report(tmp_path):
    """A missing registry.json must not abort the weekly report."""
    hq = tmp_path / "hq"
    (hq / "charts").mkdir(parents=True)
    (hq / "accounts").mkdir()
    claude = tmp_path / "emptyclaude"
    claude.mkdir()
    env = _clean_env()
    env["HQ_ROOT"] = str(hq)
    r = subprocess.run(
        [PYTHON, "-I", str(FRICTION), "--root", str(claude)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    said = r.stderr + r.stdout
    assert r.returncode == 0, said
    assert "Friction, by week and project" in r.stdout
    assert "Chart staleness" in r.stdout
    assert "registry not read" in r.stdout
    assert "registry.json is not in" not in said


def test_draft_chart_registry_missing_file(tmp_path):
    """check.py registry uses the resolved path even when the file is missing."""
    alt = tmp_path / "alt-hq"
    charts = alt / "charts"
    charts.mkdir(parents=True)
    env = _clean_env()
    env["CHARTS_HOME"] = str(charts)
    r = subprocess.run(
        [PYTHON, "-I", str(DRAFT_CHECK), "registry"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    said = r.stderr + r.stdout
    assert r.returncode != 0
    assert "Traceback" not in said
    assert "no registry at" in said
    assert "registry.json is not in" not in said


@pytest.mark.no_hq_env
def test_friction_no_hq_still_prints_report(tmp_path):
    """The weekly report must print even when no HQ checkout can be found."""
    claude = tmp_path / "emptyclaude"
    claude.mkdir()
    env = _clean_env()
    r = subprocess.run(
        [PYTHON, "-I", str(FRICTION), "--root", str(claude)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    said = r.stderr + r.stdout
    assert r.returncode == 0, said
    assert "Friction, by week and project" in r.stdout
    assert "registry not read" in r.stdout
    assert "no HQ checkout found" not in said


def test_friction_hq_root_without_charts_still_prints_report(tmp_path):
    """HQ_ROOT pointing at a tree with no charts/ must not abort the report."""
    hq = tmp_path / "not-hq"
    hq.mkdir()
    claude = tmp_path / "emptyclaude"
    claude.mkdir()
    env = _clean_env()
    env["HQ_ROOT"] = str(hq)
    r = subprocess.run(
        [PYTHON, "-I", str(FRICTION), "--root", str(claude)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    said = r.stderr + r.stdout
    assert r.returncode == 0, said
    assert "Friction, by week and project" in r.stdout
    assert "registry not read" in r.stdout
    assert "no charts/ folder" not in said


@pytest.mark.no_hq_env
def test_accounts_live_with_root_does_not_need_hq(tmp_path):
    """check.py live --root must run without an HQ checkout."""
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    (profiles / "demo.md").write_text(
        "# demo\n\n```live-check\nrun: echo hello\nexpect: hello\n```\n",
        encoding="utf-8",
    )
    env = _clean_env()
    r = subprocess.run(
        [PYTHON, "-I", str(ACCOUNTS_CHECK), "live", "--root", str(profiles)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    said = r.stderr + r.stdout
    assert r.returncode == 0, said
    assert "demo: pass" in r.stdout
    assert "no HQ checkout found" not in said


@pytest.mark.no_hq_env
def test_documented_fallbacks_without_hq(tmp_path, monkeypatch):
    """Documented last-resort fallbacks hold when no HQ checkout is found."""
    monkeypatch.chdir(tmp_path)
    vendored = (SKILLS / "draft-chart" / "check.py").resolve()

    page = _load("page_fallback_missing", PAGE)
    page.reset_ticket_states()
    with pytest.raises(ValueError, match="HQ_ROOT"):
        page.house_chart("ticket")

    beside = PAGE.with_name("ticket.chart.json")
    assert not beside.exists()
    beside.write_text(ticket_chart_text(), encoding="utf-8")
    try:
        page = _load("page_fallback_beside", PAGE)
        page.reset_ticket_states()
        assert page.house_chart("ticket") == beside.resolve()
    finally:
        beside.unlink(missing_ok=True)

    chartline = _load("chartline_vendored_fallback", SKILLS / "coordinate" / "chartline.py")
    chartline._MOD = None
    assert Path(chartline.charts_mod().__file__).resolve() == vendored

    friction = _load("friction_vendored_fallback", SKILLS / "coordinate" / "friction.py")
    friction._CHARTS = None
    assert Path(friction.charts().__file__).resolve() == vendored

    driver = _load("driver_vendored_fallback", DRIVER)
    assert Path(driver._charts().__file__).resolve() == vendored

    claude = tmp_path / "emptyclaude"
    claude.mkdir()
    r = subprocess.run(
        [PYTHON, "-I", str(FRICTION), "--root", str(claude)],
        cwd=tmp_path,
        env=_clean_env(),
        capture_output=True,
        text=True,
    )
    said = r.stderr + r.stdout
    assert r.returncode == 0, said
    assert "Friction, by week and project" in r.stdout
    assert "registry not read" in r.stdout
    assert "no HQ checkout found" not in said


@pytest.mark.no_hq_env
def test_verify_read_does_not_need_hq(tmp_path):
    """verify.py read only reads a transcript; a missing HQ must not abort it."""
    transcript = tmp_path / "t.txt"
    transcript.write_text("exit: 0\n---\nTLC finished.\n", encoding="utf-8")
    env = _clean_env()
    r = subprocess.run(
        [PYTHON, "-I", str(VERIFY), "read", str(transcript)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    said = r.stderr + r.stdout
    assert "no HQ checkout found" not in said
    assert "Traceback" not in said
    assert "No transcript" not in said
    # It must actually classify the file, not exit before read_transcript().
    assert "transcript" in said.lower() or "Not a pass" in said
