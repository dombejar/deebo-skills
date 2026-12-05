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
BRIEF = """# Design review brief

Size: phone, 375x812. Every picture is taken at this size.
Design file: /proj/design/tokens.json
Dom check: not the Tower

## Questions

A1: Does each screen have one job that a new person could name?
A2: Does each screen have one main button, and at most two strong buttons?
A3: Does the strong button stand out by its style, not by its size?
T7: Scored on ten rules of use, does every rule score 3 or more? (report-only)
"""
VERDICT += "T7: yes\n"
GOOD = GOOD.replace("2/3 yes", "3/4 yes")
TOWER_BRIEF = BRIEF.replace("Dom check: not the Tower", "Dom check: the four questions below, DC1 to DC4") + (
    "\n## Dom check\n\nDC1: one?\nDC2: two?\nDC3: three?\nDC4: four?\n")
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

    def check(self, text, verdict=None, where="auto", brief=BRIEF, rules=RULES, folder="reports"):
        f = self.run_dir / folder / "t-7.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
        args = [sys.executable, str(RUN), "report", "--file", str(f), "--rules", str(rules)]
        if verdict is not None:
            v = self.run_dir / "design" / "t-7.txt" if where == "auto" else self.run_dir / "elsewhere" / "t-7.txt"
            v.parent.mkdir(exist_ok=True)
            v.write_text(verdict, encoding="utf-8")
            if brief is not None:
                v.with_name("t-7.brief.md").write_text(brief, encoding="utf-8")
            if where != "auto":
                args += ["--design", str(v)]
        return subprocess.run(args, capture_output=True, text=True)

    def assertOk(self, text, verdict=None, where="auto", **kw):
        r = self.check(text, verdict, where, **kw)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "report ok"), r.stderr)
        return r

    def assertRefused(self, text, *words, verdict=None, where="auto", **kw):
        r = self.check(text, verdict, where, **kw)
        self.assertNotEqual(r.returncode, 0, text)
        for w in words:
            self.assertIn(w, r.stderr)


class DesignLine(Base):
    def test_a_design_line_with_the_size_and_the_design_file_passes(self):
        self.assertOk(report())
        self.assertOk(report("Design: 1440x900 | no design file | 60/60 yes\nDom check: not the Tower\n"))
        self.assertOk(report("Design: 375x812 | design file does not follow (spacing off the scale) | 59/60 yes;"
                             " J12 no (list, new)\nDom check: 4/4 yes\n"))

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
        self.assertRefused(report("Design: 375x812 | design file follows | 3/4 yes\nDom check: not the Tower\n"),
                           "A3", verdict=VERDICT)

    def test_the_coordinator_may_rule_a_new_no_older(self):
        ruled = VERDICT + "ruled: A3 older: the button came from the shared header, which this ticket did not touch\n"
        self.assertOk(report(GOOD.replace("(home, new, ticket #12)", "(home, older)")), verdict=ruled)

    def test_the_size_must_match_the_reviewer(self):
        self.assertRefused(report(GOOD.replace("375x812", "1440x900")), "1440x900", "375x812", verdict=VERDICT)

    def test_the_design_file_answer_must_match_the_reviewer(self):
        self.assertRefused(report(), "design file", verdict=VERDICT.replace("follows", "does not follow: colors"))

    def test_the_count_must_match_the_reviewer(self):
        self.assertRefused(report(GOOD.replace("3/4 yes", "4/4 yes")), "3/4", verdict=VERDICT)

    def test_a_tower_verdict_needs_its_dom_check(self):
        tower = VERDICT + "DC1: yes\nDC2: yes\nDC3: no, new, the page: the log is cramped\nDC4: yes\n"
        b = TOWER_BRIEF
        self.assertRefused(report(), "Dom check", verdict=tower, brief=b)
        self.assertRefused(report(GOOD.replace("not the Tower", "4/4 yes")), "DC3", verdict=tower, brief=b)
        self.assertRefused(report(GOOD.replace("not the Tower", "3/4 yes; DC3 no (the page, older)")), "DC3",
                           verdict=tower, brief=b)
        self.assertOk(report(GOOD.replace("not the Tower", "3/4 yes; DC3 no (the page, new)")), verdict=tower, brief=b)

    def test_an_app_screen_verdict_has_no_dom_check(self):
        self.assertRefused(report(GOOD.replace("not the Tower", "4/4 yes")), "not the Tower", verdict=VERDICT)

    def test_a_verdict_line_the_check_cannot_read_is_refused(self):
        self.assertRefused(report(), "verdict", verdict=VERDICT + "A9 is fine I think\n")

    def test_an_older_mark_with_no_verdict_is_refused(self):
        moved = report(GOOD.replace("(home, new, ticket #12)", "(home, older)"))
        self.assertRefused(moved, "A3", "verdict")
        self.assertRefused(report(GOOD.replace("(home, new, ticket #12)", "(home, report-only)")), "verdict")
        self.assertOk(report())  # an honest new mark needs no verdict to pass

    def test_a_report_in_an_old_folder_still_finds_its_verdict(self):
        moved = report(GOOD.replace("(home, new, ticket #12)", "(home, older)"))
        self.assertRefused(moved, "reviewer marked it new", verdict=VERDICT, folder="reports/old")

    def test_an_id_named_twice_is_refused(self):
        twice = report(GOOD.replace("(home, new, ticket #12)", "(home, new, ticket #12); A3 no (home, older)"))
        self.assertRefused(twice, "A3", "twice", verdict=VERDICT)
        self.assertRefused(twice, "A3", "twice")

    def test_a_screen_name_with_brackets_is_read(self):
        self.assertOk(report(GOOD.replace("(home, new, ticket #12)", "(home (sheet), new, ticket #12)")), verdict=VERDICT)

    def test_the_times_sign_is_taken_for_the_size(self):
        self.assertOk(report(GOOD.replace("375x812", "375\u00d7812")), verdict=VERDICT)

    def test_the_verdict_must_answer_every_question_in_the_brief(self):
        short = "\n".join(l for l in VERDICT.splitlines() if not l.startswith("A2:")) + "\n"
        self.assertRefused(report(GOOD.replace("3/4 yes", "2/3 yes")), "A2", verdict=short)
        extra = VERDICT + "Z9: yes\n"
        self.assertRefused(report(), "Z9", verdict=extra)

    def test_a_verdict_needs_its_brief(self):
        self.assertRefused(report(), "brief", verdict=VERDICT, brief=None)

    def test_the_verdict_size_must_be_the_brief_size(self):
        desk = VERDICT.replace("375x812", "1440x900")
        self.assertRefused(report(GOOD.replace("375x812", "1440x900")), "375x812", verdict=desk)

    def test_the_design_file_answer_must_fit_the_brief(self):
        none = VERDICT.replace("design file: follows", "design file: none")
        self.assertRefused(report(GOOD.replace("design file follows", "no design file")), "design file", verdict=none)
        no_file = BRIEF.replace("Design file: /proj/design/tokens.json", "Design file: none")
        self.assertRefused(report(), "design file", verdict=VERDICT, brief=no_file)

    def test_report_only_fits_only_a_question_marked_so(self):
        only = VERDICT.replace("A3: no, new,", "A3: no, report-only,")
        self.assertRefused(report(GOOD.replace("(home, new, ticket #12)", "(home, report-only)")), "report-only", verdict=only)
        t7 = VERDICT.replace("T7: yes", "T7: no, report-only, home: scores 2 on one rule")
        self.assertOk(report(GOOD.replace("3/4 yes; A3 no (home, new, ticket #12)",
                                          "2/4 yes; A3 no (home, new, ticket #12); T7 no (home, report-only)")), verdict=t7)

    def test_dom_check_questions_must_match_the_brief(self):
        tower = VERDICT + "DC1: yes\nDC2: yes\nDC3: yes\nDC4: yes\n"
        self.assertRefused(report(GOOD.replace("not the Tower", "4/4 yes")), "DC1", verdict=tower)  # brief has none
        self.assertRefused(report(), "DC1", verdict=VERDICT, brief=TOWER_BRIEF)  # brief has them, verdict none
        self.assertRefused(report(GOOD.replace("not the Tower", "3/4 yes")), "4/4", verdict=tower, brief=TOWER_BRIEF)

    def test_off_means_off_not_a_word_that_starts_with_it(self):
        self.assertRefused(report(GOOD.replace("not the Tower", "offline")), "Dom check", verdict=VERDICT)

    def test_a_ruling_before_its_answer_or_a_repeated_answer_is_refused(self):
        early = VERDICT.replace("A1: yes", "ruled: A3 older: shared header\nA1: yes")
        self.assertRefused(report(), "ruled", verdict=early)
        again = VERDICT + "A3: yes\n"
        self.assertRefused(report(), "A3", "twice", verdict=again)

    def test_a_reviewer_may_write_a_heading_a_capital_or_a_full_stop(self):
        loose = "# Verdict\n" + VERDICT.replace("A1: yes", "A1: Yes.").replace("A3: no, new", "A3: No, New")
        self.assertOk(report(), verdict=loose)

    def test_an_old_rules_copy_passes_with_a_note(self):
        old = RULES.read_text(encoding="utf-8").replace("the picture size, such as 375x812", "\"9/9 yes\"")
        rules = self.run_dir / "OLD-RULES.md"
        rules.write_text(old, encoding="utf-8")
        r = self.assertOk(report("Design: 9/9 yes\nDom check: off\n"), rules=rules)
        self.assertIn("not checked", r.stderr)


class RoundTwo(Base):
    def test_older_written_with_extra_words_is_still_seen(self):
        for bracket in ("(home, new, older.)", "(home, new, older (I2))", "(home, new, now older)", "(home (older), new)",
                        "(home, new, Report-only)"):
            self.assertRefused(report(GOOD.replace("(home, new, ticket #12)", bracket)), "A3", verdict=VERDICT)
            self.assertRefused(report(GOOD.replace("(home, new, ticket #12)", bracket)), "A3")

    def test_a_verdict_with_no_design_line_is_refused(self):
        no_screen = HEAD.replace("Browser: 3 PASS, 0 FAIL\n", "").split("Feel:")[0] + TAIL
        self.assertRefused(no_screen, "Design", "verdict", verdict=VERDICT)

    def test_the_ticket_id_finds_its_verdict_in_any_case(self):
        moved = report(GOOD.replace("(home, new, ticket #12)", "(home, older)")).replace("Ticket: t-7", "Ticket: T-7")
        self.assertRefused(moved, "reviewer marked it new", verdict=VERDICT)

    def test_the_reviewer_counts_read_the_new_design_line(self):
        sys.path.insert(0, str(COORD))
        import run
        self.assertEqual(run._reviewer_hits("375x812 | design file follows | 62/62 yes", "Design", {}), {"Design": "clean"})
        self.assertEqual(run._reviewer_hits("375x812 | no design file | 62/62 yes", "Design", {}), {"Design": "clean"})
        self.assertEqual(run._reviewer_hits("375x812 | no design file | 61/62 yes; A3 no (home, new)", "Design", {}),
                         {"Design": "found"})
        self.assertEqual(run._reviewer_hits("375x812 | design file does not follow (spacing) | 62/62 yes", "Design", {}),
                         {"Design": "found"})


class FromReviewPy(Base):
    def test_a_brief_from_review_py_is_read(self):
        brief = self.run_dir / "design" / "t-7.brief.md"
        brief.parent.mkdir()
        made = subprocess.run([sys.executable, str(COORD.parent.parent / "ui-ux" / "review.py"), "--app", "phone",
                               "--out", str(brief)], capture_output=True, text=True)
        self.assertEqual(made.returncode, 0, made.stderr)
        ids = re.findall(r"^([A-Z]{1,2}\d+): ", brief.read_text(encoding="utf-8").split("## Questions")[1], re.M)
        verdict = "size: 375x812\ndesign file: none\n" + "".join("%s: yes\n" % k for k in ids)
        line = "Design: 375x812 | no design file | %d/%d yes\nDom check: not the Tower\n" % (len(ids), len(ids))
        self.assertOk(report(line), verdict=verdict, brief=None)
        short = "Design: 375x812 | no design file | %d/%d yes\nDom check: not the Tower\n" % (len(ids) - 1, len(ids) - 1)
        self.assertRefused(report(short), ids[-1], verdict="\n".join(verdict.splitlines()[:-1]) + "\n", brief=None)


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
