"""Tests for run.py (note, ticket, progress), through its CLI, the state file and the page it writes."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

RUN = Path(__file__).parent.parent / "run.py"
BASE = {
    "run": {"title": "Fake run"},
    "tickets": [{"id": "a-1", "title": "First", "state": "to_build"}],
    "log": [{"time": "09:00", "text": "Run started."}],
}


def run(*args, env=None):
    return subprocess.run([sys.executable, str(RUN)] + [str(a) for a in args], capture_output=True, text=True, env=env)


def row(tokens=(0, 0, 0, 0), id="m1", model="claude-opus-5-5", **extra):
    """A transcript row: tokens are input, cache creation, cache read, output."""
    usage = dict(zip(("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"), tokens))
    message = {"id": id, "usage": usage}
    if model is not None:
        message["model"] = model
    return {"type": "assistant", "message": message, **extra}


LIMIT = " limit=500000 model=claude-opus-5-5 window=1000000"


class SizeTests(unittest.TestCase):
    SID = "fake-session"

    def size(self, lines, sid=SID, newer_copy=None):
        """Run `size` on a fake config folder. A dict in lines is one JSON row, a str goes in as it is. newer_copy is a second transcript, in another project folder, with a later date."""
        def write(folder, rows):
            f = Path(d) / "projects" / folder / (self.SID + ".jsonl")
            f.parent.mkdir(parents=True)
            f.write_text("".join((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in rows), encoding="utf-8")
            return f

        with tempfile.TemporaryDirectory() as d:
            write("C--fake", lines)
            if newer_copy:
                later = time.time() + 1000
                os.utime(write("C--other", newer_copy), (later, later))
            env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
            env["CLAUDE_CONFIG_DIR"] = d
            if sid:
                env["CLAUDE_CODE_SESSION_ID"] = sid
            return run("size", env=env)

    def counts(self, lines):
        r = self.size(lines)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_context_is_the_last_row_with_its_output_and_total_adds_every_message(self):
        self.assertEqual(self.counts([row((10, 20, 30, 5), "m1"), row((1, 2, 100, 7), "m2")]),
                         "context=110 total=175 fresh=45" + LIMIT)

    def test_a_streamed_message_counts_once_and_its_last_row_wins(self):
        self.assertEqual(self.counts([row((10, 0, 100, 1), "m1"), row((10, 0, 100, 40), "m1")]),
                         "context=150 total=150 fresh=50" + LIMIT)

    def test_a_split_lowers_total_and_raises_fresh(self):
        # one window that grows, against the same work in two windows: why the comparison needs both counts
        one = [row((0, 100, 1000 * i, 10), "m%d" % i) for i in range(6)]
        half = [(0, 500, 0, 10), (0, 100, 500, 10), (0, 100, 600, 10)]
        two = [row(t, "m%d" % i) for i, t in enumerate(half * 2)]
        self.assertEqual(self.counts(one), "context=5110 total=15660 fresh=660" + LIMIT)
        self.assertEqual(self.counts(two), "context=710 total=3660 fresh=1460" + LIMIT)

    def test_subagent_rows_and_other_row_types_do_not_count(self):
        self.assertEqual(self.counts([row((1, 0, 0, 1), "m1"), row((500, 0, 0, 500), "m2", isSidechain=True),
                                      {"type": "user", "message": {"usage": {"input_tokens": 900, "output_tokens": 900}}},
                                      {"type": "user", "message": "a string, not a dict"},
                                      {"type": "summary"}]),
                         "context=2 total=2 fresh=2" + LIMIT)

    def test_the_fuller_copy_wins_when_a_session_has_two_transcripts(self):
        full = [row((1, 0, 0, 1), "m1"), row((2, 0, 0, 2), "m2")]
        r = self.size(full, newer_copy=full[:1])
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "context=4 total=6 fresh=6" + LIMIT), r.stderr)

    def test_rows_with_no_tokens_do_not_become_the_context(self):
        # an error reply writes a row of zeros after the real one
        self.assertEqual(self.counts([row((10, 0, 90, 5), "m1"), row((0, 0, 0, 0), "m2"), {"type": "assistant", "message": {"id": "m3"}}]),
                         "context=105 total=105 fresh=15" + LIMIT)

    def test_rows_with_no_id_each_count(self):
        self.assertEqual(self.counts([row((1, 0, 0, 0), None), row((2, 0, 0, 0), None)]),
                         "context=2 total=3 fresh=3" + LIMIT)

    def test_a_row_with_a_missing_field_fails_rather_than_read_low(self):
        bad = row((5, 0, 0, 1), "m2")
        del bad["message"]["usage"]["cache_read_input_tokens"]
        r = self.size([row((1, 0, 0, 1), "m1"), bad])
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cache_read_input_tokens", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(r.stdout, "")

    def test_a_row_of_zeros_with_a_missing_field_also_fails(self):
        bad = row((0, 0, 0, 0), "m2")
        del bad["message"]["usage"]["cache_read_input_tokens"]
        r = self.size([row((1, 0, 0, 1), "m1"), bad])
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cache_read_input_tokens", r.stderr)
        self.assertEqual(r.stdout, "")

    def test_an_empty_usage_fails_rather_than_read_low(self):
        bad = row((5, 0, 0, 1), "m2")
        bad["message"]["usage"] = {}
        r = self.size([row((1, 0, 0, 1), "m1"), bad])
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("input_tokens", r.stderr)
        self.assertEqual(r.stdout, "")

    def test_failures_print_no_number_and_no_traceback(self):
        for name, lines, sid in (("no usage rows", [{"type": "user"}], self.SID),
                                 ("bad json", [row((1, 0, 0, 1)), "{not json"], self.SID),
                                 ("not a row", ["[1, 2]"], self.SID),
                                 ("no transcript", [row((1, 0, 0, 1))], "other-session"),
                                 ("no session id", [row((1, 0, 0, 1))], None)):
            r = self.size(lines, sid)
            self.assertNotEqual(r.returncode, 0, name)
            self.assertEqual(r.stdout, "", name)
            self.assertIn("run.py:", r.stderr, name)
            self.assertNotIn("Traceback", r.stderr, name)

    def test_the_limit_is_half_the_window_and_names_the_model(self):
        opus = row((10, 0, 0, 0), model="claude-opus-5-5")
        older = row((10, 0, 0, 0), model="claude-sonnet-4-5")
        alias = row((10, 0, 0, 0), model="opus")
        self.assertEqual(self.counts([opus]), "context=10 total=10 fresh=10" + LIMIT)
        self.assertEqual(self.counts([alias]), "context=10 total=10 fresh=10 limit=500000 model=opus window=1000000")
        self.assertEqual(
            self.counts([older]),
            "context=10 total=10 fresh=10 limit=100000 model=claude-sonnet-4-5 window=200000",
        )
        self.assertNotEqual(
            self.counts([opus]).split("limit=")[1],
            self.counts([older]).split("limit=")[1],
        )

    def test_the_5_6_models_have_a_limit(self):
        for model in ("claude-opus-5-6", "claude-sonnet-5-6"):
            self.assertEqual(
                self.counts([row((10, 0, 0, 0), model=model)]),
                "context=10 total=10 fresh=10 limit=500000 model=%s window=1000000" % model,
            )

    def test_a_dated_snapshot_of_a_known_name_is_unknown(self):
        for model in ("claude-opus-4-5-19990101", "claude-opus-4-6-20260101", "claude-opus-5-5-99999999", "claude-opus-5-5-20260101", "claude-sonnet-4-5-20250929"):
            r = self.size([row((10, 0, 0, 0), model=model)])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), "context=10 total=10 fresh=10 limit=none model=%s" % model)
            self.assertNotIn("window=", r.stdout)
            self.assertNotIn("Traceback", r.stderr)

    def test_an_unknown_model_prints_limit_none(self):
        for model in ("not-a-model", "claude-sonnet-6-0-20261201", "claude-notamodel-99-99-20261201"):
            r = self.size([row((10, 0, 0, 0), model=model)])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), "context=10 total=10 fresh=10 limit=none model=%s" % model)
            self.assertNotIn("Traceback", r.stderr)

    def test_a_transcript_with_no_model_prints_limit_none(self):
        r = self.size([row((10, 0, 0, 0), model=None)])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "context=10 total=10 fresh=10 limit=none model=none")
        self.assertNotIn("Traceback", r.stderr)

    def test_the_old_fixed_handover_cap_is_not_in_run_py(self):
        text = RUN.read_text(encoding="utf-8")
        for token in ("250k", "250_000", "250000", "250,000", "A dated snapshot of one of these ids uses the same window"):
            self.assertNotIn(token, text, token)


class BuilderSizeTests(unittest.TestCase):
    """HQ #23: a builder's size, read from the newest session in its worktree, judged against the run's limits and recorded on its ticket."""

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.d = Path(self._t.name)
        self.wt = self.d / "wt-t9"
        self.wt.mkdir()
        self.folder = self.d / "cfg" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.wt))
        self.folder.mkdir(parents=True)
        self.env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
        self.env["CLAUDE_CONFIG_DIR"] = str(self.d / "cfg")
        self.sp = self.d / "run-state.json"
        self.sp.write_text(json.dumps({"builder_limits": {"soft": 100, "hard": 200},
                                       "tickets": [{"id": "t-9", "title": "Fake", "state": "building", "size_note": "40 min"}]}), encoding="utf-8")

    def tearDown(self):
        self._t.cleanup()

    def session(self, name, context, age=0, model="claude-opus-5-5"):
        f = self.folder / (name + ".jsonl")
        f.write_text(json.dumps(row((context, 0, 0, 0), model=model)) + "\n", encoding="utf-8")
        os.utime(f, (time.time() - age, time.time() - age))

    def size(self, *args):
        return run("size", "--worktree", self.wt, *args, env=self.env)

    def ticket(self):
        return json.loads(self.sp.read_text(encoding="utf-8"))["tickets"][0]

    def test_the_newest_session_in_the_worktree_is_the_builder(self):
        self.session("old-builder", 500, age=600)
        self.session("fresh-builder", 30)
        r = self.size()
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "context=30 total=30 fresh=30" + LIMIT), r.stderr)

    def test_with_state_it_says_ok_soft_or_hard_and_writes_nothing_without_id(self):
        before = self.sp.read_bytes()
        for context, word in ((100, "ok"), (101, "soft"), (200, "soft"), (201, "hard")):
            self.session("b", context)
            r = self.size("--state", self.sp)
            self.assertEqual((r.returncode, r.stdout.strip()), (0, "context=%d total=%d fresh=%d%s over=%s" % (context, context, context, LIMIT, word)), r.stderr)
        self.assertEqual(self.sp.read_bytes(), before)
        self.assertFalse((self.d / "page.html").exists())

    def test_with_id_it_records_the_size_and_draws_it(self):
        self.session("b", 250)
        r = self.size("--state", self.sp, "--id", "t-9")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "context=250 total=250 fresh=250%s over=hard" % LIMIT), r.stderr)
        self.assertEqual(self.ticket()["size"], 250)
        self.assertNotIn("size_note", self.ticket())  # a real number replaces the stand-in
        self.assertIn("<b>TOO BIG</b> Size: 250 tokens, over the hard limit (200)", (self.d / "page.html").read_text(encoding="utf-8"))

    def test_an_unknown_model_still_records_the_builder_size(self):
        for model, shown in (("claude-opus-5-5-99999999", "claude-opus-5-5-99999999"), (None, "none")):
            self.sp.write_text(json.dumps({"builder_limits": {"soft": 100, "hard": 200},
                                           "tickets": [{"id": "t-9", "title": "Fake", "state": "building", "size_note": "40 min"}]}), encoding="utf-8")
            self.session("b", 40, model=model)
            before = json.loads(self.sp.read_text(encoding="utf-8"))
            r = self.size("--state", self.sp, "--id", "t-9")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), "context=40 total=40 fresh=40 limit=none model=%s over=ok" % shown)
            got = json.loads(self.sp.read_text(encoding="utf-8"))
            self.assertEqual(got["builder_limits"], before["builder_limits"])
            self.assertEqual(got["tickets"][0]["id"], "t-9")
            self.assertEqual(got["tickets"][0]["title"], "Fake")
            self.assertEqual(got["tickets"][0]["state"], "building")
            self.assertEqual(got["tickets"][0]["size"], 40)
            self.assertNotIn("size_note", got["tickets"][0])
            page = (self.d / "page.html").read_text(encoding="utf-8")
            self.assertIn("Size: 40 tokens", page)
            self.assertNotIn("Traceback", page)
            self.assertNotIn("over the", page)

    def test_an_unknown_model_above_the_hard_limit_is_still_too_big(self):
        self.session("b", 250, model="claude-opus-5-5-20260101")
        r = self.size("--state", self.sp, "--id", "t-9")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(
            r.stdout.strip(),
            "context=250 total=250 fresh=250 limit=none model=claude-opus-5-5-20260101 over=hard",
        )
        self.assertEqual(self.ticket()["size"], 250)
        self.assertIn("<b>TOO BIG</b> Size: 250 tokens, over the hard limit (200)", (self.d / "page.html").read_text(encoding="utf-8"))

    def test_refusals_change_nothing(self):
        before = self.sp.read_bytes()
        r = self.size("--state", self.sp, "--id", "t-9")  # no transcript yet
        self.assertIn("no transcript", r.stderr)
        self.session("b", 50)
        for args, said in ((("--id", "t-9"), "--id needs --state"), (("--state", self.sp, "--id", "nope"), "no ticket")):
            r = self.size(*args)
            self.assertNotEqual(r.returncode, 0, args)
            self.assertIn(said, r.stderr)
            self.assertEqual(r.stdout, "")
        self.assertEqual(self.sp.read_bytes(), before)

    def test_a_handover_counts_and_clears_the_old_size(self):
        self.session("b", 150)
        self.assertEqual(self.size("--state", self.sp, "--id", "t-9").returncode, 0)
        for n in (1, 2):
            r = run("ticket", "--state", self.sp, "--id", "t-9", "--state-value", "building", "--handover")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self.ticket()["handovers"], n)
            self.assertNotIn("size", self.ticket())
        self.assertIn("Handovers: 2. Too big: split it next time", (self.d / "page.html").read_text(encoding="utf-8"))

    def test_a_size_note_stands_in_and_an_empty_one_clears_it(self):
        self.session("b", 50)
        self.size("--state", self.sp, "--id", "t-9")
        r = run("ticket", "--state", self.sp, "--id", "t-9", "--state-value", "building", "--size-note", " 1 h 40, 210 tool uses ")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.ticket().get("size_note"), "1 h 40, 210 tool uses")
        self.assertNotIn("size", self.ticket())
        run("ticket", "--state", self.sp, "--id", "t-9", "--state-value", "building", "--size-note", "")
        self.assertNotIn("size_note", self.ticket())


GOOD_REPORT = """Ticket: t-1 Fake
State: done
Branch/commit: fake abc123
Test: pytest -> 1 passed
New tests: 1, each 3/3 pass
Range reviewed: C:/wt int...HEAD
Merge conflict: none
Standards+Spec: pass
Codex: pass
Acceptance:
- one criterion, ran a check, saw it pass
Severe: none
Known limits:
- one limit
Needs Dom: none
"""


class ReportTests(unittest.TestCase):
    def check(self, text, rules=RUN.parent / "BUILD-RULES-template.md"):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "t-1.md"
            f.write_text(text, encoding="utf-8")
            return run("report", "--file", f, "--rules", rules)

    def test_full_report_passes_and_lists_under_a_key_count(self):
        r = self.check(GOOD_REPORT)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "report ok"), r.stderr)

    def test_each_missing_line_is_refused_by_name(self):
        for key in ("Severe", "New tests", "Range reviewed", "Acceptance", "Known limits", "Needs Dom", "Standards+Spec"):
            text = re.sub(r"^%s:.*\n(- .*\n)*" % re.escape(key), "", GOOD_REPORT, flags=re.M)
            r = self.check(text)
            self.assertNotEqual(r.returncode, 0, key)
            self.assertIn("%s is missing" % key, r.stderr)

    def test_empty_line_is_refused(self):
        r = self.check(GOOD_REPORT.replace("Severe: none", "Severe:"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Severe is empty", r.stderr)

    def test_screen_lines_may_be_left_out_but_not_empty(self):
        all_three = ("Browser: 3 PASS, 0 FAIL\nFeel: pass | scan yes | probe yes | fail 0 | near 0 | not measured 0\n"
                     "Design: 375x812 | no design file | 9/9 yes\nDom check: off\nAcceptance:")
        self.assertEqual(self.check(GOOD_REPORT.replace("Acceptance:", all_three)).returncode, 0)
        r = self.check(GOOD_REPORT.replace("Acceptance:", all_three.replace("375x812 | no design file | 9/9 yes", "")))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Design is empty", r.stderr)

    def test_screen_lines_come_all_together_or_not_at_all(self):
        for lines, lost in (("Browser: 3 PASS, 0 FAIL\n", ("Design", "Dom check")),
                            ("Browser: 3 PASS, 0 FAIL\nDesign: 9/9 yes\n", ("Dom check",)),
                            ("Design: 9/9 yes\nDom check: off\n", ("Browser",))):
            r = self.check(GOOD_REPORT.replace("Acceptance:", lines + "Acceptance:"))
            self.assertNotEqual(r.returncode, 0, lines)
            for key in lost:
                self.assertIn("%s is missing" % key, r.stderr)

    def test_a_key_word_inside_another_line_cannot_stand_in_for_the_real_line(self):
        no_severe = GOOD_REPORT.replace("Severe: none\n", "").replace("- one limit", "- one limit\nSevere: none")
        no_test = GOOD_REPORT.replace("Test: pytest -> 1 passed\n", "").replace("- one criterion", "Test: ran pytest\n- one criterion")
        repeated = GOOD_REPORT + "Severe: none\n"
        for text in (no_severe, no_test, repeated):
            r = self.check(text)
            self.assertNotEqual(r.returncode, 0, text)
            self.assertIn("out of order or repeated", r.stderr)

    def test_bad_values_and_a_wrapped_report_are_refused(self):
        cases = {
            "State is not done or stuck (reason)": GOOD_REPORT.replace("State: done", "State: maybe"),
            "Severe still holds a placeholder": GOOD_REPORT.replace("Severe: none", "Severe: <each severe problem>"),
            "text before the first line": "```\n" + GOOD_REPORT + "```\n",
        }
        for why, text in cases.items():
            r = self.check(text)
            self.assertNotEqual(r.returncode, 0, why)
            self.assertIn(why, r.stderr)

    def test_a_placeholder_anywhere_in_a_value_is_refused(self):
        cases = {
            "Branch/commit": GOOD_REPORT.replace("fake abc123", "fake <sha>"),
            "Test": GOOD_REPORT.replace("pytest -> 1 passed", "pytest -> <last output line>"),
            "Acceptance": GOOD_REPORT.replace("- one criterion, ran a check, saw it pass", "- first met\n- <each criterion>"),
        }
        for key, text in cases.items():
            r = self.check(text)
            self.assertNotEqual(r.returncode, 0, key)
            self.assertIn("%s still holds a placeholder" % key, r.stderr)

    def test_angle_brackets_that_are_not_placeholders_pass(self):
        for honest in ("run `run.py report --file <report>`", "a < b and c > d", "tool <in.txt -> 1 passed", "python -I <scratchpad>/x.py <worktree> -> PASS"):
            r = self.check(GOOD_REPORT.replace("pytest -> 1 passed", honest))
            self.assertEqual(r.returncode, 0, "%s: %s" % (honest, r.stderr))
        for item in ("- <title> tag is still empty", "- <scratchpad>/x.py <worktree> -> PASS"):
            r = self.check(GOOD_REPORT.replace("- one limit", item))
            self.assertEqual(r.returncode, 0, "%s: %s" % (item, r.stderr))

    def test_an_unclosed_placeholder_at_the_start_is_still_refused(self):
        r = self.check(GOOD_REPORT.replace("Severe: none", "Severe: <each severe problem"))
        self.assertIn("Severe still holds a placeholder", r.stderr)

    def test_a_stuck_reason_goes_in_brackets_on_the_state_line(self):
        for good in ("stuck (needs slot m1)", "stuck (needs\nslot m1)", "stuck (needs slot m1)\n- one detail"):
            r = self.check(GOOD_REPORT.replace("State: done", "State: " + good))
            self.assertEqual(r.returncode, 0, "%s: %s" % (good, r.stderr))
        for bad in ("stuck", "stuck needs slot", "stuck ()", "stuck ( )", "done (needs slot)", "stuck (<reason>)"):
            r = self.check(GOOD_REPORT.replace("State: done", "State: " + bad))
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertIn("State ", r.stderr)

    def test_a_rules_copy_with_no_reason_in_its_shape_keeps_a_bare_stuck(self):
        with tempfile.TemporaryDirectory() as d:
            copy = Path(d) / "BUILD-RULES.md"
            copy.write_text("## Report\n\n```\nTicket: <id>\nState: done | stuck\n```\n", encoding="utf-8")
            self.assertEqual(self.check("Ticket: t-1\nState: stuck\n", copy).returncode, 0)
            self.assertNotEqual(self.check("Ticket: t-1\nState: maybe\n", copy).returncode, 0)

    def test_the_run_copy_of_the_rules_decides_the_shape(self):
        with tempfile.TemporaryDirectory() as d:
            copy = Path(d) / "BUILD-RULES.md"
            copy.write_text("## Report\n\n```\nTicket: <id>\nSevere: <x>\n```\n", encoding="utf-8")
            self.assertEqual(self.check("Ticket: t-1\nSevere: none\n", copy).returncode, 0)
            self.assertIn("Ticket is missing", self.check("Severe: none\n", copy).stderr)
            copy.write_text("no shape here\n", encoding="utf-8")
            r = self.check(GOOD_REPORT, copy)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("no report shape", r.stderr)
            self.assertNotIn("Traceback", r.stderr)

    def test_missing_file_is_refused_cleanly(self):
        r = run("report", "--file", "no-such-report.md", "--rules", RUN.parent / "BUILD-RULES-template.md")
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stderr)

    def test_template_names_the_pipeline_rule_and_keeps_the_slot_rule(self):
        # HQ #295: a pipeline means bk preflight by the builder; Pipeline: none keeps the test slot.
        text = (RUN.parent / "BUILD-RULES-template.md").read_text(encoding="utf-8")
        self.assertIn("\n- Pipeline: `<", text)
        tests = text.split("\n## Tests\n", 1)[1].split("\n## ", 1)[0]
        self.assertIn("bk preflight --pipeline <org>/<pipeline> --watch --text", tests)
        self.assertIn("**With no pipeline** (`Pipeline: none`). Before any whole-tree test suite, you need a test slot", tests)
        self.assertIn("It needs `bk` 3.39 or later and no test slot.", tests)
        self.assertIn("Apart from that branch, push only as Limits says.", tests)  # a remote builder still pushes its branch
        self.assertIn("You run no whole-tree suite and no `bk preflight`: the builder runs those.", text)  # Codex
        self.assertNotIn("waits for the test slot", text)

    def test_template_routing_table_is_5_rows_of_4_cells(self):
        text = (RUN.parent / "BUILD-RULES-template.md").read_text(encoding="utf-8")
        table = text.split("| Role |", 1)[1].split("\n\n", 1)[0]  # the standing-gate table follows it
        rows = [[c.strip() for c in l.strip().strip("|").split("|")]
                for l in ("| Role |" + table).splitlines() if l.startswith("|")]
        self.assertEqual(rows[0], ["Role", "Floor", "Default", "Ceiling"])
        body = rows[2:]
        self.assertEqual(len(body), 5)
        for r in body:
            self.assertEqual(len(r), 4)
            for cell in r[1:]:
                self.assertRegex(cell, r"^(haiku|sonnet|opus|fable) (low|medium|high|xhigh|max)$")


class WorktreeTests(unittest.TestCase):
    """A throwaway repo: `int` is the run branch, and every other worktree is made by a test."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name).resolve()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git(self.repo, "init", "-q", "-b", "main")
        self.commit(self.repo, "first")
        self.run_wt = self.add("int")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, where, *args):
        r = subprocess.run(["git", "-C", str(where), "-c", "user.name=fake", "-c", "user.email=fake@example.com", *args],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def commit(self, where, name):
        (Path(where) / (name + ".txt")).write_text(name, encoding="utf-8")
        self.git(where, "add", ".")
        self.git(where, "commit", "-q", "-m", name)

    def add(self, branch):
        path = self.root / ("wt-" + branch)
        self.git(self.repo, "worktree", "add", "-q", "-b", branch, str(path), "main")
        return path

    def merged(self, branch):
        path = self.add(branch)
        self.commit(path, branch)
        self.git(self.run_wt, "merge", "-q", "--no-edit", branch)
        return path

    def worktrees(self, *flags, protect=None):
        keep = [self.repo] if protect is None else protect
        args = ["worktrees", "--repo", self.repo, "--into", "int"]
        for p in keep:
            args += ["--protect", p]
        return run(*args, *flags)

    def line(self, r, path):
        """The output line about this worktree, with its path taken out."""
        found = [s for s in r.stdout.splitlines() if str(path) in s.replace("/", os.sep)]
        self.assertEqual(len(found), 1, r.stdout)
        return found[0].replace(str(path), "").replace(str(path).replace(os.sep, "/"), "")

    def test_close_removes_a_merged_worktree_and_keeps_a_protected_and_an_unmerged_one(self):
        gone = self.merged("t-1")
        site = self.merged("site")
        open_ticket = self.add("t-2")
        self.commit(open_ticket, "t-2")
        r = self.worktrees("--remove", protect=[site])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(gone.exists())
        self.assertTrue((site / "site.txt").exists())
        self.assertTrue((open_ticket / "t-2.txt").exists())
        self.assertEqual(self.line(r, gone), "removed ")
        self.assertEqual(self.line(r, site), "keep : protected")
        self.assertEqual(self.line(r, open_ticket), "keep : branch not merged into int")
        self.assertIn("t-1", self.git(self.repo, "branch", "--list", "t-1"))  # the branch stays, only the worktree goes

    def test_uncommitted_work_is_reported_and_not_removed(self):
        edited, untracked, staged = self.merged("t-3"), self.merged("t-4"), self.merged("t-5")
        (edited / "t-3.txt").write_text("changed", encoding="utf-8")
        (untracked / "new.txt").write_text("new", encoding="utf-8")
        (staged / "staged.txt").write_text("new", encoding="utf-8")
        self.git(staged, "add", ".")
        r = self.worktrees("--remove")
        self.assertEqual(r.returncode, 0, r.stderr)
        for path in (edited, untracked, staged):
            self.assertTrue(path.exists())
            self.assertEqual(self.line(r, path), "keep : uncommitted work")

    def test_without_remove_it_lists_and_changes_nothing(self):
        gone = self.merged("t-1")
        before = self.git(self.repo, "worktree", "list")
        r = self.worktrees()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.line(r, gone), "remove : merged into int")
        self.assertTrue(gone.exists())
        self.assertEqual(self.git(self.repo, "worktree", "list"), before)

    def test_the_main_checkout_and_the_runs_worktree_stay(self):
        r = self.worktrees("--remove")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.line(r, self.run_wt), "keep : the run's own worktree")
        self.assertTrue(self.run_wt.exists())
        site = self.add("site")
        r = self.worktrees("--remove", protect=[site])  # main is an ancestor of int, and not protected here
        self.assertTrue((self.repo / "first.txt").exists())
        self.assertEqual(self.line(r, self.repo), "keep : main checkout")

    def test_a_detached_or_locked_worktree_stays(self):
        detached = self.merged("t-1")
        self.git(detached, "checkout", "-q", "--detach")
        locked = self.merged("t-2")
        self.git(self.repo, "worktree", "lock", str(locked))
        r = self.worktrees("--remove")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.line(r, detached), "keep : no branch")
        self.assertEqual(self.line(r, locked), "keep : locked")
        self.assertTrue(detached.exists() and locked.exists())

    def test_a_worktree_it_cannot_read_stays_listed_and_is_not_counted_as_merged(self):
        lost = self.merged("t-1")
        (lost / ".git").unlink()
        r = self.worktrees("--remove")
        self.assertEqual(self.line(r, lost), "keep : could not check")
        self.assertTrue((lost / "t-1.txt").exists())

    def test_a_protected_path_that_matches_no_worktree_stops_everything(self):
        # a typo in the list must not leave the real worktree open to removal
        gone = self.merged("t-1")
        for bad in (self.root / "wt-sit", self.repo / "sub", ""):
            r = self.worktrees("--remove", protect=[self.repo, bad])
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertIn("--protect", r.stderr)
            self.assertNotIn("Traceback", r.stderr)
            self.assertEqual(r.stdout, "")
            self.assertTrue(gone.exists())

    def test_another_spelling_of_a_protected_path_still_protects(self):
        site = self.merged("site")
        spellings = [str(site) + os.sep, self.root / "wt-site" / ".." / "wt-site"]
        if os.name == "nt":
            spellings += [str(site).upper(), str(site).replace("\\", "/")]
        for spelling in spellings:
            r = self.worktrees("--remove", protect=[spelling])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self.line(r, site), "keep : protected")
            self.assertTrue(site.exists())

    def test_it_refuses_to_run_with_no_protected_list_or_no_such_branch(self):
        gone = self.merged("t-1")
        r = run("worktrees", "--repo", self.repo, "--into", "int", "--remove")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--protect", r.stderr)
        r = run("worktrees", "--repo", self.repo, "--into", "no-such-branch", "--protect", self.repo, "--remove")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no-such-branch", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        r = run("worktrees", "--repo", self.root / "not-a-repo", "--into", "int", "--protect", self.repo, "--remove")
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stderr)
        self.assertTrue(gone.exists())

    def test_into_must_be_a_plain_branch_name(self):
        gone = self.merged("t-1")
        self.git(self.repo, "branch", "group/a", "int")
        for bad in ("int^0", "int~0", "int^{commit}", "@{-1}", "INT", "in*", "group", "refs/heads/int", "HEAD"):
            r = run("worktrees", "--repo", self.repo, "--into", bad, "--protect", self.repo, "--remove")
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertIn("no local branch", r.stderr, bad)
            self.assertEqual(r.stdout, "", bad)
            self.assertTrue(self.run_wt.exists() and gone.exists(), bad)

    @unittest.skipUnless(os.name == "nt", "only Windows refuses to delete an open file")
    def test_a_failed_removal_is_reported_and_the_others_still_go(self):
        stuck, gone = self.merged("t-1"), self.merged("t-2")
        with open(stuck / "t-1.txt", encoding="utf-8"):
            r = self.worktrees("--remove")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("1 worktree", r.stderr)
        self.assertIn("failed : may be partly deleted", self.line(r, stuck))
        self.assertNotIn("keep", self.line(r, stuck))
        self.assertFalse(gone.exists())

    def test_a_worktree_inside_a_merged_worktree_survives(self):
        # a nested worktree is deleted with its parent, whatever the list says about it
        outer = self.add("outer")
        (outer / ".gitignore").write_text("nested/\n", encoding="utf-8")
        self.commit(outer, "outer")
        self.git(self.run_wt, "merge", "-q", "--no-edit", "outer")
        for branch in ("site", "t-1"):
            self.git(self.repo, "worktree", "add", "-q", "-b", branch, str(outer / "nested" / branch), "main")
        (outer / "nested" / "t-1" / "work.txt").write_text("not committed", encoding="utf-8")
        site = outer / "nested" / "site"
        r = self.worktrees("--remove", protect=[site])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("keep %s: holds another worktree" % outer.as_posix(), r.stdout)
        self.assertTrue((site / "first.txt").exists())
        self.assertTrue((outer / "nested" / "t-1" / "work.txt").exists())

    def test_a_nested_worktree_with_an_odd_character_in_its_path_still_counts(self):
        outer = self.add("outer")
        (outer / ".gitignore").write_text("*nested\n", encoding="utf-8")
        self.commit(outer, "outer")
        self.git(self.run_wt, "merge", "-q", "--no-edit", "outer")
        inner = outer / " nested"  # straight after the slash: a line split here leaves only the parent's path
        subprocess.run(["git", "-C", str(self.repo), "worktree", "add", "-q", "-b", "t-1", str(inner), "main"], check=True)
        (inner / "work.txt").write_text("not committed", encoding="utf-8")
        r = self.worktrees("--remove")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((inner / "work.txt").exists())

    def test_the_folder_named_by_repo_is_not_removed(self):
        here, gone = self.merged("t-1"), self.merged("t-2")
        r = run("worktrees", "--repo", here, "--into", "int", "--protect", self.repo, "--remove")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.line(r, here), "keep : protected")
        self.assertTrue(here.exists())
        self.assertFalse(gone.exists())


TABLE = """# Build rules

## This run

- Routing table:

| Role | Floor | Default | Ceiling |
|---|---|---|---|
| builder | sonnet medium | opus high | opus high |
| helper | haiku low | sonnet low | sonnet medium |
| coordinator-helper | haiku low | sonnet medium | opus high |

## Set-up
"""


class PickBase(unittest.TestCase):
    """A fake run folder: BASE as the state, TABLE as BUILD-RULES.md beside it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.state = self.dir / "state.json"
        self.state.write_text(json.dumps(BASE), encoding="utf-8")
        (self.dir / "BUILD-RULES.md").write_text(TABLE, encoding="utf-8")
        self.page = self.dir / "page.html"

    def tearDown(self):
        self.tmp.cleanup()

    def pick(self, *args):
        return run("ticket", "--state", self.state, "--id", "a-1", "--state-value", "building", *args)

    def ticket(self):
        return json.loads(self.state.read_text(encoding="utf-8"))["tickets"][0]

    def refused(self, *args, says):
        before = self.state.read_bytes()
        r = self.pick(*args)
        self.assertNotEqual(r.returncode, 0, args)
        self.assertIn(says, r.stderr, args)
        self.assertEqual(len(r.stderr.strip().splitlines()), 1, r.stderr)  # says why in one line
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(self.state.read_bytes(), before, args)
        self.assertFalse(self.page.exists(), args)


class ModelPickTests(PickBase):
    """run.py ticket --model/--effort/--role/--model-reason, checked against the routing table in BUILD-RULES.md beside the state."""

    def test_default_pick_writes_the_keys(self):
        r = self.pick("--model", "opus", "--effort", "high")
        self.assertEqual(r.returncode, 0, r.stderr)
        t = self.ticket()
        self.assertEqual((t["model"], t["effort"], t["role"]), ("opus", "high", "builder"))
        self.assertNotIn("model_reason", t)
        self.assertIn("Model: opus, high effort", self.page.read_text(encoding="utf-8"))

    def test_above_default_with_reason_writes_the_reason(self):
        r = self.pick("--role", "helper", "--model", "sonnet", "--effort", "medium", "--model-reason", "A long <diff>")
        self.assertEqual(r.returncode, 0, r.stderr)
        t = self.ticket()
        self.assertEqual((t["model"], t["effort"], t["role"], t["model_reason"]), ("sonnet", "medium", "helper", "A long <diff>"))
        self.assertIn("Why: A long &lt;diff&gt;", self.page.read_text(encoding="utf-8"))

    def test_below_default_needs_no_reason(self):
        self.assertEqual(self.pick("--model", "sonnet", "--effort", "medium").returncode, 0)
        self.assertEqual(self.pick("--model", "haiku", "--effort", "max", "--role", "helper", "--doms-word").returncode, 0)

    def test_below_the_floor_refused(self):
        self.refused("--model", "sonnet", "--effort", "low", says="floor")
        self.refused("--model", "haiku", "--effort", "max", "--doms-word", says="floor")
        self.refused("--model", "sonnet", "--effort", "low", "--model-reason", "Small", says="sonnet medium")  # names the floor

    def test_fable_above_the_ceiling_with_a_reason(self):
        r = self.pick("--model", "fable", "--effort", "low", "--model-reason", "Two fixes failed")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.ticket()["model"], "fable")

    def test_xhigh_with_doms_word(self):
        r = self.pick("--model", "fable", "--effort", "xhigh", "--model-reason", "Dom asked", "--doms-word")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.ticket()["effort"], "xhigh")

    def test_unknown_model_or_effort_refused(self):
        self.refused("--model", "gpt", "--effort", "high", says="gpt")
        self.refused("--model", "Opus", "--effort", "high", says="Opus")
        self.refused("--model", "opus", "--effort", "huge", says="huge")

    def test_above_default_without_reason_refused(self):
        self.refused("--role", "helper", "--model", "sonnet", "--effort", "medium", says="--model-reason")
        self.refused("--role", "helper", "--model", "sonnet", "--effort", "medium", "--model-reason", "  ", says="--model-reason")
        self.refused("--model", "fable", "--effort", "low", says="--model-reason")

    def test_above_ceiling_refused_even_with_a_reason(self):
        self.refused("--role", "helper", "--model", "opus", "--effort", "low", "--model-reason", "Big", says="ceiling")

    def test_above_ceiling_allowed_with_doms_word(self):
        self.assertEqual(self.pick("--model", "opus", "--effort", "xhigh", "--model-reason", "Big", "--doms-word").returncode, 0)

    def test_xhigh_above_ceiling_without_doms_word_refused(self):
        self.refused("--model", "opus", "--effort", "xhigh", "--model-reason", "Big", says="--doms-word")

    def test_above_lower_ceiling_without_doms_word_refused(self):
        self.refused("--role", "helper", "--model", "opus", "--effort", "low", "--model-reason", "Big", says="--doms-word")

    def test_xhigh_or_max_without_doms_word_refused(self):
        self.refused("--model", "fable", "--effort", "xhigh", "--model-reason", "Hard", says="--doms-word")
        self.refused("--model", "sonnet", "--effort", "max", "--model-reason", "Hard", says="--doms-word")

    def test_unknown_role_or_half_a_pick_refused(self):
        self.refused("--role", "boss", "--model", "opus", "--effort", "high", says="boss")
        self.refused("--model", "opus", says="--effort")
        self.refused("--effort", "high", says="--model")
        self.refused("--role", "helper", says="--model")

    def test_rules_file_missing_or_table_broken_refused(self):
        (self.dir / "BUILD-RULES.md").unlink()
        self.refused("--model", "opus", "--effort", "high", says="BUILD-RULES.md")
        (self.dir / "BUILD-RULES.md").write_text(TABLE.replace("| opus high |\n| helper", "| opus loud |\n| helper"), encoding="utf-8")
        self.refused("--model", "opus", "--effort", "high", says="opus loud")
        (self.dir / "BUILD-RULES.md").write_text("# no table\n", encoding="utf-8")
        self.refused("--model", "opus", "--effort", "high", says="routing table")

    def test_only_the_table_in_this_run_counts(self):
        example = "## Example\n\n| Role | Floor | Default | Ceiling |\n|---|---|---|---|\n| helper | haiku low | opus high | opus high |\n\n"
        (self.dir / "BUILD-RULES.md").write_text(TABLE.replace("## This run", example + "## This run"), encoding="utf-8")
        self.refused("--role", "helper", "--model", "opus", "--effort", "high", says="--model-reason")
        (self.dir / "BUILD-RULES.md").write_text(TABLE.replace("## This run\n", "## This run\n\n" + example.split("\n", 2)[2]), encoding="utf-8")
        self.refused("--model", "opus", "--effort", "high", says="2 routing tables")
        (self.dir / "BUILD-RULES.md").write_text(TABLE.replace("## This run", "## Other"), encoding="utf-8")
        self.refused("--model", "opus", "--effort", "high", says="This run")

    def test_aligned_divider_and_crlf_still_parse(self):
        (self.dir / "BUILD-RULES.md").write_bytes(TABLE.replace("|---|---|---|---|", "|:---|:---:|---:|---|").replace("\n", "\r\n").encode("utf-8-sig"))
        r = self.pick("--model", "opus", "--effort", "high")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_rules_argument_points_elsewhere(self):
        other = self.dir / "elsewhere"
        other.mkdir()
        (self.dir / "BUILD-RULES.md").rename(other / "BUILD-RULES.md")
        r = self.pick("--model", "opus", "--effort", "high", "--rules", other / "BUILD-RULES.md")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_new_pick_drops_an_old_reason_and_a_plain_move_keeps_the_pick(self):
        self.assertEqual(self.pick("--model", "fable", "--effort", "low", "--model-reason", "Hard").returncode, 0)
        self.assertEqual(self.pick("--model", "opus", "--effort", "high").returncode, 0)
        self.assertNotIn("model_reason", self.ticket())
        self.assertEqual(run("ticket", "--state", self.state, "--id", "a-1", "--state-value", "review").returncode, 0)
        t = self.ticket()
        self.assertEqual((t["state"], t["model"], t["effort"], t["role"]), ("review", "opus", "high", "builder"))


class WipPerModelTests(PickBase):
    """wip_limit as one limit per model: run.py ticket --state-value building refuses a tier that is full."""

    def setUp(self):
        super().setUp()
        t = lambda i, st, m=None: dict({"id": i, "title": "Fake", "state": st}, **({"model": m, "effort": "low", "role": "builder"} if m else {}))
        self.state.write_text(json.dumps(dict(BASE, wip_limit={"haiku": 2, "sonnet": 2, "opus": 1}, tickets=[
            t("a-1", "to_build"), t("f-1", "building", "fable"), t("o-1", "building", "opus"), t("s-1", "building", "sonnet")])), encoding="utf-8")

    def test_a_second_fable_ticket_is_refused_and_nothing_changes(self):
        self.refused("--model", "fable", "--effort", "low", "--model-reason", "Two fixes failed", says="fable")
        self.refused("--model", "fable", "--effort", "low", "--model-reason", "Two fixes failed", says="1 of 1")

    def test_a_ticket_that_already_holds_its_model_is_checked_too(self):
        s = json.loads(self.state.read_text(encoding="utf-8"))
        s["tickets"][0].update(model="opus", effort="high", role="builder")
        self.state.write_text(json.dumps(s), encoding="utf-8")
        self.refused(says="opus")

    def test_a_tier_under_its_limit_takes_the_ticket(self):
        r = self.pick("--model", "sonnet", "--effort", "medium")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('<span>sonnet</span><span class="cnt">2 / limit 2</span>', self.page.read_text(encoding="utf-8"))

    def test_a_ticket_already_building_may_be_set_building_again(self):
        r = run("ticket", "--state", self.state, "--id", "f-1", "--state-value", "building", "--owner", "builder-9")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_building_with_no_model_or_a_hand_typed_one_is_refused(self):
        self.refused(says="--model")
        s = json.loads(self.state.read_text(encoding="utf-8"))
        for bad in ("", "Fable", "gpt"):
            s["tickets"][0]["model"] = bad
            self.state.write_text(json.dumps(s), encoding="utf-8")
            self.refused(says=repr(bad))

    def test_other_states_are_not_limited(self):
        r = run("ticket", "--state", self.state, "--id", "a-1", "--state-value", "review", "--model", "fable", "--effort", "low", "--model-reason", "Hard")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_whole_number_limit_refuses_nothing(self):
        s = json.loads(self.state.read_text(encoding="utf-8"))
        s["wip_limit"] = 1
        self.state.write_text(json.dumps(s), encoding="utf-8")
        r = self.pick("--model", "fable", "--effort", "low", "--model-reason", "Hard")
        self.assertEqual(r.returncode, 0, r.stderr)


class MarkAndLadderTests(PickBase):
    """HQ #66: a ticket's mark (small or hard), the one-rung step up, and `pick` and `picks`."""

    def setUp(self):
        super().setUp()
        (self.dir / "BUILD-RULES.md").write_text(TABLE.replace("\n\n## Set-up", "\n| builder-hard | opus high | opus high | opus high |\n\n## Set-up"), encoding="utf-8")

    def set_model(self, model):
        s = json.loads(self.state.read_text(encoding="utf-8"))
        s["tickets"][0].update(model=model, effort="medium", role="builder")
        self.state.write_text(json.dumps(s), encoding="utf-8")

    def test_no_mark_still_builds_and_takes_a_pick(self):
        self.assertNotIn("mark", self.ticket())
        r = self.pick("--model", "opus", "--effort", "high")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.ticket()["role"], "builder")

    def test_mark_is_written_and_cleared(self):
        self.assertEqual(self.pick("--mark", "small").returncode, 0)
        self.assertEqual(self.ticket()["mark"], "small")
        self.assertEqual(self.pick("--mark", "none").returncode, 0)
        self.assertNotIn("mark", self.ticket())
        self.assertNotEqual(self.pick("--mark", "huge").returncode, 0)

    def test_a_hard_ticket_picks_on_the_builder_hard_row(self):
        r = self.pick("--mark", "hard", "--model", "opus", "--effort", "high")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.ticket()["mark"], self.ticket()["role"]), ("hard", "builder-hard"))
        self.page.unlink()
        self.refused("--model", "sonnet", "--effort", "medium", says="builder-hard floor")  # the row's floor holds
        self.refused("--role", "builder", "--model", "opus", "--effort", "high", says="marked hard")

    def test_marking_a_picked_ticket_hard_needs_a_new_pick(self):
        self.set_model("opus")
        self.refused("--mark", "hard", says="needs a new pick")
        r = self.pick("--mark", "hard", "--model", "opus", "--effort", "high")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_bad_mark_in_the_state_fails_the_build(self):
        s = json.loads(self.state.read_text(encoding="utf-8"))
        s["tickets"][0]["mark"] = "Hard"
        self.state.write_text(json.dumps(s), encoding="utf-8")
        self.refused(says="'Hard'")

    def test_a_step_up_moves_one_rung(self):
        self.set_model("sonnet")
        r = self.pick("--model", "opus", "--effort", "high")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.pick("--model", "fable", "--effort", "low", "--model-reason", "Two fixes failed")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_step_that_skips_a_rung_is_refused_unless_dom_says(self):
        self.set_model("sonnet")
        self.refused("--model", "fable", "--effort", "low", "--model-reason", "Stuck", says="skips opus")
        self.set_model("haiku")
        self.refused("--model", "opus", "--effort", "high", says="haiku to opus skips sonnet")
        r = self.pick("--model", "fable", "--effort", "low", "--model-reason", "Dom said", "--doms-word")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_move_up_to_the_rows_floor_is_not_a_rung_skip(self):
        self.set_model("haiku")
        r = self.pick("--mark", "hard", "--model", "opus", "--effort", "high")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_step_down_or_a_first_pick_is_not_a_rung_check(self):
        self.assertEqual(self.pick("--model", "fable", "--effort", "low", "--model-reason", "Big").returncode, 0)
        self.assertEqual(self.pick("--model", "sonnet", "--effort", "medium").returncode, 0)

    def test_pick_checks_without_a_state(self):
        rules = self.dir / "BUILD-RULES.md"
        ok = run("pick", "--rules", rules, "--model", "opus", "--effort", "high")
        self.assertEqual((ok.returncode, ok.stdout.strip()), (0, "pick ok"), ok.stderr)
        for args, says in ((("--model", "sonnet", "--effort", "low"), "floor"),
                           (("--role", "helper", "--model", "opus", "--effort", "low", "--model-reason", "x"), "ceiling"),
                           (("--model", "opus", "--effort", "xhigh", "--model-reason", "x"), "--doms-word")):
            bad = run("pick", "--rules", rules, *args)
            self.assertNotEqual(bad.returncode, 0, args)
            self.assertIn(says, bad.stderr)
            self.assertNotIn("Traceback", bad.stderr)

    def test_picks_lists_them_by_model_as_a_sheet_table(self):
        s = dict(BASE, tickets=[
            {"id": "a-1", "title": "Fake", "state": "done", "model": "opus", "effort": "high", "role": "builder"},
            {"id": "a-2", "title": "Fake", "state": "done"},
            {"id": "a-3", "title": "Fake", "state": "done", "model": "fable", "effort": "low", "model_reason": "Two fixes failed"},
            {"id": "a-4", "title": "Fake", "state": "done", "model": "sonnet", "effort": "medium", "mark": "small"}])
        self.state.write_text(json.dumps(s), encoding="utf-8")
        r = run("picks", "--state", self.state)
        self.assertEqual(r.returncode, 0, r.stderr)
        block = json.loads(r.stdout)
        self.assertEqual(block["kind"], "table")
        self.assertEqual(block["rows"], [["sonnet", "medium", "a-4", "marked small"], ["opus", "high", "a-1", ""],
                                         ["fable", "low", "a-3", "Two fixes failed"], ["no model", "", "a-2", ""]])
        sys.path.insert(0, str(RUN.parent))
        import sheet
        self.assertIn("<td>marked small</td>", sheet.block(block, 0))  # the sheet draws it as it is


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.state = self.dir / "state.json"
        self.state.write_text(json.dumps(BASE), encoding="utf-8")
        self.page = self.dir / "page.html"

    def tearDown(self):
        self.tmp.cleanup()

    def load(self):
        return json.loads(self.state.read_text(encoding="utf-8"))

    def test_notes_append_and_page_shows_newest_first(self):
        self.assertEqual(run("note", "--state", self.state, "--text", "Second line", "--time", "10:00").returncode, 0)
        self.assertEqual(run("note", "--state", self.state, "--text", "Third line", "--time", "11:00").returncode, 0)
        self.assertEqual([e["text"] for e in self.load()["log"]], ["Run started.", "Second line", "Third line"])
        html = self.page.read_text(encoding="utf-8")
        self.assertLess(html.index("Third line"), html.index("Second line"))
        self.assertLess(html.index("Second line"), html.index("Run started."))

    def test_a_remote_builder_shows_its_machine_and_an_empty_machine_clears_it(self):
        r = run("ticket", "--state", self.state, "--id", "a-1", "--state-value", "building", "--owner", "builder-3", "--machine", " studio ")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.load()["tickets"][0]["machine"], "studio")
        html = self.page.read_text(encoding="utf-8")
        self.assertIn('<span class="who">builder-3 on studio</span>', html)  # the ticket card
        self.assertIn(">builder-3 · studio</text>", html)  # the builder's line on the roadmap
        self.assertEqual(run("ticket", "--state", self.state, "--id", "a-1", "--state-value", "building", "--machine", "").returncode, 0)
        self.assertNotIn("machine", self.load()["tickets"][0])
        self.assertIn('<span class="who">builder-3</span>', self.page.read_text(encoding="utf-8"))
        s = self.load()
        s["tickets"][0]["machine"] = 5
        self.state.write_text(json.dumps(s), encoding="utf-8")
        r = run("note", "--state", self.state, "--text", "x")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("machine that is not text", r.stderr)

    def test_note_time_defaults_to_clock(self):
        self.assertEqual(run("note", "--state", self.state, "--text", "x").returncode, 0)
        self.assertRegex(self.load()["log"][-1]["time"], r"^\d\d:\d\d$")

    def test_ticket_update(self):
        r = run("ticket", "--state", self.state, "--id", "a-1", "--state-value", "stuck", "--owner", "builder-1", "--reason", "Test fails")
        self.assertEqual(r.returncode, 0, r.stderr)
        t = self.load()["tickets"][0]
        self.assertEqual((t["state"], t["owner"], t["reason"]), ("stuck", "builder-1", "Test fails"))
        self.assertIn("Test fails", self.page.read_text(encoding="utf-8"))

    def test_invalid_state_value_refused_and_nothing_changes(self):
        before = self.state.read_text(encoding="utf-8")
        r = run("ticket", "--state", self.state, "--id", "a-1", "--state-value", "finished")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("finished", r.stderr)
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)
        self.assertFalse(self.page.exists())

    def test_unknown_ticket_refused(self):
        r = run("ticket", "--state", self.state, "--id", "zz", "--state-value", "done")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("zz", r.stderr)

    def test_empty_note_refused(self):
        self.assertNotEqual(run("note", "--state", self.state, "--text", "  ").returncode, 0)

    def test_broken_state_file_is_not_rewritten(self):
        bad = dict(BASE, tickets=[{"id": "a-1", "state": "nope"}])
        self.state.write_text(json.dumps(bad), encoding="utf-8")
        before = self.state.read_text(encoding="utf-8")
        self.assertNotEqual(run("note", "--state", self.state, "--text", "x").returncode, 0)
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)

    def test_page_rebuild_is_deterministic(self):
        run("note", "--state", self.state, "--text", "A", "--time", "10:00")
        first = self.page.read_bytes()
        run("ticket", "--state", self.state, "--id", "a-1", "--state-value", "to_build")  # same state, rebuilds
        self.assertEqual(first, self.page.read_bytes())

    def test_reason_cleared_when_leaving_stuck(self):
        run("ticket", "--state", self.state, "--id", "a-1", "--state-value", "stuck", "--reason", "Broken")
        run("ticket", "--state", self.state, "--id", "a-1", "--state-value", "building")
        self.assertNotIn("reason", self.load()["tickets"][0])

    def test_wrong_shape_is_refused_not_a_traceback(self):
        self.state.write_text(json.dumps(dict(BASE, log={})), encoding="utf-8")
        r = run("note", "--state", self.state, "--text", "x")
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stderr)

    def test_note_updated_sets_run_updated(self):
        self.assertEqual(run("note", "--state", self.state, "--text", "x", "--updated", "14:05").returncode, 0)
        self.assertEqual(self.load()["run"]["updated"], "14:05")
        self.assertIn("14:05", self.page.read_text(encoding="utf-8"))

    def test_bad_updated_time_refused_and_nothing_changes(self):
        before = self.state.read_text(encoding="utf-8")
        for bad in ("24:00", "9:5", "12:60", "noon"):
            r = run("note", "--state", self.state, "--text", "x", "--updated", bad)
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertIn("HH:MM", r.stderr)
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)
        self.assertFalse(self.page.exists())

    def test_check_stamps_the_clock_date_and_time_and_adds_no_log_line(self):
        before = time.strftime("%Y-%m-%d %H:%M")
        self.assertEqual(run("check", "--state", self.state).returncode, 0)
        st = self.load()
        self.assertIn(st["run"]["checked"], (before, time.strftime("%Y-%m-%d %H:%M")))
        self.assertEqual(st["log"], BASE["log"])
        self.assertIn('data-checked="%s"' % st["run"]["checked"].replace(" ", "T"), self.page.read_text(encoding="utf-8"))

    def test_check_at_sets_the_given_time(self):
        self.assertEqual(run("check", "--state", self.state, "--at", "2026-11-07 00:58").returncode, 0)
        self.assertEqual(self.load()["run"]["checked"], "2026-11-07 00:58")
        self.assertIn("Sat 7 Nov, 00:58", self.page.read_text(encoding="utf-8"))

    def test_bad_check_time_refused_and_nothing_changes(self):
        before = self.state.read_text(encoding="utf-8")
        for bad in ("2026-02-30 10:00", "2026-11-07 24:00", "2026-11-07T00:58", "11/07 00:58", "00:58", ""):
            r = run("check", "--state", self.state, "--at", bad)
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertIn("run.checked", r.stderr)
            self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)
        self.assertFalse(self.page.exists())

    def test_check_session_writes_the_coordinators_name_beside_the_state(self):
        name = self.state.with_name("coordinator.txt")
        self.assertEqual(run("check", "--state", self.state).returncode, 0)
        self.assertFalse(name.exists())  # no --session, no file
        for who in ("hq-4c", "hq-wt-t50-58"):  # a take-over writes over the old name
            self.assertEqual(run("check", "--state", self.state, "--session", who).returncode, 0)
            self.assertEqual(name.read_text(encoding="utf-8"), who + "\n")

    def test_bad_session_name_refused_and_nothing_changes(self):
        before = self.state.read_text(encoding="utf-8")
        for bad in ("", "hq 4c", "-hq", "hq-4c\nother", "a" * 65, "hq/4c", "This session is hq-4c"):
            r = run("check", "--state", self.state, "--session=" + bad)
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertIn("session name", r.stderr)
            self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)
        self.assertFalse(self.page.exists())
        self.assertFalse(self.state.with_name("coordinator.txt").exists())

    def test_progress_counts_done_and_adds_one_history_point(self):
        st = dict(BASE, run={"title": "Fake run", "updated": "15:30"},
                  tickets=[{"id": "a-1", "state": "done"}, {"id": "a-2", "state": "done"}, {"id": "a-3", "state": "building"}])
        self.state.write_text(json.dumps(st), encoding="utf-8")
        for _ in range(2):
            self.assertEqual(run("progress", "--state", self.state).returncode, 0)
        pr = self.load()["progress"]
        self.assertEqual((pr["done"], pr["total"]), (2, 3))
        self.assertEqual(pr["scope_history"], [{"label": "15:30", "done": 2, "total": 3}] * 2)  # one point per call
        self.assertTrue(self.page.exists())

    def test_progress_keeps_existing_total(self):
        st = dict(BASE, progress={"done": 0, "total": 10})
        st["tickets"] = [{"id": "a-1", "state": "done"}]
        self.state.write_text(json.dumps(st), encoding="utf-8")
        self.assertEqual(run("progress", "--state", self.state).returncode, 0)
        pr = self.load()["progress"]
        self.assertEqual((pr["done"], pr["total"]), (1, 10))  # base_done = max(0, 0 - 1) = 0

    def test_progress_keeps_earlier_work(self):
        st = dict(BASE, progress={"done": 4, "total": 10})
        st["tickets"] = [{"id": "a-1", "state": "done"}, {"id": "a-2", "state": "building"}]
        self.state.write_text(json.dumps(st), encoding="utf-8")
        self.assertEqual(run("progress", "--state", self.state).returncode, 0)
        pr = self.load()["progress"]
        self.assertEqual((pr["done"], pr["total"], pr["base_done"]), (4, 10, 3))
        self.assertEqual(run("ticket", "--state", self.state, "--id", "a-2", "--state-value", "done").returncode, 0)
        self.assertEqual(run("progress", "--state", self.state).returncode, 0)
        self.assertEqual(self.load()["progress"]["done"], 5)

    def test_progress_bad_state_refused_and_nothing_changes(self):
        self.state.write_text(json.dumps(dict(BASE, tickets=[{"id": "a-1", "state": "nope"}])), encoding="utf-8")
        before = self.state.read_text(encoding="utf-8")
        self.assertNotEqual(run("progress", "--state", self.state).returncode, 0)
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)
        self.assertFalse(self.page.exists())

    def test_progress_refuses_bad_run_updated(self):
        self.state.write_text(json.dumps(dict(BASE, run={"title": "x", "updated": "25:00"})), encoding="utf-8")
        before = self.state.read_text(encoding="utf-8")
        self.assertNotEqual(run("progress", "--state", self.state).returncode, 0)
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)

    def test_out_flag(self):
        out = self.dir / "sub" / "p.html"
        self.assertEqual(run("note", "--state", self.state, "--text", "x", "--out", out).returncode, 0)
        self.assertTrue(out.exists())


WALK = "Walk on made-up data: %s steps passed. Model called: %s. Privacy review: %s."


class WalkGateTests(unittest.TestCase):
    """run.py walk on a stand-in run folder: the walk's one-line result, the run's BUILD-RULES.md, and gate G2 on the Tower (HQ #198)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.state = self.dir / "state.json"
        self.state.write_text(json.dumps(BASE), encoding="utf-8")
        self.rules = self.dir / "BUILD-RULES.md"
        self.page = self.dir / "page.html"

    def tearDown(self):
        self.tmp.cleanup()

    def app(self, line=None):
        """The stand-in app's build rules. line is its App model line; None leaves the line out."""
        self.rules.write_text(TABLE if line is None else TABLE.replace("- Routing table:", line + "\n- Routing table:"), encoding="utf-8")

    def walk(self, steps="5 of 5", model="none shown", privacy="PASS", *args):
        return run("walk", "--state", self.state, "--result", WALK % (steps, model, privacy), "--time", "10:00", *args)

    def load(self):
        return json.loads(self.state.read_text(encoding="utf-8"))

    def gate(self):
        found = [g for g in self.load().get("gates") or [] if g.get("id") == "G2"]
        self.assertEqual(len(found), 1, found)
        return found[0]

    def test_an_app_marked_no_model_passes_the_walk_gate_with_no_ruling(self):
        self.app("- App model: `none (CLAUDE.md)`")
        r = self.walk()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.gate()["status"], "passed")
        self.assertIn("G2 passed", r.stdout)
        self.assertNotIn("Dom", r.stdout)  # nothing to ask
        state = self.load()
        self.assertFalse(state.get("needs_you"))
        self.assertFalse(state.get("standing"))
        self.assertIn('<circle class="sig-ok" cx=', self.page.read_text(encoding="utf-8"))
        for source in ("docs/rules.md, section 2", "HQ #198", "ticket 198", "t-3"):  # a file or a ticket is a source
            self.app("- App model: none (%s)" % source)
            self.assertEqual(self.walk("4 of 5").returncode, 0)
            self.assertEqual(self.walk().returncode, 0)
            self.assertEqual(self.gate()["why"], "The build rules say the app calls no model. Source: %s." % source)

    def test_an_app_that_calls_a_model_still_needs_the_model_call(self):
        for line in (None, "- App model: `stand-in-model`"):
            self.app(line)
            r = self.walk()
            self.assertEqual(r.returncode, 0, r.stderr)
            gate = self.gate()
            self.assertEqual(gate["status"], "failed", line)
            self.assertIn("No model call was shown", gate["why"])
            self.assertIn("G2 failed", r.stdout)
            self.assertIn("Ask Dom", r.stdout)
            self.assertNotIn('<circle class="sig-ok"', self.page.read_text(encoding="utf-8"))
            r = self.walk("5 of 5", "stand-in-model 1.5")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self.gate()["status"], "passed", line)

    def test_the_gate_record_on_the_tower_says_why_it_passed(self):
        self.app("- App model: none (CLAUDE.md)")
        self.assertEqual(self.walk().returncode, 0)
        why = "The build rules say the app calls no model. Source: CLAUDE.md."
        self.assertEqual(self.gate()["why"], why)
        html = self.page.read_text(encoding="utf-8")
        self.assertIn("Gate G2 passed. " + why, html)  # the roadmap's words, and the log line
        self.assertIn("</tspan> walk: app calls no model (passed)</text>", html)  # beside the signal
        entry = self.load()["log"][-1]
        self.assertEqual(entry, {"time": "10:00", "text": WALK % ("5 of 5", "none shown", "PASS") + " Gate G2 passed. " + why})
        self.assertEqual(self.walk("5 of 5", "stand-in-model 1.5").returncode, 0)
        why = "A model call was shown: stand-in-model 1.5."
        self.assertEqual(self.gate()["why"], why)
        html = self.page.read_text(encoding="utf-8")
        self.assertEqual(html.count("Gate G2 passed. " + why), 2)  # the roadmap's words, and the log line
        self.assertIn("</tspan> walk: model call shown (passed)</text>", html)

    def test_an_app_with_no_such_line_is_an_app_that_calls_a_model(self):
        template = (RUN.parent / "BUILD-RULES-template.md").read_text(encoding="utf-8")
        self.assertIn("- App model: ", template)  # the template's own placeholder must not read as "none"
        outside = TABLE.replace("## Set-up\n", "## Set-up\n\n- App model: none (CLAUDE.md)\n")
        self.assertIn("App model", outside)
        for text in (template, outside):
            self.rules.write_text(text, encoding="utf-8")
            self.assertEqual(self.walk().returncode, 0)
            self.assertEqual(self.gate()["status"], "failed", text[:40])
        for line in ("- App model: none", "- App model: none ()", "- App model: none (<rule file>)", "- App model: none (the coordinator)", "- App model: none (me)", "- App model: none (I checked)",
                     "- App model: none (I checked, 2 times)", "- App model: none (e.g. I think so)", "- App model: none (v. 2)",
                     "- App model: nonesuch (CLAUDE.md)", "- App model: none (CLAUDE.md)\n- App model: stand-in-model", "App model: none (CLAUDE.md)"):
            self.app(line)
            self.assertEqual(self.walk().returncode, 0, line)
            self.assertEqual(self.gate()["status"], "failed", line)
        self.rules.unlink()  # no rules file is no such line
        r = self.walk()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.gate()["status"], "failed")

    def test_a_line_that_also_names_a_model_is_not_a_plain_none(self):
        # the brackets must not span the line: text after the closing bracket means the app calls a model
        for line in ("- App model: none (CLAUDE.md) for the UI; gpt-4o-mini for search (t-12)", "- App model: none (CLAUDE.md) and fake-model-2 (t-12)",
                     "- App model: none (CLAUDE.md), fake-model-2", "- App model: none (CLAUDE.md (t-12))", "- App model: `none (CLAUDE.md)` for the UI",
                     "- App model: none (CLAUDE.md)."):
            self.app(line)
            r = self.walk()
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self.gate()["status"], "failed", line)
            self.assertIn("Ask Dom", r.stdout)
        self.app("- App model:   `none  (CLAUDE.md, t-12)`  ")  # spaces alone change nothing
        self.assertEqual(self.walk().returncode, 0)
        self.assertEqual(self.gate()["why"], "The build rules say the app calls no model. Source: CLAUDE.md, t-12.")

    def test_a_word_that_says_no_model_is_known_is_not_a_model_call(self):
        self.app()
        before = self.state.read_bytes()
        for word in ("unclear", "unspecified", "unknown", "missing", "unconfirmed", "Unclear", "still unconfirmed"):
            r = self.walk("5 of 5", word)
            self.assertNotEqual(r.returncode, 0, word)
            self.assertIn("neither", r.stderr)
            self.assertEqual(self.state.read_bytes(), before, word)
        self.assertEqual(self.walk("5 of 5", "fake-unclear-2").returncode, 0)  # part of a name is still a name
        self.assertEqual(self.gate()["status"], "passed")

    def test_rules_named_by_flag_are_the_ones_read(self):
        self.app()
        other = self.dir / "other" / "BUILD-RULES.md"
        other.parent.mkdir()
        other.write_bytes(TABLE.replace("- Routing table:", "- app model: None (ticket t-3)\n- Routing table:").replace("\n", "\r\n").encode("utf-8-sig"))
        self.assertEqual(self.walk().returncode, 0)
        self.assertEqual(self.gate()["status"], "failed")
        self.assertEqual(self.walk("5 of 5", "none shown", "PASS", "--rules", other).returncode, 0)
        self.assertEqual(self.gate()["status"], "passed")
        self.assertIn("Source: ticket t-3.", self.gate()["why"])

    def test_a_failed_step_or_privacy_review_fails_the_gate_for_any_app(self):
        self.app("- App model: none (CLAUDE.md)")
        for steps, privacy, says in (("4 of 5", "PASS", "4 of 5 steps passed."), ("0 of 0", "PASS", "0 of 0 steps passed."),
                                     ("5 of 5", "FIX", "Privacy review: FIX."), ("5 of 5", "not run", "Privacy review: not run.")):
            for model in ("none shown", "stand-in-model"):
                r = self.walk(steps, model, privacy)
                self.assertEqual(r.returncode, 0, r.stderr)
                gate = self.gate()
                self.assertEqual((gate["status"], gate["why"]), ("failed", says))
                self.assertNotIn("label", gate)
                self.assertNotIn("Ask Dom", r.stdout)  # a failed step is fixed, not ruled on
                self.assertTrue(self.load()["log"][-1]["text"].endswith("Gate G2 failed. " + says))
        self.assertNotIn('<circle class="sig-ok"', self.page.read_text(encoding="utf-8"))

    def test_a_new_walk_replaces_the_old_g2_and_keeps_the_other_gates(self):
        s = dict(BASE, gates=[{"id": "G1", "status": "passed"}, {"id": "G2", "status": "passed", "label": "typed by hand"}])
        self.state.write_text(json.dumps(s), encoding="utf-8")
        self.app()
        self.assertEqual(self.walk().returncode, 0)
        gates = self.load()["gates"]
        self.assertEqual(gates[0], {"id": "G1", "status": "passed"})
        self.assertEqual([g["id"] for g in gates], ["G1", "G2"])
        self.assertEqual(self.gate()["status"], "failed")
        self.assertNotIn("typed by hand", self.page.read_text(encoding="utf-8"))

    def test_a_result_out_of_shape_is_refused_and_nothing_changes(self):
        self.app("- App model: none (CLAUDE.md)")
        before = self.state.read_bytes()
        good = WALK % ("5 of 5", "none shown", "PASS")
        for result in ("The walk passed.", good.replace("5 of 5", "6 of 5"), good.replace("PASS", "pass"), good.replace("none shown", ""),
                       good.replace("none shown", "<name>"), good + " And more.", good.replace("made-up", "real"),
                       *(good.replace("none shown", x) for x in ("unknown", "no model", "not shown", "n/a", "none, shown", "model none shown", "tbd", "?", "-"))):
            r = run("walk", "--state", self.state, "--result", result)
            self.assertNotEqual(r.returncode, 0, result)
            self.assertNotIn("Traceback", r.stderr)
            self.assertEqual(len(r.stderr.strip().splitlines()), 1, r.stderr)
            self.assertEqual(self.state.read_bytes(), before, result)
            self.assertFalse(self.page.exists(), result)
        r = run("walk", "--state", self.state, "--result", good, "--time", "25:00")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.state.read_bytes(), before)


CARD = Path(__file__).parent.parent / "MODELS.md"
IDS = "claude-haiku-5-5,claude-sonnet-5-6,claude-opus-5-6,claude-fable-5-2"


def fake_card(checked="2026-11-01", ids=IDS.split(",")):
    blocks = "".join("## %s\n\n- Id: `%s`. Alias for `--model`: `x`.\n- Source: fake.\n- Checked: %s\n\n" % (i, i, checked) for i in ids)
    return "# Model card\n\nChecked: %s\n\n%s" % (checked, blocks)


class ModelCardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.state = self.dir / "state.json"
        self.state.write_text(json.dumps(BASE), encoding="utf-8")
        self.page = self.dir / "page.html"
        self.card = self.dir / "MODELS.md"

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, card=None, today="2026-11-11", ids=IDS):
        if card is not None:
            self.card.write_text(card, encoding="utf-8")
        return run("models", "--state", self.state, "--card", self.card, "--today", today, "--ids", ids)

    def needs(self):
        return json.loads(self.state.read_text(encoding="utf-8")).get("needs_you", [])

    def test_stale_card_adds_one_line(self):
        r = self.check(fake_card("2026-10-11"))  # 31 days before today
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.needs()), 1)
        self.assertIn("2026-10-11", self.needs()[0])
        self.assertIn("HQ ticket", self.needs()[0])
        self.assertIn(self.needs()[0], self.page.read_text(encoding="utf-8"))

    def test_missing_id_adds_one_line_naming_it(self):
        r = self.check(fake_card(), ids=IDS + ",claude-sonnet-6")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.needs()), 1)
        self.assertIn("claude-sonnet-6", self.needs()[0])
        self.assertNotIn("claude-opus-5-6", self.needs()[0])
        self.assertIn("HQ ticket", self.needs()[0])

    def test_id_above_the_first_block_does_not_count(self):
        card = fake_card().replace("Checked: 2026-11-01\n\n", "Checked: 2026-11-01\n\n- Id: `claude-sonnet-6`\n\n", 1)
        self.assertEqual(self.check(card, ids=IDS + ",claude-sonnet-6").returncode, 0)
        self.assertIn("claude-sonnet-6", self.needs()[0])

    def test_stale_and_missing_share_one_line(self):
        self.assertEqual(self.check(fake_card("2026-01-01"), ids=IDS + ",claude-sonnet-6").returncode, 0)
        self.assertEqual(len(self.needs()), 1)
        self.assertIn("2026-01-01", self.needs()[0])
        self.assertIn("claude-sonnet-6", self.needs()[0])

    def test_fresh_complete_card_changes_nothing(self):
        before = self.state.read_text(encoding="utf-8")
        r = self.check(fake_card("2026-10-12"))  # 30 days before today: still fresh
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)
        self.assertFalse(self.page.exists())

    def test_same_line_is_not_added_twice(self):
        self.check(fake_card("2026-01-01"))
        self.check()
        self.assertEqual(len(self.needs()), 1)

    def test_bad_dates_refused_and_nothing_changes(self):
        before = self.state.read_text(encoding="utf-8")
        for card, today in ((fake_card(), "2026-13-01"), (fake_card(), "11/11/2026"), (fake_card(), ""),
                            (fake_card("2026-02-30"), "2026-11-11"), (fake_card("2026-12-01"), "2026-11-11"),
                            ("# Model card\n\n## x\n\n- Id: `claude-haiku-5-5`.\n- Checked: 2026-11-11\n", "2026-11-11")):
            r = self.check(card, today=today)
            self.assertNotEqual(r.returncode, 0, (card[:40], today))
            self.assertIn("run.py:", r.stderr)
            self.assertEqual(self.state.read_text(encoding="utf-8"), before)
            self.assertFalse(self.page.exists())

    def test_empty_ids_refused(self):
        self.assertNotEqual(self.check(fake_card(), ids=" , ").returncode, 0)

    def test_shipped_card_is_complete_and_every_block_has_a_source_and_date(self):
        text = CARD.read_text(encoding="utf-8")
        checked = re.search(r"^Checked: (\S+)$", text, re.M).group(1)
        r = run("models", "--state", self.state, "--card", CARD, "--today", checked, "--ids", IDS)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.needs(), [])
        blocks = re.split(r"^## ", text, flags=re.M)[1:]
        self.assertEqual(len(blocks), 4)
        for b in blocks:
            self.assertRegex(b, r"(?m)^- Source: \S", b.splitlines()[0])
            self.assertRegex(b, r"(?m)^- Checked: \d{4}-\d{2}-\d{2}$", b.splitlines()[0])


if __name__ == "__main__":
    unittest.main()
