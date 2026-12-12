"""drawing.py, the drawing-set library, and the worked example built through it (HQ #276)."""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import drawing  # noqa: E402
from drawing import Doc, Pair, Section, Sheet, Svg, Table, interface_table, page, seq  # noqa: E402

DOC = Doc(prefix="ZZ-T", title="Test set", rev="C", date="2030-02-03")


def load_example():
    spec = importlib.util.spec_from_file_location("drawing_set_example", HERE / "example" / "example.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def polyline_points(svg):
    return [tuple(map(float, p.split(","))) for p in re.search(r'<polyline points="([^"]+)"', svg).group(1).split()]


def polygons(svg):
    return [[tuple(map(float, p.split(","))) for p in m.split()] for m in re.findall(r'<polygon points="([^"]+)"', svg)]


def a_sheet(n=1, wide=True):
    g = Svg(200, 100, "a test drawing %d" % n)
    g.box(10, 10, 80, 40, "1.0", "Part")
    return Sheet("Sheet %d" % n, g.out(), "Caption %d." % n, wide=wide)


# ---------------- Svg ----------------

def test_a_line_stops_short_under_its_arrowhead_and_the_tip_stays_on_the_point():
    g = Svg(200, 100, "x")
    g.line([(0, 0), (100, 0)])
    svg = g.out()
    assert polyline_points(svg)[-1] == (95.0, 0.0)
    (head,) = polygons(svg)
    assert head[0] == (100.0, 0.0)


def test_a_line_with_both_heads_is_cut_at_both_ends():
    g = Svg(200, 100, "x")
    g.line([(0, 50), (0, 0)], both=True)
    svg = g.out()
    pts = polyline_points(svg)
    assert pts[0] == (0.0, 45.0) and pts[-1] == (0.0, 5.0)
    assert sorted(h[0] for h in polygons(svg)) == [(0.0, 0.0), (0.0, 50.0)]


def test_a_line_with_no_head_is_not_cut():
    g = Svg(200, 100, "x")
    g.line([(0, 0), (100, 0)], head=False)
    svg = g.out()
    assert polyline_points(svg) == [(0.0, 0.0), (100.0, 0.0)]
    assert polygons(svg) == []


def test_text_is_escaped_and_raw_text_is_not():
    g = Svg(200, 100, 'a "label" & <more>')
    g.text(0, 0, "<b> & c")
    g.text(0, 0, '<tspan class="n">1</tspan>', rawt=True)
    svg = g.out()
    assert "&lt;b&gt; &amp; c" in svg
    assert '<tspan class="n">1</tspan>' in svg
    assert 'aria-label="a &quot;label&quot; &amp; &lt;more&gt;"' in svg


def test_every_drawing_has_a_viewbox_and_a_min_width_and_the_template_sets_it_to_full_width():
    svg = Svg(1200, 400, "x").out()
    assert 'viewBox="0 0 1200 400"' in svg
    assert "min-width:1080px" in svg
    assert 'min-width:500px' in Svg(1200, 400, "x", minw=500).out()
    assert re.search(r"\.dg\{[^}]*width:100%", drawing.TEMPLATE.read_text(encoding="utf-8"))


def test_a_final_state_has_a_double_ring():
    g = Svg(200, 100, "x")
    g.state(0, 0, 80, 30, "Done", final=True)
    assert g.out().count("<rect") == 2


def test_seq_refuses_an_item_it_does_not_know():
    with pytest.raises(ValueError, match="unknown sequence item 'arrow'"):
        seq(400, 200, [(50, ["A"], 0), (250, ["B"], 0)], [("arrow", 0, 1, 100, "1", "hi")], "x")


# ---------------- page ----------------

def build(sections, **kw):
    return page(heading="H", lede="L", doc=DOC, sections=sections, **kw)


def test_the_title_block_carries_the_prefix_rev_date_and_sheet_count_it_was_given():
    out = build([Section("1.0 A", "A", parts=[a_sheet(1), a_sheet(2)]), Section("2.0 B", "B", parts=[a_sheet(3)])])
    for n in (1, 2, 3):
        assert "<b>ZZ-T-%03d</b>" % n in out
        assert "<b>%d of 3</b>" % n in out
    assert out.count("<b>C</b>") == 4  # three sheets and the doc block
    assert out.count("<b>2030-02-03</b>") == 4
    assert "<b>ZZ-T-000</b>" in out
    assert "HQ-NB" not in out and "2026-12-10" not in out


def test_a_set_of_any_length_numbers_its_sheets_in_page_order():
    for n in (1, 3, 9):
        out = build([Section("1.0 A", "A", parts=[a_sheet(i) for i in range(1, n + 1)])])
        assert re.findall(r'<span class="fno">FIG (\d+)</span>', out) == [str(i) for i in range(1, n + 1)]
        assert "<b>%d of %d</b>" % (n, n) in out


def test_a_pair_counts_as_two_sheets_side_by_side():
    out = build([Section("1.0 A", "A", parts=[a_sheet(1), Pair(a_sheet(2, wide=False), a_sheet(3, wide=False))])])
    assert '<div class="two">' in out
    assert "<b>3 of 3</b>" in out
    assert out.count("Swipe sideways") == 1  # only the wide sheet


def test_tables_are_numbered_apart_from_sheets():
    t = interface_table([("I-01", "A", "B", "data", "daily")])
    out = build([Section("1.0 A", "A", parts=[a_sheet(1), t, Table("Other", ["X", "Y"], [("1", "2")])])])
    assert "TABLE 1</span><span class=\"ft\">Interfaces" in out
    assert "TABLE 2</span><span class=\"ft\">Other" in out
    assert '<td class="id">I-01</td>' in out
    assert "<b>1 of 1</b>" in out


def test_no_slot_survives_and_text_that_looks_like_a_slot_is_left_alone():
    out = build([Section("1.0 A", "A {{BODY}}", parts=[a_sheet(1)])], foot="see {{FOOT}}")
    assert not re.search(r"\{\{(TITLE|SEARCH|KICKER|HEADING|LEDE|DOC|QUESTIONS|BODY|FOOT)\}\}", out.replace("A {{BODY}}", "").replace("see {{FOOT}}", ""))
    assert out.count("A {{BODY}}") == 1 and out.count("see {{FOOT}}") == 1


def test_a_template_slot_the_page_does_not_fill_is_an_error(tmp_path):
    tpl = tmp_path / "t.html"
    tpl.write_text(drawing.TEMPLATE.read_text(encoding="utf-8").replace("{{FOOT}}", "{{FOOT}}{{EXTRA}}"), encoding="utf-8")
    with pytest.raises(ValueError, match="EXTRA"):
        build([Section("1.0 A", "A", parts=[a_sheet(1)])], template=tpl)


def test_questions_come_first_numbered_and_none_means_no_box():
    out = build([Section("1.0 A", "A", parts=[a_sheet(1)])], questions=[("Q one?", "detail"), ("Q two?", "more")])
    assert out.index("Waiting on your yes") < out.index("1.0 A")
    assert "2 questions." in out
    assert "Waiting on your yes" not in build([Section("1.0 A", "A", parts=[a_sheet(1)])])


def test_a_part_of_the_wrong_kind_is_refused():
    with pytest.raises(TypeError, match="Sheet, Pair, Table or HTML string"):
        build([Section("1.0 A", "A", parts=[42])])


def test_page_text_is_escaped():
    out = page(heading="<script>x</script>", lede="a & b", doc=DOC, sections=[Section("1.0 A", "A", parts=[a_sheet(1)])])
    assert "<script>x</script>" not in out
    assert "&lt;script&gt;" in out and "a &amp; b" in out


# ---------------- the worked example ----------------

def test_the_example_builds_end_to_end(tmp_path):
    ex = load_example()
    ex.main([str(tmp_path / "out" / "index.html")])
    out = (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    assert out.startswith("<!DOCTYPE html>")
    assert "{{" not in out
    assert re.findall(r'<span class="fno">FIG (\d+)</span>', out) == ["1", "2", "3", "4", "5"]
    assert "<b>EX-TL-005</b>" in out and "<b>5 of 5</b>" in out
    assert out.count('<svg class="dg"') == 5


def test_a_copy_of_the_example_outside_the_skill_finds_the_library_through_drawing_set_dir(tmp_path):
    import os
    import shutil
    import subprocess
    job = tmp_path / "job"
    job.mkdir()
    shutil.copy(HERE / "example" / "example.py", job / "build.py")
    env = {k: v for k, v in os.environ.items() if k != "DRAWING_SET_DIR"}
    res = subprocess.run([sys.executable, "-I", str(job / "build.py"), str(job / "out.html")], capture_output=True, text=True, env=env)
    assert res.returncode != 0
    assert "set DRAWING_SET_DIR" in res.stderr
    res = subprocess.run([sys.executable, "-I", str(job / "build.py"), str(job / "out.html")], capture_output=True, text=True,
                         env=dict(env, DRAWING_SET_DIR=str(HERE)))
    assert res.returncode == 0, res.stderr
    assert "<b>5 of 5</b>" in (job / "out.html").read_text(encoding="utf-8")
