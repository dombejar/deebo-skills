"""The page checks for spacing and type: the Probe lines of groups J and K,
C21 and E6, with the reader they share (layoutlib.py).

The stand-in tests in test_check.py run each check on its bad and clean
pages. These tests hold the acceptance cases and what layoutlib must do.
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
STANDINS = HERE / "standins"
sys.path.insert(0, str(UIUX))

import layoutlib  # noqa: E402
from uiux_core import load_lines  # noqa: E402

LINES = load_lines()
GROUP = [r for r in LINES.values() if r["group"] in "JK" and "Probe" in r["kinds"]]
OURS = sorted([r["id"] for r in GROUP] + ["C21", "E6"])


def run(*args):
    cmd = [sys.executable, "-I", str(CHECK), *map(str, args)]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180)


def lines_of(out: str, prefix: str) -> list[str]:
    return [ln for ln in out.splitlines() if ln.startswith(prefix)]


def page(folder: Path, body: str, style: str = "", name: str = "index.html") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / name
    f.write_text("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
                 "<meta name='viewport' content='width=device-width, initial-scale=1'><title>t</title>"
                 "<style>body { margin: 16px; font: 16px/24px sans-serif; } p { margin: 0 0 16px; }"
                 f" {style}</style></head><body><main>{body}</main></body></html>\n", encoding="utf-8")
    return f


def design(folder: Path, scales: dict) -> Path:
    (folder / "tokens.json").write_text(json.dumps({"scales": scales}), encoding="utf-8")
    pf = folder / "ui-ux.json"
    pf.write_text(json.dumps({"design_file": "tokens.json"}), encoding="utf-8")
    return pf


# --- What the ticket covers --------------------------------------------------------

def test_the_group_is_twenty_three_probe_lines_and_each_has_its_check():
    by = {g: [r["id"] for r in GROUP if r["group"] == g] for g in "JK"}
    assert {g: len(v) for g, v in by.items()} == {"J": 13, "K": 10}, by
    for line in OURS:
        assert (UIUX / "checks" / f"{line.lower()}.py").is_file(), line
        assert LINES[line]["check"] == line.lower()


@pytest.mark.parametrize("line", OURS)
def test_each_line_has_a_bad_and_a_clean_page(line):
    folder = STANDINS / line.lower()
    kinds = {b.parent.name: json.loads(b.read_text(encoding="utf-8"))["kind"] for b in folder.glob("bad*/expect.json")}
    pages = [name for name, kind in kinds.items() if kind == "probe"]
    assert pages, folder
    if "scan" in kinds.values():
        # A line with a scan half too (J1, with ticket 186's): its page stand-ins take 190's names.
        assert all(name.startswith("bad-page") for name in pages), kinds
        assert [p for p in folder.glob("clean-page*") if (p / "index.html").is_file()], folder
    assert [p for p in folder.glob("clean*") if (p / "index.html").is_file()], folder


# --- The reader, in a browser ----------------------------------------------------------

@pytest.fixture
def browser_page():
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        yield browser.new_page(viewport={"width": 375, "height": 812})
        browser.close()


@pytest.mark.browser
def test_a_text_edge_is_its_line_box_and_a_hidden_box_is_not_an_edge(tmp_path, browser_page):
    f = page(tmp_path, '<h1 id="t" style="font-size: 32px; line-height: 40px; margin: 0">Shop</h1>'
                       '<div id="wrap" style="padding: 20px 0 0"><p id="p" style="margin: 0">Socks</p></div>')
    browser_page.goto(f.as_uri())
    layoutlib.load(browser_page)
    box = lambda sel: browser_page.evaluate(f"window.__lay.vbox(document.querySelector('{sel}'))")  # noqa: E731
    h1, wrap, p = box("#t"), box("#wrap"), box("#p")
    assert h1["b"] - h1["t"] == pytest.approx(40, abs=0.01)     # the line box, not the glyphs
    assert p["b"] - p["t"] == pytest.approx(24, abs=0.01)
    assert wrap == p                                            # a wrapper with no edge shows only what it holds
    assert layoutlib.gap(h1, p) == pytest.approx(20, abs=0.01)  # measured from the text, through the padding


@pytest.mark.browser
def test_an_edge_is_a_border_a_background_a_shadow_or_a_drawn_part(tmp_path, browser_page):
    f = page(tmp_path, '<div id="line" style="border: 1px solid #999">a</div>'
                       '<div id="fill" style="background: #eee">b</div>'
                       '<div id="shade" style="box-shadow: 0 1px 2px #0004">c</div>'
                       '<div id="none" style="padding: 8px">d</div><input id="field">')
    browser_page.goto(f.as_uri())
    layoutlib.load(browser_page)
    got = browser_page.evaluate("['line', 'fill', 'shade', 'none', 'field'].map("
                                "id => window.__lay.hasEdge(document.getElementById(id)))")
    assert got == [True, True, True, False, True]


@pytest.mark.browser
def test_texts_reads_size_line_height_and_body_size(tmp_path, browser_page):
    f = page(tmp_path, '<h1 style="font-size: 32px; line-height: 1.25">Shop</h1>'
                       '<p>' + "Socks and shirts for every day of the week, made to last. " * 3 + '</p>'
                       '<p style="font-size: 12px">Small print.</p><button>Buy</button>')
    browser_page.goto(f.as_uri())
    found = layoutlib.texts(browser_page)
    by = {t["element"].split(" ")[0]: t for t in found}
    assert by["h1"]["heading"] and by["h1"]["ratio"] == pytest.approx(1.25)
    reading = [t for t in found if t["reading"]]
    assert len(reading) == 1 and reading[0]["ratio"] == pytest.approx(1.5) and reading[0]["lines"] >= 2
    assert by["button"]["button"]
    assert layoutlib.body_size(found) == 16


# --- The acceptance cases ---------------------------------------------------------------

@pytest.mark.browser
def test_a_gap_off_the_scale_is_named_with_its_two_parts(tmp_path):
    f = page(tmp_path, '<p id="one" style="margin-bottom: 20px">Free returns.</p><p id="two">Fast delivery.</p>')
    pf = design(tmp_path, {"space": [4, 8, 12, 16, 24, 32]})
    res = run("--app", "phone", "--line", "J1", "--page", f, "--project-file", pf)
    assert res.returncode == 0, res.stdout + res.stderr   # J lines warn by default
    assert any('p#one' in ln and 'p#two' in ln and "20 px apart" in ln for ln in lines_of(res.stdout, "J1 warn")), \
        res.stdout


@pytest.mark.browser
def test_a_column_gap_is_read_from_box_to_box_not_from_uneven_text(tmp_path):
    f = page(tmp_path, '<div class="cols"><p id="short">Wool.</p>'
                       '<p id="long">Cotton socks that keep your feet cool on a long walk.</p></div>',
             ".cols { display: grid; grid-template-columns: 1fr 1fr; column-gap: 20px; } .cols p { margin: 0; }")
    pf = design(tmp_path, {"space": [4, 8, 12, 16, 24, 32]})
    res = run("--app", "desk", "--line", "J1", "--page", f, "--project-file", pf)
    fails = lines_of(res.stdout, "J1 warn")
    assert len(fails) == 1 and "p#short" in fails[0] and "20 px apart" in fails[0], res.stdout + res.stderr


@pytest.mark.browser
def test_with_no_design_file_the_scale_line_is_not_measured(tmp_path):
    f = page(tmp_path, '<p>Free returns.</p>')
    res = run("--app", "phone", "--line", "J1", "--page", f)
    nm = lines_of(res.stdout, "J1 not measured")
    assert nm and "no scale" in nm[0], res.stdout + res.stderr


@pytest.mark.browser
def test_a_label_farther_from_its_field_than_the_fields_sit_apart_is_named(tmp_path):
    f = page(tmp_path, '<form><label for="a">Email</label><input id="a">'
                       '<label for="b">Name</label><input id="b"></form>',
             "label { display: block; margin-bottom: 20px; } input { display: block; margin-bottom: 12px; }")
    res = run("--app", "phone", "--line", "J4", "--page", f)
    hits = lines_of(res.stdout, "J4 warn")    # every J line warns by default
    assert any('label "Email" and input#a' in ln and "label 20 px from its field, fields 12 px apart" in ln
               for ln in hits), res.stdout + res.stderr


@pytest.mark.browser
def test_a_button_whose_side_padding_is_not_twice_its_top_padding_is_named(tmp_path):
    f = page(tmp_path, '<button id="buy" style="padding: 12px 12px">Buy</button>'
                       '<button id="save" style="padding: 8px 16px">Save</button>')
    res = run("--app", "phone", "--line", "C21", "--page", f)
    hits = lines_of(res.stdout, "C21 warn")   # C21 has no number in its text, so it warns
    assert len(hits) == 1 and "button#buy" in hits[0] and "12 px" in hits[0], res.stdout + res.stderr


@pytest.mark.browser
def test_a_screen_with_more_than_six_text_sizes_is_named_with_the_count(tmp_path):
    sizes = [11, 12, 14, 16, 20, 24, 32]
    f = page(tmp_path, "".join(f'<p style="font-size: {s}px">Size {s} text.</p>' for s in sizes))
    res = run("--app", "desk", "--line", "K4", "--page", f)
    hits = lines_of(res.stdout, "K4 warn")    # every K line warns by default
    assert any("7 text sizes" in ln for ln in hits), res.stdout + res.stderr
    f = page(tmp_path, "".join(f'<p style="font-size: {s}px">Size {s} text.</p>' for s in sizes[1:]), name="six.html")
    res = run("--app", "desk", "--line", "K4", "--page", f)
    assert "K4 pass" in res.stdout, res.stdout


@pytest.mark.browser
def test_reading_text_with_a_line_height_under_1_3_is_named(tmp_path):
    words = "Our socks are knit from soft cotton and last for years of daily wear. " * 3
    f = page(tmp_path, f'<p id="tight" style="line-height: 1.2">{words}</p><p id="easy">{words}</p>')
    res = run("--app", "phone", "--line", "K6", "--page", f)
    assert res.returncode == 0, res.stdout + res.stderr   # K lines warn by default
    hits = lines_of(res.stdout, "K6 warn")
    assert len(hits) == 1 and "p#tight" in hits[0] and "line height 1.2" in hits[0], res.stdout


@pytest.mark.browser
def test_text_cut_at_200_percent_is_named(tmp_path):
    f = page(tmp_path, '<div id="badge" style="height: 24px; width: 120px; overflow: hidden">Free shipping</div>'
                       '<div id="roomy" style="width: 300px">Free returns</div>')
    res = run("--app", "phone", "--line", "E6", "--page", f)
    assert res.returncode == 1, res.stdout + res.stderr
    hits = lines_of(res.stdout, "E6 fail")
    assert any("div#badge" in ln and "text cut at 200%" in ln for ln in hits), res.stdout
    assert not any("roomy" in ln for ln in hits), res.stdout


@pytest.mark.browser
def test_j4_leaves_out_checkboxes_and_reads_each_form_on_its_own(tmp_path):
    f = page(tmp_path, '<form><label><input type="checkbox"> Gift wrap</label><label><input type="checkbox"> Card</label></form>'
                       '<form><label for="a">Email</label><input id="a"></form>'
                       '<form><label for="b">Code</label><input id="b"></form>',
             "label { display: block; margin-bottom: 4px; } input { display: block; margin-bottom: 8px; }"
             " input[type=checkbox] { display: inline; margin: 0 12px 0 0; } form { margin-bottom: 0; }")
    res = run("--app", "phone", "--line", "J4", "--page", f)
    assert res.returncode == 0 and "J4 pass" in res.stdout, res.stdout + res.stderr


# --- Fix round 2: ordinary pages the second review found named ---------------------

def lines_run(page_file, app, *lines, project_file=None):
    args = ["--app", app]
    for line in lines:
        args += ["--line", line]
    args += ["--page", page_file]
    if project_file:
        args += ["--project-file", project_file]
    return run(*args)


@pytest.mark.browser
def test_a_chevron_at_a_rows_end_is_not_an_icon_far_from_its_text(tmp_path):
    chevron = '<svg width="16" height="16" viewBox="0 0 16 16"><path d="M5 3l5 5-5 5" stroke="#333" fill="none"/></svg>'
    f = page(tmp_path, f'<ul style="list-style: none; padding: 0">'
                       f'<li style="display: flex; justify-content: space-between"><span>Profile</span>{chevron}</li>'
                       f'<li style="display: flex"><span>Orders</span><span style="margin-left: auto">{chevron}</span></li></ul>')
    res = lines_run(f, "phone", "J7")
    assert res.returncode == 0 and "J7 pass" in res.stdout, res.stdout + res.stderr


@pytest.mark.browser
def test_a_grid_of_article_cards_is_not_a_stack_of_sections(tmp_path):
    cards = "".join(f'<article style="border: 1px solid #999; padding: 16px">Card {c}</article>' for c in "ABCDEF")
    f = page(tmp_path, f'<div style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px">{cards}</div>')
    res = lines_run(f, "desk", "J8")
    assert res.returncode == 0 and "J8 pass" in res.stdout, res.stdout + res.stderr


@pytest.mark.browser
def test_card_blurbs_in_a_row_are_not_columns_of_reading_text(tmp_path):
    blurb = "A sturdy everyday bag with room for a laptop, a lunch box and a spare jumper or two."
    cards = "".join(f'<div style="padding: 16px"><p style="font-size: 14px">{blurb}</p></div>' for _ in range(4))
    f = page(tmp_path, f'<div style="display: grid; grid-template-columns: repeat(4, 220px); gap: 24px">{cards}</div>')
    res = lines_run(f, "desk", "J17")
    assert res.returncode == 0 and "J17 pass" in res.stdout, res.stdout + res.stderr


@pytest.mark.browser
def test_the_space_between_inline_buttons_and_a_spread_row_are_not_gaps_off_the_scale(tmp_path):
    f = page(tmp_path, '<div><button style="padding: 8px 16px">One</button> <button style="padding: 8px 16px">Two</button></div>'
                       '<div style="display: flex; justify-content: space-between"><span>Logo</span><span>Menu</span></div>',
             "button { font: inherit; border: 1px solid #999; background: #eee; }")
    pf = design(tmp_path, {"space": [4, 8, 12, 16, 24, 32, 48, 64]})
    res = lines_run(f, "desk", "J1", project_file=pf)
    assert not [ln for ln in lines_of(res.stdout, "J1 warn") if "apart" in ln], res.stdout + res.stderr


@pytest.mark.browser
def test_a_one_line_button_with_the_page_line_height_is_not_named_but_a_heading_is(tmp_path):
    f = page(tmp_path, '<h2 id="t" style="line-height: 1.5">Confirm</h2><button style="line-height: 1.5">Add to cart</button>')
    res = lines_run(f, "desk", "K7")
    hits = lines_of(res.stdout, "K7 warn")
    assert len(hits) == 1 and "h2#t" in hits[0], res.stdout + res.stderr


@pytest.mark.browser
def test_text_drawn_in_an_svg_is_a_picture_not_page_text(tmp_path):
    f = page(tmp_path, '<p>Sales this week.</p><svg width="200" height="40"><text x="0" y="20" font-size="9">Mon</text></svg>')
    res = lines_run(f, "phone", "K1", "K3")
    assert "K1 pass" in res.stdout and "K3 pass" in res.stdout, res.stdout + res.stderr
