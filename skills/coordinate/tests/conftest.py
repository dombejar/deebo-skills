"""Legacy coordinate tests need a ticket chart; they inherit CHARTS_HOME unless marked no_hq_env."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

FIXTURE_CHARTS = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "charts"


@pytest.fixture(autouse=True)
def _default_charts_home(request, monkeypatch):
    if request.node.get_closest_marker("no_hq_env"):
        monkeypatch.delenv("CHARTS_HOME", raising=False)
        monkeypatch.delenv("HQ_ROOT", raising=False)
        monkeypatch.delenv("TARGET_ROOT", raising=False)
        return
    if not os.environ.get("CHARTS_HOME") and not os.environ.get("HQ_ROOT") and not os.environ.get("TARGET_ROOT"):
        monkeypatch.setenv("CHARTS_HOME", str(FIXTURE_CHARTS))
