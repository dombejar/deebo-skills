"""Tests for the run sheet, through its CLI and its output. Fake data only.

Fake keys are joined at run time, so that no key-shaped text sits in the repo.
"""
import base64
import copy
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).parent
SHEET = HERE.parent / "sheet.py"
PAGE = HERE.parent / "page.py"
FAKE = json.loads((HERE / "sheets" / "fake-run.json").read_text(encoding="utf-8"))
sys.path.insert(0, str(HERE.parent))
import sheet as sheet_mod  # noqa: E402

KEYS = {
    "anthropic": "sk-" + "ant-" + "a1" * 15,
    "aws": "AKIA" + "ABCDEFGH12345678",
    "github": "ghp" + "_" + "a1" * 15,
    "slack": "xoxb" + "-" + "1234567890-abc",
    "stripe": "sk" + "_live_" + "a1" * 10,
    "google": "AIza" + "a1" * 18,
    "hugging face": "hf" + "_" + "a1" * 15,
    "doppler": "dp" + ".st." + "a1" * 10,
    "jwt": "eyJ" + "a1" * 8 + ".eyJ" + "a1" * 8 + "." + "a1" * 5,
    "private key": "-----BEGIN RSA " + "PRIVATE KEY-----",
    "bearer": "Bearer " + "a1" * 15,
    "name=value": "pass" + "word=" + "hunter2hunter2",
    "short value": "pass" + "word=" + "hunter2",
    "name in capitals": "ANTHROPIC_API" + "_KEY=" + "abcdefgh12345678",
    "name after a word": "DB_PASS" + "WORD=" + "hunter22",
    "name with a colon": "access_tok" + "en: " + "abc123def456",
    "name in quotes": '"api_' + 'key": "' + 'abc123def456"',
    "small bearer": "bearer " + "a1" * 15,
    "aws for a session": "ASIA" + "ABCDEFGH12345678",
    "gitlab": "glpat" + "-" + "a1" * 10,
    "npm": "npm" + "_" + "a1" * 15,
    "asana": "1/" + "1" * 16 + ":" + "a1" * 16,
    "api key, letters only": "api_" + "key: " + "abcdefghijkl",
    "api key in quotes, letters only": '"Api' + 'Key": "' + 'abcdefghijkl"',
    "long letters after a colon": "sec" + "ret: " + "abcdefghijklmnop",
    "punycode email": "someone" + "@" + "example.xn--p1ai",
    "env secret key": "SECRET" + "_KEY=" + "abcdefgh12345678",
    "aws secret": "AWS_SECRET" + "_ACCESS_KEY=" + "abcdefgh12345678",
    "private key name": "PRIVATE" + "_KEY=" + "abcdefgh12345678",
    "pwd": "pw" + "d=" + "hunter22",
    "basic auth": "Authorization" + ": Basic " + "dXNlcjpwYXNzd29yZA==",
    "basic auth, letters only": "Authorization" + ": Basic " + "dXNlcjpwYXNz",
    "windows user path": "C:" + "\\Users\\" + "someone\\run\\a.md",
    "windows user path, forward slashes": "c:/" + "users/" + "someone/run",
    "mac user path": "/Users/" + "someone/run/a.md",
    "linux user path": "/home/" + "someone/run",
}
EMAIL = "someone" + "@" + "fake-mail.example"


class Sheet(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = Path(self._t.name)

    def tearDown(self):
        self._t.cleanup()

    def run_build(self, sheet, rehash=True):
        """rehash: an edited sheet gets the hash its check would carry, so only the hash tests see a stale one."""
        p, out = self.tmp / "s.json", self.tmp / "out" / "s.html"
        if rehash and isinstance(sheet, dict) and isinstance(sheet.get("check"), dict):
            sheet = dict(sheet, check=dict(sheet["check"], hash=sheet_mod.facts_hash(sheet)))
        p.write_text(json.dumps(sheet), encoding="utf-8")
        out.unlink(missing_ok=True)
        r = subprocess.run([sys.executable, str(SHEET), "build", "--sheet", str(p), "--out", str(out)], capture_output=True, text=True, encoding="utf-8")
        return r, out

    def html(self, sheet=FAKE):
        r, out = self.run_build(sheet)
        self.assertEqual(r.returncode, 0, r.stderr)
        return out.read_text(encoding="utf-8")

    def refused(self, sheet, words):
        r, out = self.run_build(sheet)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(words, r.stderr)
        self.assertFalse(out.exists(), "a refused sheet must leave no file to publish")
        return r.stderr

    def edit(self, **kw):
        s = copy.deepcopy(FAKE)
        for k, v in kw.items():
            if v is None:
                s.pop(k)
            else:
                s[k] = v
        return s

    # ---------- the shape ----------
    def test_uses_the_towers_frame_and_the_artifact_contract(self):
        h = self.html()
        self.assertTrue(h.startswith("<title>Run sheet: Fake app UI run</title>"))
        for tag in ("<!doctype", "<html", "<head", "<body"):
            self.assertNotIn(tag, h.lower())
        for part in ('class="tick-h t-top"', 'class="sa-in"', 'class="tb"', 'class="pa-l"', "prefers-color-scheme: dark"):
            self.assertIn(part, h)
        self.assertEqual(set(re.findall(r"(?:https?:)?//([A-Za-z0-9.-]+)", h)) - {"claude.ai"}, {"fonts.googleapis.com"})

    def test_panels_are_lettered_in_order_with_the_proof_panel_last(self):
        h = self.html()
        titles = re.findall(r'<span class="pa-l" aria-hidden="true">(.)</span><h2 class="pa-t">(.*?)</h2>', h)
        self.assertEqual([t[0] for t in titles], list("ABCDEFGHIJ"))
        self.assertEqual(titles[0][1], "The run in one look")
        self.assertEqual(titles[-1][1], "What was proven")

    def test_snapshot_label_carries_its_time(self):
        h = self.html()
        self.assertIn("Snapshot at 2026-11-03 18:40. It does not update.", h)
        self.refused(self.edit(as_of=None), "as_of")

    def test_same_sheet_same_bytes(self):
        self.assertEqual(self.html(), self.html())

    def test_example_is_current(self):
        ex = (HERE.parent / "examples" / "sample-sheet.html").read_bytes().decode("utf-8").replace("\r\n", "\n")
        self.assertEqual(ex, self.html())

    def test_text_is_escaped(self):
        s = copy.deepcopy(FAKE)
        s["panels"][0]["blocks"][0]["text"] = "<script>alert(1)</script>"
        h = self.html(s)
        self.assertNotIn("<script>alert", h)
        self.assertIn("&lt;script&gt;", h)

    def test_tower_link_shows_and_must_be_an_artifact_link(self):
        self.assertIn('href="%s"' % FAKE["tower"], self.html())
        self.refused(self.edit(tower="https://fake.example/x"), "tower")

    def test_a_short_diagram_keeps_its_natural_size_and_a_diagram_gets_a_swipe_hint(self):
        h = self.html()
        self.assertRegex(h, r'<svg class="kd"[^>]*style="min-width:1050px;max-width:1050px"')
        self.assertEqual(h.count('<p class="swipe">'), h.count('<svg class="kd"') - 1)  # the timeline is a list on a phone
        s = self.edit(panels=[{"title": "Words", "blocks": [{"kind": "text", "text": "No diagram."}]}])
        self.assertNotIn('<p class="swipe">', self.html(s))

    def test_a_timeline_carries_a_phone_list_with_every_milestone_and_what_is_done(self):
        h = self.html()
        items = re.findall(r"<li( class=\"todo\")?><span class=\"d\">(.*?)</span><span>(.*?)</span></li>", h.split('<ol class="tl">')[1].split("</ol>")[0])
        self.assertEqual(len(items), 8)
        self.assertEqual(items[0][1], "11/1")
        self.assertIn("✓", items[0][2])
        self.assertEqual(items[-1][0], ' class="todo"')
        self.assertNotIn("✓", items[-1][2])
        s = self.edit(panels=[{"title": "T", "blocks": [{"kind": "timeline", "data": {"milestones": [{"label": "<b>x", "date": "1"}]}}]}])
        self.assertIn("&lt;b&gt;x</span>", self.html(s))

    def test_every_block_shows_its_caption(self):
        blocks = [{"kind": "lead", "text": "x"}, {"kind": "text", "text": "x"}, {"kind": "tally", "items": [{"value": "1", "label": "x"}]},
                  {"kind": "steps", "items": [{"text": "x"}]}, {"kind": "list", "items": ["x"]}, {"kind": "needs", "items": ["x"]},
                  {"kind": "table", "heads": ["a"], "rows": [["1"]]}, {"kind": "flowchart", "data": {"steps": [{"label": "a"}, {"label": "b"}]}}]
        h = self.html(self.edit(panels=[{"title": "T", "blocks": [dict(b, caption="Cap %s <b>" % b["kind"]) for b in blocks]}]))
        for b in blocks:
            self.assertIn('<p class="cap">Cap %s &lt;b&gt;</p>' % b["kind"], h)

    def test_a_what_if_on_a_sheet_keeps_its_script(self):
        s = self.edit(panels=[{"title": "Try it", "blocks": [{"kind": "what_if", "data": {"label": "n", "formula": "x * 2", "input": {"type": "slider", "min": 1, "max": 3, "step": 1, "value": 2}, "output": {"label": "r", "unit": "", "decimals": 0}}}]}])
        self.assertIn("querySelectorAll('.wi')", self.html(s))
        self.assertNotIn("querySelectorAll('.wi')", self.html())

    # ---------- rules baked in ----------
    def test_timeline_over_the_limit_is_refused(self):
        ms = [{"label": "m%d" % i, "date": "11/%d" % i, "done": True} for i in range(1, 12)]
        for kind in ("timeline", "Timeline"):  # the kit takes a kind in any case, so the limit must too
            self.refused(self.edit(panels=[{"title": "T", "blocks": [{"kind": kind, "data": {"milestones": ms}}]}]), "up to 10 milestones")

    def test_the_kits_own_rules_still_hold(self):
        self.refused(self.edit(panels=[{"title": "T", "blocks": [{"kind": "pie", "data": {}}]}]), "never-use")
        self.refused(self.edit(panels=[{"title": "T", "blocks": [{"kind": "nope", "data": {}}]}]), "unknown kit kind")
        self.refused(self.edit(panels=[{"title": "T", "blocks": [{"data": {}}]}]), "unknown kit kind")

    def test_bad_shapes_name_the_problem(self):
        self.refused(self.edit(panels=[{"title": "T", "span": "s9", "blocks": [{"kind": "text", "text": "x"}]}]), "span")
        self.refused(self.edit(panels=[{"title": "T", "blocks": [{"kind": "table", "heads": ["a", "b"], "rows": [["1"]]}]}]), "panels[0].blocks[0]")
        self.refused(self.edit(panels=[{"title": "T", "blocks": [{"kind": "tally", "items": ["x"]}]}]), "tally item")
        self.refused(self.edit(panels=[]), "panels")
        self.refused(self.edit(written_by=None), "written_by")

    def test_must_say_what_was_proven_and_what_was_traced(self):
        self.refused(self.edit(proven=None), "proven")
        self.refused(self.edit(traced=None), "traced")
        self.refused(self.edit(proven=[], traced=[]), "proven and what was only traced")
        h = self.html()
        self.assertIn(FAKE["proven"][0], h)
        self.assertIn(html.escape(FAKE["traced"][0]), h)
        self.assertIn("ONLY READ", h)

    def test_sources_must_be_named_and_a_session_log_is_refused(self):
        self.refused(self.edit(sources=None), "sources")
        for logs in (["run-state.json", "abc123.JSONL"], ["abc123.jsonl.bak"], ["abc123.jsonl, lines 1 to 40"]):
            self.refused(self.edit(sources=logs), "session log")
        self.assertIn('The builder reports for <span class="nb">t-23</span> and <span class="nb">t-26</span>', self.html())

    def test_a_ticket_id_stays_whole_in_text_and_nothing_else_changes(self):
        s = self.edit(tower="https://claude.ai/artifact/abc-123", panels=[
            {"title": "t-1 first", "blocks": [
                {"kind": "text", "text": "See t-23, AB-7 and gpt-6-astra on 2026-11-03."},
                {"kind": "flowchart", "data": {"steps": [{"label": "t-40"}, {"label": "t-41"}]}}]}])
        h = self.html(s)
        self.assertIn(".nb { white-space:nowrap; }", h)
        for whole in ("t-1", "t-23", "AB-7"):
            self.assertIn('<span class="nb">%s</span>' % whole, h)
        self.assertIn("gpt-6-astra on 2026-11-03", h)
        self.assertIn('href="https://claude.ai/artifact/abc-123"', h)  # not inside a tag
        for svg in re.findall(r"<svg\b.*?</svg>", h, re.S):  # a span does not draw in a diagram
            self.assertNotIn('class="nb"', svg)
        self.assertRegex(h, r"<text\b[^>]*>t-40</text>")

    # ---------- who checks ----------
    def test_an_unchecked_sheet_says_draft_everywhere_a_reader_looks(self):
        h = self.html(self.edit(check=None))
        self.assertIn("Draft: no one has checked these facts", h)
        self.assertIn('<span class="k">Checked by</span><span class="v">Not checked</span>', h)
        self.assertIn("This sheet is a draft.", h)

    def test_a_checked_sheet_names_the_checker_and_what_was_fixed(self):
        h = self.html()
        self.assertNotIn("Draft:", h)
        self.assertIn('<span class="k">Checked by</span><span class="v">Reviewer, 18:55</span>', h)
        self.assertIn("Reviewer checked the facts at 18:55, and fixed 1 fact.", h)
        clean = self.html(self.edit(check={"by": "Reviewer", "at": "18:55", "fixed": 0}))
        self.assertIn("and found nothing wrong.", clean)

    def test_the_writer_cannot_check_their_own_sheet(self):
        for who in (" claude ", "The Claude"):
            self.refused(self.edit(check={"by": who, "at": "18:55", "fixed": 0}), "Someone other than the writer")

    def test_the_check_is_tied_to_the_facts_it_read(self):
        r, _ = self.run_build(FAKE, rehash=False)  # the sample's stored hash is right
        self.assertEqual(r.returncode, 0, r.stderr)
        s = copy.deepcopy(FAKE)
        s["proven"][0] = "A fact changed after the check."
        r, out = self.run_build(s, rehash=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("check.hash does not match", r.stderr)
        self.assertFalse(out.exists())
        s = copy.deepcopy(FAKE)
        s["check"].pop("hash")
        self.assertNotEqual(self.run_build(s, rehash=False)[0].returncode, 0)
        r = subprocess.run([sys.executable, str(SHEET), "hash", "--sheet", str(HERE / "sheets" / "fake-run.json")], capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), FAKE["check"]["hash"])

    def test_a_refused_build_deletes_the_older_page(self):
        p, out = self.tmp / "s.json", self.tmp / "s.html"
        out.write_text("an older page", encoding="utf-8")
        p.write_text(json.dumps(self.edit(title=EMAIL)), encoding="utf-8")
        r = subprocess.run([sys.executable, str(SHEET), "build", "--sheet", str(p), "--out", str(out)], capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(out.exists(), "a stale page must not stay where it could be published")

    def test_a_check_must_be_whole(self):
        for bad in ({"at": "18:55", "fixed": 0}, {"by": "x", "fixed": 0}, {"by": "x", "at": "1"}, {"by": "x", "at": "1", "fixed": True}, {"by": "x", "at": "1", "fixed": -1},
                    {"by": False, "at": False, "fixed": 0}, {"by": "x", "at": 1855, "fixed": 0}):
            self.refused(self.edit(check=bad), "check")

    # ---------- the scan ----------
    def test_a_key_or_email_anywhere_is_refused_and_not_echoed(self):
        for name, secret in dict(KEYS, email=EMAIL).items():
            for place in ("text", "note", "name", "source"):
                s = copy.deepcopy(FAKE)
                if place == "text":
                    s["panels"][1]["blocks"][0]["items"][0]["text"] = "See %s now." % secret
                elif place == "note":  # the kit clips this note in the drawing, so only the source scan can see all of it
                    s["panels"][3]["blocks"][0]["data"]["milestones"][0]["label"] = "x " + secret
                elif place == "name":
                    s["panels"][0]["extra " + secret] = 1
                else:
                    s["sources"].append(secret)
                r, out = self.run_build(s)
                self.assertNotEqual(r.returncode, 0, (name, place))
                self.assertIn("refused, nothing written", r.stderr, (name, place))
                self.assertNotIn(secret, r.stderr, (name, place))
                self.assertFalse(out.exists(), (name, place))

    def test_a_non_ascii_email_domain_is_refused(self):
        s = copy.deepcopy(FAKE)
        s["title"] = "someone" + "@" + "bücher.example"
        self.refused(s, "an email address in sheet.title")

    def test_a_key_split_into_a_name_and_a_value_is_refused(self):
        s = copy.deepcopy(FAKE)
        s["panels"][0]["blocks"][0]["text"] = {"api_" + "key": "abc123def456"}
        self.assertNotIn("abc123def456", self.refused(s, "a key in the sheet file"))

    def test_the_refusal_says_where(self):
        s = copy.deepcopy(FAKE)
        s["panels"][1]["blocks"][0]["items"][0]["text"] = EMAIL
        self.assertIn("an email address in sheet.panels[1].blocks[0].items[0].text", self.refused(s, "refused"))

    def test_plain_run_words_are_not_refused(self):
        s = copy.deepcopy(FAKE)
        s["panels"][0]["blocks"][0]["text"] = (
            "12 tokens: 250000 used. The session used 90 tokens, with task-123456789012345678901 and "
            "sha 0123456789abcdef0123456789abcdef01234567. See https://claude.ai/artifact/aaaa1111-0000-4000-8000-000000000001 "
            "and the token limit: 250,000. Dom's mask key is on the mid-run @ 18:40 note. "
            "Password: required on login. Secret: rotation is not in scope. token: 1,250,000. API key: required. "
            "It used playwright@1.40.0 and actions/checkout@v4.1. See https://fake.example/users/team and the home/ folder. "
            "The page at /users/settings now loads, GET /users/42 works and /home/feed shows. "
            "Authorization: Basic authentication is used. A basic plan. Authorization: required. Run pwd first. The private key: rotation is not in scope.")
        self.html(s)

    def test_a_missing_file_error_does_not_print_its_name(self):
        name = "someone" + "@" + "fake-mail.example"
        for cmd in ([sys.executable, str(SHEET), "build", "--sheet", str(self.tmp / (name + ".json")), "--out", str(self.tmp / "o.html")],
                    self.py312() + ["--file", str(self.tmp / (name + ".html")), "--shots", str(self.tmp / "s")]):
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r.returncode, 0, cmd)
            self.assertIn("could not be read or written", r.stderr, cmd)
            self.assertNotIn(name, r.stderr, cmd)
            self.assertNotIn("Traceback", r.stderr, cmd)

    def test_the_styles_and_scripts_do_not_trip_the_scan(self):
        self.assertEqual(sheet_mod.hits(sheet_mod.CSS), [])
        self.assertEqual(sheet_mod.hits(sheet_mod.SWIPE_JS), [])
        self.assertEqual(sheet_mod.hits(sheet_mod.page.frame("t", '<div data-zoom class="wi"></div>')), [])

    # ---------- the render check's rules ----------
    def test_render_rules(self):
        ok = {"empty": False, "sideways": 0, "wide": [], "nohint": [], "small": [], "cut": [], "broken": []}
        self.assertIn("panel D did not load", sheet_mod.render_problems(375, dict(ok, broken=["D"]), 0)[0])
        rules = sheet_mod.render_problems
        self.assertIn("empty", rules(1440, dict(ok, empty=True), 0)[0])
        self.assertEqual(rules(1440, ok, 0), [])
        self.assertEqual(rules(375, dict(ok, wide=["D"]), 0), [])  # a phone diagram may scroll if it has a hint
        self.assertIn("sideways", rules(375, dict(ok, sideways=3), 0)[0])
        self.assertIn("script errors", rules(1440, ok, 2)[0])
        self.assertIn("panel D is cut off", rules(1440, dict(ok, wide=["D"]), 0)[0])
        self.assertIn("too small", rules(1440, dict(ok, small=["D"]), 0)[0])
        self.assertIn("no swipe hint", rules(375, dict(ok, wide=["D"], nohint=["D"]), 0)[0])
        self.assertIn("text is cut off", rules(375, dict(ok, cut=["D"]), 0)[0])

    def test_a_browser_failure_prints_a_short_error_without_the_path(self):
        page_file = self.tmp / "sheet.html"
        page_file.write_text(self.html(), encoding="utf-8")

        class FakeError(Exception):
            pass

        class Broken:
            def __enter__(self):
                raise FakeError("net::ERR_FAILED at %s" % page_file.resolve().as_uri())

            def __exit__(self, *a):
                return False

        api = types.ModuleType("playwright.sync_api")
        api.Error, api.sync_playwright = FakeError, Broken
        with mock.patch.dict(sys.modules, {"playwright": types.ModuleType("playwright"), "playwright.sync_api": api}):
            with self.assertRaises(SystemExit) as e:
                sheet_mod.main(["render", "--file", str(page_file), "--shots", str(self.tmp / "shots")])
        msg = str(e.exception.code)
        self.assertIn("the browser failed (FakeError)", msg)
        self.assertNotIn(str(self.tmp), msg)
        self.assertNotIn("file:", msg)
        self.assertEqual([p.name for p in self.tmp.glob(".render-*")], [])

    def py312(self):
        py = shutil.which("py")
        if not py or subprocess.run([py, "-3.12", "-c", "import playwright"], capture_output=True).returncode:
            self.skipTest("py -3.12 with Playwright is not here")
        return [py, "-3.12", str(SHEET), "render"]

    def test_dry_run_builds_renders_and_lands_on_the_tower_as_a_card(self):
        render = self.py312()
        page_file, shots = self.tmp / "sheet.html", self.tmp / "shots"
        page_file.write_text(self.html(), encoding="utf-8", newline="\n")
        r = subprocess.run(render + ["--file", str(page_file), "--shots", str(shots)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("PASS 1440", r.stdout)
        self.assertIn("PASS 375", r.stdout)
        for f in ("sheet-1440.png", "sheet-375.png", "sheet-card.png"):
            self.assertGreater((shots / f).stat().st_size, 1000, f)
        self.assertEqual([p.name for p in self.tmp.glob(".render-*")], [])
        # the card: a run-wide entry in explainers on a fake run state, then the Tower's own build
        state = json.loads((HERE / "states" / "quiet.json").read_text(encoding="utf-8"))
        url = "https://claude.ai/artifact/aaaa1111-0000-4000-8000-000000000010"
        state["explainers"] = [{"image": "media/run-sheet.png", "title": "Run sheet", "line": "Snapshot at 2026-11-03 18:40. Checked.", "url": url}]
        sp, tower = self.tmp / "state.json", self.tmp / "page.html"
        sp.write_text(json.dumps(state), encoding="utf-8")
        subprocess.run([sys.executable, str(PAGE), "build", "--state", str(sp), "--out", str(tower)], check=True)
        page = tower.read_text(encoding="utf-8")
        self.assertIn("Explainers for the whole run", page)
        self.assertIn('href="%s"' % url, page)
        self.assertIn("Snapshot at 2026-11-03 18:40. Checked.", page)

    def test_render_refuses_a_key_added_by_hand_and_writes_no_shots(self):
        render = self.py312()
        page_file, shots = self.tmp / "sheet.html", self.tmp / "shots"
        page_file.write_text(self.html() + EMAIL, encoding="utf-8")
        r = subprocess.run(render + ["--file", str(page_file), "--shots", str(shots)], capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("refused", r.stderr)
        self.assertFalse(shots.exists())

    def test_render_refuses_an_address_hidden_in_a_character_reference_and_keeps_the_file_name_out(self):
        render = self.py312()
        secret_name = "someone" + "@" + "fake-mail.example.html"
        page_file, shots = self.tmp / secret_name, self.tmp / "shots"
        page_file.write_text(self.html() + "someone&#64;fake-mail.example", encoding="utf-8")
        r = subprocess.run(render + ["--file", str(page_file), "--shots", str(shots)], capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("as a browser shows it", r.stderr)
        self.assertNotIn(secret_name, r.stderr)
        self.assertFalse(shots.exists())

    def test_render_fails_a_missing_picture_below_the_fold_and_passes_a_real_one(self):
        render = self.py312()
        words = {"title": "Words", "blocks": [{"kind": "text", "text": "A long panel. " * 400}]}
        pic = {"title": "Picture", "blocks": [{"kind": "annotated_screenshot", "data": {"image": "media/shot.png", "alt": "A fake screen", "callouts": [{"x": 10, "y": 10, "text": "Here"}]}}]}
        page_file, shots = self.tmp / "sheet.html", self.tmp / "shots"
        page_file.write_text(self.html(self.edit(panels=[words, pic])), encoding="utf-8")
        r = subprocess.run(render + ["--file", str(page_file), "--shots", str(shots)], capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("FAIL 1440: a picture in panel B did not load", r.stdout)
        (self.tmp / "media").mkdir()
        (self.tmp / "media" / "shot.png").write_bytes(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="))
        r = subprocess.run(render + ["--file", str(page_file), "--shots", str(shots)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_every_kit_diagram_passes_the_cut_off_check_as_drawn(self):
        render = self.py312()  # the height check must not fail the kit's own drawings
        kit = json.loads((HERE / "states" / "kit.json").read_text(encoding="utf-8"))["extra"]
        blocks = [{"kind": e["kind"], "data": e["data"]} for e in kit if not ({"image", "before", "after"} & set(e["data"])) and e["kind"] != "timeline"]
        self.assertGreaterEqual(len(blocks), 10)
        page_file, shots = self.tmp / "sheet.html", self.tmp / "shots"
        page_file.write_text(self.html(self.edit(panels=[{"title": b["kind"], "blocks": [b]} for b in blocks])), encoding="utf-8")
        r = subprocess.run(render + ["--file", str(page_file), "--shots", str(shots)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_render_fails_an_empty_page(self):
        render = self.py312()
        page_file, shots = self.tmp / "sheet.html", self.tmp / "shots"
        for doc in ("", "<div></div>", '<section class="pa"><div class="pa-b"> </div></section>', '<div class="pa-b" hidden>Invisible words</div>'):
            page_file.write_text(doc, encoding="utf-8")
            r = subprocess.run(render + ["--file", str(page_file), "--shots", str(shots)], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r.returncode, 0, doc)
            self.assertIn("FAIL 1440: the page is empty", r.stdout, doc)
            self.assertIn("FAIL 375: the page is empty", r.stdout, doc)

    def test_only_the_draft_mark_reads_as_a_draft_not_text_that_quotes_it(self):
        self.assertIn(sheet_mod.DRAFT, self.html(self.edit(check=None)))
        quoted = self.edit(panels=[{"title": "T", "blocks": [{"kind": "text", "text": "The old mark said Draft: no one has checked these facts"}]}])
        self.assertNotIn(sheet_mod.DRAFT, self.html(quoted))

    def test_render_fails_a_draft(self):
        render = self.py312()
        page_file, shots = self.tmp / "sheet.html", self.tmp / "shots"
        page_file.write_text(self.html(self.edit(check=None)), encoding="utf-8")
        r = subprocess.run(render + ["--file", str(page_file), "--shots", str(shots)], capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("FAIL 1440: the page is a draft", r.stdout)
        self.assertIn("FAIL 375: the page is a draft", r.stdout)

    def test_the_swipe_hint_shows_only_where_the_diagram_overflows(self):
        self.py312()
        small = {"kind": "flowchart", "data": {"steps": [{"label": "a"}, {"label": "b"}]}}  # about 330 px: fits a 600 px phone
        wide = {"kind": "swimlanes", "data": copy.deepcopy(next(e["data"] for e in json.loads((HERE / "states" / "kit.json").read_text(encoding="utf-8"))["extra"] if e["kind"] == "swimlanes"))}
        page_file = self.tmp / "sheet.html"
        page_file.write_text(self.html(self.edit(panels=[{"title": "Small", "blocks": [small]}, {"title": "Wide", "blocks": [wide]}])), encoding="utf-8")
        probe = self.tmp / "probe.py"
        probe.write_text(
            "import sys\nfrom playwright.sync_api import sync_playwright\nwith sync_playwright() as p:\n"
            "    b = p.chromium.launch()\n    pg = b.new_page(viewport={'width': 600, 'height': 800})\n    pg.goto(sys.argv[1])\n"
            "    print(pg.evaluate(\"[...document.querySelectorAll('.swipe')].map(h => [getComputedStyle(h).display !== 'none', h.nextElementSibling.scrollWidth > h.nextElementSibling.clientWidth + 1])\"))\n"
            "    b.close()\n", encoding="utf-8")
        r = subprocess.run([shutil.which("py"), "-3.12", str(probe), page_file.resolve().as_uri()], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout.replace("True", "true").replace("False", "false")), [[False, False], [True, True]])

    def test_the_measure_catches_text_below_a_diagrams_box(self):
        self.py312()
        fake = '<section class="pa"><span class="pa-l">A</span><svg class="kd" width="100" height="100" viewBox="0 0 100 100"><text x="10" y="150">Lost</text></svg></section>'
        page_file, shots = self.tmp / "sheet.html", self.tmp / "shots"
        page_file.write_text(fake, encoding="utf-8")
        r = subprocess.run([shutil.which("py"), "-3.12", str(SHEET), "render", "--file", str(page_file), "--shots", str(shots)], capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("text is cut off in the diagram in panel A", r.stdout)

    def test_render_fails_a_wide_diagram_in_a_narrow_panel(self):
        render = self.py312()
        ms = [{"label": "m%d" % i, "date": "11/%d" % i, "done": True} for i in range(1, 11)]
        s = self.edit(panels=[{"title": "Narrow", "span": "s5", "blocks": [{"kind": "timeline", "data": {"milestones": ms}}]}, {"title": "Other", "span": "s7", "blocks": [{"kind": "text", "text": "x"}]}])
        page_file, shots = self.tmp / "sheet.html", self.tmp / "shots"
        page_file.write_text(self.html(s), encoding="utf-8")
        r = subprocess.run(render + ["--file", str(page_file), "--shots", str(shots)], capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("FAIL 1440: the diagram in panel A is too small to read", r.stdout)
        self.assertIn("PASS 375", r.stdout)


if __name__ == "__main__":
    unittest.main()
