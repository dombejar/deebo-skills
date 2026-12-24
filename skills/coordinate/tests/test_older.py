"""Older faults (ticket 197): a fail in a file the ticket's diff does not touch is listed once, gets one ticket, and does not block.

Run: python -m pytest skills/coordinate/tests/test_older.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

COORD = Path(__file__).resolve().parent.parent
RUN = COORD / "run.py"
RULES = COORD / "BUILD-RULES-template.md"
REPO = COORD.parent.parent
sys.path.insert(0, str(COORD))
CHECK = REPO / "ui-ux" / "check.py"
STANDIN = REPO / "ui-ux" / "tests" / "standins" / "i5" / "bad"

HEAD = """Ticket: t-1 Fake
State: done
Branch/commit: fake abc123
Test: pytest -> 1 passed
New tests: 1, each 3/3 pass
Range reviewed: C:/wt int...HEAD
Merge conflict: none
Standards+Spec: pass
Codex: pass
Browser: 3 PASS, 0 FAIL
"""
TAIL = """Design: 375x812 | no design file | 9/9 yes
Dom check: off
Acceptance:
- one criterion, ran a check, saw it pass
Severe: none
Known limits:
- one limit
Needs Dom: none
"""
FEEL_I2 = "Feel: fail | scan yes | probe no | fail 1 (I2) | near 0 | not measured 0 | warn 0 | no project file"
FEEL_I5 = "Feel: fail | scan yes | probe no | fail 1 (I5) | near 0 | not measured 0 | warn 0 | no project file"
FEEL_TWO = "Feel: fail | scan yes | probe no | fail 2 (I2, H1) | near 0 | not measured 0 | warn 0 | no project file"
FAKE_EMAIL = "pat.fake@example.com"


def run(*args, cwd=None):
    return subprocess.run([sys.executable, str(RUN)] + [str(a) for a in args], capture_output=True, text=True, cwd=cwd)


def report(lines):
    """A screen report; lines are the Feel line and, when given, the Older line."""
    return HEAD + "".join(l + "\n" for l in lines) + TAIL


def finding(line, file=None, at=1, value="x", result="fail", page=None):
    part = {"file": file, "line": at} if file else {"page": page, "element": "button"}
    return {"line": line, "result": result, "part": part, "value": value, "limit": "a limit", "note": ""}


def check_json(lines, feel):
    """check.py --json output: lines maps an id to its findings."""
    return {"app": "phone", "project": None, "pages": [], "feel": feel,
            "lines": {k: {"result": "fail" if any(f["result"] == "fail" for f in v) else "pass", "findings": v}
                      for k, v in lines.items()}}


class Base(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.d = Path(self._d.name)
        self.dir = self.d / "run" / "older"
        self.repo = self.d / "repo"
        self.repo.mkdir()

    def tearDown(self):
        self._d.cleanup()

    def write(self, name, text):
        f = self.d / name
        f.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
        return f

    def files(self, check, folder):  # noqa: C901
        """Make each file the check names in the stand-in repo, so older mark finds it there."""
        import older
        for rec in check.get("lines", {}).values() if isinstance(check, dict) else ():
            for f in rec.get("findings", []):
                name = (f.get("part") or {}).get("file")
                if not name or older.ABSOLUTE.match(name) or older.ABSOLUTE.match(folder or ""):
                    continue
                path = older._path(folder or "", name)
                if path.startswith("../") or path == "..":
                    continue
                (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
                (self.repo / path).write_text("x\n", encoding="utf-8")

    def mark(self, check, changed, ticket="t-1", folder="app", ok=True, make=True, project=None):
        """Run older mark. The check's project field is the stand-in repo's project folder: project, or else the
        folder when it is a plain path, or else app."""
        import older
        if project is None:
            project = folder if folder is not None and not older.ABSOLUTE.match(folder) else "app"
        if isinstance(check, dict) and "lines" in check:
            check = dict(check, project=str(self.repo / older._clean(project)))
        c = self.write("check.json", check)
        g = self.write("changed.txt", changed)
        if make:
            self.files(check, older._clean(project))
        args = ["older", "mark", "--check", c, "--diff", g, "--dir", self.dir, "--ticket", ticket, "--repo", self.repo]
        if folder is not None:
            args += ["--folder", folder]
        r = run(*args)
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def lines(self, r):
        """The Feel and Older lines older mark printed."""
        out = [l for l in r.stdout.splitlines() if l.startswith(("Feel:", "Older:"))]
        self.assertEqual([l.split(":")[0] for l in out], ["Feel", "Older"], r.stdout)
        return out

    def bodies(self):
        return sorted(p.name for p in self.dir.glob("older-*.md")) if self.dir.is_dir() else []

    def check_report(self, text, diff=None, rules=RULES):
        f = self.write("t-1.md", text)
        args = ["report", "--file", f, "--rules", rules]
        if diff is not None:
            args += ["--diff", self.write("ticket.diff", diff)]
        return run(*args)

    def assertReportOk(self, text, diff=None):
        r = self.check_report(text, diff)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "report ok"), r.stderr)

    def assertReportRefused(self, text, *words, diff=None):
        r = self.check_report(text, diff)
        self.assertNotEqual(r.returncode, 0, text)
        for w in words:
            self.assertIn(w, r.stderr)


@unittest.skipUnless(CHECK.is_file(), "ui-ux/check.py is not in this tree")
class StandIn(Base):
    """The stand-in app with a known fault: ui-ux/tests/standins/i5/bad starts at scale(0) on style.css lines 2 and 6.
    I5 is a house fail line; I2 now warns (ticket 185), so it would not show the fault."""

    def check(self):
        r = subprocess.run([sys.executable, str(CHECK), "--app", "phone", "--project", str(STANDIN), "--line", "I5", "--json"],
                           capture_output=True, text=True, cwd=str(REPO))
        self.assertTrue(r.stdout.strip(), r.stderr)
        return json.loads(r.stdout)

    def test_a_ticket_that_does_not_touch_the_part_passes_the_report_check(self):
        out = self.lines(self.mark(self.check(), "app/index.html\n"))
        self.assertEqual(out[0], FEEL_I5 + " | older (I5)")
        self.assertReportOk(report(out))

    def test_the_report_lists_the_older_fault_with_its_line_number(self):
        out = self.lines(self.mark(self.check(), "app/index.html\n"))
        self.assertEqual(out[1], "Older: I5 app/style.css:2,6 (ticket older-1, new)")

    def test_the_first_report_files_one_ticket_and_a_second_names_it_and_files_none(self):
        first = self.lines(self.mark(self.check(), "app/index.html\n", ticket="t-1"))
        self.assertIn("(ticket older-1, new)", first[1])
        self.assertEqual(self.bodies(), ["older-1.md"])
        body = (self.dir / "older-1.md").read_text(encoding="utf-8")
        listed = run("older", "list", "--dir", self.dir)
        self.assertIn("gh issue create", listed.stdout)
        self.assertEqual(run("older", "filed", "--dir", self.dir, "--id", "older-1", "--issue", "#57").returncode, 0)
        second = self.lines(self.mark(self.check(), "app/other.js\n", ticket="t-2"))
        self.assertEqual(second[1], "Older: I5 app/style.css:2,6 (ticket #57)")
        self.assertEqual(self.bodies(), ["older-1.md"])
        self.assertEqual((self.dir / "older-1.md").read_text(encoding="utf-8"), body, "a later run rewrote the ticket")
        self.assertEqual(run("older", "list", "--dir", self.dir).stdout.strip(), "nothing to file")

    def test_a_rerun_before_the_coordinator_files_still_says_new_and_writes_nothing_more(self):
        self.mark(self.check(), "app/index.html\n", ticket="t-1")
        again = self.lines(self.mark(self.check(), "app/index.html\n", ticket="t-1"))
        self.assertEqual(again[1], "Older: I5 app/style.css:2,6 (ticket older-1, new)")
        self.assertEqual(self.bodies(), ["older-1.md"])
        listed = run("older", "list", "--dir", self.dir).stdout
        self.assertEqual(listed.count("gh issue create"), 1, listed)

    def test_a_fault_in_a_part_the_ticket_changed_still_fails(self):
        out = self.lines(self.mark(self.check(), "app/style.css\napp/index.html\n"))
        self.assertEqual(out, [FEEL_I5, "Older: none"])
        self.assertEqual(self.bodies(), [])
        self.assertReportRefused(report(out), "Feel shows a fail", "I5")

    def test_a_unified_diff_names_the_changed_files_too(self):
        diff = ("diff --git a/app/style.css b/app/style.css\n--- a/app/style.css\n+++ b/app/style.css\n"
                "@@ -1 +1 @@\n-a\n+b\n")
        self.assertEqual(self.lines(self.mark(self.check(), diff))[0], FEEL_I5)
        other = diff.replace("app/style.css", "app/index.html")
        self.assertEqual(self.lines(self.mark(self.check(), other))[0], FEEL_I5 + " | older (I5)")

    def test_the_filed_ticket_holds_no_real_data(self):
        data = self.check()
        for f in data["lines"]["I5"]["findings"]:
            f["value"] = "transform: scale(0); /* %s */" % FAKE_EMAIL
            f["note"] = "seen for " + FAKE_EMAIL
        self.mark(data, "app/index.html\n")
        body = (self.dir / "older-1.md").read_text(encoding="utf-8")
        ledger = (self.dir / "ledger.json").read_text(encoding="utf-8")
        for text in (body, ledger):
            self.assertNotIn(FAKE_EMAIL, text)
            self.assertNotIn("scale(0)", text)
        for want in ("I5", "app/style.css", "2, 6", "Nothing starts at size 0", "t-1"):
            self.assertIn(want, body)


class Mark(Base):
    def test_a_line_with_a_fail_in_a_changed_file_is_not_older(self):
        data = check_json({"I2": [finding("I2", "style.css", 4), finding("I2", "new.css", 2)]}, FEEL_I2)
        out = self.lines(self.mark(data, "app/new.css\n"))
        self.assertEqual(out, [FEEL_I2, "Older: none"])
        self.assertEqual(self.bodies(), [])

    def test_only_the_lines_in_unchanged_files_are_marked(self):
        data = check_json({"I2": [finding("I2", "style.css", 4)], "H1": [finding("H1", "page.html", 7)]}, FEEL_TWO)
        r = self.mark(data, "app/page.html\n")
        out = self.lines(r)
        self.assertEqual(out[0], FEEL_TWO + " | older (I2)")
        self.assertEqual(out[1], "Older: I2 app/style.css:4 (ticket older-1, new)")
        self.assertIn("still failing: H1", r.stdout)

    def test_two_older_lines_get_two_tickets_in_the_order_of_the_feel_line(self):
        data = check_json({"H1": [finding("H1", "page.html", 7)], "I2": [finding("I2", "style.css", 4)]}, FEEL_TWO)
        out = self.lines(self.mark(data, "app/main.js\n"))
        self.assertEqual(out[0], FEEL_TWO + " | older (I2, H1)")
        self.assertEqual(out[1], "Older: I2 app/style.css:4 (ticket older-1, new); H1 app/page.html:7 (ticket older-2, new)")
        self.assertEqual(self.bodies(), ["older-1.md", "older-2.md"])
        self.assertReportOk(report(out))

    def test_one_line_in_one_file_is_one_ticket_with_each_line_number(self):
        data = check_json({"I2": [finding("I2", "style.css", 4), finding("I2", "style.css", 9)]}, FEEL_I2)
        out = self.lines(self.mark(data, "app/main.js\n"))
        self.assertEqual(out[1], "Older: I2 app/style.css:4,9 (ticket older-1, new)")
        self.assertEqual(self.bodies(), ["older-1.md"])

    def test_a_fault_that_moved_lines_keeps_its_ticket(self):
        self.mark(check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2), "app/main.js\n")
        out = self.lines(self.mark(check_json({"I2": [finding("I2", "style.css", 12)]}, FEEL_I2), "app/main.js\n", ticket="t-2"))
        self.assertEqual(out[1], "Older: I2 app/style.css:12 (ticket older-1, new)")
        self.assertEqual(self.bodies(), ["older-1.md"])

    def test_a_filed_ticket_is_named_by_its_issue(self):
        self.mark(check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2), "app/main.js\n")
        r = run("older", "filed", "--dir", self.dir, "--id", "older-1", "--issue", "#57")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = self.lines(self.mark(check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2), "app/main.js\n", ticket="t-2"))
        self.assertEqual(out[1], "Older: I2 app/style.css:4 (ticket #57)")
        self.assertEqual(self.bodies(), ["older-1.md"])

    def test_filed_refuses_an_id_it_does_not_hold(self):
        self.mark(check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2), "app/main.js\n")
        r = run("older", "filed", "--dir", self.dir, "--id", "older-9", "--issue", "#57")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("older-9", r.stderr)

    def test_a_probe_fault_on_a_page_is_never_older(self):
        data = check_json({"I2": [finding("I2", page="http://127.0.0.1:9/")]}, FEEL_I2)
        self.assertEqual(self.lines(self.mark(data, "app/main.js\n")), [FEEL_I2, "Older: none"])

    def test_a_probe_fault_that_also_fails_on_the_base_branch_is_older(self):
        # HQ #225: a page probe names no file, so only the base branch's own check can show the ticket did not cause it
        data = check_json({"I2": [finding("I2", page="http://127.0.0.1:9/")]}, FEEL_I2)
        base = self.write("base.json", check_json({"I2": [finding("I2", page="http://127.0.0.1:9/")]}, FEEL_I2))
        c = self.write("check.json", dict(data, project=str(self.repo / "app")))
        g = self.write("changed.txt", "app/main.js\n")
        r = run("older", "mark", "--check", c, "--diff", g, "--dir", self.dir, "--ticket", "t-1", "--repo", self.repo,
                "--base", base)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = self.lines(r)
        self.assertEqual(out, [FEEL_I2 + " | older (I2)", "Older: I2 also fails on the base branch (ticket older-1, new)"])
        self.assertIn("on the base branch", (self.dir / "older-1.md").read_text(encoding="utf-8"))
        import older
        self.assertEqual(older.report_problems(out[0][len("Feel:"):], out[1][len("Older:"):]), [])
        clean = self.write("base2.json", check_json({"I2": []}, "pass"))
        r = run("older", "mark", "--check", c, "--diff", g, "--dir", self.d / "o2", "--ticket", "t-1", "--repo", self.repo,
                "--base", clean)
        self.assertEqual(self.lines(r), [FEEL_I2, "Older: none"])

    def test_near_and_warn_findings_are_not_faults(self):
        data = check_json({"I2": [finding("I2", "style.css", 4), finding("I2", "main.js", 3, result="near")]}, FEEL_I2)
        out = self.lines(self.mark(data, "app/main.js\n"))
        self.assertEqual(out[0], FEEL_I2 + " | older (I2)")

    def test_the_check_project_maps_the_scan_paths_to_the_diff_paths(self):
        data = check_json({"I2": [finding("I2", "css/style.css", 4)]}, FEEL_I2)
        self.assertEqual(self.lines(self.mark(data, "web/app/css/style.css\n", folder=None, project="web/app"))[0], FEEL_I2)
        self.assertEqual(self.lines(self.mark(data, "css/style.css\n", folder=None, project=""))[0], FEEL_I2)
        self.assertEqual(self.lines(self.mark(data, "app/main.js\n", folder=None, project=""))[0], FEEL_I2 + " | older (I2)")

    def test_a_folder_written_with_dots_or_backslashes_still_maps(self):
        data = check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2)
        for folder in ("./app", "app/", ".\\app"):
            self.assertEqual(self.lines(self.mark(data, "app/style.css\n", folder=folder))[0], FEEL_I2, folder)

    def test_a_pass_marks_nothing(self):
        feel = "Feel: pass | scan yes | probe no | fail 0 | near 0 | not measured 0 | warn 0 | no project file"
        out = self.lines(self.mark(check_json({}, feel), "app/main.js\n"))
        self.assertEqual(out, [feel, "Older: none"])
        self.assertFalse((self.dir / "ledger.json").exists())

    def test_an_empty_diff_is_refused(self):
        r = self.mark(check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2), "\n", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("names no file", r.stderr)

    def test_a_file_that_is_not_the_check_output_is_refused(self):
        r = self.mark({"hello": 1}, "app/main.js\n", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("check.py --json", r.stderr)

    def test_a_broken_ledger_is_refused_and_left_alone(self):
        self.dir.mkdir(parents=True)
        (self.dir / "ledger.json").write_text("{not json", encoding="utf-8")
        r = self.mark(check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2), "app/main.js\n", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ledger.json", r.stderr)
        self.assertEqual((self.dir / "ledger.json").read_text(encoding="utf-8"), "{not json")

    def test_the_new_ticket_prints_the_command_that_files_it(self):
        r = self.mark(check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2), "app/main.js\n")
        self.assertIn("gh issue create --title", r.stdout)
        self.assertIn("--body-file", r.stdout)
        self.assertIn(str(self.dir / "older-1.md"), r.stdout)

    def test_filed_twice_is_refused(self):
        self.mark(check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2), "app/main.js\n")
        self.assertEqual(run("older", "filed", "--dir", self.dir, "--id", "older-1", "--issue", "#57").returncode, 0)
        r = run("older", "filed", "--dir", self.dir, "--id", "older-1", "--issue", "#58")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("#57", r.stderr)

    def test_an_issue_that_would_break_the_older_line_is_refused(self):
        self.mark(check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2), "app/main.js\n")
        for bad in ("#57 (dup)", "57; 58", ""):
            r = run("older", "filed", "--dir", self.dir, "--id", "older-1", "--issue", bad)
            self.assertNotEqual(r.returncode, 0, bad)

    def test_a_scan_path_with_backslashes_or_dots_matches_the_diff(self):
        for file in ("sub\\b.html", "./sub/b.html"):
            data = check_json({"I2": [finding("I2", file, 3)]}, FEEL_I2)
            self.assertEqual(self.lines(self.mark(data, "app/sub/b.html\n"))[0], FEEL_I2, file)

    def test_a_path_with_a_space_passes_the_report_check(self):
        data = check_json({"I2": [finding("I2", "my file.css", 3)]}, FEEL_I2)
        out = self.lines(self.mark(data, "app/main.js\n"))
        self.assertEqual(out[1], "Older: I2 app/my file.css:3 (ticket older-1, new)")
        self.assertReportOk(report(out))

    def test_the_ticket_body_holds_no_limit_from_the_finding(self):
        f = finding("I2", "style.css", 4)
        f["limit"] = "at most 3 for " + FAKE_EMAIL
        self.mark(check_json({"I2": [f]}, FEEL_I2), "app/main.js\n")
        self.assertNotIn(FAKE_EMAIL, (self.dir / "older-1.md").read_text(encoding="utf-8"))

    def test_a_ledger_entry_that_is_not_a_record_is_refused(self):
        self.dir.mkdir(parents=True)
        (self.dir / "ledger.json").write_text('{"faults": {"I2|app/a.css": 1}}', encoding="utf-8")
        r = self.mark(check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2), "app/main.js\n", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ledger.json", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_two_builders_at_once_get_two_tickets(self):
        import concurrent.futures
        jobs = []
        for i in range(6):
            c = self.write("c%d.json" % i, dict(check_json({"I2": [finding("I2", "f%d.css" % i, 4)]}, FEEL_I2),
                                                 project=str(self.repo / "app")))
            g = self.write("g%d.txt" % i, "app/main.js\n")
            (self.repo / "app").mkdir(exist_ok=True)
            (self.repo / "app" / ("f%d.css" % i)).write_text("x\n", encoding="utf-8")
            jobs.append(["older", "mark", "--check", c, "--diff", g, "--dir", self.dir, "--ticket", "t-%d" % i, "--folder", "app",
                         "--repo", self.repo])
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            rs = list(pool.map(lambda a: run(*a), jobs))
        self.assertTrue(all(r.returncode == 0 for r in rs), [r.stderr for r in rs])
        self.assertEqual(self.bodies(), ["older-%d.md" % i for i in range(1, 7)])
        ledger = json.loads((self.dir / "ledger.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(v["id"] for v in ledger["faults"].values()), ["older-%d" % i for i in range(1, 7)])

    def test_a_stale_lock_is_taken_over(self):
        import os, time
        self.dir.mkdir(parents=True)
        lock = self.dir / "ledger.lock"
        lock.write_text("", encoding="utf-8")
        old = time.time() - 600
        os.utime(lock, (old, old))
        self.mark(check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2), "app/main.js\n")
        self.assertFalse(lock.exists())

    def test_with_no_folder_the_check_project_is_used(self):
        data = check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2)
        self.assertEqual(self.lines(self.mark(data, "app/style.css\n", folder=None, project="app"))[0], FEEL_I2)

    def test_a_wrong_folder_beside_a_file_of_the_same_name_is_refused(self):
        data = check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2)
        for d in ("app", "src"):
            (self.repo / d).mkdir(exist_ok=True)
            (self.repo / d / "style.css").write_text("x\n", encoding="utf-8")
        for folder in ("src", "app/../src"):
            r = self.mark(data, "app/style.css\n", folder=folder, project="app", ok=False, make=False)
            self.assertNotEqual(r.returncode, 0, folder)
            self.assertIn("--folder", r.stderr)
            self.assertIn("app", r.stderr)
            self.assertEqual(self.bodies(), [], folder)
        out = self.lines(self.mark(data, "app/style.css\n", folder=None, project="app", make=False))
        self.assertEqual(out, [FEEL_I2, "Older: none"])

    def test_a_check_project_outside_the_repo_is_refused(self):
        data = check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2)
        c = self.write("check.json", dict(data, project=str(self.d / "elsewhere" / "app")))
        g = self.write("changed.txt", "app/main.js\n")
        r = run("older", "mark", "--check", c, "--diff", g, "--dir", self.dir, "--ticket", "t-1", "--repo", self.repo)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("outside", r.stderr)

    def test_a_check_with_no_project_is_refused(self):
        data = check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2)
        c = self.write("check.json", data)
        g = self.write("changed.txt", "app/main.js\n")
        r = run("older", "mark", "--check", c, "--diff", g, "--dir", self.dir, "--ticket", "t-1", "--repo", self.repo)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--project", r.stderr)

    def test_a_path_with_dot_dot_matches_the_diff(self):
        data = check_json({"I2": [finding("I2", "../shared/a.css", 4)]}, FEEL_I2)
        self.assertEqual(self.lines(self.mark(data, "shared/a.css\n", folder="app"))[0], FEEL_I2)

    def test_an_absolute_folder_is_refused(self):
        data = check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2)
        for folder in ("C:\\Users\\janedoe\\repo\\app", "c:/repo/app", "/home/pat/repo/app", "\\\\server\\share\\app"):
            r = self.mark(data, "app/style.css\n", folder=folder, ok=False)
            self.assertNotEqual(r.returncode, 0, folder)
            self.assertIn("--folder", r.stderr)
            self.assertEqual(self.bodies(), [], folder)

    def test_an_absolute_file_path_is_refused(self):
        for name in ("C:\\Users\\janedoe\\app\\style.css", "/home/pat/app/style.css"):
            data = check_json({"I2": [finding("I2", name, 4)]}, FEEL_I2)
            r = self.mark(data, "app/style.css\n", ok=False)
            self.assertNotEqual(r.returncode, 0, name)
            self.assertEqual(self.bodies(), [], name)

    def test_a_wrong_relative_folder_is_refused(self):
        data = check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2)
        (self.repo / "app").mkdir()
        (self.repo / "app" / "style.css").write_text("x\n", encoding="utf-8")
        r = self.mark(data, "app/style.css\n", folder="src", project="app", ok=False, make=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("src", r.stderr)
        self.assertEqual(self.bodies(), [])

    def test_an_older_path_that_is_not_in_the_repo_is_refused(self):
        data = check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2)
        r = self.mark(data, "app/main.js\n", ok=False, make=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not a file in the repo", r.stderr)

    def test_a_path_out_of_the_repo_is_refused(self):
        data = check_json({"I2": [finding("I2", "../../outside.css", 4)]}, FEEL_I2)
        r = self.mark(data, "app/main.js\n", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.bodies(), [])

    def test_a_ticket_that_is_not_a_plain_id_is_refused(self):
        data = check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2)
        for bad in (FAKE_EMAIL, "C:\\Users\\janedoe\\t-1", "t 1", "t-1\nInjected", ""):
            r = self.mark(data, "app/main.js\n", ticket=bad, ok=False)
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertEqual(self.bodies(), [], bad)
        for good in ("t-24", "197", "#123", "owner/repo#123"):
            self.assertEqual(self.mark(data, "app/main.js\n", ticket=good).returncode, 0, good)

    def test_no_email_or_user_folder_reaches_the_body(self):
        data = check_json({"I2": [finding("I2", "style.css", 4)]}, FEEL_I2)
        for kwargs in ({"folder": "C:\\Users\\janedoe\\repo\\app"}, {"ticket": FAKE_EMAIL}):
            self.mark(data, "app/main.js\n", ok=False, **kwargs)
        user = check_json({"I2": [finding("I2", "C:\\Users\\janedoe\\%s\\a.css" % FAKE_EMAIL, 4)]}, FEEL_I2)
        self.mark(user, "app/main.js\n", ok=False)
        self.assertEqual(self.bodies(), [])
        self.mark(data, "app/main.js\n")
        for f in [self.dir / "older-1.md", self.dir / "ledger.json"]:
            text = f.read_text(encoding="utf-8")
            self.assertNotIn(FAKE_EMAIL, text)
            self.assertNotIn("janedoe", text)
            self.assertNotIn("Users", text)

    def test_a_run_leaves_another_runs_lock_alone(self):
        import older
        import os
        self.dir.mkdir(parents=True)
        lock = self.dir / "ledger.lock"
        with older.locked(self.dir):
            os.remove(lock)
            lock.write_text("someone else", encoding="utf-8")
        self.assertEqual(lock.read_text(encoding="utf-8"), "someone else")


class ReportCheck(Base):
    OLDER = "Older: I2 app/style.css:4 (ticket older-1)"

    def test_a_marked_report_with_its_older_line_passes(self):
        self.assertReportOk(report([FEEL_I2 + " | older (I2)", self.OLDER]))
        self.assertReportOk(report([FEEL_I2 + " | older (I2)", self.OLDER.replace("older-1)", "older-1, new)")]))

    def test_a_report_with_no_older_mark_needs_no_older_line(self):
        feel = "Feel: pass | scan yes | probe no | fail 0 | near 0 | not measured 0 | warn 0 | no project file"
        self.assertReportOk(report([feel]))
        self.assertReportOk(report([feel, "Older: none"]))

    def test_an_older_mark_with_no_older_line_is_refused(self):
        self.assertReportRefused(report([FEEL_I2 + " | older (I2)"]), "Older is missing")

    def test_older_none_beside_a_mark_is_refused(self):
        self.assertReportRefused(report([FEEL_I2 + " | older (I2)", "Older: none"]), "Older", "I2")

    def test_an_older_line_must_match_the_mark(self):
        self.assertReportRefused(report([FEEL_TWO + " | older (I2, H1)", self.OLDER]), "Older", "H1")
        self.assertReportRefused(report([FEEL_I2, self.OLDER]), "Feel shows a fail")
        self.assertReportRefused(report([FEEL_I2 + " | older (I2)", self.OLDER + "; H1 app/a.css:2 (ticket older-2)"]),
                                 "Older", "H1")

    def test_an_older_item_needs_a_file_line_and_a_ticket(self):
        for bad in ("Older: I2 app/style.css (ticket older-1)", "Older: I2 app/style.css:4",
                    "Older: I2 app/style.css:4 (older-1)", "Older: style.css:4 (ticket older-1)",
                    "Older: I2 app/style.css:4 (ticket )"):
            self.assertReportRefused(report([FEEL_I2 + " | older (I2)", bad]), "Older")

    def test_with_the_diff_an_older_item_in_a_changed_file_is_refused(self):
        text = report([FEEL_I2 + " | older (I2)", self.OLDER])
        self.assertReportRefused(text, "app/style.css", "changed", diff="app/style.css\n")
        self.assertReportOk(text, diff="app/index.html\n")
        unified = "diff --git a/app/style.css b/app/style.css\n--- a/app/style.css\n+++ b/app/style.css\n@@ -1 +1 @@\n-a\n+b\n"
        self.assertReportRefused(text, "app/style.css", diff=unified)

    def test_an_old_rules_copy_with_no_older_line_skips_it(self):
        old = "".join(l for l in RULES.read_text(encoding="utf-8").splitlines(keepends=True) if not l.startswith("Older:"))
        rules = self.write("OLD-RULES.md", old)
        r = self.check_report(report([FEEL_I2 + " | older (I2)"]), rules=rules)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_an_old_rules_copy_still_checks_an_older_line_it_is_given(self):
        old = "".join(l for l in RULES.read_text(encoding="utf-8").splitlines(keepends=True) if not l.startswith("Older:"))
        rules = self.write("OLD-RULES.md", old)
        good = self.check_report(report([FEEL_I2 + " | older (I2)", self.OLDER]), rules=rules)
        self.assertEqual(good.returncode, 0, good.stderr)
        bad = self.check_report(report([FEEL_I2 + " | older (I2)", "Older: none"]), rules=rules)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("Older says none", bad.stderr)

    def test_a_long_older_line_passes_the_word_limit(self):
        ids = ["A1", "A2", "B1", "C3", "D4", "E5"]
        feel = ("Feel: fail | scan yes | probe no | fail 6 (%s) | near 0 | not measured 0 | warn 0 | no project file"
                " | older (%s)" % (", ".join(ids), ", ".join(ids)))
        older = "Older: " + "; ".join("%s app/some/deep/folder/file%d.css:%d (ticket older-%d, new)" % (x, i, i + 3, i)
                                      for i, x in enumerate(ids))
        self.assertReportOk(report([feel, older]))

    def test_the_digest_shows_the_older_line(self):
        reports = self.d / "reports"
        reports.mkdir()
        (reports / "t-1.md").write_text(report([FEEL_I2 + " | older (I2)", self.OLDER]), encoding="utf-8")
        g = run("digest", "--dir", reports)
        self.assertEqual(g.returncode, 0, g.stderr)
        self.assertIn(self.OLDER, g.stdout)


class Template(unittest.TestCase):
    def test_the_template_names_the_older_command_and_the_filing_step(self):
        text = RULES.read_text(encoding="utf-8")
        self.assertIn("run.py older mark", text)
        filing = (COORD / "REPORT-CHECK.md").read_text(encoding="utf-8")  # the coordinator's step
        for part in ("gh issue create", "--body-file", "run.py older filed", "run.py older list"):
            self.assertIn(part, filing)
        self.assertNotIn("/tmp/", text)
        shape = text.split("## Report", 1)[1]
        older = next(l for l in shape.splitlines() if l.startswith("Older:"))
        self.assertIn("when Feel marks older", older)

    def test_the_template_keeps_its_line_endings(self):
        raw = RULES.read_bytes()
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))


if __name__ == "__main__":
    unittest.main()


class WriteReport(unittest.TestCase):
    """HQ #225: the Feel and Older lines go into the report by script, not by hand."""

    def setUp(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        global older
        import older
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.rep = self.dir / "t-1.md"

    def test_lines_replace_the_ones_there_and_older_follows_feel(self):
        self.rep.write_text("Ticket: t-1\nFeel: <paste>\nOlder: <paste>\nDesign: x\n", encoding="utf-8")
        older.write_report(self.rep, "Feel: fail 1 (I2) | older (I2)", "Older: I2 a.css 3 #57")
        self.assertEqual(self.rep.read_text(encoding="utf-8"), "Ticket: t-1\nFeel: fail 1 (I2) | older (I2)\nOlder: I2 a.css 3 #57\nDesign: x\n")

    def test_no_older_mark_drops_the_older_line(self):
        self.rep.write_text("Ticket: t-1\nOlder: old\nFeel: x\n", encoding="utf-8")
        older.write_report(self.rep, "Feel: pass", "Older: none")
        self.assertEqual(self.rep.read_text(encoding="utf-8"), "Ticket: t-1\nFeel: pass\n")

    def test_a_report_with_no_feel_line_gets_one_at_the_end(self):
        self.rep.write_text("Ticket: t-1\n", encoding="utf-8")
        older.write_report(self.rep, "pass", "Older: none")
        self.assertEqual(self.rep.read_text(encoding="utf-8"), "Ticket: t-1\nFeel: pass\n")

    def test_a_line_break_is_refused(self):
        self.rep.write_text("Ticket: t-1\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            older.write_report(self.rep, "Feel: pass\nState: done", "Older: none")
