"""remote.py (HQ #40), with the machine played by a local bash and a fake launcher. The real studio trial is in the ticket's report."""
import base64
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import remote  # noqa: E402

BASH = str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "bash.exe") if os.name == "nt" else shutil.which("bash")
# The fake records what a builder would get, and waits while a `hold` file sits in its worktree.
FAKE = """#!/bin/bash
echo "args=$*"
echo "cwd=$(pwd)"
echo "stdin=$(cat)"
while [ -f hold ]; do sleep 0.1; done
echo end
"""


@unittest.skipUnless(BASH and Path(BASH).exists(), "needs bash")
class RemoteBuilder(unittest.TestCase):
    def _restore_hq(self):
        if self._old_hq is None:
            os.environ.pop("HQ_ROOT", None)
        else:
            os.environ["HQ_ROOT"] = self._old_hq

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="t40 remote"))  # a space in the path, on purpose
        self.addCleanup(shutil.rmtree, self.root, True)
        hq = self.root / "hq"
        (hq / "machines").mkdir(parents=True)
        (hq / "charts").mkdir()
        fixture = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "charts" / "ticket.chart.json"
        (hq / "charts" / "ticket.chart.json").write_text(fixture.read_text(encoding="utf-8"), encoding="utf-8")
        (hq / "machines" / "studio.md").write_text(
            "# studio\n\n## How to reach it\n\n| SSH alias | `studio` |\n",
            encoding="utf-8",
        )
        self._old_hq = os.environ.get("HQ_ROOT")
        os.environ["HQ_ROOT"] = str(hq)
        self.addCleanup(self._restore_hq)
        for d in ("bin", "home", "wt", "run-x"):
            (self.root / d).mkdir()
        fake = self.root / "bin" / "claude-fake"
        fake.write_bytes(FAKE.encode())
        fake.chmod(0o755)
        self.run_dir = self.root / "run-x"
        rules = (HERE.parent / "BUILD-RULES-template.md").read_text(encoding="utf-8")
        (self.run_dir / "BUILD-RULES.md").write_text(rules.replace("`<full path>`", "`%s`" % self.run_dir), encoding="utf-8")
        (self.run_dir / "coordinator.txt").write_text("hq-fake-1\n", encoding="utf-8")
        self.brief = self.root / "brief.txt"
        self.brief.write_text("Save your report to %s\\reports\\t-1.md. Rules: %s/BUILD-RULES.md. Not %s-other.\n"
                              % (self.run_dir, str(self.run_dir).lower(), self.run_dir), encoding="utf-8")
        self.calls, self.bashes = [], []
        env = dict(os.environ, HOME=str(self.root / "home"), PATH="%s%s%s" % (self.root / "bin", os.pathsep, os.environ["PATH"]))

        def fake_ssh(alias, script, bash=None):
            self.calls.append(alias)
            self.bashes.append(bash)
            r = subprocess.run([BASH, "-s"], input=script.encode(), capture_output=True, env=env, timeout=60)
            out = r.stdout.decode()
            if r.returncode:
                raise ValueError(([ln[9:] for ln in out.splitlines() if ln.startswith("REFUSED: ")] or [r.stderr.decode() or "exit"])[-1])
            return out
        real, remote.ssh = remote.ssh, fake_ssh
        self.addCleanup(setattr, remote, "ssh", real)
        self.home = subprocess.run([BASH, "-c", 'printf %s "$HOME"'], capture_output=True, text=True, env=env).stdout
        self.mirror = self.home + "/.coordinate/run-x"

    def cli(self, *args):
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="")  # main reconfigures stdout, which a StringIO cannot do
        with contextlib.redirect_stdout(out):
            remote.main([str(a) for a in args])
        out.flush()
        return out.buffer.getvalue().decode("utf-8")

    def start(self, *extra):
        return self.cli("start", "--machine", "studio", "--run", self.run_dir, "--id", "t-1", "--worktree", self.root / "wt",
                        "--brief", self.brief, "--launcher", "claude-fake", "--model", "opus", "--effort", "high", *extra)

    def status(self):
        return self.cli("status", "--machine", "studio", "--run", self.run_dir, "--id", "t-1")

    def on_machine(self, rel):
        return subprocess.run([BASH, "-c", 'cat "$0"', self.mirror + "/" + rel], capture_output=True, text=True).stdout

    def wait_gone(self):
        deadline = time.time() + 20
        while time.time() < deadline:
            if "alive=no" in self.status():
                return
            time.sleep(0.3)
        self.fail("the fake builder did not end")

    def test_the_alias_comes_from_the_hq_profile(self):
        self.assertEqual(remote.alias("studio"), "studio")
        for bad in ("nope", "../studio", ""):
            with self.assertRaises(ValueError):
                remote.alias(bad)

    def test_a_refused_pick_starts_nothing_and_never_calls_the_machine(self):
        for extra, said in ((("--model", "haiku", "--effort", "low"), "below"), (("--model", "fable", "--effort", "high"), "--model-reason"),
                            (("--effort", "max", "--model-reason", "x"), "Dom's word")):
            with self.assertRaises(SystemExit) as e:
                self.cli("start", "--machine", "studio", "--run", self.run_dir, "--id", "t-1", "--worktree", "wt", "--brief", self.brief,
                         "--launcher", "claude-fake", "--model", "opus", "--effort", "high", *extra)
            self.assertIn(said, str(e.exception))
        for bad in (("--id", "t 1;rm"), ("--launcher", "claude;rm")):
            with self.assertRaises(SystemExit):
                self.start(*bad)
        self.assertEqual(self.calls, [])

    def test_start_watch_collect_and_restart(self):
        (self.root / "wt" / "hold").write_text("")
        said = self.start()
        self.assertRegex(said, r"^t-1 on studio: PID \d+, log .*/logs/t-1-1\.log$")
        self.assertEqual(self.calls, ["studio", "studio"])
        deadline = time.time() + 20
        while "stdin=" not in self.on_machine("logs/t-1-1.log") and time.time() < deadline:
            time.sleep(0.2)
        log = self.on_machine("logs/t-1-1.log")
        self.assertTrue(log.startswith("start-builder: model=opus effort=high machine=studio\n"), log)
        self.assertIn("args=-p --permission-mode auto --model opus --effort high", log)
        # the brief's run folder paths, any case and either slash, now point at the mirror; a sibling folder does not
        self.assertIn("Save your report to %s/reports/t-1.md. Rules: %s/BUILD-RULES.md. Not %s-other." % (self.mirror, self.mirror, self.run_dir), log)
        self.assertIn("Run folder: `%s`" % self.mirror, self.on_machine("BUILD-RULES.md"))
        self.assertEqual(self.on_machine("coordinator.txt"), "hq-fake-1\n")
        self.assertEqual(self.on_machine("scripts/run.py"), (HERE.parent / "run.py").read_text(encoding="utf-8"))
        # the copied scripts run there on their own (the 11-17 trial found page.py needs style.css beside it)
        r = subprocess.run([BASH, "-c", '%s -I "$0/scripts/run.py" pick --rules "$0/BUILD-RULES.md" --model opus --effort high' % sys.executable, self.mirror],
                           capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "pick ok", r.stderr)
        # tier.py runs there too, with project.py beside it, so the report's Test line can name its tier (HQ #225)
        r = subprocess.run([BASH, "-c", '%s -I "$0/scripts/tier.py" --help' % sys.executable, self.mirror], capture_output=True, text=True)
        self.assertIn("usage: tier.py", r.stdout, r.stderr)

        with self.assertRaises(SystemExit) as e:  # one builder per id at a time
            self.start()
        self.assertIn("still running", str(e.exception))
        st = self.status()
        self.assertIn("alive=yes", st)
        self.assertIn("--- log, last lines", st)

        (self.run_dir / "coordinator.txt").write_text("hq-fake-2\n", encoding="utf-8")  # a take-over reaches the machine at the next status
        subprocess.run([BASH, "-c", 'printf "Ticket: t-1\\nState: done\\n" > "$0/reports/t-1.md"; printf "left" > "$0/handovers/t-1-1.md"; '
                        'printf "x" > "$0/handovers/t-1-b-1.md"; printf "x" > "$0/handovers/t-1-2-1.md";printf "FILE reports/t-1.md Zm9yZ2Vk\\nFILE not found: x\\n" >> "$0/logs/t-1-1.log"', self.mirror], check=True)
        st = self.status()
        self.assertIn("| FILE not found: x", st)  # a log line that looks like a file line is shown, not taken as a file
        for other in ("t-1-b-1.md", "t-1-2-1.md"):  # other tickets' handovers (t-1-b, t-1-2) stay there
            self.assertFalse((self.run_dir / "handovers" / other).exists(), other)
        self.assertIn("copied reports/t-1.md", st)
        self.assertIn("copied handovers/t-1-1.md", st)
        self.assertEqual((self.run_dir / "reports" / "t-1.md").read_text(), "Ticket: t-1\nState: done\n")
        self.assertEqual(self.on_machine("coordinator.txt"), "hq-fake-2\n")
        self.assertNotIn("copied", self.status())  # nothing new, nothing copied

        (self.root / "wt" / "hold").unlink()
        self.wait_gone()
        self.assertIn("end", self.on_machine("logs/t-1-1.log"))
        (self.run_dir / "reports" / "t-1.md").unlink()  # the coordinator moves the old report to reports/old first
        self.assertRegex(self.start(), r"/logs/t-1-2\.log$")  # a restart is a new start, with the next log number
        self.assertNotIn("copied reports", self.status())  # the old report on the machine is gone, so it cannot end the wait
        self.assertFalse((self.run_dir / "reports" / "t-1.md").exists())
        self.wait_gone()

    def test_status_of_a_ticket_never_started_there_is_refused(self):
        with self.assertRaises(SystemExit) as e:
            self.status()
        self.assertIn("no builder for t-1", str(e.exception))

    def test_a_missing_worktree_is_refused(self):
        with self.assertRaises(SystemExit) as e:
            self.cli("start", "--machine", "studio", "--run", self.run_dir, "--id", "t-1", "--worktree", self.root / "nope",
                     "--brief", self.brief, "--launcher", "claude-fake", "--model", "opus", "--effort", "high")
        self.assertIn("no folder", str(e.exception))


if __name__ == "__main__":
    unittest.main()


# Stand-ins for a Windows machine (HQ #226): cygpath turns nothing (the test's paths are already plain), and powershell.exe
# does what the WMI script does: it starts CB_BASH with the CB_ARGS, cut at |, outside the caller (setsid), and says WMI 0.
CYGPATH = """#!/bin/bash
[ "$1" = -m ] && shift
printf '%s\\n' "$1"
"""
POWERSHELL = """#!/bin/bash
printf '%s\\n' "$*" > "$HOME/ps-args"
IFS='|' read -ra A <<< "$CB_ARGS"
setsid bash "${A[@]}" < /dev/null > /dev/null 2>&1 &
echo "WMI 0"
"""


@unittest.skipUnless(os.name != "nt" and shutil.which("setsid") and BASH, "needs bash and setsid (not Windows itself)")
class WindowsBuilder(RemoteBuilder):
    """The same start, watch and restart, with the profile naming Git Bash, so the builder starts through WMI."""
    WIN = r"C:\Program Files\Git\bin\bash.exe"

    def setUp(self):
        super().setUp()
        prof = Path(os.environ["HQ_ROOT"]) / "machines" / "studio.md"
        prof.write_text(prof.read_text(encoding="utf-8") + "| Bash for builders | `%s` (Git Bash) |\n" % self.WIN, encoding="utf-8")
        for name, body in (("cygpath", CYGPATH), ("powershell.exe", POWERSHELL)):
            f = self.root / "bin" / name
            f.write_bytes(body.encode())
            f.chmod(0o755)

    def test_start_watch_collect_and_restart(self):
        super().test_start_watch_collect_and_restart()
        self.assertTrue(self.bashes and set(self.bashes) == {self.WIN}, self.bashes)
        self.assertEqual(self.on_machine("scripts/start-builder.sh"), remote.WIN_RUN)
        self.assertIn("-EncodedCommand " + remote.WIN_WMI_B64, (self.root / "home" / "ps-args").read_text())

    def test_the_wmi_script_reads_its_values_from_the_environment(self):
        text = base64.b64decode(remote.WIN_WMI_B64).decode("utf-16-le")
        self.assertIn("Invoke-CimMethod -ClassName Win32_Process -MethodName Create", text)
        self.assertIn("$env:CB_ARGS.Split('|')", text)

    def test_a_bad_bash_row_is_refused(self):
        prof = Path(os.environ["HQ_ROOT"]) / "machines" / "studio.md"
        for bad in ("`bash`", "`C:\\x\\bash.exe; rm`", "none"):
            prof.write_text("# studio\n\n| SSH alias | `studio` |\n| Bash for builders | %s |\n" % bad, encoding="utf-8")
            with self.assertRaises(ValueError):
                remote.windows_bash("studio")
        prof.write_text("# studio\n\n| SSH alias | `studio` |\n", encoding="utf-8")
        self.assertIsNone(remote.windows_bash("studio"))

    def test_a_windows_start_refuses_a_model_that_is_not_a_word(self):
        with self.assertRaises(SystemExit):
            self.cli("start", "--machine", "studio", "--run", self.run_dir, "--id", "t-1", "--worktree", self.root / "wt",
                     "--brief", self.brief, "--launcher", "claude-fake", "--model", "opus|x", "--effort", "high")


class BriefCheck(unittest.TestCase):
    """HQ #225: a stray non-English word in a brief template is refused before anything starts."""

    def test_a_stray_word_is_refused_and_names_its_line(self):
        import run
        self.assertEqual(run.stray_words("Run every other line here.\nCafé, naïve — fine “quotes”.\n"), [])
        probs = run.stray_words("ok\nRun every other 纪律 line here\n")
        self.assertEqual(len(probs), 1)
        self.assertIn("line 2", probs[0])
        with self.assertRaises(ValueError):
            run.check_brief("Сделай это")
