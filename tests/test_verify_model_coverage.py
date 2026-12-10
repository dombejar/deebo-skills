"""verify-model names the files chart `ticket` covers, and the tree they are in (HQ #233)."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "verify-model" / "SKILL.md"


def ticket_section():
    text = SKILL.read_text(encoding="utf-8")
    return text.split("# Verify the succession model", 1)[0]


def covered(section):
    block = section.split("Covered files, from", 1)[1].split("\n\n", 2)[1]
    return [m.group(1) for m in re.finditer(r"^- `([^`]+)`$", block, re.M)]


def hq_root():
    spec = importlib.util.spec_from_file_location("hq_paths", REPO / "skills" / "hq_paths.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:
        return mod.hq_root(required=False)
    except mod.HQPathError:
        return None


def test_the_list_names_repo_paths_in_the_hq_checkout():
    section = ticket_section()
    assert "relative to the HQ checkout, `$HQ_ROOT`" in section
    assert covered(section) == ["skills/coordinate/page.py", "skills/coordinate/STATE.md"]


def test_the_list_matches_the_chart_in_hq():
    root = hq_root()
    chart = root / "charts" / "ticket.chart.json" if root else None
    if chart is None or not chart.is_file():
        pytest.skip("no HQ checkout with charts/ticket.chart.json: set HQ_ROOT")
    data = json.loads(chart.read_text(encoding="utf-8"))
    section = ticket_section()
    assert covered(section) == data["coverage"]
    assert "`%s`" % data["confirmed"] in section
