"""One stand-in coordinator run. Made-up data only. HQ #99.

The run uses the queue, the live check, the gates, the escalation command and the
feature-map line. The Tower shows them in the ketchup shape. A change to the
coordinate skill or the hooks is proved here, not by prose alone.

The run needs only this plugin. Run it from any folder:
    python -I <coordinate scripts>/tests/test_stand_in_run.py
The hook half reads HQ's ledger, hooks and workflow from an HQ checkout ($HQ_ROOT,
or a walk up from the current folder). With no checkout, that half is skipped.
"""
import importlib.util
import json
import os
import shlex
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zlib
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

C = Path(__file__).resolve().parents[1]
REPO = C.parents[1]
RUN = C / "run.py"
TEMPLATE = C / "BUILD-RULES-template.md"
SKILL = C / "SKILL.md"
MAP = C / "tests" / "fixtures" / "stand-in-app" / "FEATURE-MAP.md"
STILL = C / "examples" / "stand-in-tower.png"
FIXTURE_CHARTS = REPO / "tests" / "fixtures" / "charts"
# The template and SKILL.md write these from the scripts folder; HQ's ledger writes them from a tree root.
NAMED = ("tests/test_stand_in_run.py", "examples/stand-in-tower.png")


def hq_root():
    """The HQ checkout, or None. Same lookup as the plugin's other scripts."""
    spec = importlib.util.spec_from_file_location("hq_paths", REPO / "skills" / "hq_paths.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:
        return mod.hq_root(required=False)
    except mod.HQPathError:
        return None


SAME = (
    "One stand-in coordinator run uses the queue, the live check, the gates, "
    "the escalation command and the feature-map line.",
    "The Tower shows them in the ketchup shape.",
    "A change to the coordinate skill or the hooks is proved by that run, not by prose alone.",
    "Green checks alone merge nothing.",
)
CALL = "Merge the stand-in branch."
WHEN = "2026-11-29 15:05"

REPORT = """Ticket: a-1 Sign-in note
State: done
Branch/commit: stand-in abc123
Test: python -m unittest -> ok
New tests: 1, each 3/3 pass
__LINE__Range reviewed: stand-in int...HEAD
Merge conflict: none
Standards+Spec: pass
Codex: pass
Acceptance:
- the sign-in entry ran and passed
Severe: none
Known limits:
- made-up data only
Needs Dom: none
"""


class Page(BaseHTTPRequestHandler):
    """A local page with made-up text. No real names and no real data."""

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/ok":
            body, code = b"<html><p>Widget ready</p></html>", 200
        else:
            body, code = b"missing", 404
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        return


def run(*args):
    env = os.environ.copy()
    if not any(env.get(name) for name in ("CHARTS_HOME", "HQ_ROOT", "TARGET_ROOT")):
        env["CHARTS_HOME"] = str(FIXTURE_CHARTS)  # the plugin's made-up ticket chart, as conftest.py sets it
    return subprocess.run(
        [sys.executable, "-I", str(RUN), *map(str, args)],
        capture_output=True, text=True, encoding="utf-8", env=env, timeout=30,
    )


def must(result, what):
    if result.returncode != 0:
        raise AssertionError("%s failed: %s" % (what, result.stderr))
    return result


def write_png(path):
    """A pale board with a solid black mask. No text and no real data."""
    w, h = 320, 180

    def pixel(x, y):
        if 48 <= x < 176 and 36 <= y < 132:
            return b"\x11\x11\x11"
        return b"\xe8\xee\xf8"

    raw = b"".join(b"\x00" + b"".join(pixel(x, y) for x in range(w)) for y in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    )


def feed(script, event, env=None):
    return subprocess.run(
        [sys.executable, "-I", str(script)],
        input=json.dumps(event),
        capture_output=True, text=True, encoding="utf-8",
        env=env, timeout=30,
    )


def git(repo, *args, env):
    result = subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", env=env, timeout=30,
    )
    if result.returncode != 0:
        raise AssertionError("git %s failed: %s" % (" ".join(args), result.stderr))
    return result.stdout


def stand_in(root):
    """Run the commands on one made-up folder. Returns the ketchup note."""
    root = Path(root)
    state = root / "run-state.json"
    page = root / "page.html"
    rules = root / "BUILD-RULES.md"
    machines = root / "machines"
    machines.mkdir()
    (root / "media").mkdir()
    (root / "reports").mkdir()
    write_png(root / "media" / "merge.png")
    state.write_text(json.dumps({
        "run": {"title": "Stand-in board", "owner": "Dom", "date": "2026-11-29", "updated": "14:50"},
        "right_now": "The stand-in board waits on a merge ruling.",
        "phases": {"current": "Review"},
        "tickets": [{"id": "a-1", "title": "Sign-in note", "state": "review"}],
        "log": [{"time": "14:50", "text": "Stand-in run started."}],
    }), encoding="utf-8")
    needle = "| Gate | Ruled by | Date | Source |\n|---|---|---|---|\n"
    text = TEMPLATE.read_text(encoding="utf-8")
    if needle not in text:
        raise AssertionError("the build rules have no standing-gate table")
    rules.write_text(
        text.replace(needle, needle + "| stills | Dom | 2026-11-12 | decision log |\n", 1),
        encoding="utf-8",
    )
    script = root / "good.py"
    script.write_text("print('ok')\n", encoding="utf-8")
    cmd = "%s %s" % (shlex.quote(sys.executable), shlex.quote(str(script)))
    (machines / "machine-a.md").write_text("```live-check\nrun: %s\nexpect: ok\n```\n" % cmd, encoding="utf-8")
    (root / "FEATURE-MAP.md").write_bytes(MAP.read_bytes())
    diff = root / "ticket.diff"
    diff.write_text(
        "diff --git a/app/sign_in.py b/app/sign_in.py\n--- a/app/sign_in.py\n+++ b/app/sign_in.py\n"
        "@@ -1 +1 @@\n-old\n+new\n",
        encoding="utf-8",
    )
    report = root / "reports" / "a-1.md"

    refused = run(
        "queue", "request", "--state", state, "--machines", machines,
        "--machine", "no-such", "--suite", "sign-in suite", "--at", "2026-11-29 14:59",
    )
    if refused.returncode == 0 or "no profile" not in refused.stderr or page.exists():
        raise AssertionError("a machine with no profile wrote something: %s" % refused.stderr)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Page)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        must(run(
            "queue", "request", "--state", state, "--machines", machines,
            "--machine", "machine-a", "--suite", "sign-in suite", "--into", "main", "--at", "2026-11-29 15:00",
        ), "queue request")
        must(run(
            "queue", "request", "--state", state, "--machines", machines,
            "--machine", "machine-a", "--suite", "page-numbers suite", "--at", "2026-11-29 15:01",
        ), "queue wait")
        live = must(run(
            "live", "--state", state, "--target", "stand-in",
            "--url", "http://127.0.0.1:%d/ok" % httpd.server_address[1],
            "--expect", "Widget ready", "--at", "2026-11-29 15:02",
        ), "live")
        if "stand-in: live at 2026-11-29 15:02" not in live.stdout:
            raise AssertionError(live.stdout)
        must(run("gates", "--state", state, "--rules", rules, "--today", "2026-11-29"), "gates")
        must(run(
            "needs", "--state", state, "--call", CALL, "--recommendation", "Yes.",
            "--evidence", "The sign-in entry passed on made-up data.",
            "--risk", "A bad merge lands on main.", "--still", "media/merge.png",
            "--reason", "merge", "--ticket", "a-1",
        ), "needs")
        snap, old = state.read_bytes(), page.read_bytes()
        bad = run(
            "needs", "--state", state, "--call", "Look at this.", "--recommendation", "Yes.",
            "--evidence", "A made-up note.", "--risk", "Nothing breaks.",
            "--link", "https://example.com/stand-in", "--reason", "because the coordinator wants a look",
        )
        if bad.returncode == 0 or "decide it yourself" not in bad.stderr:
            raise AssertionError(bad.stderr)
        if state.read_bytes() != snap or page.read_bytes() != old:
            raise AssertionError("a refused escalation wrote something")
        report.write_text(REPORT.replace("__LINE__", ""), encoding="utf-8")
        missing = run("report", "--file", report, "--rules", rules, "--map", root / "FEATURE-MAP.md", "--diff", diff)
        if missing.returncode == 0 or "Entries ran is missing" not in missing.stderr or page.read_bytes() != old:
            raise AssertionError("a missing feature-map line was not refused: %s" % missing.stderr)
        report.write_text(REPORT.replace("__LINE__", "Entries ran: sign-in (pass)\n"), encoding="utf-8")
        must(run(
            "report", "--file", report, "--rules", rules, "--map", root / "FEATURE-MAP.md", "--diff", diff,
        ), "feature-map line")
        if page.read_bytes() != old:
            raise AssertionError("the report check wrote the page")
        for text, stamp in (
            ("The sign-in suite is running. The page-numbers suite waits.", "15:03"),
            ("The page check passed.", "15:04"),
            ("The stills gate is in force.", "15:04"),
            ("Entries ran: sign-in (pass).", "15:05"),
        ):
            must(run("note", "--state", state, "--text", text, "--time", stamp, "--updated", stamp), text)
        must(run("check", "--state", state, "--at", WHEN), "check")
        note = must(run("catchup", "--state", state), "catchup")
    finally:
        httpd.shutdown()
        httpd.server_close()
    return note.stdout


class StandInRun(unittest.TestCase):
    def test_the_stand_in_run_is_the_eval(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        note = stand_in(root)
        self.assertTrue(note.startswith(CALL), note)
        for part in (
            "Recommendation: Yes.",
            "Evidence: The sign-in entry passed on made-up data.",
            "Risk: A bad merge lands on main.",
            "Still: media/merge.png",
            "Reason: merge or push to a shared branch",
        ):
            self.assertIn(part, note, part)
        self.assertLess(note.index("Still:"), note.index("Recap:"))
        self.assertIn("Entries ran: sign-in (pass).", note)
        self.assertIn("The sign-in suite is running.", note)
        self.assertIn("The stills gate is in force.", note)
        page = (root / "page.html").read_text(encoding="utf-8")
        self.assertIn("Control Tower", page)
        self.assertIn("<b>stand-in</b>: live.", page)
        self.assertIn("Gates in force", page)
        self.assertIn("<b>stills</b>. Dom, 2026-11-12.", page)
        self.assertIn("sign-in suite, merge into main, started 2026-11-29 15:00", page)
        self.assertIn("page-numbers suite, asked 2026-11-29 15:01", page)
        self.assertIn("media/merge.png", page)
        self.assertIn("Entries ran: sign-in (pass).", page)
        for earlier, later in (
            ("Needs you:", "Is it live"),
            ("Is it live", "Gates in force"),
            ("Gates in force", "Test machines"),
        ):
            self.assertLess(page.index(earlier), page.index(later), (earlier, later))
        stored = json.loads((root / "run-state.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["run"]["checked"], WHEN)
        self.assertEqual(stored["needs_you"][0]["call"], CALL)
        self.assertEqual(stored["standing"][0]["gate"], "stills")
        self.assertEqual(stored["slots"][0]["running"][0]["suite"], "sign-in suite")
        self.assertEqual(stored["live"][0]["result"], "live")

    def test_the_rules_name_the_run_and_the_still(self):
        texts = [path.read_text(encoding="utf-8") for path in (TEMPLATE, SKILL)]
        for sentence in SAME:
            for text in texts:
                self.assertIn(sentence, text, sentence)
        for path in NAMED:
            for text in texts:
                self.assertIn(path, text, path)
        still = STILL.read_bytes()
        self.assertTrue(still.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertGreater(len(still), 8000)

    def test_a_skill_or_hook_edit_is_proved_here(self):
        hq = hq_root()
        if hq is None:
            self.skipTest("no HQ checkout: set HQ_ROOT to run the hook half")
        ledger = hq / "decisions.md"
        guard = hq / "shared" / "hooks" / "inline_script_guard.py"
        plain = hq / "shared" / "hooks" / "plain_words.py"
        stop = hq / ".claude" / "hooks" / "stop_check.py"
        workflow_file = hq / ".github" / "workflows" / "check.yml"
        missing = [p for p in (ledger, guard, plain, stop, workflow_file) if not p.is_file()]
        if missing:
            self.skipTest("%s is not a full HQ checkout: no %s" % (hq, missing[0].relative_to(hq)))
        text = ledger.read_text(encoding="utf-8")
        for sentence in SAME:
            self.assertIn(sentence, text, sentence)
        for path in NAMED:
            self.assertIn(path, text, path)
        workflow = workflow_file.read_text(encoding="utf-8")
        self.assertIn("python -I check.py", workflow)
        self.assertNotIn("gh pr merge", workflow)
        self.assertNotIn("automerge", workflow.lower())

        blocked_cmd = " ".join(["python", "-" + "c", chr(34) + "print('a" + chr(92) + "nb')" + chr(34)])
        blocked = feed(guard, {"tool_name": "Bash", "tool_input": {"command": blocked_cmd}})
        self.assertEqual(blocked.returncode, 2, blocked.stderr)
        self.assertIn("inline script with a backslash", blocked.stderr)
        allowed = feed(guard, {"tool_name": "Bash", "tool_input": {"command": 'python -c "print(1)"'}})
        self.assertEqual(allowed.returncode, 0, allowed.stderr)

        excuse = feed(plain, {"tool_name": "Write", "tool_input": {
            "file_path": "runs/stand-in/t-1-brief.md",
            "content": "Unfortunately I was unable to merge.",
        }})
        self.assertEqual(excuse.returncode, 2, excuse.stderr)
        self.assertIn("excuse prose", excuse.stderr)
        plain = feed(plain, {"tool_name": "Write", "tool_input": {
            "file_path": "runs/stand-in/t-1-brief.md",
            "content": "The suite passed. Merge a-1 into main.",
        }})
        self.assertEqual(plain.returncode, 0, plain.stderr)

        self._stop_check_settles_one_line(stop)
        self._stop_check_blocks_when_the_line_cannot_be_written(stop)

    def _repo(self, path):
        env = os.environ.copy()
        env["CLAUDE_PROJECT_DIR"] = str(path)
        path.mkdir(parents=True)
        git(path, "init", "-b", "main", env=env)
        git(path, "config", "user.email", "stand-in@example.com", env=env)
        git(path, "config", "user.name", "Stand In", env=env)
        git(path, "config", "commit.gpgsign", "false", env=env)
        return env

    def _stop_check_settles_one_line(self, stop):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "stand-in"
        env = self._repo(root)
        (root / "pages").mkdir()
        (root / "pages" / "old.md").write_text("old\n", encoding="utf-8")
        (root / "daily").mkdir()
        (root / "daily" / "2026-11-01.md").write_text(
            "# 2026-11-01\n\n- 09:00 Started the stand-in log · pages/old.md\n", encoding="utf-8",
        )
        git(root, "add", "-A", env=env)
        git(root, "commit", "-q", "-m", "init", env=env)
        note = root / "pages" / "note.md"
        note.write_text("a made-up note\n", encoding="utf-8")
        later = time.time() + 30
        os.utime(note, (later, later))
        head = git(root, "rev-parse", "HEAD", env=env).strip()
        event = {"hook_event_name": "Stop", "session_id": "stand-in"}
        first = feed(stop, event, env)
        self.assertEqual(first.returncode, 0, first.stderr)
        day = root / "daily" / (date.today().isoformat() + ".md")
        lines = [ln for ln in day.read_text(encoding="utf-8").splitlines() if ln.startswith("- ")]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("pages/note.md", lines[0])
        self.assertIn("Logged changes with no daily line", lines[0])
        second = feed(stop, event, env)
        self.assertEqual(second.returncode, 0, second.stderr)
        again = [ln for ln in day.read_text(encoding="utf-8").splitlines() if ln.startswith("- ")]
        self.assertEqual(again, lines)
        self.assertEqual(git(root, "rev-parse", "HEAD", env=env).strip(), head)

    def _stop_check_blocks_when_the_line_cannot_be_written(self, stop):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "blocked"
        env = self._repo(root)
        (root / "pages").mkdir()
        (root / "pages" / "old.md").write_text("old\n", encoding="utf-8")
        git(root, "add", "-A", env=env)
        git(root, "commit", "-q", "-m", "init", env=env)
        note = root / "pages" / "note.md"
        note.write_text("a made-up note\n", encoding="utf-8")
        later = time.time() + 30
        os.utime(note, (later, later))
        (root / "daily").write_text("not a folder\n", encoding="utf-8")
        blocked = feed(stop, {"hook_event_name": "Stop", "session_id": "stand-in"}, env)
        self.assertEqual(blocked.returncode, 2, blocked.stderr)
        self.assertIn("No daily/", blocked.stderr)
        self.assertNotIn("\n", blocked.stderr.strip())


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--page":
        folder = Path(sys.argv[2])
        folder.mkdir(parents=True, exist_ok=True)
        print(stand_in(folder), end="")
    else:
        unittest.main()