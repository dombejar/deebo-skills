"""The page checks for touch and motion: H2 and H3, and the probe halves of
H4, I1, I3, I8 and I10, with the reader they share (probelib.py).

The stand-in tests in test_check.py run each check on its bad and clean
pages. These tests hold the acceptance cases and what probelib must do.
"""
from __future__ import annotations

import json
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

import probelib  # noqa: E402
from scanlib import house_result  # noqa: E402

PROBED = ("H4", "I1", "I3", "I8", "I10")


def run(*args):
    cmd = [sys.executable, "-I", str(CHECK), *map(str, args)]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180)


def lines_of(out: str, prefix: str) -> list[str]:
    return [ln for ln in out.splitlines() if ln.startswith(prefix)]


def page(tmp_path, body: str, style: str = "", name: str = "index.html") -> Path:
    f = tmp_path / name
    f.write_text("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
                 "<meta name='viewport' content='width=device-width, initial-scale=1'>"
                 f"<title>t</title><style>body {{ margin: 16px; }} {style}</style></head>"
                 f"<body><main><h1>Sample shop</h1>{body}</main></body></html>\n", encoding="utf-8")
    return f


# --- The reader, with no browser ---------------------------------------------

def test_scale_of_reads_a_transform_matrix_and_the_scale_property():
    assert probelib.scale_of({"transform": "none", "scale": "none"}) == 1
    assert probelib.scale_of({"transform": "matrix(0.97, 0, 0, 0.97, 0, 0)", "scale": "none"}) == pytest.approx(0.97)
    assert probelib.scale_of({"transform": "none", "scale": "0.95"}) == pytest.approx(0.95)
    assert probelib.scale_of({"transform": "none", "scale": "96%"}) == pytest.approx(0.96)
    # A turn keeps the size: matrix(cos, sin, -sin, cos) of 0.5 scale.
    assert probelib.scale_of({"transform": "matrix(0, 0.5, -0.5, 0, 0, 0)"}) == pytest.approx(0.5)


def test_timed_leaves_out_endless_and_instant_motions():
    e = {"infinite": False, "duration": 200}
    assert probelib.timed([e, {"infinite": True, "duration": 800}, {"infinite": False, "duration": 0}]) == [e]


def test_motion_text_names_element_properties_and_time():
    e = {"element": "div.menu", "props": ["height", "maxHeight"], "duration": 600}
    assert probelib.motion_text(e) == "div.menu height, max-height 600ms"


def test_the_new_page_lines_follow_the_house_rule():
    # H2, H3, H4 and I3 hold C or R with a number, so they fail; I1, I8 and I10 have no number.
    assert {l: house_result(l) for l in ("H2", "H3", "H4", "I3", "I1", "I8", "I10")} == {
        "H2": "fail", "H3": "fail", "H4": "fail", "I3": "fail", "I1": "warn", "I8": "warn", "I10": "warn"}


# --- The acceptance cases ------------------------------------------------------

@pytest.mark.browser
def test_a_tappable_part_with_no_pressed_look_is_named(tmp_path):
    f = page(tmp_path, '<button id="add" class="go">Add</button> <span role="button" tabindex="0" id="more">More</span>',
             ".go, #more { display: inline-block; min-width: 48px; min-height: 48px; }")
    res = run("--app", "phone", "--line", "H4", "--page", f)
    assert res.returncode == 1, res.stdout + res.stderr
    hits = lines_of(res.stdout, "H4 fail")
    assert any('button#add "Add"' in ln and "with no pressed look" in ln for ln in hits), res.stdout
    assert any('span#more "More"' in ln for ln in hits), res.stdout


@pytest.mark.browser
def test_a_menu_that_opens_with_a_600ms_height_change_is_named_with_time_and_property():
    f = STANDINS / "i3" / "bad-page" / "index.html"
    res = run("--app", "phone", "--line", "I3", "--line", "I1", "--page", f)
    assert res.returncode == 1, res.stdout + res.stderr
    (i3,) = lines_of(res.stdout, "I3 fail")
    assert "div#menu" in i3 and "height 600ms" in i3 and "a dropdown" in i3, i3
    assert 'after tapping button#open-menu "Menu"' in i3, i3
    (i1,) = lines_of(res.stdout, "I1 warn")   # I1 has no number in its text, so it warns
    assert "height 600ms" in i1, i1


@pytest.mark.browser
def test_a_14px_input_at_phone_size_is_named(tmp_path):
    f = page(tmp_path, '<input id="email" type="email" style="font-size: 14px">'
                       '<input id="code" style="font-size: 16px"><input type="checkbox" style="font-size: 10px">')
    res = run("--app", "phone", "--line", "H3", "--page", f)
    assert res.returncode == 1, res.stdout + res.stderr
    hits = lines_of(res.stdout, "H3 fail")
    assert len(hits) == 1 and "input#email" in hits[0] and "14 px text" in hits[0], res.stdout


@pytest.mark.browser
def test_a_page_ignoring_reduced_motion_warns_and_a_project_file_makes_it_fail(tmp_path):
    f = STANDINS / "i10" / "bad-page" / "index.html"
    res = run("--app", "phone", "--line", "I10", "--page", f)
    assert res.returncode == 0, res.stdout + res.stderr
    assert any("div#banner" in ln and "transform 250ms under reduced motion" in ln
               for ln in lines_of(res.stdout, "I10 warn")), res.stdout

    pf = tmp_path / "ui-ux.json"
    pf.write_text(json.dumps({"app": "phone", "lines": {"I10": {
        "to": "fail", "reason": "A made-up shop whose buyers asked for less motion."}}}), encoding="utf-8")
    res = run("--project-file", pf, "--line", "I10", "--page", f)
    assert res.returncode == 1, res.stdout + res.stderr
    assert lines_of(res.stdout, "I10 fail") and "changed I10 to fail" in res.stdout, res.stdout


@pytest.mark.browser
def test_hit_area_is_24_on_desk_and_44_on_phone(tmp_path):
    f = page(tmp_path, '<button id="close" aria-label="Close">x</button>',
             "#close { width: 30px; height: 30px; padding: 0; box-sizing: border-box; }")
    phone = run("--app", "phone", "--line", "H1", "--page", f)
    assert any("button#close" in ln and "30 px" in ln and "44 px" in ln
               for ln in lines_of(phone.stdout, "H1 fail")), phone.stdout
    desk = run("--app", "desk", "--line", "H1", "--page", f)
    assert desk.returncode == 0 and "H1 pass" in desk.stdout, desk.stdout
    small = page(tmp_path, '<button id="close" aria-label="Close">x</button>',
                 "#close { width: 20px; height: 20px; padding: 0; box-sizing: border-box; }", "small.html")
    desk = run("--app", "desk", "--line", "H1", "--page", small)
    assert any("20 px" in ln and "24 px" in ln for ln in lines_of(desk.stdout, "H1 fail")), desk.stdout


# --- What the reader must do in a browser ---------------------------------------

@pytest.fixture
def browser_page():
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
        yield ctx.new_page()
        browser.close()


class Run:
    label = "t"
    app = "phone"


@pytest.mark.browser
def test_a_press_never_clicks(tmp_path, browser_page):
    f = page(tmp_path, '<button id="add" onclick="document.title = \'clicked\'">Add</button>',
             "#add { min-height: 48px; transition: transform 120ms; } #add:active { transform: scale(0.97); }")
    browser_page.goto(f.as_uri())
    probelib.start(browser_page)
    (part,) = probelib.parts(browser_page)
    before, during = probelib.press(browser_page, part["key"], 1)
    assert probelib.scale_of(before) == 1 and probelib.scale_of(during) == pytest.approx(0.97)
    assert browser_page.title() == "t"
    moves = probelib.log(browser_page, 1)
    assert moves and all(m["duration"] == 120 for m in moves), moves


@pytest.mark.browser
def test_explore_keeps_load_open_and_close_apart(browser_page):
    browser_page.goto((STANDINS / "i8" / "clean-page" / "index.html").as_uri())
    found = probelib.explore(browser_page, Run, close=True)
    assert found["load"] == []
    (step,) = found["steps"]
    assert [probelib.motion_text(e) for e in step["open"]] == ["div#panel opacity 250ms"]
    assert [probelib.motion_text(e) for e in step["close"]] == ["div#panel opacity 150ms"]


@pytest.mark.browser
def test_a_tap_that_leaves_the_page_comes_back_and_the_rest_are_tapped(tmp_path, browser_page):
    (tmp_path / "away.html").write_text("<!doctype html><title>away</title><p>Away.</p>", encoding="utf-8")
    f = page(tmp_path, '<button id="go" onclick="location.href=\'away.html\'">Go</button>'
                       '<button id="open" aria-expanded="false" '
                       'onclick="document.getElementById(\'box\').classList.add(\'open\')">Open</button>'
                       '<div id="box" class="box">Box</div>',
             ".box { opacity: 0; transition: opacity 200ms; } .box.open { opacity: 1; }")
    browser_page.goto(f.as_uri())
    found = probelib.explore(browser_page, Run)
    assert browser_page.url == f.as_uri()
    names = [s["part"]["name"] for s in found["steps"]]
    assert names == ['button#go "Go"', 'button#open "Open"'], names
    assert [probelib.motion_text(e) for e in found["steps"][1]["open"]] == ["div#box opacity 200ms"]


@pytest.mark.browser
def test_a_submit_button_is_not_tapped(tmp_path, browser_page):
    f = page(tmp_path, '<form action="away.html"><button id="send">Send</button></form>')
    browser_page.goto(f.as_uri())
    found = probelib.explore(browser_page, Run)
    assert found["steps"] == [] and browser_page.url == f.as_uri()


@pytest.mark.browser
@pytest.mark.parametrize("line", PROBED)
def test_each_probe_half_passes_a_still_page(tmp_path, line):
    f = page(tmp_path, '<p>Nothing moves here.</p>')
    res = run("--app", "phone", "--line", line, "--page", f)
    assert res.returncode == 0 and f"{line} pass" in res.stdout, res.stdout + res.stderr


# --- Fix round 1: cases the review found ----------------------------------------

@pytest.mark.browser
def test_h2_leaves_out_a_part_inside_another_at_any_depth(tmp_path):
    f = page(tmp_path, '<div role="button" tabindex="0" class="c"><div role="button" tabindex="0" class="c">'
                       '<button id="deep">Deep</button></div></div>',
             ".c { padding: 4px; } #deep { min-height: 48px; }")
    res = run("--app", "phone", "--line", "H2", "--page", f)
    assert res.returncode == 0 and "H2 pass" in res.stdout, res.stdout + res.stderr


@pytest.mark.browser
def test_a_submenu_inside_its_tapped_part_is_what_the_tap_opened(tmp_path):
    f = page(tmp_path, '<div id="shop" role="button" tabindex="0" aria-haspopup="true" '
                       'onclick="this.classList.toggle(\'open\')">Shop'
                       '<ul class="sub menu"><li>Shoes</li><li>Bags</li></ul></div>',
             "#shop { min-height: 48px; } .sub { max-height: 0; overflow: hidden; transition: max-height 600ms; }"
             " #shop.open .sub { max-height: 200px; }")
    res = run("--app", "phone", "--line", "I3", "--page", f)
    assert any("ul.sub.menu" in ln and "max-height 600ms" in ln for ln in lines_of(res.stdout, "I3 fail")), res.stdout


@pytest.mark.browser
def test_a_hover_that_ends_is_not_taken_for_what_the_next_tap_opened(tmp_path):
    f = page(tmp_path, '<button class="b">One</button> <button class="b">Two</button>',
             ".b { min-height: 48px; background: #eee; transition: background-color 400ms; } .b:hover { background: #ccc; }")
    res = run("--app", "desk", "--line", "I3", "--page", f)
    assert res.returncode == 0 and "I3 pass" in res.stdout, res.stdout + res.stderr


@pytest.mark.browser
def test_a_menu_closed_by_its_backdrop_is_closed_and_timed(tmp_path):
    f = page(tmp_path, '<button id="open" aria-expanded="false" onclick="document.body.classList.add(\'on\')">Open</button>'
                       '<div class="shade" onclick="document.body.classList.remove(\'on\')"></div>'
                       '<div id="menu" class="menu">Orders</div>',
             "#open { min-height: 48px; } .shade { position: fixed; inset: 0; display: none; }"
             " .on .shade { display: block; } .menu { opacity: 0; transition: opacity 300ms; }"
             " .on .menu { opacity: 1; transition: opacity 200ms; }")
    res = run("--app", "phone", "--line", "I8", "--page", f)
    assert any("div#menu" in ln and "exit 300ms, entrance 200ms" in ln for ln in lines_of(res.stdout, "I8 warn")), \
        res.stdout + res.stderr


@pytest.mark.browser
def test_a_pressed_look_on_a_child_counts(tmp_path):
    f = page(tmp_path, '<button class="b"><span>Add</span></button>',
             ".b { min-height: 48px; } .b span { display: inline-block; transition: transform 120ms; }"
             " .b:active span { transform: scale(0.96); }")
    res = run("--app", "phone", "--line", "H4", "--page", f)
    assert res.returncode == 0 and "H4 pass" in res.stdout, res.stdout + res.stderr


# --- Fix round 2: cases the second review found ----------------------------------

@pytest.mark.browser
def test_h4_times_the_press_not_the_release(tmp_path):
    f = page(tmp_path, '<button id="save">Save</button>',
             "#save { min-height: 48px; transition: transform 300ms; }"
             " #save:active { transform: scale(0.97); transition-duration: 120ms; }")
    res = run("--app", "phone", "--line", "H4", "--page", f)
    assert res.returncode == 0 and "H4 pass" in res.stdout, res.stdout + res.stderr


@pytest.mark.browser
def test_a_hover_on_a_card_around_the_part_is_not_what_the_tap_opened(tmp_path):
    f = page(tmp_path, '<div class="card"><button id="menu" aria-expanded="false" aria-controls="m" '
                       'onclick="m.classList.toggle(\'open\')">Menu</button></div><div id="m" class="menu">Orders</div>',
             ".card { transition: transform 500ms; } .card:hover { transform: translateY(-4px); }"
             " #menu { min-height: 48px; } .menu { opacity: 0; transition: opacity 150ms; }"
             " .menu.open { opacity: 1; transition: opacity 250ms; }")
    res = run("--app", "desk", "--line", "I3", "--line", "I8", "--page", f)
    assert res.returncode == 0 and "I3 pass" in res.stdout and "I8 pass" in res.stdout, res.stdout + res.stderr


@pytest.mark.browser
def test_a_press_on_any_part_clicks_nothing_even_with_a_part_in_the_corner(tmp_path, browser_page):
    f = page(tmp_path, '<button id="corner" onclick="document.title = \'corner\'">Menu</button>'
                       '<button id="add" onclick="document.title = \'add\'">Add</button>',
             "#corner { position: fixed; left: 0; top: 0; width: 48px; height: 48px; }"
             " #add { margin-top: 80px; min-height: 48px; }")
    browser_page.goto(f.as_uri())
    probelib.start(browser_page)
    for part in probelib.parts(browser_page):
        assert probelib.press(browser_page, part["key"]) is not None, part
    assert browser_page.title() == "t"


@pytest.mark.browser
def test_motion_the_page_runs_on_its_own_is_not_blamed_on_a_tap(tmp_path):
    f = page(tmp_path, '<div id="box">News</div><button id="b">Save</button>',
             "#b { min-height: 48px; }")
    f.write_text(f.read_text().replace("</body>", "<script>setInterval(() => box.animate("
                 "[{transform: 'translateX(0)'}, {transform: 'translateX(4px)'}], {duration: 400}), 300);</script></body>"))
    res = run("--app", "desk", "--line", "I3", "--page", f)
    assert "after tapping" not in res.stdout, res.stdout + res.stderr


@pytest.mark.browser
def test_a_see_through_or_covered_part_is_not_pressed(tmp_path):
    f = page(tmp_path, '<div class="pop"><button id="p">Hidden pop</button></div>'
                       '<button id="under">Under</button><div class="lid"></div>',
             ".pop { opacity: 0; pointer-events: none; } #under { min-height: 48px; }"
             " .lid { position: fixed; inset: 0; }")
    res = run("--app", "phone", "--line", "H4", "--page", f)
    assert res.returncode == 0 and "H4 pass" in res.stdout, res.stdout + res.stderr


@pytest.mark.browser
def test_h2_reads_a_row_of_links_and_leaves_out_a_closed_drawer(tmp_path):
    row = page(tmp_path, '<nav><a href="#a">One</a><a href="#b">Two</a><a href="#c">Three</a></nav>',
               "nav a { display: inline; padding: 12px 8px; }", "row.html")
    res = run("--app", "phone", "--line", "H2", "--page", row)
    assert any("0 px apart" in ln for ln in lines_of(res.stdout, "H2 fail")), res.stdout
    drawer = page(tmp_path, '<aside class="drawer"><a href="#a">One</a><a href="#b">Two</a></aside>'
                            '<p>Read about <a href="#c">returns</a> and <a href="#d">sizes</a> here.</p>',
                  ".drawer { position: fixed; left: 0; top: 0; transform: translateX(-100%); }"
                  " .drawer a { display: block; min-height: 48px; }", "drawer.html")
    res = run("--app", "phone", "--line", "H2", "--page", drawer)
    assert res.returncode == 0 and "H2 pass" in res.stdout, res.stdout + res.stderr
