"""HQ #240: each ticket's peak size, handovers, tokens, fix rounds and superseded reports, kept in the run state across handovers."""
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


def run(*args, env=None):
    return subprocess.run([sys.executable, str(RUN)] + [str(a) for a in args], capture_output=True, text=True, env=env)


def row(context, total_id="m1"):
    usage = {"input_tokens": context, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 0}
    return {"type": "assistant", "message": {"id": total_id, "usage": usage, "model": "claude-opus-5-5"}}


class TicketNumbersTests(unittest.TestCase):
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
                                       "tickets": [{"id": "t-9", "title": "Fake", "state": "building"},
                                                   {"id": "t-90", "title": "Other fake", "state": "to_build"}]}), encoding="utf-8")
        (self.d / "reports").mkdir()

    def tearDown(self):
        self._t.cleanup()

    def session(self, name, *contexts, age=0):
        """One builder session: each context is one reply, so the last is the window and their sum is the total."""
        f = self.folder / (name + ".jsonl")
        f.write_text("".join(json.dumps(row(c, "m%d" % i)) + "\n" for i, c in enumerate(contexts)), encoding="utf-8")
        os.utime(f, (time.time() - age, time.time() - age))

    def measure(self):
        r = run("size", "--worktree", self.wt, "--state", self.sp, "--id", "t-9", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def ticket(self, tid="t-9"):
        return [t for t in json.loads(self.sp.read_text(encoding="utf-8"))["tickets"] if t["id"] == tid][0]

    def tick(self, *args, state="building", tid="t-9"):
        return run("ticket", "--state", self.sp, "--id", tid, "--state-value", state, *args)

    def report(self, tid="t-9", text="Ticket: t-9\n"):
        (self.d / "reports" / ("%s.md" % tid)).write_text(text, encoding="utf-8")

    def test_the_peak_is_the_largest_size_and_a_handover_keeps_it(self):
        self.session("b1", 40, 120)
        self.measure()
        self.session("b1", 40, 120, 90)  # the window can shrink after a compaction
        self.measure()
        t = self.ticket()
        self.assertEqual((t["size"], t["size_peak"]), (90, 120))
        self.assertEqual(self.tick("--handover").returncode, 0)
        t = self.ticket()
        self.assertNotIn("size", t)
        self.assertEqual((t["size_peak"], t["handovers"]), (120, 1))
        self.session("b2", 30, age=-10)  # the fresh builder is newer
        self.measure()
        t = self.ticket()
        self.assertEqual((t["size"], t["size_peak"]), (30, 120))

    def test_tokens_add_up_each_builder_session_once(self):
        self.session("b1", 40, 60)
        self.measure()
        self.measure()  # a second measure of the same session replaces, never adds
        self.assertEqual(self.ticket()["tokens"], 100)
        self.session("b1", 40, 60, 70)
        self.measure()
        self.assertEqual(self.ticket()["tokens"], 170)
        self.tick("--handover")
        self.session("b2", 25, age=-10)
        self.measure()
        t = self.ticket()
        self.assertEqual(t["tokens"], 195)
        self.assertEqual(t["token_sessions"], {"b1": 170, "b2": 25})

    def test_tokens_by_hand_for_a_builder_with_no_transcript(self):
        r = self.tick("--tokens", "5000", "--session", "builder-240")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.tick("--tokens", "6000", "--session", "builder-240")  # the same session again replaces
        self.assertEqual(r.returncode, 0, r.stderr)
        self.tick("--tokens", "700", "--session", "builder-240-fix")
        t = self.ticket()
        self.assertEqual((t["tokens"], t["token_sessions"]), (6700, {"builder-240": 6000, "builder-240-fix": 700}))

    def test_bad_tokens_are_refused_and_change_nothing(self):
        before = self.sp.read_bytes()
        for args, said in ((("--tokens", "5000"), "--tokens needs --session"),
                           (("--session", "b"), "--session needs --tokens"),
                           (("--tokens", "-1", "--session", "b"), "--tokens"),
                           (("--tokens", "lots", "--session", "b"), "--tokens"),
                           (("--tokens", "5", "--session", " "), "--session")):
            r = self.tick(*args)
            self.assertNotEqual(r.returncode, 0, args)
            self.assertIn(said, r.stderr, args)
        self.assertEqual(self.sp.read_bytes(), before)

    def test_fix_rounds_count_and_a_fresh_builder_round_counts_twice(self):
        self.assertEqual(self.tick("--fix-round").returncode, 0)
        r = self.tick("--fix-round", "--fresh-builder")
        self.assertEqual(r.returncode, 0, r.stderr)
        t = self.ticket()
        self.assertEqual((t["fix_rounds"], t["fix_rounds_fresh"]), (2, 1))
        before = self.sp.read_bytes()
        r = self.tick("--fresh-builder")
        self.assertIn("--fresh-builder needs --fix-round", r.stderr)
        self.assertEqual(self.sp.read_bytes(), before)

    def test_supersede_moves_the_report_and_counts_old_reports_on_disk(self):
        old = self.d / "reports" / "old"
        old.mkdir()
        (old / "t-9-1.md").write_text("an earlier move by hand\n", encoding="utf-8")
        (old / "t-90-1.md").write_text("another ticket\n", encoding="utf-8")
        self.report(text="second report\n")
        r = self.tick("--supersede")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.d / "reports" / "t-9.md").exists())
        self.assertEqual((old / "t-9-2.md").read_text(encoding="utf-8"), "second report\n")
        self.assertEqual(self.ticket()["superseded"], 2)
        self.assertNotIn("superseded", self.ticket("t-90"))
        self.report(text="third report\n")
        self.tick("--supersede")
        self.assertEqual(((old / "t-9-3.md").read_text(encoding="utf-8"), self.ticket()["superseded"]), ("third report\n", 3))

    def test_supersede_refusals_change_nothing(self):
        before = self.sp.read_bytes()
        r = self.tick("--supersede")
        self.assertIn("no report to supersede", r.stderr)
        self.report()
        r = self.tick("--supersede", state="done")
        self.assertIn("done", r.stderr)
        self.assertTrue((self.d / "reports" / "t-9.md").exists())
        self.assertFalse((self.d / "reports" / "old").exists())
        r = self.tick("--supersede", state="nonsense")
        self.assertNotEqual(r.returncode, 0)
        self.assertTrue((self.d / "reports" / "t-9.md").exists())
        self.assertEqual(self.sp.read_bytes(), before)

    def test_numbers_prints_every_ticket_as_a_table_and_writes_nothing(self):
        self.session("b1", 40, 120)
        self.measure()
        self.tick("--handover")
        self.tick("--fix-round", "--fresh-builder")
        self.tick("--size-note", "1 h 40, 210 tool uses")
        before = self.sp.read_bytes()
        r = run("numbers", "--state", self.sp)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        self.assertEqual(got["kind"], "table")
        self.assertEqual(got["heads"], ["Ticket", "Size", "Peak", "Handovers", "Tokens", "Fix rounds", "By a fresh builder", "Superseded reports"])
        self.assertEqual(got["rows"], [["t-9", "1 h 40, 210 tool uses", "120", "1", "160", "1", "1", "0"],
                                       ["t-90", "not measured", "not measured", "0", "not measured", "0", "0", "0"]])
        self.assertEqual(self.sp.read_bytes(), before)

    def test_the_numbers_survive_a_coordinator_take_over(self):
        self.session("b1", 40, 120)
        self.measure()
        self.tick("--fix-round", "--fresh-builder")
        self.tick("--tokens", "900", "--session", "fix-builder")
        self.report()
        self.tick("--supersede")
        kept = {k: v for k, v in self.ticket().items() if k in ("size_peak", "tokens", "token_sessions", "fix_rounds", "fix_rounds_fresh", "superseded")}
        self.assertEqual(len(kept), 6)
        # the old coordinator's last steps, then the new one's take-over steps (SKILL.md section 10), each a fresh process
        steps = (("note", "--text", "Coordinator session ended: context=1 total=1 fresh=1"),
                 ("needs", "--call", "Close the old coordinator window, then paste the prompt from the handoff.", "--recommendation", "Close it.",
                  "--evidence", "Fake.", "--risk", "None.", "--link", "https://claude.ai/artifact/fake", "--reason", "scope"),
                 ("note", "--text", "Coordinator session started"),
                 ("check", "--session", "NewCoordinator", "--at", "2026-12-10 18:00"),
                 ("needs", "--clear", "--call", "Close the old coordinator window, then paste the prompt from the handoff."),
                 ("progress",))
        for step in steps:
            r = run(step[0], "--state", self.sp, *step[1:])
            self.assertEqual(r.returncode, 0, (step, r.stderr))
        self.measure()  # the new coordinator measures the same builder session: no double count
        self.tick("--handover")
        t = self.ticket()
        self.assertEqual({k: t[k] for k in kept}, kept)
        self.assertEqual(t["handovers"], 1)

    def test_a_bad_number_in_the_state_fails_the_build(self):
        for key, value in (("size_peak", -1), ("tokens", "many"), ("fix_rounds", 1.5), ("fix_rounds_fresh", True),
                           ("superseded", None), ("token_sessions", {"b1": -3}), ("token_sessions", [1])):
            self.sp.write_text(json.dumps({"tickets": [{"id": "t-9", "title": "Fake", "state": "building", key: value}]}), encoding="utf-8")
            before = self.sp.read_bytes()
            r = run("note", "--state", self.sp, "--text", "Fake note.")
            self.assertNotEqual(r.returncode, 0, key)
            self.assertIn(key, r.stderr)
            self.assertEqual(self.sp.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
