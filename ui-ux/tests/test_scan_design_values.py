"""The code search for values that must come from the design file (ticket 186): line T9, and the
Scan halves of J1, J2, N2, L15 and L1.

The stand-in tests in test_check.py run each check on its bad and clean folders.
These tests hold what is true of the whole group: the design file, a missing scale,
the forms a value can take, and the house rule that says which lines fail and which warn.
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
sys.path.insert(0, str(UIUX))

from scanlib import house_result  # noqa: E402

LINES = ("T9", "J1", "J2", "N2", "L15", "L1")
NEEDS_DESIGN = ("T9", "J1", "J2", "N2", "L15")
DESIGN = {
    "scales": {"space": [4, 8, 12, 16, 24, 32], "text": [12, 14, 16, 20, 24], "radius": [4, 8, 16],
               "duration": [100, 200, 300], "z": [10, 20, 100]},
    "colors": {"ink": {"light": "#1a1a2e", "dark": "#f2f2f5"}, "brand": "#0a7a5c"},
    "shadows": {"card": "0 2px 4px rgba(26, 26, 46, 0.12)"},
}


def run(*args):
    cmd = [sys.executable, "-I", str(CHECK), *map(str, args)]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180)


def project(tmp_path, files, design=DESIGN, name="design/tokens.json"):
    """A made-up project: these files, and a project file naming this design file (none: no project file)."""
    d = tmp_path / "app"
    d.mkdir()
    for rel, text in files.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(text, encoding="utf-8")
    if design is not None:
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(json.dumps(design), encoding="utf-8")
        (d / "ui-ux.json").write_text(json.dumps({"design_file": name}), encoding="utf-8")
    return d


def lines_of(res, line):
    return [ln for ln in res.stdout.splitlines() if ln.startswith(f"{line} ")]


def result(res, line):
    row = next(ln for ln in res.stdout.splitlines() if ln.startswith("lines: "))
    return dict(p.split(" ", 1) for p in row[len("lines: "):].split(", "))[line]


# --- the house rule ------------------------------------------------------------------------------

def test_the_house_rule_says_which_lines_fail_and_which_warn():
    # J1 is C and its words give a number, but every J and K line warns by default (the owner's ruling, 12/4).
    for line in ("J1", "T9", "J2", "N2", "L15", "L1"):
        assert house_result(line) == "warn", line


def test_a_project_file_turns_a_j_line_back_to_fail(tmp_path):
    d = project(tmp_path, {"style.css": ".a {\n  padding: 13px;\n}\n"})
    assert result(run("--app", "phone", "--line", "J1", "--project", d), "J1") == "warn"
    (d / "ui-ux.json").write_text(json.dumps({"design_file": "design/tokens.json", "lines": {
        "J1": {"to": "fail", "reason": "This made-up project holds every gap to its scale."}}}), encoding="utf-8")
    res = run("--app", "phone", "--line", "J1", "--project", d)
    assert res.returncode == 1 and result(res, "J1") == "fail", res.stdout + res.stderr


# --- the design file -------------------------------------------------------------------------------

@pytest.mark.parametrize("line", NEEDS_DESIGN)
def test_with_no_design_file_a_line_is_not_measured(tmp_path, line):
    d = project(tmp_path, {"style.css": ".card {\n  padding: 13px;\n  color: #123456;\n}\n"}, design=None)
    res = run("--app", "phone", "--line", line, "--project", d)
    assert result(res, line) == "not measured", res.stdout
    assert any("not measured" in ln and "design file" in ln for ln in lines_of(res, line)), res.stdout


def test_with_a_project_file_that_names_no_design_file_a_line_is_not_measured(tmp_path):
    d = project(tmp_path, {"style.css": ".card { padding: 13px; }\n"}, design=None)
    (d / "ui-ux.json").write_text('{"app": "phone"}', encoding="utf-8")
    res = run("--line", "J1", "--project", d)
    assert result(res, "J1") == "not measured", res.stdout


def test_pure_black_needs_no_design_file(tmp_path):
    d = project(tmp_path, {"style.css": ".page {\n  color: #000;\n}\n"}, design=None)
    res = run("--app", "phone", "--line", "L1", "--project", d)
    assert result(res, "L1") == "warn", res.stdout


def test_a_design_file_with_no_space_scale_leaves_the_spacing_lines_not_measured(tmp_path):
    design = {"scales": {"radius": [4, 8]}}
    d = project(tmp_path, {"style.css": ".card {\n  padding: 13px;\n  top: 3px;\n}\n"}, design=design)
    for line in ("J1", "J2"):
        res = run("--app", "phone", "--line", line, "--project", d)
        assert result(res, line) == "not measured", res.stdout
        assert any('no scale "space"' in ln for ln in lines_of(res, line)), res.stdout


def test_a_kind_the_design_file_has_no_scale_for_is_not_measured_by_t9(tmp_path):
    design = {"scales": {"space": [4, 8]}}
    d = project(tmp_path, {"style.css": ".menu {\n  z-index: 10;\n  padding: 13px;\n}\n"}, design=design)
    res = run("--app", "phone", "--line", "T9", "--project", d)
    assert result(res, "T9") == "not measured", res.stdout
    assert any('no scale "z"' in ln and "not measured" in ln for ln in lines_of(res, "T9")), res.stdout
    assert any("padding: 13px" in ln for ln in lines_of(res, "T9")), res.stdout  # the other kinds still run


def test_a_kind_the_code_never_types_needs_no_scale(tmp_path):
    d = project(tmp_path, {"style.css": ".a {\n  padding: 8px;\n}\n"}, design={"scales": {"space": [4, 8]}})
    assert result(run("--app", "phone", "--line", "T9", "--project", d), "T9") == "pass"


def test_the_design_file_itself_is_never_a_finding(tmp_path):
    # The design file holds the raw values on purpose: odd numbers, pure black, a hand-made shadow.
    design = dict(DESIGN, notes={"padding": "13px", "color": "#000", "shadow": "0 3px 7px #000"})
    d = project(tmp_path, {"style.css": ".card {\n  padding: 8px;\n}\n"}, design=design, name="tokens.json")
    for line in LINES:
        res = run("--app", "phone", "--line", line, "--project", d)
        assert result(res, line) == "pass", (line, res.stdout)


# --- the forms a value can take ----------------------------------------------------------------------

def test_a_raw_color_is_found_in_every_form_and_named_with_its_place(tmp_path):
    files = {
        "style.css": ".a {\n  color: #123456;\n}\n",
        "index.html": '<!doctype html>\n<html>\n<head><style>\n.b { background: rgb(1, 2, 3); }\n</style></head>\n'
                      '<body>\n<p style="border-color: hsl(10, 50%, 50%)">x</p>\n'
                      '<svg><path fill="#abcdef" d="M0 0"/></svg>\n</body>\n</html>\n',
        "App.jsx": "export const A = () => (\n  <p style={{ color: '#fedcba' }}>x</p>\n);\n",
        "Card.vue": '<template>\n  <p :style="{ color: \'#a1b2c3\' }">x</p>\n</template>\n',
    }
    res = run("--app", "phone", "--line", "L15", "--project", project(tmp_path, files))
    out = lines_of(res, "L15")
    for place, value in (("style.css:2", "#123456"), ("index.html:4", "rgb(1, 2, 3)"),
                         ("index.html:7", "hsl(10, 50%, 50%)"), ("index.html:8", "#abcdef"),
                         ("App.jsx:2", "#fedcba"), ("Card.vue:2", "#a1b2c3")):
        assert any(place in ln and value in ln for ln in out), (place, res.stdout)


def test_a_definition_used_many_times_is_one_finding_at_its_own_place(tmp_path):
    css = ":root {\n  --accent: #ff6600;\n}\n.a { color: var(--accent); }\n.b { color: var(--accent); }\n"
    res = run("--app", "phone", "--line", "L15", "--project", project(tmp_path, {"style.css": css}))
    hits = [ln for ln in lines_of(res, "L15") if "--accent" in ln]
    assert len(hits) == 1 and "style.css:2" in hits[0], res.stdout


def test_a_definition_no_rule_uses_is_not_read(tmp_path):
    css = ":root {\n  --unused: #ff6600;\n  --odd: 13px;\n}\n"
    d = project(tmp_path, {"style.css": css})
    for line in ("L15", "J1"):
        assert result(run("--app", "phone", "--line", line, "--project", d), line) == "pass"


def test_each_theme_of_a_variable_is_read(tmp_path):
    css = (":root {\n  --ink: #1a1a2e;\n}\n@media (prefers-color-scheme: dark) {\n  :root {\n    --ink: #fff;\n  }\n}\n"
           ".page { color: var(--ink); }\n")
    d = project(tmp_path, {"style.css": css})
    for line in ("L15", "L1"):
        hits = lines_of(run("--app", "phone", "--line", line, "--project", d), line)
        assert any("style.css:6" in ln and "--ink: #fff" in ln for ln in hits), (line, hits)


def test_a_fallback_counts_only_when_its_variable_is_not_defined(tmp_path):
    css = ".a { padding: var(--nowhere, 13px); }\n:root { --gap: 8px; }\n.b { padding: var(--gap, 13px); }\n"
    hits = lines_of(run("--app", "phone", "--line", "J1", "--project", project(tmp_path, {"style.css": css})), "J1")
    assert len(hits) == 1 and "style.css:1" in hits[0], hits


def test_rem_is_read_at_16_and_a_negative_margin_by_its_size(tmp_path):
    css = ".a { padding: 1rem; margin-top: -8px; }\n.b { padding: 0.8rem; }\n"
    hits = lines_of(run("--app", "phone", "--line", "J1", "--project", project(tmp_path, {"style.css": css})), "J1")
    assert len(hits) == 1 and "0.8rem" in hits[0], hits


def test_a_tailwind_value_in_brackets_is_read_and_a_theme_class_is_not(tmp_path):
    html = ('<!doctype html>\n<html>\n<body>\n<div class="p-4 rounded-lg bg-brand duration-200 z-10 '
            'rounded-[6px] md:duration-[250ms] shadow-[0_3px_7px_#000] z-[999]">x</div>\n</body>\n</html>\n')
    res = run("--app", "phone", "--line", "T9", "--project", project(tmp_path, {"index.html": html}))
    out = " ".join(lines_of(res, "T9"))
    for value in ("rounded-[6px]", "duration-[250ms]", "shadow-[0_3px_7px_#000]", "z-[999]"):
        assert value in out, (value, res.stdout)
    assert "p-4" not in out and "bg-brand" not in out


def test_a_noted_exception_is_not_a_spacing_finding(tmp_path):
    css = ".a {\n  margin-top: 2px; /* exception: lines the icon up */\n  padding: 2px;\n}\n"
    hits = lines_of(run("--app", "phone", "--line", "J1", "--project", project(tmp_path, {"style.css": css})), "J1")
    assert len(hits) == 1 and "style.css:3" in hits[0], hits


def test_math_functions_percentages_and_viewport_units_are_left_alone(tmp_path):
    css = ".a { padding: calc(100% - 13px) 5% 2vw 1.5em; top: 50%; border-radius: 50%; }\n"
    d = project(tmp_path, {"style.css": css})
    for line in ("J1", "J2", "N2"):
        assert result(run("--app", "phone", "--line", line, "--project", d), line) == "pass", line


def test_a_shadow_from_the_design_file_is_clean_and_one_typed_by_hand_is_not(tmp_path):
    css = (":root {\n  --shadow-card: 0 2px 4px rgba(26,26,46,.12);\n  --shadow-odd: 0 3px 7px rgba(26, 26, 46, 0.12);\n}\n"
           ".a { box-shadow: var(--shadow-card); }\n.b { box-shadow: var(--shadow-odd); }\n"
           ".c { box-shadow: 0 2px 4px rgba(26, 26, 46, 0.12); }\n")
    hits = lines_of(run("--app", "phone", "--line", "T9", "--project", project(tmp_path, {"style.css": css})), "T9")
    places = sorted(ln.split(": ")[1] for ln in hits)
    assert places == ["style.css:3", "style.css:7"], hits


def test_a_color_typed_in_a_rule_is_raw_even_when_the_design_file_has_it(tmp_path):
    css = ":root {\n  --brand: #0a7a5c;\n}\n.a { color: var(--brand); }\n.b { color: #0A7A5C; }\n"
    hits = lines_of(run("--app", "phone", "--line", "L15", "--project", project(tmp_path, {"style.css": css})), "L15")
    assert len(hits) == 1 and "style.css:5" in hits[0] and "brand" in hits[0], hits


def test_pure_black_with_some_see_through_is_not_pure(tmp_path):
    css = (".a { background: rgba(0, 0, 0, 0.33); }\n.b { color: #000000cc; }\n.c { border-color: #fff; }\n"
           ".d { color: rgb(0 0 0); }\n")
    hits = lines_of(run("--app", "phone", "--line", "L1", "--project", project(tmp_path, {"style.css": css}, design=None)), "L1")
    assert sorted(ln.split(": ")[1] for ln in hits) == ["style.css:3", "style.css:4"], hits


def test_a_tailwind_black_or_white_with_an_opacity_is_not_pure(tmp_path):
    html = '<!doctype html>\n<html>\n<body>\n<div class="bg-black/50 text-white">x</div>\n</body>\n</html>\n'
    hits = lines_of(run("--app", "phone", "--line", "L1", "--project", project(tmp_path, {"index.html": html}, design=None)), "L1")
    assert len(hits) == 1 and "text-white" in hits[0], hits


def test_font_names_and_animation_names_are_not_colors(tmp_path):
    css = ".a { font-family: Crimson, Gold, serif; animation: red 200ms ease; transition-property: color; }\n"
    d = project(tmp_path, {"style.css": css})
    for line in ("L15", "L1"):
        assert result(run("--app", "phone", "--line", line, "--project", d), line) == "pass", line


# --- round 1: what the first review found ------------------------------------------------------------

def test_t9_leaves_out_a_noted_spacing_exception_as_j1_does(tmp_path):
    css = ".a {\n  margin-top: 2px; /* exception: lines the icon up */\n}\n"
    d = project(tmp_path, {"style.css": css})
    for line in ("J1", "T9"):
        assert result(run("--app", "phone", "--line", line, "--project", d), line) == "pass", line


def test_the_word_exception_in_a_url_is_no_note(tmp_path):
    css = '.a {\n  padding: 2px; background: url(http://x.test/exception.png);\n}\n'
    d = project(tmp_path, {"style.css": css})
    assert result(run("--app", "phone", "--line", "J1", "--project", d), "J1") == "warn"


def test_a_raw_color_variable_used_twice_over_is_one_l15_finding(tmp_path):
    css = ":root {\n  --accent: #ff6600;\n}\n.a { background: var(--accent); box-shadow: 0 0 0 2px var(--accent); }\n"
    hits = lines_of(run("--app", "phone", "--line", "L15", "--project", project(tmp_path, {"style.css": css})), "L15")
    assert len([h for h in hits if "style.css:2" in h]) == 1, hits


def test_markup_in_a_jsx_string_is_not_a_tag(tmp_path):
    jsx = "export const html = \"<div style='margin: 13px'>\";\nexport const A = () => <p style={{ margin: 8 }}>x</p>;\n"
    d = project(tmp_path, {"App.jsx": jsx})
    assert result(run("--app", "phone", "--line", "J1", "--project", d), "J1") == "pass"


def test_a_z_index_of_10_below_zero_is_not_read_as_10(tmp_path):
    d = project(tmp_path, {"style.css": ".a {\n  z-index: -10;\n}\n"})
    assert result(run("--app", "phone", "--line", "T9", "--project", d), "T9") == "warn"


# --- round 2: what the second review found ------------------------------------------------------------

def test_a_variable_name_keeps_its_case(tmp_path):
    css = ":root {\n  --Gap: 13px;\n  --colorBrand: #000;\n  --gap: 8px;\n}\n.x { padding: var(--Gap); color: var(--colorBrand); margin: var(--gap); }\n"
    d = project(tmp_path, {"style.css": css})
    assert any("style.css:2" in ln for ln in lines_of(run("--app", "phone", "--line", "J1", "--project", d), "J1"))
    assert any("style.css:3" in ln for ln in lines_of(run("--app", "phone", "--line", "L1", "--project", d), "L1"))
    hits = lines_of(run("--app", "phone", "--line", "J1", "--project", d), "J1")
    assert not any("style.css:4" in ln for ln in hits), hits


def test_a_color_whose_alpha_comes_from_a_variable_is_not_read_as_opaque(tmp_path):
    css = ":root {\n  --o: 0.4;\n}\n.a { background: rgb(0 0 0 / var(--o)); }\n"
    d = project(tmp_path, {"style.css": css})
    for line in ("L1", "L15"):
        assert result(run("--app", "phone", "--line", line, "--project", d), line) == "pass", line


def test_an_apostrophe_in_jsx_text_does_not_hide_a_tag(tmp_path):
    jsx = "export const A = () => (\n  <p>Don't <b style={{ padding: 13 }}>bold</b> it's fine</p>\n);\n"
    d = project(tmp_path, {"App.jsx": jsx})
    assert result(run("--app", "phone", "--line", "J1", "--project", d), "J1") == "warn"


def test_a_protocol_relative_url_or_a_longer_word_is_no_note(tmp_path):
    css = (".a {\n  margin: 13px; background: url(//cdn.example.test/exception.png);\n}\n"
           ".b {\n  margin: 13px; /* exceptional */\n}\n")
    hits = lines_of(run("--app", "phone", "--line", "J1", "--project", project(tmp_path, {"style.css": css})), "J1")
    assert len(hits) == 2, hits


def test_a_tailwind_class_and_a_style_property_are_named_on_their_own_line(tmp_path):
    html = '<!doctype html>\n<html>\n<body>\n<div\n  id="a"\n  class="flex p-[13px]">x</div>\n</body>\n</html>\n'
    jsx = "export const A = () => (\n  <p\n    style={{\n      color: 'red',\n      padding: 13,\n    }}\n  >x</p>\n);\n"
    d = project(tmp_path, {"index.html": html, "App.jsx": jsx})
    hits = lines_of(run("--app", "phone", "--line", "J1", "--project", d), "J1")
    assert any("index.html:6" in h for h in hits) and any("App.jsx:5" in h for h in hits), hits


def test_scroll_margins_and_a_negative_delay_are_read(tmp_path):
    css = ".a { scroll-margin-top: 13px; scroll-padding: 13px; }\n.b { animation-delay: -250ms; }\n"
    d = project(tmp_path, {"style.css": css})
    assert len(lines_of(run("--app", "phone", "--line", "J1", "--project", d), "J1")) == 2
    assert any("animation-delay" in h for h in lines_of(run("--app", "phone", "--line", "T9", "--project", d), "T9"))


def test_pure_black_and_white_in_the_newer_color_forms(tmp_path):
    css = (".a { color: oklch(0 0 0); }\n.b { color: lab(100% 0 0); }\n.c { color: hwb(0 0% 100%); }\n"
           ".d { color: color(srgb 1 1 1); }\n.e { color: hsl(0.5turn 0% 0%); }\n.f { color: oklch(0.5 0.1 200); }\n")
    hits = lines_of(run("--app", "phone", "--line", "L1", "--project", project(tmp_path, {"style.css": css}, design=None)), "L1")
    assert sorted(h.split(": ")[1] for h in hits) == ["style.css:%d" % n for n in range(1, 6)], hits


def test_a_color_inside_a_design_shadow_is_named_by_the_design_file(tmp_path):
    css = (":root {\n  --c: rgba(26, 26, 46, 0.12);\n  --card: 0 2px 4px var(--c);\n}\n.a { box-shadow: var(--card); }\n")
    d = project(tmp_path, {"style.css": css})
    for line in ("L15", "T9"):
        assert result(run("--app", "phone", "--line", line, "--project", d), line) == "pass", line


def test_a_negative_tailwind_hairline_and_off_screen_text_are_left_out(tmp_path):
    html = '<!doctype html>\n<html>\n<body>\n<div class="-mt-[1px] -top-[1px]">x</div>\n</body>\n</html>\n'
    css = ".skip { position: absolute; left: -9999px; }\n"
    d = project(tmp_path, {"index.html": html, "style.css": css})
    for line in ("J1", "J2", "T9"):
        assert result(run("--app", "phone", "--line", line, "--project", d), line) == "pass", line
