"""Tests for vendored checkers in deebo-skills. Run from the repo root: python -m pytest -q"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CHECK = REPO / "skills" / "draft-chart" / "check.py"
VERIFY = REPO / "skills" / "verify-model" / "verify.py"
ACCOUNTS = REPO / "skills" / "claude-accounts" / "check.py"
SCAN = REPO / "skills" / "content-intake" / "scan.py"
PYTHON = sys.executable


def run(args, cwd=None, env=None):
    return subprocess.run(
        [PYTHON, "-I", *args],
        cwd=cwd or REPO,
        env=env,
        capture_output=True,
        text=True,
    )


def test_check_py_help():
    r = run([str(CHECK), "--help"])
    assert r.returncode == 0, r.stderr
    assert "lint" in r.stdout


def test_check_py_lints_stub_chart(tmp_path):
    chart = tmp_path / "lamp.chart.json"
    chart.write_text(
        json.dumps(
            {
                "id": "lamp",
                "initial": "off",
                "stub": "A made-up lamp draft for the self-check.",
                "coverage": [],
                "states": {"off": {"description": "The lamp is off", "type": "final"}},
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    r = run([str(CHECK), "lint", str(chart)])
    assert r.returncode == 0, r.stdout + r.stderr


def test_check_py_rejects_empty_object(tmp_path):
    chart = tmp_path / "bad.chart.json"
    chart.write_text("{}\n", encoding="utf-8")
    r = run([str(CHECK), "lint", str(chart)])
    assert r.returncode != 0


def test_verify_py_help():
    r = run([str(VERIFY), "--help"])
    assert r.returncode == 0, r.stderr
    assert "--home" in r.stdout


def test_accounts_check_help():
    r = run([str(ACCOUNTS), "--help"])
    assert r.returncode == 0, r.stderr


def test_scan_py_clean_file(tmp_path):
    f = tmp_path / "clean.txt"
    f.write_text("hello world\n", encoding="utf-8")
    r = run([str(SCAN), str(f)])
    assert r.returncode == 0, r.stdout + r.stderr
