"""The Feel line: a screen change's report carries the summary of ui-ux/check.py, and run.py report holds it.

Run: python -m pytest skills/coordinate/tests/test_feel_line.py
"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

COORD = Path(__file__).resolve().parent.parent
RUN = COORD / "run.py"
RULES = COORD / "BUILD-RULES-template.md"
REPO = COORD.parent.parent
CHECK = REPO / "ui-ux" / "check.py"
STANDINS = REPO / "ui-ux" / "tests" / "standins"

HEAD = """Ticket: t-1 Fake
State: done
Branch/commit: fake abc123
Test: pytest -> 1 passed
New tests: 1, each 3/3 pass
Range reviewed: C:/wt int...HEAD
Merge conflict: none
Standards+Spec: pass
Codex: pass
"""
TAIL = """Acceptance:
- one criterion, ran a check, saw it pass
Severe: none
Known limits:
- one limit
Needs Dom: none
"""
SCREEN = "Browser: 3 PASS, 0 FAIL\n{feel}Design: 375x812 | no design file | 9/9 yes\nDom check: off\n"
PASS = "Feel: pass | scan yes | probe yes | fail 0 | near 0 | not measured 0\n"
FAIL_I5 = "Feel: fail | scan yes | probe no | fail 1 (I5) | near 0 | not measured 0"
FAIL_TWO = "Feel: fail | scan yes | probe yes | fail 2 (I5, H1) | near 0 | not measured 0"


def older_line(feel):
    """The Older line that goes with an older mark (ticket 197), or none."""
    m = re.search(r" \| older \(([^()]*)\)", feel)
    if not m:
        return ""
    ids = [x.strip() for x in m.group(1).split(",") if x.strip()] or ["I5"]
    return "Older: " + "; ".join("%s app/style.css:%d (ticket older-%d)" % (x, i + 2, i + 1) for i, x in enumerate(ids)) + "\n"


def report(feel=PASS, screen=True):
    feel += older_line(feel)
    return HEAD + (SCREEN.format(feel=feel) if screen else feel) + TAIL


def run(*args):
    return subprocess.run([sys.executable, str(RUN)] + [str(a) for a in args], capture_output=True, text=True)


def check(text):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "t-1.md"
        f.write_text(text, encoding="utf-8")
        return run("report", "--file", f, "--rules", RULES)


class FeelLine(unittest.TestCase):
    def assertOk(self, text):
        r = check(text)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "report ok"), r.stderr)

    def assertRefused(self, text, *words):
        r = check(text)
        self.assertNotEqual(r.returncode, 0, text)
        for w in words:
            self.assertIn(w, r.stderr)

    def test_a_screen_change_with_the_feel_line_passes(self):
        self.assertOk(report())

    def test_a_screen_change_with_no_feel_line_is_refused_by_name(self):
        self.assertRefused(report(feel=""), "Feel is missing")

    def test_a_ticket_that_changes_no_screen_needs_no_feel_line(self):
        self.assertOk(report(feel="", screen=False))

    def test_a_feel_line_alone_asks_for_the_other_screen_lines(self):
        self.assertRefused(report(screen=False), "Browser is missing", "Design is missing")

    def test_a_fail_is_refused_and_named(self):
        self.assertRefused(report(feel=FAIL_I5 + "\n"), "Feel shows a fail", "I5", "older (")

    def test_a_fail_marked_older_passes(self):
        self.assertOk(report(feel=FAIL_I5 + " | older (I5)\n"))

    def test_each_failed_line_must_be_marked_older(self):
        self.assertRefused(report(feel=FAIL_TWO + " | older (I5)\n"), "Feel shows a fail", "H1")
        self.assertOk(report(feel=FAIL_TWO + " | older (I5, H1)\n"))

    def test_a_fail_count_under_a_pass_word_is_still_a_fail(self):
        self.assertRefused(report(feel="Feel: pass | scan yes | probe no | fail 1 (I5) | near 0 | not measured 0\n"),
                           "Feel is not the last line of ui-ux/check.py")

    def test_a_line_that_is_not_the_check_summary_is_refused(self):
        for bad in ("Feel: ran it, looks fine\n", "Feel: great | scan yes | probe yes | fail 0 | near 0 | not measured 0\n",
                    "Feel: fail | scan yes | probe yes | near 0 | not measured 0\n"):
            self.assertRefused(report(feel=bad), "Feel is not the last line of ui-ux/check.py")

    def test_an_older_mark_on_a_pass_or_a_line_that_did_not_fail_is_refused(self):
        self.assertRefused(report(feel=PASS.rstrip("\n") + " | older (I5)\n"), "older")
        self.assertRefused(report(feel=FAIL_I5 + " | older (I5, K9)\n"), "K9")

    def test_near_and_not_measured_do_not_refuse(self):
        self.assertOk(report(feel="Feel: near | scan yes | probe yes | fail 0 | near 1 | not measured 0\n"))
        self.assertOk(report(feel="Feel: not measured | scan yes | probe no | fail 0 | near 0 | not measured 3\n"))


    def test_a_line_that_is_not_exactly_the_check_summary_is_refused(self):
        for bad in ("Feel: pass | fail 0 | near 0 | not measured 0",
                    "Feel: pass | scan yes | probe yes | fail 0 | near 0 | not measured 2",
                    "Feel: not measured | scan yes | probe yes | fail 0 | near 0 | not measured 0",
                    "Feel: near | scan yes | probe yes | fail 0 | near 0 | not measured 0",
                    "Feel: pass | scan yes | probe yes | fail 0 (I5) | near 0 | not measured 0",
                    "Feel: fail | scan yes | probe yes | fail 2 (I5) | near 0 | not measured 0",
                    "Feel: fail | scan yes | probe yes | fail 2 (I5, I5) | near 0 | not measured 0 | older (I5)"):
            self.assertRefused(report(feel=bad + "\n"), "Feel is not the last line of ui-ux/check.py")

    def test_the_line_must_be_spaced_as_the_check_prints_it(self):
        for bad in ("Feel: fail | scan yes | probe yes | fail 2 (I5,H1) | near 0 | not measured 0 | older (I5, H1)",
                    "Feel: pass |  scan yes | probe yes | fail 0 | near 0 | not measured 0",
                    "Feel: pass | scan yes\n| probe yes | fail 0 | near 0 | not measured 0"):
            self.assertRefused(report(feel=bad + "\n"), "Feel is not the last line of ui-ux/check.py")

    def test_an_older_mark_must_name_each_line_once(self):
        for bad in (FAIL_I5 + " | older ()", FAIL_I5 + " | older (I5, I5)"):
            self.assertRefused(report(feel=bad + "\n"), "older")


    def test_the_eight_part_line_with_warn_and_the_project_part_passes(self):
        # ticket 184 adds "warn N (ids)" and a project part at the end, and "warn" as a first word
        for good in ("Feel: pass | scan yes | probe yes | fail 0 | near 0 | not measured 0 | warn 0 | no project file",
                     "Feel: warn | scan yes | probe no | fail 0 | near 1 | not measured 0 | warn 1 (J2) | changed J2 to warn",
                     "Feel: near | scan yes | probe yes | fail 0 | near 2 | not measured 0 | warn 0 | changed none"):
            self.assertOk(report(feel=good + "\n"))

    def test_warn_is_not_a_fail_but_a_fail_beside_it_still_is(self):
        self.assertRefused(report(feel="Feel: fail | scan yes | probe yes | fail 1 (I5) | near 0 | not measured 0"
                                       " | warn 1 (J2) | changed J2 to warn\n"), "Feel shows a fail", "I5")
        self.assertOk(report(feel="Feel: fail | scan yes | probe yes | fail 1 (I5) | near 0 | not measured 0"
                                  " | warn 1 (J2) | changed J2 to warn | older (I5)\n"))

    def test_the_first_word_must_be_the_worst_result_with_warn_in_the_order(self):
        for bad in ("Feel: pass | scan yes | probe yes | fail 0 | near 0 | not measured 0 | warn 1 (J2) | changed none",
                    "Feel: warn | scan yes | probe yes | fail 0 | near 0 | not measured 1 | warn 1 (J2) | changed none",
                    "Feel: warn | scan yes | probe yes | fail 0 | near 0 | not measured 0 | warn 0 | changed none",
                    "Feel: warn | scan yes | probe yes | fail 0 | near 0 | not measured 0 | warn 2 (J2) | changed none"):
            self.assertRefused(report(feel=bad + "\n"), "Feel is not the last line of ui-ux/check.py")

    def test_three_or_more_older_fails_pass_the_word_limit(self):
        ids = "A1, A2, B1, C3, D4"
        self.assertOk(report(feel="Feel: fail | scan yes | probe yes | fail 5 (%s) | near 0 | not measured 0"
                                  " | warn 0 | no project file | older (%s)\n" % (ids, ids)))

    def test_the_colon_spacing_and_the_counts_are_as_printed(self):
        for bad in ("Feel:pass | scan yes | probe yes | fail 0 | near 0 | not measured 0",
                    "Feel:  pass | scan yes | probe yes | fail 0 | near 0 | not measured 0",
                    "Feel:\tpass | scan yes | probe yes | fail 0 | near 0 | not measured 0",
                    "Feel: pass | scan yes | probe yes | fail 00 | near 0 | not measured 0",
                    "Feel: pass | scan yes | probe yes | fail 0 | near 0 | not measured 0 | near 0"):
            self.assertRefused(report(feel=bad + "\n"), "Feel is not the last line of ui-ux/check.py")

    def test_a_feel_line_with_a_space_before_the_colon_is_refused(self):
        self.assertRefused(report(feel="Feel : " + FAIL_I5[6:] + "\n", screen=False), "Feel :")


class OldRules(unittest.TestCase):
    """A run that started before this change keeps its own copy of the rules, with no Feel line in the shape."""

    def check_old(self, text):
        old = "".join(l for l in RULES.read_text(encoding="utf-8").splitlines(keepends=True) if not l.startswith("Feel:"))
        with tempfile.TemporaryDirectory() as d:
            rules = Path(d) / "BUILD-RULES.md"
            rules.write_text(old, encoding="utf-8")
            f = Path(d) / "t-1.md"
            f.write_text(text, encoding="utf-8")
            return run("report", "--file", f, "--rules", rules)

    def test_an_old_copy_still_refuses_a_fail_on_a_feel_line(self):
        r = self.check_old(report(feel=FAIL_I5 + "\n"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Feel shows a fail", r.stderr)

    def test_an_old_copy_refuses_an_empty_feel_line(self):
        r = self.check_old(report(feel="Feel:\n"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Feel is empty", r.stderr)

    def test_an_old_copy_takes_a_good_feel_line_or_none(self):
        self.assertEqual(self.check_old(report()).returncode, 0)
        self.assertEqual(self.check_old(report(feel="")).returncode, 0)


class Template(unittest.TestCase):
    def test_the_template_names_the_check_command_and_the_older_mark(self):
        text = RULES.read_text(encoding="utf-8")
        self.assertIn("`ui-ux/check.py` at the plugin's root", text)
        self.assertIn("Feel:", text)
        self.assertIn("older (", text)
        self.assertIn("python <coordinate scripts>/../../ui-ux/check.py", text)
        shape = text.split("## Report", 1)[1]
        feel = next(l for l in shape.splitlines() if l.startswith("Feel:"))
        self.assertIn("screen changes only", feel)


@unittest.skipUnless(CHECK.is_file(), "ui-ux/check.py is not in this tree")
class StandInRun(unittest.TestCase):
    """A stand-in coordinator run: a builder runs the check on a stand-in app, writes its report, and the coordinator reads it."""

    def feel(self, project):
        # Only I5: these are I5's stand-ins, and other checks judge other lines on the same page.
        r = subprocess.run([sys.executable, str(CHECK), "--app", "phone", "--line", "I5", "--project", str(project)],
                           capture_output=True, text=True, cwd=str(REPO))
        lines = [l for l in r.stdout.splitlines() if l.startswith("Feel:")]
        self.assertEqual(len(lines), 1, r.stdout + r.stderr)
        return lines[0]

    def test_the_run_reads_a_report_with_the_feel_line(self):
        clean = self.feel(STANDINS / "i5" / "clean")
        bad = self.feel(STANDINS / "i5" / "bad")
        self.assertTrue(clean.startswith("Feel: pass"), clean)
        self.assertTrue(bad.startswith("Feel: fail"), bad)
        with tempfile.TemporaryDirectory() as d:
            reports = Path(d) / "reports"
            reports.mkdir()
            (reports / "t-1.md").write_text(report(feel=clean + "\n"), encoding="utf-8")
            r = run("report", "--file", reports / "t-1.md", "--rules", RULES)
            self.assertEqual(r.returncode, 0, r.stderr)
            g = run("digest", "--dir", reports)
            self.assertEqual(g.returncode, 0, g.stderr)
            self.assertIn(clean, g.stdout)
            (reports / "t-2.md").write_text(report(feel=bad + "\n").replace("t-1", "t-2"), encoding="utf-8")
            r = run("report", "--file", reports / "t-2.md", "--rules", RULES)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("I5", r.stderr)
            (reports / "t-2.md").write_text(report(feel=bad + " | older (I5)\n").replace("t-1", "t-2"), encoding="utf-8")
            self.assertEqual(run("report", "--file", reports / "t-2.md", "--rules", RULES).returncode, 0)


if __name__ == "__main__":
    unittest.main()
