"""The page checks for keys, access and tables: the Probe lines of groups P, Q and S (ticket 193),
with the key, focus and color helpers they share in probelib.py.

The stand-in tests in test_check.py run each check on its bad and clean pages,
and those pages hold the acceptance cases. These tests hold what the helpers
must do, and which line warns or fails by the house rule.
"""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
UIUX = HERE.parent
sys.path.insert(0, str(UIUX))
sys.path.insert(0, str(UIUX / "checks"))
import probelib  # noqa: E402
from scanlib import house_result  # noqa: E402
from uiux_core import FAIL, WARN  # noqa: E402

LINES = {"P7", "P9", "P11", "P13", "Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q8", "Q9", "Q10",
         "S1", "S4", "S5", "S8", "S10"}
STANDINS = HERE / "standins"


def test_every_probe_line_of_p_q_and_s_has_a_probe():
    rows = [json.loads(r) for r in (UIUX / "lines.jsonl").read_text(encoding="utf-8").splitlines() if r.strip()]
    wanted = {r["id"] for r in rows if r["group"] in "PQS" and "Probe" in r["kinds"]}
    assert wanted == LINES
    for line in sorted(wanted):
        mod = importlib.import_module(line.lower())
        assert callable(getattr(mod, "measure", None)), line


@pytest.mark.parametrize("line,result", [
    ("Q1", FAIL), ("Q4", FAIL), ("Q10", FAIL), ("P9", FAIL), ("S8", FAIL),
    ("Q2", WARN), ("Q3", WARN), ("S1", WARN), ("P7", WARN), ("P13", WARN), ("S10", WARN),
])
def test_the_house_rule_gives_each_line_its_result(line, result):
    assert house_result(line) == result
    assert importlib.import_module(line.lower()).HOUSE == result


@pytest.mark.parametrize("folder", ["q1/bad", "q3/bad", "q3/bad-escape", "q2/bad", "s1/bad", "q10/bad", "p7/bad"])
def test_each_acceptance_case_has_a_bad_page(folder):
    assert (STANDINS / folder / "expect.json").is_file()


def test_rgba_reads_computed_colors():
    assert probelib.rgba("rgb(26, 79, 138)") == (26, 79, 138, 1.0)
    assert probelib.rgba("rgba(0, 0, 0, 0.5)") == (0, 0, 0, 0.5)
    assert probelib.rgba("rgb(10 20 30 / 50%)") == (10, 20, 30, 0.5)
    assert probelib.rgba("transparent") is None


def test_contrast_matches_the_known_values():
    white, black = (255, 255, 255, 1.0), (0, 0, 0, 1.0)
    assert round(probelib.contrast(black, white), 1) == 21.0
    assert round(probelib.contrast(white, white), 1) == 1.0
    assert round(probelib.contrast((230, 230, 230, 1.0), white), 1) == 1.2
    assert round(probelib.contrast((26, 79, 138, 1.0), white), 1) >= 3
    # A see-through ring is laid on the color behind it first.
    assert probelib.contrast((0, 0, 0, 0.0), white) == pytest.approx(1.0)


def test_the_helpers_import_no_playwright():
    src = (UIUX / "probelib.py").read_text(encoding="utf-8")
    assert "import playwright" not in src and "from playwright" not in src
