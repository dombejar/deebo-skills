"""Tests for the visual kit (HQ #12), through the CLI like test_page.py.

Run: python -m unittest discover -s skills/coordinate/tests   (from the repo root)
"""
import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
PAGE = HERE.parent / "page.py"
KIT_STATE = json.loads((HERE / "states" / "kit.json").read_text(encoding="utf-8"))
PIECES = {e["kind"]: e for e in KIT_STATE["extra"]}


def run_page(state, tmp):
    p = Path(tmp) / "in.json"
    p.write_text(json.dumps(state), encoding="utf-8")
    out = Path(tmp) / "out.html"
    r = subprocess.run([sys.executable, str(PAGE), "build", "--state", str(p), "--out", str(out)], capture_output=True, text=True)
    return r, (out.read_bytes().decode("utf-8") if r.returncode == 0 else None)


class KitTests(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = self._t.name

    def tearDown(self):
        self._t.cleanup()

    def one(self, kind, data=None, **over):
        d = copy.deepcopy(PIECES[kind]["data"] if data is None else data)
        r, page = run_page({"extra": [{"kind": kind, "title": "T", "data": d}]}, self.tmp)
        return r, page

    def refused(self, kind, data, needle):
        r, page = self.one(kind, data)
        self.assertEqual(r.returncode, 1, kind)
        self.assertIn(needle, r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_every_piece_renders_from_sample_data(self):
        self.assertEqual(len(PIECES), 19)
        for kind in PIECES:
            r, page = self.one(kind)
            self.assertEqual(r.returncode, 0, (kind, r.stderr))
            self.assertIn('<span class="pa-l" aria-hidden="true">H</span>', page, kind)

    def test_extras_continue_the_core_letters_after_the_core_sections(self):
        r, page = run_page(KIT_STATE, self.tmp)
        self.assertEqual(r.returncode, 0, r.stderr)
        letters = re.findall(r'<span class="pa-l" aria-hidden="true">(\w)</span>', page)
        self.assertEqual("".join(letters), "".join(chr(65 + i) for i in range(7 + 19)))
        self.assertLess(page.index("Tower log"), page.index("Plan structure"))
        self.assertLess(page.index("The mail app and its neighbours"), page.index('<span class="k">Tower</span>'))

    def test_no_extra_means_no_extra_panels_and_no_script(self):
        r, page = run_page({}, self.tmp)
        self.assertNotIn(">H</span>", page)
        self.assertNotIn("<script", page)

    def test_too_many_extras_refused(self):
        r, _ = run_page({"extra": [{"kind": "tree", "data": PIECES["tree"]["data"]}] * 20}, self.tmp)
        self.assertEqual(r.returncode, 1)

    def test_determinism_with_extras(self):
        a = run_page(KIT_STATE, self.tmp)[1]
        self.assertEqual(run_page(KIT_STATE, self.tmp)[1], a)

    def test_example_is_current(self):
        ex = (HERE.parent / "examples" / "kit-page.html").read_bytes().decode("utf-8").replace("\r\n", "\n")
        self.assertEqual(ex, run_page(KIT_STATE, self.tmp)[1])

    def test_contract_holds_with_every_piece(self):
        page = run_page(KIT_STATE, self.tmp)[1]
        self.assertTrue(page.startswith("<title>"))
        for tag in ("<!doctype", "<html", "<head", "<body"):
            self.assertNotIn(tag, page.lower())
        self.assertEqual(set(re.findall(r"(?:https?:)?//([A-Za-z0-9.-]+)", page)), {"fonts.googleapis.com"})
        self.assertNotIn("filter", page.split("</style>")[1])  # nothing blurs
        self.assertEqual(page.count("<script"), 2)  # what-if and the full-size view

    def test_text_in_pieces_is_escaped(self):
        evil = "<script>x()</script>"
        d = copy.deepcopy(PIECES["status_table"]["data"])
        d["rows"][0]["item"] = evil
        r, page = self.one("status_table", d)
        self.assertNotIn("<script", page)
        self.assertIn("&lt;script&gt;x()&lt;/script&gt;", page)

    # ----- one rule per piece -----
    def test_limit_bar_needs_max_source(self):
        d = copy.deepcopy(PIECES["limit_bars"]["data"])
        del d["bars"][0]["max_source"]
        self.refused("limit_bars", d, "max_source")
        d["bars"][0]["max_source"] = "  "
        self.refused("limit_bars", d, "max_source")
        self.assertIn("Max from: run plan, line 4", self.one("limit_bars")[1])

    def test_dependency_map_too_big_says_see_board(self):
        nodes = [{"id": "t-%d" % i} for i in range(9)]
        r, page = self.one("dependency_map", {"nodes": nodes, "edges": []})
        self.assertEqual(r.returncode, 0)
        self.assertIn("Too many to draw, see board", page)
        self.assertNotIn("<svg", page.split("Too many")[0].split('<h2 class="pa-t">T</h2>')[1])
        r, page = self.one("dependency_map", {"nodes": nodes[:8], "edges": [["t-0", "t-1"]]})
        self.assertIn("<svg", page.split('<h2 class="pa-t">T</h2>')[1])

    def test_dependency_map_loop_refused(self):
        self.refused("dependency_map", {"nodes": [{"id": "a"}, {"id": "b"}], "edges": [["a", "b"], ["b", "a"]]}, "loop")

    def test_gantt_needs_real_dates(self):
        for bad in ({"start": "soon"}, {"end": None}, {"end": "2026-02-30"}, {"end": "2026-10-01"}):
            d = copy.deepcopy(PIECES["gantt"]["data"])
            d["bars"][1].update(bad)
            self.refused("gantt", d, "bar")
        d = copy.deepcopy(PIECES["gantt"]["data"])
        del d["today"]
        self.refused("gantt", d, "today")
        page = self.one("gantt")[1]
        self.assertIn('class="today"', page)
        self.assertIn('class="dia"', page)

    def test_small_multiples_share_one_scale(self):
        d = copy.deepcopy(PIECES["small_multiples"]["data"])
        d["panels"][1]["max"] = 10
        self.refused("small_multiples", d, "own scale")
        d = copy.deepcopy(PIECES["small_multiples"]["data"])
        d["panels"][0]["values"].append(99)
        self.refused("small_multiples", d, "outside the shared scale")
        self.assertIn("Every panel uses the same scale: 0 to 6 tickets", self.one("small_multiples")[1])

    def test_masks_are_solid_blocks(self):
        page = self.one("annotated_screenshot")[1]
        self.assertIn('class="mask"', page)
        self.assertIn("name hidden", page)
        self.assertNotIn("blur", page.lower())

    def test_media_must_be_relative(self):
        for src in ("https://example.com/x.png", "//example.com/x.png", "/abs/x.png", "javascript:alert(1)", "", "../x.png", "a/../../x.png"):
            d = copy.deepcopy(PIECES["annotated_screenshot"]["data"])
            d["image"] = src
            self.refused("annotated_screenshot", d, "relative path")

    def test_waterfall_end_must_add_up(self):
        d = copy.deepcopy(PIECES["waterfall"]["data"])
        d["end"]["value"] = 11
        self.refused("waterfall", d, "does not equal")
        page = self.one("waterfall")[1]
        self.assertIn("−1", page)
        self.assertIn("+2", page)

    def test_sparkline_sits_next_to_its_number(self):
        page = self.one("sparkline")[1]
        self.assertRegex(page, r'<b class="sn">4 tickets</b><svg class="sp"')
        d = {"items": [{"label": "x", "values": [1]}]}
        self.refused("sparkline", d, "values")

    def test_slope_needs_two_points(self):
        self.refused("slope_chart", {"items": [{"label": "a", "a": 1}]}, "two points")

    def test_what_if_formula_is_plain_and_visible_at_rest(self):
        page = self.one("what_if")[1]
        self.assertIn('<b class="wi-out">5.0</b>', page)  # 10 / 2 at rest, no JS needed
        self.assertIn("<script>", page)
        self.assertNotIn("fetch(", page)
        self.assertNotIn("new Function", page)  # no eval in the page
        for f in ("__import__('os')", "x**9", "alert(1)", "2 // 1", "xx + 1", "(1)(2)"):
            d = copy.deepcopy(PIECES["what_if"]["data"])
            d["formula"] = f
            self.refused("what_if", d, "formula")

    def test_what_if_checks_every_step_and_keeps_fine_steps(self):
        d = copy.deepcopy(PIECES["what_if"]["data"])
        d["input"].update({"min": 0, "value": 2})  # 10 / 0 at the first step
        self.refused("what_if", d, "does not work for x = 0")
        d["input"].update({"min": 0.5, "max": 0.8, "step": 0.001, "value": 0.5})
        page = self.one("what_if", d)[1]
        self.assertIn('step="0.001"', page)
        self.assertIn('data-r="20.0;', page)
        d["input"].update({"step": 0.0001})
        self.refused("what_if", d, "steps")

    def test_what_if_select_works(self):
        d = {"label": "Plan", "input": {"type": "select", "value": 2, "options": [{"label": "Small", "value": 1}, {"label": "Big", "value": 2}]}, "formula": "x * 3"}
        page = self.one("what_if", d)[1]
        self.assertIn('data-r="3;6"', page)
        self.assertIn('<option value="2" selected>Big</option>', page)

    def test_flat_small_multiples_draw(self):
        d = {"panels": [{"label": "a", "values": [0, 0]}, {"label": "b", "values": [0, 0]}]}
        self.assertEqual(self.one("small_multiples", d)[0].returncode, 0)

    def test_dependency_map_bad_data_fails_at_any_size(self):
        nodes = [{"id": "t-%d" % i} for i in range(9)]
        self.refused("dependency_map", {"nodes": nodes, "edges": [["t-0", "t-99"]]}, "edge")
        self.refused("dependency_map", {"nodes": nodes, "edges": [["t-0", "t-1"], ["t-1", "t-0"]]}, "loop")

    def test_system_card_is_one_box(self):
        d = copy.deepcopy(PIECES["system_card"]["data"])
        d["system"] = [d["system"], d["system"]]
        self.refused("system_card", d, "exactly one box")

    def test_tree_depth_capped(self):
        node = {"label": "leaf"}
        for _ in range(4):
            node = {"label": "n", "children": [node]}
        self.refused("tree", {"root": node}, "deeper")

    def test_status_table_needs_a_real_yes_or_no(self):
        d = copy.deepcopy(PIECES["status_table"]["data"])
        d["rows"][0]["ok"] = "yes"
        self.refused("status_table", d, "ok: true or false")
        page = self.one("status_table")[1]
        self.assertIn("✓ pass", page)
        self.assertIn("✗ fail", page)

    def test_party_names_must_match(self):
        d = copy.deepcopy(PIECES["sequence_diagram"]["data"])
        d["messages"][0]["to"] = "Nobody"
        self.refused("sequence_diagram", d, "listed parties")
        d = copy.deepcopy(PIECES["swimlanes"]["data"])
        d["steps"][0]["lane"] = "Nobody"
        self.refused("swimlanes", d, "lane must be one of")
        d = copy.deepcopy(PIECES["state_diagram"]["data"])
        d["moves"][0]["to"] = "gone"
        self.refused("state_diagram", d, "listed states")

    def test_wrong_data_shape_fails_cleanly(self):
        for kind in PIECES:
            r, _ = self.one(kind, {"nonsense": 1})
            self.assertEqual(r.returncode, 1, kind)
            self.assertNotIn("Traceback", r.stderr, kind)

    # ----- never-use guard -----
    def test_every_never_use_kind_is_refused_with_the_replacement(self):
        want = {"pie": "waffle", "donut": "waffle", "sankey": "state diagram", "treemap": "tree", "sunburst": "tree",
                "circle_packing": "tree", "radar": "status table", "word_cloud": "status table", "stream_graph": "small multiples",
                "3d": "flat 2D", "dual_axis": "small multiples", "burndown": "burnup"}
        for kind, repl in want.items():
            r, _ = run_page({"extra": [{"kind": kind, "data": {}}]}, self.tmp)
            self.assertEqual(r.returncode, 1, kind)
            self.assertIn("never-use", r.stderr, kind)
            self.assertIn(repl, r.stderr, kind)
        for spelled in ("Pie Chart", "dual-axis", "Word Cloud", "pie_chart"):
            r, _ = run_page({"extra": [{"kind": spelled, "data": {}}]}, self.tmp)
            self.assertIn("never-use", r.stderr, spelled)

    def test_unknown_kind_refused(self):
        r, _ = run_page({"extra": [{"kind": "bubble", "data": {}}]}, self.tmp)
        self.assertEqual(r.returncode, 1)
        self.assertIn("unknown kit kind", r.stderr)


class LadderTests(unittest.TestCase):
    def test_each_update_type_maps_to_real_pieces(self):
        sys.path.insert(0, str(HERE.parent))
        import ladder
        import kit
        self.assertEqual(ladder.pick("handoff")[0], "sequence_diagram")
        self.assertEqual(ladder.pick("why waiting"), ["dependency_map"])
        self.assertEqual(ladder.pick("scope-change"), ["waterfall"])
        self.assertEqual(ladder.pick("explore"), ["what_if", "interactive"])
        self.assertEqual(ladder.pick("screen change"), ["screens", "before_after"])
        for names in ladder.LADDER.values():
            self.assertNotIn("video", names)  # a video comes only when Dom asks, so the ladder never offers one
            for n in names:
                self.assertTrue(n in kit.KINDS or n in ladder.CORE or n in ladder.EXPLAINER, n)
        out = subprocess.run([sys.executable, "-I", str(HERE.parent / "ladder.py"), "screen_change"], capture_output=True, text=True).stdout
        self.assertEqual(out.split(), ["screens", "before_after"])
        out = subprocess.run([sys.executable, "-I", str(HERE.parent / "ladder.py"), "explore"], capture_output=True, text=True).stdout
        self.assertEqual(out.split(), ["what_if", "interactive:explainer"])
        with self.assertRaises(ValueError):
            ladder.pick("gossip")


if __name__ == "__main__":
    unittest.main()
