"""Tests for the page builder, through its entry point (the CLI) and its output only.

Run: python -m unittest discover -s skills/coordinate/tests   (from the repo root)
"""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
PAGE = HERE.parent / "page.py"
STATES = HERE / "states"
SECTIONS = ["Right now", "Run roadmap", "Tickets", "Progress", "Screens", "Tower log", "Known limits"]


def build(state_path, out_dir):
    out = Path(out_dir) / (Path(state_path).stem + ".html")
    subprocess.run([sys.executable, str(PAGE), "build", "--state", str(state_path), "--out", str(out)], check=True)
    return out.read_bytes().decode("utf-8")


def build_dict(state, out_dir):
    p = Path(out_dir) / "inline.json"
    p.write_text(json.dumps(state), encoding="utf-8")
    return build(p, out_dir)


class PageTests(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = self._t.name
        self.pages = {p.stem: build(p, self.tmp) for p in sorted(STATES.glob("*.json"))}
        self.assertGreaterEqual(len(self.pages), 3)

    def tearDown(self):
        self._t.cleanup()

    def test_every_section_appears_in_order(self):
        for name, page in self.pages.items():
            pos = [page.find('<h2 class="pa-t">%s</h2>' % s) for s in SECTIONS]
            self.assertTrue(all(p >= 0 for p in pos), (name, pos))
            self.assertEqual(pos, sorted(pos), name)
            self.assertIn("Tower</span>", page)

    def test_needs_you_pill_only_when_items_exist(self):
        self.assertIn("Needs you: 1", self.pages["busy"])
        self.assertIn("Needs you: 2", self.pages["hostile"])
        self.assertNotIn("Needs you", self.pages["quiet"])
        self.assertNotIn('class="pill"', self.pages["quiet"])

    def test_stuck_ticket_shows_stuck_and_reason(self):
        busy = self.pages["busy"]
        self.assertIn("STUCK", busy)
        self.assertIn("Two ways to open a draft. Dom must choose one.", busy)
        self.assertIn("card bad", busy)
        self.assertNotIn("STUCK", self.pages["quiet"])

    def test_wip_limit_shown_and_over_limit_flagged(self):
        self.assertIn("1 / limit 2", self.pages["busy"])
        self.assertIn("Over the limit.", self.pages["hostile"])
        self.assertNotIn("Over the limit.", self.pages["busy"])

    def board(self, state):
        h = build_dict(state, self.tmp)
        return h[h.index('aria-label="Tickets"'):h.index("</section>", h.index('aria-label="Tickets"'))]

    def test_a_whole_number_wip_limit_draws_the_board_as_before(self):
        state = {"wip_limit": 1, "tickets": [
            {"id": "a-1", "title": "One", "state": "building", "model": "opus", "effort": "high"},
            {"id": "a-2", "title": "Two", "state": "building"},
            {"id": "a-3", "title": "Three", "state": "done"}]}
        before = (  # page.py's board before 49c2, byte for byte
            'aria-label="Tickets"><div class="pa-h"><span class="pa-l" aria-hidden="true">C</span><h2 class="pa-t">Tickets</h2><span class="pa-m">this run · 3</span></div>'
            '<div class="pa-b"><div class="board"><div class="col"><div class="col-h"><span>To build</span><span class="cnt">0</span></div><ul class="cards"><li class="empty">none</li></ul></div>'
            '<div class="col"><div class="col-h"><span>Building</span><span class="cnt over">2 / limit 1</span></div><ul class="cards"><li class="card"><span class="tid">a-1</span> One'
            '<span class="who">not assigned</span><span class="who">Model: opus, high effort</span></li><li class="card"><span class="tid">a-2</span> Two<span class="who">not assigned</span></li></ul></div>'
            '<div class="col"><div class="col-h"><span>Review</span><span class="cnt">0</span></div><ul class="cards"><li class="empty">none</li></ul></div>'
            '<div class="col"><div class="col-h"><span>Done</span><span class="cnt">1</span></div><ul class="cards"><li class="card good"><span class="tid">a-3</span> Three<span class="who">not assigned</span></li></ul></div></div>'
            '<p class="wip over">Work in progress: <b>2 of 1</b> building. Over the limit.</p></div>')
        self.assertEqual(self.board(state), before)

    def test_a_limit_per_model_shows_each_tier_and_flags_the_one_over(self):
        b = lambda i, m: {"id": i, "title": "T", "state": "building", "model": m, "effort": "low"}
        state = {"wip_limit": {"haiku": 2, "sonnet": 2, "opus": 2},  # no fable: it means 1
                 "tickets": [b("a-1", "opus"), b("a-2", "opus"), b("a-3", "fable"), b("a-4", "fable"), {"id": "a-5", "title": "T", "state": "building"}]}
        h = self.board(state)
        self.assertIn('<span>opus</span><span class="cnt">2 / limit 2</span>', h)
        self.assertIn('<span>haiku</span><span class="cnt">0 / limit 2</span>', h)
        self.assertIn('<span class="over">fable</span><span class="cnt over">2 / limit 1, over</span>', h)
        self.assertIn('<span>no model</span><span class="cnt">1</span>', h)
        self.assertLess(h.index("<span>haiku<"), h.index("<span>sonnet<"))  # lowest model first
        self.assertLess(h.index("<span>opus<"), h.index(">fable<"))
        self.assertIn('<span class="cnt over">5</span>', h)
        self.assertIn('<p class="wip over">Work in progress: <b>5</b> building. Over the limit: fable.</p>', h)
        state["tickets"].pop(3)
        h = self.board(state)
        self.assertNotIn("over", h)
        self.assertIn('<p class="wip">Work in progress: <b>4</b> building.</p>', h)
        self.assertIn('<span>fable</span><span class="cnt">1 / limit 1</span>', h)

    def test_a_bad_limit_per_model_is_refused(self):
        for bad in ({"gpt": 1}, {"Opus": 1}, {"opus": 1.5}, {"opus": True}, {"opus": -1}, {"opus": "2"}, True, -1, []):
            p = Path(self.tmp) / "bad.json"
            p.write_text(json.dumps({"wip_limit": bad}), encoding="utf-8")
            r = subprocess.run([sys.executable, str(PAGE), "build", "--state", str(p), "--out", str(Path(self.tmp) / "x.html")], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, bad)
            self.assertIn("wip_limit", r.stderr, bad)
            self.assertNotIn("Traceback", r.stderr, bad)

    def test_same_state_same_bytes(self):
        for p in sorted(STATES.glob("*.json")):
            self.assertEqual(build(p, self.tmp), self.pages[p.stem])

    def test_artifact_contract(self):
        for name, page in self.pages.items():
            self.assertTrue(page.startswith("<title>"), name)
            self.assertLess(page.index("<title>"), page.index('<meta name="claude:viewport-fit-sides" content="cover">'))
            self.assertLess(page.index('<meta name="claude:viewport-fit-sides"'), page.index("<style>"))
            for tag in ("<!doctype", "<html", "<head", "<body"):
                self.assertNotIn(tag, page.lower(), (name, tag))
            hosts = set(re.findall(r"(?:https?:)?//([A-Za-z0-9.-]+)", page))
            fake = {"example.com", "claude.ai"}  # media URLs the sample state passes through, and explainer links (not loaded)
            self.assertEqual(hosts - fake, {"fonts.googleapis.com"}, name)
            self.assertIn("prefers-color-scheme: dark", page)
            self.assertIn(':root[data-theme="dark"]', page)
            self.assertIn("prefers-reduced-motion", page)
            self.assertIn("safe-area-inset-left", page)
            self.assertIn("background:var(--bg)", page)

    def test_text_is_escaped(self):
        page = self.pages["hostile"]
        self.assertNotIn("<script", page)
        self.assertNotIn("<img", page)  # no stills with a usable image; hostile title not injected
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertIn("&lt;script&gt;park()&lt;/script&gt;", page)
        self.assertNotIn("<b>bold", page)

    def test_no_video_frame_and_no_image_note(self):
        for name, page in self.pages.items():
            self.assertNotIn("<video", page, name)
            self.assertNotIn("no video yet", page, name)
        self.assertIn("no image", self.pages["busy"])

    def test_no_stills_gives_one_line(self):
        page = self.pages["quiet"]
        self.assertIn('<p class="empty">No screenshots yet.</p>', page)
        self.assertNotIn('class="story"', page)

    def test_three_tickets_three_cards_with_own_stills(self):
        state = {"tickets": [{"id": "a-1", "title": "One", "state": "done"}, {"id": "a-2", "title": "Two", "state": "done"},
                             {"id": "a-3", "title": "Three", "state": "done"}, {"id": "a-4", "title": "No shots", "state": "done"}],
                 "stills": [{"image": "m/%d.png" % i, "ticket": "a-%d" % (1 + i % 3), "caption": "cap %d" % i} for i in range(6)]}
        page = build_dict(state, self.tmp)
        cards = re.findall(r'<div class="scr">(.*?)</ol></div>', page, re.S)
        self.assertEqual(len(cards), 3)
        for k, c in enumerate(cards, 1):
            self.assertIn('<span class="tid">a-%d</span>' % k, c)
            self.assertEqual(sorted(re.findall(r'src="m/(\d)\.png"', c)), sorted(str(i) for i in range(6) if 1 + i % 3 == k))
        self.assertNotIn("a-4</span> No shots</h3>", page)

    def test_stills_without_a_ticket_go_in_a_last_card(self):
        page = build_dict({"tickets": [{"id": "a-1", "title": "One", "state": "done"}], "stills": [{"image": "m/x.png", "caption": "loose"}]}, self.tmp)
        self.assertIn("Other screens", page)

    def test_still_ticket_must_exist(self):
        p = Path(self.tmp) / "bad.json"
        p.write_text(json.dumps({"tickets": [{"id": "a-1", "state": "done"}], "stills": [{"image": "m/x.png", "ticket": "zz"}]}), encoding="utf-8")
        r = subprocess.run([sys.executable, "-I", str(PAGE), "build", "--state", str(p), "--out", str(Path(self.tmp) / "x.html")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("stills[0].ticket", r.stderr)

    XSTATE = {
        "tickets": [{"id": "a-1", "title": "One", "state": "done"}, {"id": "a-2", "title": "Two", "state": "done"}, {"id": "a-3", "title": "Three", "state": "done"}],
        "stills": [{"image": "m/s.png", "ticket": "a-1", "caption": "A still"}],
        "explainers": [
            {"ticket": "a-1", "image": "m/e1.png", "title": "Explain one", "line": "Line one.", "url": "https://claude.ai/artifact/abc-1"},
            {"ticket": "a-1", "image": "m/e2.png", "title": "Explain two", "line": "Line two.", "url": "https://claude.ai/code/artifact/abc-2"},
            {"image": "m/e3.png", "title": "Explain run", "line": "Line run.", "url": "https://claude.ai/artifact/abc-3"},
            {"ticket": "a-3", "title": "No stills here", "url": "https://claude.ai/artifact/abc-4"},
        ],
    }

    def explainer_fail(self, state):
        p = Path(self.tmp) / "xbad.json"
        p.write_text(json.dumps(state), encoding="utf-8")
        r = subprocess.run([sys.executable, "-I", str(PAGE), "build", "--state", str(p), "--out", str(Path(self.tmp) / "xbad.html")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        return r.stderr

    def test_explainer_cards_sit_in_the_right_places(self):
        page = build_dict(self.XSTATE, self.tmp)
        screens = page[page.index('<h2 class="pa-t">Screens</h2>'):page.index('<h2 class="pa-t">Tower log</h2>')]
        cards = re.findall(r'<div class="scr( run)?"><h3 class="scr-t">(.*?)</h3>(.*?)(?=<div class="scr|</div></div></section>)', screens, re.S)
        self.assertEqual([c[0] for c in cards], [" run", "", ""])  # run-wide first, then a-1, then a-3 (no stills, still a card)
        self.assertIn("Explainers for the whole run", cards[0][1])
        self.assertIn('class="tid">a-1</span>', cards[1][1])
        self.assertIn('class="tid">a-3</span>', cards[2][1])
        self.assertEqual(re.findall(r'<b class="xt">(.*?)</b>', cards[0][2]), ["Explain run"])
        self.assertEqual(re.findall(r'<b class="xt">(.*?)</b>', cards[1][2]), ["Explain one", "Explain two"])
        self.assertEqual(re.findall(r'<b class="xt">(.*?)</b>', cards[2][2]), ["No stills here"])
        self.assertLess(cards[1][2].index("Explain two"), cards[1][2].index('<ol class="story">'))  # explainers above the stills
        self.assertNotIn("<ol", cards[2][2])
        one = cards[1][2]
        self.assertIn("Line one.", one)
        self.assertIn('src="m/e1.png"', one)
        self.assertIn('<a class="xl" href="https://claude.ai/artifact/abc-1" target="_blank" rel="noopener" aria-label="Open explainer: Explain one">Open explainer</a>', one)
        self.assertIn('href="https://claude.ai/code/artifact/abc-2" target="_blank" rel="noopener"', one)
        self.assertEqual(page.count('class="xl"'), 4)

    def test_explainer_picture_opens_full_size(self):
        page = build_dict(self.XSTATE, self.tmp)
        self.assertIn('data-zoom aria-label="Open full size: Explain one"><img src="m/e1.png" alt="Explain one"', page)
        self.assertEqual(page.count('aria-label="Open full size: Explain run"'), 1)
        self.assertIn("<dialog", page)

    def test_explainer_only_run_still_draws_the_screens_panel(self):
        page = build_dict({"explainers": [{"image": "m/e.png", "title": "Only one", "url": "https://claude.ai/artifact/abc"}]}, self.tmp)
        self.assertIn("Explainers for the whole run", page)
        self.assertNotIn("No screenshots yet", page)

    def test_explainer_url_must_be_an_artifact_link(self):
        for bad in ("https://example.com/artifact/x", "http://claude.ai/artifact/x", "https://claude.ai/artifact/", "https://claude.ai.evil.com/artifact/x",
                    "javascript:alert(1)", "https://claude.ai/chat/x", "", None):
            st = json.loads(json.dumps(self.XSTATE))
            st["explainers"][1]["url"] = bad
            err = self.explainer_fail(st)
            self.assertIn("explainers[1].url", err, bad)

    def test_explainer_ticket_must_exist(self):
        st = json.loads(json.dumps(self.XSTATE))
        st["explainers"][2]["ticket"] = "zz"
        self.assertIn("explainers[2].ticket", self.explainer_fail(st))

    def test_explainer_image_must_be_relative(self):
        st = json.loads(json.dumps(self.XSTATE))
        st["explainers"][0]["image"] = "https://example.com/x.png"
        self.assertIn("explainers[0].image", self.explainer_fail(st))

    def test_no_latest_video_slot_on_the_page(self):
        for name, page in self.pages.items():
            self.assertNotIn("latest video", page.lower(), name)
            self.assertNotIn("<video", page, name)
            self.assertNotIn('class="vid', page, name)

    def test_every_picture_opens_full_size_with_alt_and_mask(self):
        state = {"tickets": [{"id": "a-1", "title": "One", "state": "done"}],
                 "stills": [{"image": "m/s.png", "ticket": "a-1", "caption": "A still caption"}],
                 "extra": [{"kind": "annotated_screenshot", "data": {"image": "m/a.png", "alt": "Annot alt", "callouts": [{"x": 1, "y": 2, "text": "c"}],
                                                                    "masks": [{"x": 5, "y": 5, "w": 10, "h": 10, "label": "hide me"}]}},
                           {"kind": "before_after", "data": {"before": "m/b.png", "after": "m/c.png", "alt": "BA alt",
                                                             "masks": [{"x": 5, "y": 5, "w": 10, "h": 10, "label": "hide ba"}]}}]}
        page = build_dict(state, self.tmp)
        stages = re.findall(r'<div class="stage" role="button" tabindex="0" data-zoom aria-label="Open full size: ([^"]*)">(.*?)</div>', page, re.S)
        self.assertEqual([a for a, _ in stages], ["A still caption", "Annot alt", "Before: BA alt", "After: BA alt"])
        for alt, inner in stages[1:]:  # the dialog script copies the whole stage, so the mask inside it travels along
            self.assertIn('class="mask"', inner, alt)
        for alt, inner in stages:
            self.assertIn('alt="%s"' % alt, inner)
        self.assertIn("<dialog", page)
        self.assertIn("showModal", page)
        self.assertNotRegex(page, r"object-fit\s*:\s*cover")

    def test_log_newest_first(self):
        busy = self.pages["busy"]
        self.assertLess(busy.index("18:40"), busy.index("17:55"))
        self.assertLess(busy.index("17:55"), busy.index("17:10"))

    def test_roadmap_has_builder_lines_gates_and_marker(self):
        busy = self.pages["busy"]
        self.assertIn("you are here", busy)
        for s in ("builder-1", "builder-2", "G1", "G2", "G3", "not assigned yet"):
            self.assertIn(s, busy)
        self.assertEqual(busy.count('class="lane l'), 2)
        self.assertIn("+1 more", self.pages["hostile"])  # 6 unassigned, spur shows 5

    def roadmap(self, tickets):
        page = build_dict({"tickets": tickets, "phases": {"current": "Build"}}, self.tmp)
        svg = re.search(r'<svg class="fm" viewBox="0 0 (\d+) (\d+)"[^>]*aria-label="([^"]*)">(.*?)</svg>', page)
        return page, int(svg.group(2)), svg.group(3), svg.group(4)

    def stop_y(self, svg, tid):  # y of the stop whose id label reads tid
        return int(re.search(r'<text[^>]*x="\d+" y="(\d+)"[^>]*>(?:<tspan class="b">)?%s<' % re.escape(tid), svg).group(1))

    def test_roadmap_folds_done_lanes_in_a_big_run(self):  # HQ #22: 15 tickets, 13 builders, 12 done
        owners = ["b%d" % (i // 2 if i < 4 else i - 2) for i in range(12)]  # 10 builders hold the 12 done tickets
        tickets = [{"id": "d%02d" % i, "owner": o, "state": "done"} for i, o in enumerate(owners)]
        tickets += [{"id": "live%d" % i, "owner": "live-b%d" % i, "state": "building"} for i in range(3)]
        page, h, aria, svg = self.roadmap(tickets)
        self.assertLessEqual(h, 500)
        self.assertEqual(svg.count('class="lane l'), 4)  # 3 live lanes and one Done line
        self.assertEqual(svg.count('class="lane l2"'), 1)  # grey is the Done line's alone
        self.assertIn(">Done: 12<", svg)
        self.assertIn(">from 10 builders<", svg)
        done_top = min(self.stop_y(svg, t["id"]) for t in tickets[:10])
        self.assertIn(">+2 more<", svg)  # 10 Done stops drawn; d10 and d11 are named in the label only
        self.assertNotIn(">d11<", svg)
        for i in range(3):
            self.assertLess(self.stop_y(svg, "live%d" % i), done_top)
            self.assertIn("live%d building" % i, aria)
            self.assertIn("<b>live%d building</b> (live-b%d)" % (i, i), page)  # named above the map too
        for t in tickets[:12]:
            self.assertIn("%s done" % t["id"], aria)
        self.assertIn("One line per builder at work", page)
        self.assertIn("Done work: one grey line", page)

    def test_roadmap_stuck_stays_red_in_a_big_run(self):
        tickets = [{"id": "d%d" % i, "owner": "b%d" % i, "state": "done"} for i in range(8)]
        tickets += [{"id": "s1", "owner": "b0", "state": "stuck"}, {"id": "s2", "owner": "sb", "state": "stuck"}]
        page, h, aria, svg = self.roadmap(tickets)
        self.assertEqual(svg.count('class="ring"'), 2)
        for tid in ("s1", "s2"):
            self.assertRegex(svg, r'<text class="rd"[^>]*><tspan class="b">%s<' % tid)
            self.assertIn("%s stuck" % tid, aria)
            self.assertIn('<b style="color:var(--red)">%s stuck</b>' % tid, page)
        self.assertIn("d0 done; s1 stuck", aria)  # b0 has live work, so its done ticket stays on its own lane
        self.assertIn(">Done: 7<", svg)
        self.assertIn(">from 7 builders<", svg)
        tickets.append({"id": "s3", "state": "stuck"})  # stuck with no owner: on the spur, and named in words too
        page = self.roadmap(tickets)[0]
        self.assertIn('<b style="color:var(--red)">s3 stuck</b> (not assigned)', page)

    def test_roadmap_small_run_is_unchanged(self):
        tickets = [{"id": "a", "owner": "b1", "state": "done"}, {"id": "b", "owner": "b2", "state": "done"}, {"id": "c", "owner": "b3", "state": "building"}]
        page, h, aria, svg = self.roadmap(tickets)
        self.assertEqual(h, 170 + 78 * 2 + 62)  # one lane per builder, as before HQ #22
        self.assertEqual(svg.count('class="lane l'), 3)
        self.assertNotIn("Done:", svg)
        self.assertNotIn("Live now", page)
        self.assertIn("One line per builder</span>", page)

    def test_bad_state_is_refused(self):
        with self.assertRaises(subprocess.CalledProcessError):
            build_dict({"tickets": [{"id": "z", "state": "wat"}]}, self.tmp)

    def test_bad_input_fails_cleanly_and_keeps_old_page(self):
        out = Path(self.tmp) / "keep.html"
        out.write_text("OLD PAGE", encoding="utf-8")
        for bad in ({"tickets": ["oops"]}, {"wip_limit": "two"}, {"progress": {"done": "x"}}, [1]):
            p = Path(self.tmp) / "bad.json"
            p.write_text(json.dumps(bad), encoding="utf-8")
            r = subprocess.run([sys.executable, str(PAGE), "build", "--state", str(p), "--out", str(out)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, bad)
            self.assertNotIn("Traceback", r.stderr, bad)
            self.assertEqual(out.read_text(encoding="utf-8"), "OLD PAGE")

    def test_non_relative_media_fails_the_build(self):
        bad = ("https://example.com/x.mp4", "//evil.example/x.mp4", "java\tscript:alert(1)", " JavaScript:alert(1)", "data:text/html,hi", "/abs.mp4", "../x.mp4")
        for src in bad:
            for state, field in (({"stills": [{"image": src}]}, "stills[0].image"),):
                p = Path(self.tmp) / "bad.json"
                p.write_text(json.dumps(state), encoding="utf-8")
                r = subprocess.run([sys.executable, "-I", str(PAGE), "build", "--state", str(p), "--out", str(Path(self.tmp) / "x.html")], capture_output=True, text=True)
                self.assertEqual(r.returncode, 1, (src, field))
                self.assertIn(field + " must be a relative path", r.stderr)

    def test_runs_under_isolated_python(self):
        r = subprocess.run([sys.executable, "-I", str(PAGE), "build", "--state", str(STATES / "quiet.json"), "--out", str(Path(self.tmp) / "iso.html")])
        self.assertEqual(r.returncode, 0)

    def test_malformed_nested_state_exits_cleanly(self):
        p = Path(self.tmp) / "bad.json"
        p.write_text(json.dumps({"progress": {"scope_history": 5}}), encoding="utf-8")
        r = subprocess.run([sys.executable, str(PAGE), "build", "--state", str(p), "--out", str(Path(self.tmp) / "x.html")], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("page.py:", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_waffle_shows_small_progress_on_big_projects(self):
        page = build_dict({"progress": {"done": 1, "total": 250}}, self.tmp)
        self.assertEqual(page.count('class="on"'), 1)

    def test_empty_state_still_builds(self):
        page = build_dict({"tickets": None, "log": None}, self.tmp)
        for s in SECTIONS:
            self.assertIn('<h2 class="pa-t">%s</h2>' % s, page)

    def _log_page(self, n):
        log = [{"time": "10:%02d" % (i % 60), "text": "entry-%03d" % i} for i in range(1, n + 1)]
        return build_dict({"log": log}, self.tmp)

    def test_log_45_shows_8_and_folds_37(self):
        page = self._log_page(45)
        main, fold = page.split('<details class="older">')
        self.assertEqual(re.findall(r"entry-\d+", main), ["entry-%03d" % i for i in range(45, 37, -1)])
        self.assertIn("<summary>Older entries (37)</summary>", fold)
        self.assertEqual(re.findall(r"entry-\d+", fold), ["entry-%03d" % i for i in range(37, 0, -1)])
        self.assertEqual(page.count("<details"), 1)
        self.assertNotIn("<details open", page)

    def test_log_8_or_fewer_has_no_fold(self):
        for n in (0, 3, 8):
            self.assertNotIn("<details", self._log_page(n))
        self.assertIn("<details", self._log_page(9))

    def test_tower_names(self):
        page = self.pages["busy"]
        self.assertEqual(page.count("Control Tower"), 1)
        self.assertTrue(page.startswith("<title>Tower: "))
        self.assertNotIn("check-in", page.lower())

    def test_slot_lines(self):
        page = self.pages["busy"]
        self.assertEqual(page.count("<tr><td><b>machine-"), 2)
        self.assertIn("<tr><td><b>machine-a</b></td><td>t-24 full suite</td><td>t-26 full suite, t-25 full suite</td></tr>", page)
        self.assertIn("<tr><td><b>machine-b</b></td><td>Idle</td><td>None</td></tr>", page)

    def test_no_slots_shows_nothing(self):
        self.assertNotIn("Test machines", self.pages["quiet"])
        self.assertNotIn('class="slots"', self.pages["quiet"])

    def test_two_suites_on_one_slot_is_refused(self):
        p = Path(self.tmp) / "two.json"
        p.write_text(json.dumps({"slots": [{"machine": "m1", "running": ["a", "b"]}]}), encoding="utf-8")
        r = subprocess.run([sys.executable, str(PAGE), "build", "--state", str(p), "--out", str(Path(self.tmp) / "two.html")], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("slots[0]", r.stderr)
        self.assertIn("one suite at a time", r.stderr)
        self.assertFalse((Path(self.tmp) / "two.html").exists())

    def test_fifth_station_is_walk_and_the_old_name_still_builds(self):
        for cur in ("Walk", "Video"):  # a live run may still hold the old name
            page = build_dict({"phases": {"current": cur}}, self.tmp)
            self.assertIn(">5 Walk</text>", page, cur)
            self.assertIn("walk passes?", page, cur)
            self.assertIn("You are here: Walk.", page, cur)
            self.assertIn("you are here: 5", page, cur)
            self.assertNotIn("5 Video", page, cur)
            self.assertNotIn("video passes?", page, cur)
        p = Path(self.tmp) / "bad.json"
        p.write_text(json.dumps({"phases": {"current": "Bogus"}}), encoding="utf-8")
        r = subprocess.run([sys.executable, str(PAGE), "build", "--state", str(p), "--out", str(Path(self.tmp) / "bad.html")], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Walk", r.stderr)
        self.assertNotIn("Video", r.stderr)  # the error names only the name to use

    def test_card_shows_model_effort_and_reason(self):
        state = {"tickets": [
            {"id": "m-1", "title": "Picked", "state": "building", "model": "fable", "effort": "high", "model_reason": "Hard <b>merge</b> & race"},
            {"id": "m-2", "title": "Plain", "state": "building", "model": "sonnet", "effort": "medium"},
        ]}
        page = build_dict(state, self.tmp)
        self.assertIn('<span class="who">Model: fable, high effort</span><span class="who">Why: Hard &lt;b&gt;merge&lt;/b&gt; &amp; race</span>', page)
        self.assertIn('<span class="who">Model: sonnet, medium effort</span></li>', page)  # no reason, no Why line
        self.assertNotIn("<b>merge", page)

    def test_card_shows_builder_size_handovers_and_red_over_the_hard_limit(self):
        state = {"tickets": [
            {"id": "s-1", "title": "Small", "state": "building", "size": 120400},
            {"id": "s-2", "title": "Past soft", "state": "building", "size": 212000, "handovers": 1},
            {"id": "s-3", "title": "Past hard", "state": "building", "size": 300001, "handovers": 2},
            {"id": "s-4", "title": "No count", "state": "building", "size_note": "1 h 40, 210 tool uses <b>"},
            {"id": "s-5", "title": "No data", "state": "building", "handovers": 0},
        ]}
        page = build_dict(state, self.tmp)
        self.assertIn('<span class="who">Size: 120,400 tokens</span></li>', page)
        self.assertIn('<span class="who">Size: 212,000 tokens, over the soft limit (200,000)</span><span class="who">Handovers: 1</span></li>', page)
        self.assertIn('<span class="why"><b>TOO BIG</b> Size: 300,001 tokens, over the hard limit (300,000)</span>'
                      '<span class="who">Handovers: 2. Too big: split it next time</span></li>', page)
        self.assertIn('<span class="who">Size: 1 h 40, 210 tool uses &lt;b&gt;</span></li>', page)
        self.assertIn('No data<span class="who">not assigned</span></li>', page)  # no size and no handover: nothing shows
        for name, p in self.pages.items():
            self.assertNotIn("Size:", p, name)
            self.assertNotIn("Handovers:", p, name)

    def test_builder_limits_come_from_the_state(self):
        state = {"builder_limits": {"soft": 50000, "hard": 80000}, "tickets": [
            {"id": "s-1", "title": "A", "state": "building", "size": 60000},
            {"id": "s-2", "title": "B", "state": "building", "size": 80000},
            {"id": "s-3", "title": "C", "state": "building", "size": 90000}]}
        page = build_dict(state, self.tmp)
        self.assertIn("Size: 60,000 tokens, over the soft limit (50,000)", page)
        self.assertIn("Size: 80,000 tokens, over the soft limit (50,000)", page)  # at the hard limit is not over it
        self.assertIn("<b>TOO BIG</b> Size: 90,000 tokens, over the hard limit (80,000)", page)

    def test_bad_builder_limits_and_sizes_are_refused(self):
        bad = [{"builder_limits": {"soft": 300, "hard": 200}}, {"builder_limits": {"soft": 0, "hard": 200}},
               {"builder_limits": {"soft": 100}}, {"builder_limits": {"soft": 1, "hard": 2, "x": 3}},
               {"builder_limits": {"soft": True, "hard": 2}}, {"builder_limits": 200000},
               {"tickets": [{"id": "x", "state": "building", "size": "200k"}]},
               {"tickets": [{"id": "x", "state": "building", "size": -1}]},
               {"tickets": [{"id": "x", "state": "building", "handovers": 1.5}]},
               {"tickets": [{"id": "x", "state": "building", "size_note": 5}]}]
        for i, state in enumerate(bad):
            p = Path(self.tmp) / "bad.json"
            p.write_text(json.dumps(state), encoding="utf-8")
            r = subprocess.run([sys.executable, str(PAGE), "build", "--state", str(p), "--out", str(Path(self.tmp) / ("bad%d.html" % i))], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0, state)
            self.assertNotIn("Traceback", r.stderr, state)
            self.assertFalse((Path(self.tmp) / ("bad%d.html" % i)).exists(), state)

    def test_card_without_model_keys_has_no_model_line(self):
        for name, page in self.pages.items():
            self.assertNotIn("Model:", page, name)

    def test_last_check_shows_date_and_time_first_in_right_now(self):
        page = build_dict({"run": {"checked": "2026-11-07 00:58"}, "right_now": "Building."}, self.tmp)
        line = '<p class="chk" data-checked="2026-11-07T00:58">Coordinator last checked: <b>Sat 7 Nov, 00:58</b><span class="chk-age"></span></p>'
        self.assertIn(line, page)
        self.assertLess(page.index(line), page.index('<p class="now">'))
        self.assertIn("chk-age", page[page.index("<script>"):])  # the age script ships only with the line

    def test_no_last_check_no_line_and_no_script(self):
        page = self.pages["quiet"]
        self.assertNotIn("Coordinator last checked", page)
        self.assertNotIn("data-checked", page)
        self.assertNotIn("document.querySelector('.chk')", page)

    def test_bad_last_check_fails_and_names_the_field(self):
        for bad in ("2026-11-07", "2026-13-01 10:00", "7 Nov 00:58", 1234):
            p = Path(self.tmp) / "bad.json"
            p.write_text(json.dumps({"run": {"checked": bad}}), encoding="utf-8")
            r = subprocess.run([sys.executable, str(PAGE), "build", "--state", str(p), "--out", str(Path(self.tmp) / "bad.html")], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertIn("run.checked", r.stderr)

    def test_example_is_current(self):
        ex = HERE.parent / "examples" / "sample-page.html"
        text = ex.read_bytes().decode("utf-8").replace("\r\n", "\n")  # git may convert line ends
        self.assertEqual(text, self.pages["busy"])


if __name__ == "__main__":
    unittest.main()
