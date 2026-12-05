"""Scan checks for 12 lines no ticket built (HQ ticket 204): J3, K9's scan half,
K10, K11, K13, L16, M2, M3, M4, M7, M14 and R1.

The stand-in folders run through the shared tests in test_check.py. These tests
add what that file does not hold: each line's kind, its check and its house
result; the shadow and selector readers; and one ordinary made-up shop that
gives no finding for any of the 12.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
UIUX = HERE.parent
CHECK = UIUX / "check.py"
STANDINS = HERE / "standins"
CLEAN_SHOP = HERE / "type-shadow-clean"
LINES = ["J3", "K9", "K10", "K11", "K13", "L16", "M2", "M3", "M4", "M7", "M14", "R1"]
sys.path.insert(0, str(UIUX))

import scanlib  # noqa: E402
from scanlib import house_result, shadow_layers, style_rules  # noqa: E402


def records():
    return {r["id"]: r for r in map(json.loads, (UIUX / "lines.jsonl").read_text(encoding="utf-8").splitlines()) if r}


def load(name):
    spec = importlib.util.spec_from_file_location(f"t204_{name}", UIUX / "checks" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def run(*args):
    return subprocess.run([sys.executable, "-I", str(CHECK), *map(str, args)], capture_output=True, text=True,
                          timeout=180)


def test_no_lines_kind_changes():
    kinds = {lid: records()[lid]["kinds"] for lid in LINES}
    assert kinds == {lid: (["Scan", "Probe"] if lid == "K9" else ["Scan"]) for lid in LINES}


@pytest.mark.parametrize("lid", LINES)
def test_each_line_has_a_scan_check_that_follows_the_house_rule(lid):
    mod = load(lid.lower())
    assert mod.LINE == lid and hasattr(mod, "scan_project")
    assert mod.HOUSE == house_result(lid)
    bad = list((STANDINS / lid.lower()).glob("bad*/expect.json"))
    scans = [e for e in bad if json.loads(e.read_text(encoding="utf-8"))["kind"] == "scan"]
    assert scans, lid
    for exp in bad:
        assert json.loads(exp.read_text(encoding="utf-8")).get("result", "fail") == mod.HOUSE, exp


def test_only_m7_fails_by_the_house_rule():
    assert [lid for lid in LINES if house_result(lid) == "fail"] == ["M7"]


def test_k9_keeps_its_page_half_beside_the_scan_half():
    mod = load("k9")
    assert hasattr(mod, "measure") and hasattr(mod, "scan_project")
    folders = {p.name for p in (STANDINS / "k9").iterdir() if p.is_dir()}
    assert {"bad-page", "clean-page", "bad", "clean"} <= folders


def test_an_ordinary_shop_gives_no_finding_for_any_of_the_12():
    res = run("--app", "phone", *[a for lid in LINES for a in ("--line", lid)], "--project", CLEAN_SHOP)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "lines: " + ", ".join(f"{lid} pass" for lid in LINES) in res.stdout, res.stdout


# --- the readers ------------------------------------------------------------------

def test_shadow_layers_reads_each_layer_in_px():
    got = shadow_layers("0 2px 4px rgba(0,0,0,.2), inset 0 0 0 1px #ccc, 0 .5rem 1rem hsl(220 40% 20% / .15)")
    assert [(l.x, l.y, l.blur, l.spread, l.inset) for l in got] == [
        (0, 2, 4, 0, False), (0, 0, 0, 1, True), (0, 8, 16, 0, False)]
    assert got[0].color == "#00000033" and got[0].written == "rgba(0,0,0,.2)"
    assert shadow_layers("none") == [] and shadow_layers("0 calc(1px * 2) 4px #000") == []


def test_a_rule_reads_its_variables_and_its_same_selector_peers():
    rules = style_rules([("a.css", ":root { --s: 0 2px 4px #123; }\n.c { box-shadow: var(--s); }\n"
                                   ".c { letter-spacing: .1em; }\n")])
    c = [r for r in rules if r.rule.selector.strip() == ".c"]
    assert c[0].read("box-shadow") == "0 2px 4px #123"
    assert c[0].read("letter-spacing") is None and c[0].read_any("letter-spacing") == ".1em"


def test_a_shadow_named_in_a_variable_is_read_once_where_it_is_typed():
    files = [("a.css", ":root {\n  --s: 0 4px 2px #123;\n}\n.c {\n  box-shadow: var(--s);\n}\n")]
    assert [(s.path, s.line) for s, _ in scanlib.typed_shadows(files)] == [("a.css", 2)]


@pytest.mark.parametrize("compound,kind", [
    (".card", "card"), (".card--raised", "card"), (".card__title", None), (".menu-item", None),
    (".btn-primary", "button"), (".button:hover", None), ("dialog", "dialog"), ("[role=dialog]", "dialog"),
    (".app-bar", "top bar"), (".modal", "dialog"), (".dropdown", "menu"), (".toast", "notice"), (".cardigan", None),
])
def test_m7_reads_the_kind_of_part_from_the_selector(compound, kind):
    assert load("m7").kind_of(compound) == kind


@pytest.mark.parametrize("value,face", [
    ('"Inter", system-ui, sans-serif', "Inter"), ("system-ui, -apple-system, sans-serif", None),
    ('"JetBrains Mono", monospace', None), ("var(--font)", None), ("Georgia, serif", "Georgia"),
])
def test_k10_takes_the_first_face_a_list_chose(value, face):
    assert load("k10").first_face(value) == face


def test_m4_reads_a_grey_shadow_as_no_hue_and_a_tint_as_hue():
    m4 = load("m4")
    assert m4.no_hue("#00000040") and m4.no_hue("#20202040")
    assert not m4.no_hue("#0f172a33") and not m4.no_hue("#ffffff66") and not m4.no_hue(None)


def _l16(files):
    return [f.value for f in load("l16").scan_project(files)]


def test_l16_reads_the_markup_for_a_fill_on_one_class_or_id():
    css = ("a.css", ".tag {\n  color: #f8fafc;\n}\n#t0 {\n  background: #1d4ed8;\n}\n")
    assert _l16([css]) == ["#t0 sets the fill #1d4ed8 and no text color"]   # no markup: kept
    assert _l16([css, ("i.html", '<span class="tag" id="t0">Late</span>')]) == []
    assert _l16([css, ("i.html", '<span id="t0">Late</span>')]) == ["#t0 sets the fill #1d4ed8 and no text color"]
    assert _l16([css, ("i.html", '<span id="t0"></span>')]) == []   # holds no text


def test_l16_leaves_out_a_state_rule_and_a_light_neutral_fill():
    assert _l16([("a.css", ".btn:hover {\n  background: #1e40af;\n}\n.card {\n  background: #ffffff;\n}\n"
                           ".chip {\n  background: #e5e7eb;\n}\n")]) == []
    assert _l16([("a.css", ".note {\n  background: #fde68a;\n}\n")]) == [".note sets the fill #fde68a and no text color"]


def test_m4_leaves_out_a_see_through_layer():
    assert not load("m4").no_hue("#00000000")


# --- review round 1: false findings on ordinary CSS --------------------------------

def _values(line, files):
    return [f.value for f in load(line.lower()).scan_project(files)]


def test_m7_leaves_out_a_ring_and_a_focus_rule():
    assert _values("M7", [("a.css", ".btn-check:focus+.btn{box-shadow:0 0 0 .25rem rgba(1,1,1,.5)}"
                                    ".card{box-shadow:0 1px 3px #0003}")]) == []
    assert _values("M7", [("a.css", ".btn{box-shadow:0 0 0 1px #ccc}.card{box-shadow:0 1px 3px #0003}")]) == []
    assert _values("M7", [("a.css", "article header{box-shadow:0 8px 16px #0f172a33}"
                                    ".app-bar{box-shadow:0 2px 4px #0f172a33}")]) == []


def test_m14_reads_opacity_and_leaves_out_a_bare_overlay():
    assert _values("M14", [("a.css", ".modal-backdrop{background-color:#000;opacity:.33}")]) == []
    assert _values("M14", [("a.css", ".modal{--bs-backdrop-opacity:0.4}.modal-backdrop{background-color:#000}"
                                     ".modal-backdrop.fade{opacity:0}"
                                     ".modal-backdrop.show{opacity:var(--bs-backdrop-opacity)}")]) == []
    assert _values("M14", [("a.css", ".overlay{background:rgba(0,0,0,.6)}.hero .overlay{background:rgba(0,0,0,.2)}")]) == []
    assert _values("M14", [("a.css", ".modal-backdrop{background-color:#000;opacity:.8}")]) == ["dim layer #000 at 80% black"]


def test_k9_leaves_out_a_utility_class_and_reads_spacing_set_elsewhere():
    assert _values("K9", [("a.css", ".text-uppercase{text-transform:uppercase!important}")]) == []
    assert _values("K9", [("a.css", "p::first-letter{text-transform:uppercase}")]) == []
    css = ("a.css", ".label{letter-spacing:.08em}")
    assert _values("K9", [css, ("i.html", '<span class="uppercase label">New</span>')]) == []
    assert _values("K9", [("i.html", '<span class="uppercase" style="letter-spacing:.08em">New</span>')]) == []
    assert _values("K9", [("i.html", '<span class="uppercase tracking-[0.5px]">New</span>')]) == []


def test_k11_reads_heavy_weight_on_the_part_itself_not_its_container():
    for css in ("main h1{font-weight:700}", ".prose h2{font-weight:700}", "li a{font-weight:700}",
                ".article-title{font-weight:700}", ".nav-article-link{font-weight:800}"):
        assert not any("reading text" in v for v in _values("K11", [("a.css", css)])), css
    assert any("reading text" in v for v in _values("K11", [("a.css", ".prose p{font-weight:700}")]))


def test_k10_leaves_out_icon_fonts_code_classes_and_a_variable_cut():
    css = ('body{font-family:Inter,sans-serif}h1{font-family:Lora,serif}'
           ".fa{font-family:'Font Awesome 6 Free'}.bi::before{font-family:bootstrap-icons !important}"
           ".mi{font-family:'Material Icons'}.hljs{font-family:Menlo,monospace}.code-block{font-family:'Fira Code'}"
           "@supports (font-variation-settings: normal){body{font-family:'Inter var',sans-serif}}"
           ':root{--bs-font-sans-serif:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue","Noto Sans",'
           '"Liberation Sans",Arial,sans-serif}.x{font-family:var(--bs-font-sans-serif)}')
    assert _values("K10", [("a.css", css)]) == []


def test_l16_takes_a_text_color_from_the_same_selector_in_another_block():
    css = ".card{background:#123;color:#fff}@media (prefers-color-scheme:dark){.card{background:#222}}"
    assert _values("L16", [("a.css", css)]) == []
    assert _values("L16", [("a.css", ".orange-card{background:#f80}")]) == [".orange-card sets the fill #f80 and no text color"]


def test_r1_reads_only_the_dark_theme_and_opaque_black():
    assert _values("R1", [("a.css", ":root:not(.dark) body{background:#000}")]) == []
    assert _values("R1", [("a.css", ".dark{--shadow-base:#000}")]) == []
    assert _values("R1", [("i.html", '<div class="dark:bg-black/50 dark:hover:bg-black">x</div>')]) == []


def test_small_nits_m2_hairline_m4_tint_k13_justify_all():
    assert _values("M2", [("a.css", ".a{box-shadow:.5px -.5px 0 #0f172a}")]) == []
    assert _values("M4", [("a.css", ".a{box-shadow:0 2px 4px hsl(220 10% 10% / .2)}")]) == []
    assert _values("K13", [("a.css", ".a{text-align:justify-all}")]) == []


# --- review round 2 ------------------------------------------------------------

@pytest.mark.parametrize("compound,kind", [
    (".card-btn", "button"), (".menu-button", "button"), (".modal-btn", "button"),
    (".navbar-brand", None), (".navbar-nav", None), (".btn-primary", "button"),
])
def test_m7_names_a_part_by_its_last_word_when_that_is_a_kind(compound, kind):
    assert load("m7").kind_of(compound) == kind


def test_m7_a_button_inside_a_card_is_a_button():
    assert _values("M7", [("a.css", ".card-btn{box-shadow:0 6px 12px #0f172a33}.button{box-shadow:0 2px 4px #0f172a33}")]) == []


def test_k10_names_each_third_face_once():
    css = ".a{font-family:Inter}.b{font-family:Lora}.c{font-family:Oswald}.d{font-family:Oswald}.e{font-family:Lobster}"
    assert _values("K10", [("a.css", css)]) == ['a third typeface "Oswald", after Inter and Lora',
                                                'a third typeface "Lobster", after Inter and Lora']


def test_k13_names_a_justify_in_a_variable_once():
    files = [("a.css", ":root{--align:justify}\n.a{text-align:var(--align)}\n.b{text-align:var(--align)}\n")]
    assert len(_values("K13", files)) == 1


def test_a_shadow_from_a_variable_is_not_named_again_where_a_rule_adds_a_layer():
    files = [("a.css", ":root{--sh:0 4px 20px #000}\n.a{box-shadow:var(--sh), 0 2px 4px #0f172a33}\n")]
    assert [(s.line, len(l)) for s, l in scanlib.typed_shadows(files)] == [(1, 1), (2, 1)]
    assert len(_values("M2", files)) == 1 and len(_values("M4", files)) == 1


def test_k9_judges_a_tracking_class_even_when_the_css_defines_it():
    files = [("a.css", ".tracking-tight{letter-spacing:-.025em}"), ("i.html", '<p class="uppercase tracking-tight">HI</p>')]
    assert _values("K9", files) == ["class uppercase with letter-spacing -0.025 em"]


def test_a_current_color_shadow_is_read():
    assert [(l.y, l.blur, l.color) for l in shadow_layers("0 4px 20px currentColor")] == [(4, 20, None)]
    assert len(_values("M2", [("a.css", ".a{box-shadow:0 4px 20px currentColor}")])) == 1


# --- the coordinator's fix round: false warns on ordinary pages ---------------------------------

def test_k11_still_names_a_thin_weight_on_text_beside_an_icon_font():
    css = ".fa-thin{font-family:'Font Awesome 6 Pro';font-weight:100}.lede{font-family:Inter;font-weight:200}"
    assert _values("K11", [("a.css", css)]) == ["font-weight 200: a thin weight"]


def test_k11_reads_the_icon_font_from_another_rule_for_the_same_part():
    css = ".mi{font-family:'Material Symbols Rounded'}\n.mi{font-weight:100}"
    assert _values("K11", [("a.css", css)]) == []


def test_m3_a_hard_line_is_left_out_but_a_blurred_upward_shadow_is_named():
    hard = ".a{box-shadow:0 2px 4px #0f172a33}.f{box-shadow:0 -1px 0 #e5e7eb}"
    soft = ".a{box-shadow:0 2px 4px #0f172a33}.f{box-shadow:0 -2px 6px #0f172a33}"
    assert _values("M3", [("a.css", hard)]) == []
    assert len(_values("M3", [("a.css", soft)])) == 1


@pytest.mark.parametrize("cls,named", [
    ("text-white", False), ("md:text-slate-50", False), ("text-[#fff]", False), ("!text-black", False),
    ("text-red-500/80", False), ("hover:text-white", True), ("text-sm", True), ("text-center", True),
    ("text-[14px]", True), ("text-opacity-50", True),
])
def test_l16_a_tailwind_text_color_class_is_the_text_color(cls, named):
    files = [("a.css", ".badge{background:#1d4ed8}"), ("i.html", f'<span class="badge {cls}">New</span>')]
    assert bool(_values("L16", files)) is named


def test_r1_a_backdrop_or_shadow_variable_is_not_a_surface_but_a_black_surface_is():
    css = ".dark{--modal-backdrop-bg:#000;--overlay-bg:#000;--scrim-background:#000;--shadow-bg:#000;--card-bg:#000}"
    assert _values("R1", [("a.css", css)]) == ["--card-bg: #000 in the dark theme"]


def test_k10_sf_pro_is_a_system_face():
    css = '.a{font-family:"SF Pro Text"}.b{font-family:"SF Compact Display"}.c{font-family:Inter}.d{font-family:Lora}'
    assert _values("K10", [("a.css", css)]) == []


def test_j3_a_full_bleed_break_out_is_left_out_but_a_plain_margin_is_named():
    css = ".bleed{margin-inline:calc(50% - 50vw)}.b2{margin-left:calc(-50vw + 50%)}.card{margin-bottom:16px}"
    assert _values("J3", [("a.css", css)]) == [".card sets its own margin-bottom: 16px"]


def test_j3_a_fluid_calc_with_vw_is_still_named():
    assert _values("J3", [("a.css", ".x{margin-bottom:calc(1rem + 2vw)}")]) == [
        ".x sets its own margin-bottom: calc(1rem + 2vw)"]
