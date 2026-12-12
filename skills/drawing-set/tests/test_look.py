"""look.py, the drawing-set render check, in a real browser (HQ #276).

Set CHROME_PATH to a Chromium when Playwright's own is not installed. Deselect with -m "not browser".
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("playwright")

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import look  # noqa: E402

CHROME = os.environ.get("CHROME_PATH")
pytestmark = pytest.mark.browser


def example_page(tmp_path):
    spec = importlib.util.spec_from_file_location("drawing_set_example_look", HERE / "example" / "example.py")
    ex = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ex)
    return ex.write(tmp_path / "index.html", ex.build())


def test_the_example_passes_in_every_mode_with_a_screenshot_of_each_sheet(tmp_path, capsys):
    shots = tmp_path / "shots"
    assert look.look(example_page(tmp_path), shots, CHROME) == 0
    out = capsys.readouterr().out
    assert [l.split()[:2] for l in out.splitlines() if l.startswith(("PASS", "FAIL"))] == [
        ["PASS", "desktop"], ["PASS", "phone"], ["PASS", "dark"]]
    for mode in ("desktop", "phone", "dark"):
        assert (shots / ("%s-top.png" % mode)).is_file()
        assert len(list(shots.glob("%s-[0-9]*.png" % mode))) == 6  # five sheets and the interface table


def test_a_script_error_fails(tmp_path, capsys):
    p = example_page(tmp_path)
    p.write_text(p.read_text(encoding="utf-8").replace("</body>", "<script>nope()</script></body>"), encoding="utf-8")
    assert look.look(p, tmp_path / "shots", CHROME) == 1
    out = capsys.readouterr().out
    assert "FAIL desktop" in out and "script error" in out


def test_a_page_that_scrolls_sideways_fails(tmp_path, capsys):
    p = example_page(tmp_path)
    p.write_text(p.read_text(encoding="utf-8").replace("</body>", '<div style="width:2400px;height:4px;position:relative"></div></body>')
                 .replace("overflow-x:clip", ""), encoding="utf-8")
    assert look.look(p, tmp_path / "shots", CHROME) == 1
    assert "the page scrolls sideways" in capsys.readouterr().out


BAD_FONT = '<link href="https://fonts.googleapis.com/css2?family=No+Such+Font+At+All" rel="stylesheet">'


def test_a_font_that_cannot_load_is_a_note_not_a_failure(tmp_path, capsys):
    p = example_page(tmp_path)
    p.write_text(p.read_text(encoding="utf-8").replace("</head>", BAD_FONT + "</head>"), encoding="utf-8")
    assert look.look(p, tmp_path / "shots", CHROME) == 0
    assert "note: Google Fonts could not be reached" in capsys.readouterr().out


def test_a_resource_that_fails_to_load_fails_even_beside_a_font_that_cannot(tmp_path, capsys):
    p = example_page(tmp_path)
    p.write_text(p.read_text(encoding="utf-8").replace("</head>", BAD_FONT + "</head>")
                 .replace("</body>", '<img src="no-such-picture.png" alt=""></body>'), encoding="utf-8")
    assert look.look(p, tmp_path / "shots", CHROME) == 1
    out = capsys.readouterr().out
    assert "FAIL desktop" in out and "console error" in out
