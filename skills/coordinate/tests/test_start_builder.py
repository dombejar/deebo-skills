"""start-builder.ps1, with a fake `claude` on PATH. The real window-close check was a dry run (HQ #27)."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "start-builder.ps1"
RULES = SCRIPT.with_name("BUILD-RULES-template.md")  # its routing table is the real starting one
# The fake records what a builder would get. It writes its stdin bytes as hex, so an encoding change shows.
# It also leaves a `ran` file beside itself, so a refused start can prove nothing ran.
FAKE_PY = """import os, sys
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ran"), "w").close()
print("cwd=" + os.getcwd())
print("args=" + " ".join(sys.argv[1:]))
print("marker=[%s]" % os.environ.get("CLAUDECODE", ""))
print("config=[%s]" % os.environ.get("CLAUDE_CONFIG_DIR", ""))
print("stdin=" + sys.stdin.buffer.read().hex())
print("end")
"""
BRIEF = "fake brief 1440 × 900\n".encode("utf-8")


@unittest.skipUnless(os.name == "nt", "Windows only")
class StartBuilder(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="t27 start"))  # a space in the path, on purpose
        self.addCleanup(shutil.rmtree, self.root, True)
        (self.root / "bin").mkdir()
        (self.root / "bin" / "fake.py").write_text(FAKE_PY)
        (self.root / "bin" / "claude.cmd").write_text(f'@"{sys.executable}" -I "%~dp0fake.py" %*\r\n')
        self.worktree = self.root / "work tree"
        self.worktree.mkdir()
        self.brief = self.root / "brief.txt"
        self.brief.write_bytes(BRIEF)
        self.log = self.root / "new logs" / "t-1.log"

    def start(self, *extra, rules=RULES):
        env = dict(os.environ, PATH=f"{self.root / 'bin'}{os.pathsep}{os.environ['PATH']}", CLAUDECODE="1", CLAUDE_CONFIG_DIR="fake-config")
        return subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
             "-Worktree", str(self.worktree), "-Brief", str(self.brief), "-Log", str(self.log), *(["-Rules", str(rules)] if rules else []), *extra],
            capture_output=True, text=True, env=env, timeout=60)

    def wait_log(self):
        deadline = time.time() + 20
        while time.time() < deadline and "end" not in (self.log.read_text() if self.log.exists() else ""):
            time.sleep(0.2)
        return self.log.read_text()

    def assertRefused(self, out, word):
        said = (out.stdout + out.stderr).strip()
        self.assertNotEqual(out.returncode, 0, said)
        self.assertEqual(len(said.splitlines()), 1, said)  # one plain sentence, not PowerShell's long error
        self.assertTrue(said.endswith("."), said)
        self.assertIn(word, said)
        time.sleep(1)  # time for a wrongly started fake to show itself
        self.assertFalse(self.log.exists(), "a refused start wrote a log")
        self.assertFalse((self.root / "bin" / "ran").exists(), "a refused start ran claude")

    def test_starts_in_worktree_with_brief_and_clean_markers(self):
        out = self.start("-Model", "opus", "-Effort", "high")

        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue(out.stdout.strip().isdigit(), out.stdout)
        text = self.wait_log()
        self.assertIn(f"cwd={self.worktree}", text)
        self.assertIn("args=-p --permission-mode auto --model opus --effort high", text)
        self.assertIn("marker=[]", text)
        self.assertIn("config=[fake-config]", text)
        self.assertIn("stdin=" + BRIEF.hex(), text.splitlines())  # exact: no line-ending change, no extra bytes
        self.assertEqual(text.splitlines()[0], "start-builder: model=opus effort=high")

    def test_fable_with_reason_and_xhigh_with_doms_word_start(self):
        out = self.start("-Model", "fable", "-Effort", "xhigh", "-Reason", "came back stuck on sonnet", "-DomsWord")

        self.assertEqual(out.returncode, 0, out.stderr)
        text = self.wait_log()
        self.assertIn("args=-p --permission-mode auto --model fable --effort xhigh", text)
        self.assertEqual(text.splitlines()[0], "start-builder: model=fable effort=xhigh reason=came back stuck on sonnet")

    def test_a_brief_with_stray_words_is_refused(self):
        self.brief.write_text("Run every other \u7eaa\u5f8b line here.\n", encoding="utf-8")
        self.assertRefused(self.start("-Model", "opus", "-Effort", "high"), "letters that are not English")

    def test_no_model_is_refused(self):
        self.assertRefused(self.start("-Effort", "low"), "model '' is not one of haiku, sonnet, opus, fable")

    def test_no_effort_is_refused(self):
        self.assertRefused(self.start("-Model", "haiku"), "effort ''")

    def test_bad_model_is_refused(self):
        self.assertRefused(self.start("-Model", "gpt", "-Effort", "low"), "gpt")

    def test_bad_effort_is_refused(self):
        self.assertRefused(self.start("-Model", "haiku", "-Effort", "huge"), "huge")

    def test_fable_without_reason_is_refused(self):
        self.assertRefused(self.start("-Model", "fable", "-Effort", "low"), "-Reason")

    def test_xhigh_and_max_without_doms_word_are_refused(self):
        for effort in ("xhigh", "max"):
            with self.subTest(effort=effort):
                self.assertRefused(self.start("-Model", "sonnet", "-Effort", effort), "-DomsWord")

    def test_no_rules_is_refused(self):
        self.assertRefused(self.start("-Model", "opus", "-Effort", "high", rules=None), "-Rules")

    def test_missing_rules_file_is_refused(self):
        self.assertRefused(self.start("-Model", "opus", "-Effort", "high", rules=self.root / "none.md"), "none.md")

    def test_below_the_floor_is_refused(self):
        self.assertRefused(self.start("-Model", "sonnet", "-Effort", "low"), "below the builder floor (sonnet medium)")
        self.assertRefused(self.start("-Role", "builder-hard", "-Model", "sonnet", "-Effort", "medium"), "builder-hard floor")

    def test_above_the_ceiling_is_refused_but_dom_can_allow_it(self):
        self.assertRefused(self.start("-Role", "helper", "-Model", "opus", "-Effort", "low", "-Reason", "big"), "ceiling")
        out = self.start("-Role", "helper", "-Model", "opus", "-Effort", "low", "-Reason", 'big "diff" C:\\x\\', "-DomsWord")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.wait_log().splitlines()[0], "start-builder: model=opus effort=low reason=big 'diff' C:\\x")

    def test_unknown_role_is_refused(self):
        self.assertRefused(self.start("-Role", "boss", "-Model", "opus", "-Effort", "high"), "boss")

    def test_log_that_is_the_brief_is_refused_and_the_brief_kept(self):
        self.log = self.brief
        out = self.start("-Model", "haiku", "-Effort", "low")
        self.assertNotEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("-Log must not be the brief", out.stderr)
        self.assertEqual(self.brief.read_bytes(), BRIEF)
        time.sleep(1)
        self.assertFalse((self.root / "bin" / "ran").exists(), "a refused start ran claude")


if __name__ == "__main__":
    unittest.main()
