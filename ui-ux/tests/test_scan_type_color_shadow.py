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
