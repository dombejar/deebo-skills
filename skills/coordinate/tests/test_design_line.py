"""The Design and Dom check lines (ticket 196): the size, the design file, and the reviewer's own marks.

Run: python -m pytest skills/coordinate/tests/test_design_line.py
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

HEAD = """Ticket: t-7 Fake
State: done
Branch/commit: fake abc123
Test: pytest -> 1 passed
New tests: 1, each 3/3 pass
Range reviewed: C:/wt int...HEAD
Merge conflict: none
Standards+Spec: pass
Codex: pass
Browser: 3 PASS, 0 FAIL
Feel: pass | scan yes | probe yes | fail 0 | near 0 | not measured 0 | warn 0 | no project file
"""
TAIL = """Acceptance:
- one criterion, ran a check, saw it pass
Severe: none
Known limits:
- one limit
Needs Dom: none
"""
GOOD = "Design: 375x812 | design file follows | 2/3 yes; A3 no (home, new, ticket #12)\nDom check: not the Tower\n"
VERDICT = """size: 375x812
design file: follows
A1: yes
A2: yes
A3: no, new, home: the strong button is bigger, not a different style
"""
PERSON = re.compile(r"\bDom\b")


def report(screen=GOOD):
    return HEAD + screen + TAIL


class Base(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.run_dir = Path(self._d.name)
        (self.run_dir / "reports").mkdir()

    def tearDown(self):
        self._d.cleanup()

    def check(self, text, verdict=None, where="auto"):
        f = self.run_dir / "reports" / "t-7.md"
        f.write_text(text, encoding="utf-8")
        args = [sys.executable, str(RUN), "report", "--file", str(f), "--rules", str(RULES)]
        if verdict is not None:
            v = self.run_dir / "design" / "t-7.txt" if where == "auto" else self.run_dir / "elsewhere.txt"
            v.parent.mkdir(exist_ok=True)
            v.write_text(verdict, encoding="utf-8")
            if where != "auto":
                args += ["--design", str(v)]
        return subprocess.run(args, capture_output=True, text=True)

    def assertOk(self, text, verdict=None, where="auto"):
        r = self.check(text, verdict, where)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "report ok"), r.stderr)

    def assertRefused(self, text, *words, verdict=None, where="auto"):
        r = self.check(text, verdict, where)
        self.assertNotEqual(r.returncode, 0, text)
        for w in words:
            self.assertIn(w, r.stderr)


class DesignLine(Base):
    def test_a_design_line_with_the_size_and_the_design_file_passes(self):
        self.assertOk(report())
        self.assertOk(report("Design: 1440x900 | no design file | 60/60 yes\nDom check: not the Tower\n"))
        self.assertOk(report("Design: 375x812 | design file does not follow (spacing off the scale) | 59/60 yes;"
                             " J12 no (list, older)\nDom check: 4/4 yes\n"))

    def test_a_design_line_with_no_size_is_refused(self):
        self.assertRefused(report("Design: 9/9 yes\nDom check: off\n"), "Design", "375x812")

    def test_a_design_line_that_does_not_say_if_the_screen_follows_the_design_file_is_refused(self):
        self.assertRefused(report("Design: 375x812 | 60/60 yes\nDom check: off\n"), "design file")

    def test_more_yes_than_questions_is_refused(self):
        self.assertRefused(report("Design: 375x812 | no design file | 61/60 yes\nDom check: off\n"), "61/60")

    def test_a_ticket_with_no_screen_needs_no_design_line(self):
        self.assertOk(HEAD.replace("Browser: 3 PASS, 0 FAIL\n", "").split("Feel:")[0] + TAIL)


class Verdict(Base):
    def test_a_report_that_copies_the_reviewer_passes(self):
        self.assertOk(report(), verdict=VERDICT)
        self.assertOk(report(), verdict=VERDICT, where="named")

    def test_a_builder_who_moves_new_to_older_is_refused(self):
        moved = report(GOOD.replace("(home, new, ticket #12)", "(home, older)"))
        self.assertRefused(moved, "A3", "new", "older", "reviewer", verdict=VERDICT)
        self.assertRefused(moved, "A3", verdict=VERDICT, where="named")
        only = report(GOOD.replace("(home, new, ticket #12)", "(home, report-only)"))
        self.assertRefused(only, "A3", verdict=VERDICT)

    def test_a_builder_who_drops_a_new_no_is_refused(self):
        self.assertRefused(report("Design: 375x812 | design file follows | 2/3 yes\nDom check: not the Tower\n"),
                           "A3", verdict=VERDICT)

    def test_the_coordinator_may_rule_a_new_no_older(self):
        ruled = VERDICT + "ruled: A3 older: the button came from the shared header, which this ticket did not touch\n"
        self.assertOk(report(GOOD.replace("(home, new, ticket #12)", "(home, older)")), verdict=ruled)

    def test_the_size_must_match_the_reviewer(self):
        self.assertRefused(report(GOOD.replace("375x812", "1440x900")), "1440x900", "375x812", verdict=VERDICT)

    def test_the_design_file_answer_must_match_the_reviewer(self):
        self.assertRefused(report(), "design file", verdict=VERDICT.replace("follows", "does not follow: colors"))

    def test_the_count_must_match_the_reviewer(self):
        self.assertRefused(report(GOOD.replace("2/3 yes", "3/3 yes")), "2/3", verdict=VERDICT)

    def test_a_tower_verdict_needs_its_dom_check(self):
        tower = VERDICT + "DC1: yes\nDC2: yes\nDC3: no, new, the page: the log is cramped\nDC4: yes\n"
        self.assertRefused(report(), "Dom check", verdict=tower)
        self.assertRefused(report(GOOD.replace("not the Tower", "4/4 yes")), "DC3", verdict=tower)
        self.assertRefused(report(GOOD.replace("not the Tower", "3/4 yes; DC3 no (the page, older)")), "DC3", verdict=tower)
        self.assertOk(report(GOOD.replace("not the Tower", "3/4 yes; DC3 no (the page, new)")), verdict=tower)

    def test_an_app_screen_verdict_has_no_dom_check(self):
        self.assertRefused(report(GOOD.replace("not the Tower", "4/4 yes")), "not the Tower", verdict=VERDICT)

    def test_a_verdict_line_the_check_cannot_read_is_refused(self):
        self.assertRefused(report(), "verdict", verdict=VERDICT + "A9 is fine I think\n")


class Template(unittest.TestCase):
    def setUp(self):
        self.text = RULES.read_text(encoding="utf-8")

    def test_the_template_names_no_person(self):
        names_only = self.text.replace("Dom check", "").replace("Needs Dom", "")
        self.assertIsNone(PERSON.search(names_only), PERSON.search(names_only) and
                          names_only[PERSON.search(names_only).start() - 80:PERSON.search(names_only).end() + 40])
        self.assertNotIn("C:\\Users", self.text)

    def test_the_template_drops_the_nine_questions_for_the_fitted_brief(self):
        self.assertNotIn("9 questions", self.text)
        self.assertNotIn("9/9", self.text)
        self.assertIn("ui-ux/review.py", self.text)
        self.assertIn("design/<ticket id>.txt", self.text)
        self.assertIn("not the Tower", self.text)
        self.assertIn("--tower", self.text)

    def test_the_template_keeps_its_line_endings(self):
        raw = RULES.read_bytes()
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))


if __name__ == "__main__":
    unittest.main()
