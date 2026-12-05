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


SEND_FORM = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Made-up send</title></head><body>
<h1>Made-up form</h1><form id="f" novalidate><label for="m">Made-up note</label> <input id="m">
<p id="m-error" class="error" hidden>Write a note.</p><button id="send">Send</button></form>
<script>document.getElementById('f').addEventListener('submit', e => { e.preventDefault();
document.getElementById('m-error').hidden = false; document.title = 'sent'; });</script></body></html>"""


@pytest.mark.browser
def test_q8_never_submits_a_form_whose_button_is_risky(tmp_path):
    import subprocess
    page = tmp_path / "index.html"
    page.write_text(SEND_FORM, encoding="utf-8")
    res = subprocess.run([sys.executable, str(UIUX / "check.py"), "--app", "desk", "--line", "Q8", "--page", str(page)],
                         capture_output=True, text=True)
    assert "Q8 not measured" in res.stdout and "risky control" in res.stdout, res.stdout
    assert "not announced" not in res.stdout, res.stdout


def _probe(tmp_path, line, html):
    import subprocess
    page = tmp_path / "index.html"
    page.write_text(html, encoding="utf-8")
    res = subprocess.run([sys.executable, str(UIUX / "check.py"), "--app", "desk", "--line", line, "--page", str(page)],
                         capture_output=True, text=True)
    return res.stdout


SEND_ON_ENTER = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Made-up chat</title></head><body>
<form id="chat" aria-label="Made-up chat"><label>Made-up note <input id="m"></label>
<label>Made-up place <input id="p"></label><button id="send">Send</button></form>
<script>document.getElementById('send').addEventListener('click', () => { document.title = 'sent'; });</script></body></html>"""


@pytest.mark.browser
def test_q9_never_presses_enter_in_a_form_whose_button_is_risky(tmp_path):
    out = _probe(tmp_path, "Q9", SEND_ON_ENTER)
    assert "Q9 not measured" in out and "risky control" in out, out
    assert "does not submit" not in out, out


@pytest.mark.browser
def test_q5_never_presses_enter_in_a_form_whose_button_is_risky(tmp_path):
    html = SEND_ON_ENTER.replace('<input id="m">', '<input id="m" role="combobox" aria-expanded="false" aria-controls="l">'
                                 '<ul id="l" role="listbox" hidden><li role="option" id="o1">Made-up pick</li></ul>')
    out = _probe(tmp_path, "Q5", html)
    assert "Q5 not measured" in out and "risky control" in out, out


@pytest.mark.browser
def test_q9_does_not_fail_a_form_that_needs_values_first(tmp_path):
    html = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Made-up sign up</title></head><body>
<form id="join" aria-label="Made-up join"><label>Made-up mail <input type="email" required></label>
<label>Made-up name <input required></label><button id="go">Join</button></form></body></html>"""
    out = _probe(tmp_path, "Q9", html)
    assert "Q9 not measured" in out and "needs values" in out, out
    assert "does not submit" not in out, out


@pytest.mark.browser
def test_s4_never_ticks_a_risky_row_checkbox(tmp_path):
    rows = "".join('<tr><td><input type="checkbox" aria-label="Delete made-up row %d"></td><td>Row %d</td></tr>' % (i, i)
                   for i in range(1, 4))
    html = ("""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Made-up rows</title></head><body>
<table id="items"><thead><tr><th><input type="checkbox" aria-label="Select all"></th><th>Item</th></tr></thead><tbody>"""
            + rows + "</tbody></table></body></html>")
    out = _probe(tmp_path, "S4", html)
    assert "S4 not measured" in out and "risky control" in out, out
    assert "batch bar" not in out, out
