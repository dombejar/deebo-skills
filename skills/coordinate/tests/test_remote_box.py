"""remote.py's box mode (HQ #216): a builder on a fresh box, started, watched and stopped from here.

job.py is played by a fake job.py (BOX_JOB is pointed at it), which runs as a real process here, writes the way in
while its "box" lives, and holds while a `hold` file exists. The box's SSH is played by a local bash (box_ssh is
replaced). No test rents a box or calls Vultr or GitHub: job.py's own part is in skills/box/tests.
"""
import contextlib
import io
import json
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
import run  # noqa: E402

BASH = shutil.which("bash")
FAKE_JOB = r'''
import argparse, os, sys, time
from pathlib import Path
ap = argparse.ArgumentParser()
for name in ("--repo", "--commit", "--base", "--job-file", "--share", "--expose", "--branch", "--model", "--effort",
             "--timeout", "--plan", "--issue"):
    ap.add_argument(name)
ap.add_argument("--package", action="append")
a = ap.parse_args()
w = Path(os.environ["FAKE_WORLD"])
(w / "job-argv.txt").write_text("\0".join(sys.argv[1:]))
(w / "job-cwd.txt").write_text(os.getcwd())
print("box: renting vc2-2c-4gb in lax as box-20261208t153012z-a1b2c3d4e5f6", flush=True)
way = Path(a.expose)
way.mkdir(parents=True, exist_ok=True)
for name, text in (("key", "FAKE KEY\n"), ("known_hosts", "192.0.2.10 ssh-ed25519 AAAA\n"), ("user", "box\n"),
                   ("label", "box-20261208t153012z-a1b2c3d4e5f6\n"), ("host", "192.0.2.10\n")):
    (way / name).write_text(text)
print("box-job: agent starting as the user agent, for up to 10800 s", flush=True)
while (w / "hold").exists():
    time.sleep(0.05)
for name in ("host", "key", "known_hosts", "user", "label"):
    (way / name).unlink()
back = Path(a.share) / "reports" / "t-1.md"
if (w / "report-back").exists():
    back.write_text((w / "report-back").read_text())
print("box: deleted; Vultr no longer lists it", flush=True)
if (w / "not-gone").exists():
    print("box: BOX NOT CONFIRMED GONE: delete it by hand", flush=True)
print("job: finished: yes (the agent says it finished)", flush=True)
print("job: pull request: https://github.example/acme/scratch/pull/7", flush=True)
'''

# A job.py that no signal reaches (as on Windows, from another console): it ends only by the stop file in its way in,
# and then removes the way in and says the box is deleted, as box.py does.
STOPPABLE_JOB = FAKE_JOB.replace('while (w / "hold").exists():\n    time.sleep(0.05)\n', """import signal
signal.signal(signal.SIGTERM, signal.SIG_IGN)
while (w / "hold").exists() and not (way / "stop").exists():
    time.sleep(0.05)
if (way / "stop").exists():
    print("job: stop file seen; the box is deleted", flush=True)
""")


@unittest.skipUnless(BASH and os.name != "nt", "needs bash")
class BoxBuilder(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="t216 box"))  # a space in the path, on purpose
        self.addCleanup(shutil.rmtree, self.root, True)
        hq = self.root / "hq"
        (hq / "machines").mkdir(parents=True)
        (hq / "charts").mkdir()
        fixture = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "charts" / "ticket.chart.json"
        (hq / "charts" / "ticket.chart.json").write_text(fixture.read_text(encoding="utf-8"), encoding="utf-8")
        (hq / "machines" / "box.md").write_text("# box (a rented Vultr server, one job each)\n", encoding="utf-8")
        self.hq = hq
        self.world = self.root / "world"
        self.world.mkdir()
        (self.world / "hold").write_text("")
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        for tool in ("vultr-cli", "ssh", "ssh-keygen"):
            (bin_dir / tool).write_text("#!/bin/sh\nexit 0\n")
            (bin_dir / tool).chmod(0o755)
        self.fake_job = self.root / "fake" / "job.py"
        self.fake_job.parent.mkdir()
        self.fake_job.write_text(FAKE_JOB, encoding="utf-8")
        env = {"HQ_ROOT": str(hq), "HOME": str(self.root / "home"), "FAKE_WORLD": str(self.world),
               "PATH": "%s%s%s" % (bin_dir, os.pathsep, os.environ["PATH"]),
               "VULTR_API_KEY": "fake-v", "CLAUDE_CODE_OAUTH_TOKEN": "fake-c", "GITHUB_TOKEN_BOX": "fake-g"}
        (self.root / "home").mkdir()
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
                                 for k, v in old.items()])
        self.share_there = str(self.root / "the-box" / "box-share")
        for name, value in (("BOX_JOB", self.fake_job), ("BOX_SHARE", self.share_there)):
            real = getattr(remote, name)
            setattr(remote, name, value)
            self.addCleanup(setattr, remote, name, real)
        self.ssh_calls = []

        def fake_box_ssh(way, script):
            self.ssh_calls.append(Path(way, "host").read_text().strip())
            r = subprocess.run([BASH, "-s"], input=script.encode(), capture_output=True, timeout=60)
            if r.returncode:
                raise ValueError(r.stderr.decode() or "exit %d" % r.returncode)
            return r.stdout.decode()
        real_ssh = type(self).real_box_ssh = remote.box_ssh
        remote.box_ssh = fake_box_ssh
        self.addCleanup(setattr, remote, "box_ssh", real_ssh)

        self.run_dir = self.root / "run-x"
        self.run_dir.mkdir()
        rules = (HERE.parent / "BUILD-RULES-template.md").read_text(encoding="utf-8")
        (self.run_dir / "BUILD-RULES.md").write_text(rules.replace("`<full path>`", "`%s`" % self.run_dir), encoding="utf-8")
        (self.run_dir / "coordinator.txt").write_text("hq-fake-1\n", encoding="utf-8")
        self.brief = self.root / "brief.txt"
        self.brief.write_text("Save your report to %s/reports/t-1.md. Rules: %s/BUILD-RULES.md.\nMachine: box\n"
                              % (self.run_dir, self.run_dir), encoding="utf-8")
        self.home = self.root / "home" / ".coordinate" / "run-x" / "box" / "t-1"
        self.addCleanup(self.stop_quietly)

    def stop_quietly(self):
        (self.world / "hold").unlink(missing_ok=True)
        pid = self.home / "pid"
        if pid.exists():
            deadline = time.time() + 10
            while remote.job_alive(int(pid.read_text())) and time.time() < deadline:
                time.sleep(0.05)

    def cli(self, *args):
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="")
        with contextlib.redirect_stdout(out):
            remote.main([str(a) for a in args])
        out.flush()
        return out.buffer.getvalue().decode("utf-8")

    def start(self, *extra):
        return self.cli("start", "--machine", "box", "--run", self.run_dir, "--id", "t-1", "--brief", self.brief,
                        "--repo", "acme/scratch", "--commit", "run-branch", "--model", "opus", "--effort", "high", *extra)

    def status(self):
        return self.cli("status", "--machine", "box", "--run", self.run_dir, "--id", "t-1")

    def wait_for(self, what, path):
        deadline = time.time() + 15
        while time.time() < deadline:
            if path.exists() and what in path.read_text():
                return
            time.sleep(0.05)
        self.fail("never saw %r in %s" % (what, path))

    def wait_ended(self):
        """Every status said until the job ended (a file is copied once, by whichever status first sees it)."""
        deadline, said = time.time() + 15, ""
        while time.time() < deadline:
            st = self.status()
            said += st
            if "alive=no" in st:
                return said
            time.sleep(0.1)
        self.fail("the fake job did not end")

    # ------------------------------------------------------------ start

    def test_start_rents_a_fresh_box_through_job_py_with_the_pick_the_share_and_a_branch_of_its_own(self):
        said = self.start()
        self.assertRegex(said, r"^t-1 on box: PID \d+, log .*/logs/t-1-1\.log, branch box/t-1-\d{8}t\d{6}z-[0-9a-f]{6}, plan vc2-2c-4gb$")
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        argv = (self.world / "job-argv.txt").read_text().split("\0")
        # with neither --plan nor a package, job.py is started exactly as before (HQ #222)
        self.assertNotIn("--plan", argv)
        self.assertNotIn("--package", argv)
        opt = lambda name: argv[argv.index(name) + 1]  # noqa: E731
        self.assertEqual((opt("--repo"), opt("--commit"), opt("--base")), ("acme/scratch", "run-branch", "run-branch"))
        self.assertEqual((opt("--model"), opt("--effort")), ("opus", "high"))
        self.assertEqual(opt("--timeout"), "10800")
        self.assertEqual(opt("--branch"), said.rsplit("branch ", 1)[1].split(",")[0].strip())
        self.assertEqual(Path(opt("--share")), self.home / "share")
        self.assertEqual(Path(opt("--expose")), self.home / "way")
        self.assertEqual(Path((self.world / "job-cwd.txt").read_text()), self.home)  # a bundle that could not be pushed lands here
        # the brief that goes to the box has the run folder's paths turned into the shared folder's
        brief = Path(opt("--job-file")).read_text()
        self.assertIn("Save your report to %s/reports/t-1.md. Rules: %s/BUILD-RULES.md." % (self.share_there, self.share_there), brief)
        self.assertNotIn(str(self.run_dir), brief)
        share = self.home / "share"
        self.assertIn("Run folder: `%s`" % self.share_there, (share / "BUILD-RULES.md").read_text())
        self.assertEqual((share / "coordinator.txt").read_text(), "hq-fake-1\n")
        self.assertEqual((share / "scripts" / "run.py").read_text(), (HERE.parent / "run.py").read_text())
        self.assertTrue((share / "reports").is_dir() and (share / "handovers").is_dir())
        self.assertEqual(oct((self.home / "way").stat().st_mode & 0o777), "0o700")
        log = (self.home / "logs" / "t-1-1.log").read_text()
        self.assertTrue(log.startswith("start-builder: model=opus effort=high machine=box\n"), log)

    def test_a_plan_and_packages_reach_job_py_and_status_shows_the_plan(self):
        # HQ #222: the size and the system packages come from the project's machine file, through start
        pkgs = self.root / "packages.txt"
        pkgs.write_text("# what Chromium needs\nlibnss3 libgbm1\nlibasound2t64  # sound\n", encoding="utf-8")
        said = self.start("--plan", "vc2-4c-8gb", "--package", "libcairo2", "--packages-file", pkgs)
        self.assertIn(", plan vc2-4c-8gb, 4 system packages", said)
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        argv = (self.world / "job-argv.txt").read_text().split("\0")
        self.assertEqual(argv[argv.index("--plan") + 1], "vc2-4c-8gb")
        self.assertEqual([argv[i + 1] for i, x in enumerate(argv) if x == "--package"],
                         ["libcairo2", "libnss3", "libgbm1", "libasound2t64"])
        st = self.status()
        self.assertIn("\nplan=vc2-4c-8gb\n", st)
        self.assertIn("\npackages=libcairo2 libnss3 libgbm1 libasound2t64\n", st)

    def test_the_ui_ux_checker_reaches_the_box_and_its_path_in_the_brief_follows(self):
        # HQ #225: Feel runs on the box, so the plugin's ui-ux checker goes in the shared folder
        plugin = HERE.parent.parent.parent
        self.brief.write_text("Run python %s/ui-ux/check.py --app desk.\n" % plugin, encoding="utf-8")
        self.start()
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        share = self.home / "share"
        self.assertTrue((share / "plugin" / "ui-ux" / "check.py").is_file())
        self.assertFalse((share / "plugin" / "ui-ux" / "tests").exists())
        argv = (self.world / "job-argv.txt").read_text().split("\0")
        brief = Path(argv[argv.index("--job-file") + 1]).read_text()
        self.assertIn("Run python %s/plugin/ui-ux/check.py --app desk." % self.share_there, brief)

    def test_an_issue_number_reaches_job_py(self):
        # HQ #225: the box reads the ticket and its comments itself
        self.start("--issue", "225")
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        argv = (self.world / "job-argv.txt").read_text().split("\0")
        self.assertEqual(argv[argv.index("--issue") + 1], "225")

    def test_a_bad_package_name_or_plan_is_refused_before_job_py_starts(self):
        for extra, said in ((("--package", "libnss3;reboot"), "not a plain package name"),
                            (("--package=-y",), "not a plain package name"),
                            (("--plan", "vc2 4c"), "not a Vultr plan name")):
            with self.assertRaises(SystemExit) as e:
                self.start(*extra)
            self.assertIn(said, str(e.exception))
            self.assertIn("Nothing was rented", str(e.exception))
        self.assertFalse((self.world / "job-argv.txt").exists())
        self.assertFalse((self.home / "pid").exists())

    def test_one_box_per_ticket_at_a_time(self):
        self.start()
        with self.assertRaises(SystemExit) as e:
            self.start()
        self.assertIn("still running", str(e.exception))

    def test_a_refused_pick_rents_nothing(self):
        with self.assertRaises(SystemExit) as e:
            self.start("--model-reason", "", "--effort", "max")
        self.assertIn("Dom's word", str(e.exception))
        self.assertFalse((self.world / "job-argv.txt").exists())

    def test_no_box_profile_rents_nothing(self):
        (self.hq / "machines" / "box.md").unlink()
        with self.assertRaises(SystemExit) as e:
            self.start()
        self.assertIn("machines/box.md", str(e.exception).replace(os.sep, "/"))
        self.assertFalse((self.world / "job-argv.txt").exists())

    def test_a_missing_key_or_tool_rents_nothing_and_says_which(self):
        os.environ.pop("GITHUB_TOKEN_BOX")
        with self.assertRaises(SystemExit) as e:
            self.start()
        self.assertIn("GITHUB_TOKEN_BOX", str(e.exception))
        self.assertFalse((self.world / "job-argv.txt").exists())

    def test_a_worktree_or_launcher_is_refused_for_a_box(self):
        for extra in (("--worktree", "wt"), ("--launcher", "claude-me")):
            with self.assertRaises(SystemExit) as e:
                self.start(*extra)
            self.assertIn("box", str(e.exception))
        with self.assertRaises(SystemExit):
            self.cli("start", "--machine", "box", "--run", self.run_dir, "--id", "t-1", "--brief", self.brief,
                     "--model", "opus", "--effort", "high")  # no --repo, no --commit

    # ------------------------------------------------------------ status while it runs, and after

    def test_status_reads_the_builder_s_state_and_report_on_the_box_while_it_runs(self):
        self.start()
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        there = Path(self.share_there)
        (there / "reports").mkdir(parents=True)
        (there / "handovers").mkdir()
        (there / "reports" / "t-1.md").write_text("Ticket: t-1\nState: done\n")
        (there / "handovers" / "t-1-1.md").write_text("left\n")
        (there / "handovers" / "t-1-2-1.md").write_text("another ticket's\n")
        (there / "reports" / "t-1-b.md").write_text("another ticket's\n")
        os.symlink(self.root / "home", there / "handovers" / "t-1-2.md")
        st = self.status()
        self.assertIn("alive=yes", st)
        self.assertIn("box=up 192.0.2.10", st)
        self.assertIn("agent=", st)
        self.assertIn("| box-job: agent starting as the user agent", st)
        self.assertIn("copied reports/t-1.md", st)
        self.assertIn("copied handovers/t-1-1.md", st)
        self.assertEqual((self.run_dir / "reports" / "t-1.md").read_text(), "Ticket: t-1\nState: done\n")
        for other in ("handovers/t-1-2-1.md", "reports/t-1-b.md", "handovers/t-1-2.md"):
            self.assertFalse((self.run_dir / other).exists(), other)
        self.assertEqual(self.ssh_calls, ["192.0.2.10"])
        self.assertNotIn("copied", self.status())  # nothing new, nothing copied

    def test_status_names_the_pull_request_in_a_log_with_windows_line_ends(self):
        # job.py on Windows writes its log with CRLF, and status reads it as bytes (HQ #222's real run)
        self.start()
        (self.world / "hold").unlink()
        self.wait_ended()
        log = self.home / "logs" / "t-1-1.log"
        log.write_bytes(log.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        st = self.status()
        self.assertIn("\npr=https://github.example/acme/scratch/pull/7\n", st)

    def test_after_the_box_is_gone_status_takes_the_report_that_came_back_and_names_the_pull_request(self):
        self.start()
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        (self.world / "report-back").write_text("Ticket: t-1\nState: done\n")
        (self.world / "hold").unlink()
        st = self.wait_ended()
        self.assertIn("box=none", st)
        self.assertIn("pr=https://github.example/acme/scratch/pull/7", st)
        self.assertIn("copied reports/t-1.md", st)
        self.assertEqual((self.run_dir / "reports" / "t-1.md").read_text(), "Ticket: t-1\nState: done\n")
        calls = len(self.ssh_calls)
        self.assertIn("box=none", self.status())
        self.assertEqual(len(self.ssh_calls), calls)  # with the box gone, status does not try to reach it

    def test_a_box_not_confirmed_gone_is_loud_in_status(self):
        self.start()
        (self.world / "not-gone").write_text("")
        (self.world / "hold").unlink()
        st = self.wait_ended()
        self.assertIn("box=NOT CONFIRMED GONE", st)

    def test_a_restart_gets_a_fresh_share_so_an_old_report_cannot_end_the_wait(self):
        self.start()
        (self.world / "report-back").write_text("old\n")
        (self.world / "hold").unlink()
        self.wait_ended()
        (self.run_dir / "reports" / "t-1.md").unlink()  # the coordinator moves the old report to reports/old first
        os.remove(self.world / "report-back")
        (self.world / "hold").write_text("")
        self.assertRegex(self.start(), r"/logs/t-1-2\.log, branch ")
        self.assertFalse((self.home / "share" / "reports" / "t-1.md").exists())
        self.assertNotIn("copied reports", self.status())

    def test_status_of_a_ticket_never_started_on_a_box_is_refused(self):
        with self.assertRaises(SystemExit) as e:
            self.status()
        self.assertIn("no builder for t-1", str(e.exception))

    def test_the_way_in_is_ssh_with_the_job_s_own_key_and_host_key_only(self):
        way = self.root / "way"
        way.mkdir()
        for name, text in (("host", "192.0.2.10\n"), ("user", "box\n"), ("key", "K\n"), ("known_hosts", "x\n")):
            (way / name).write_text(text)
        fake = self.root / "bin" / "ssh"
        fake.write_text('#!/bin/bash\nprintf "%s\\n" "$@" > "$FAKE_WORLD/ssh-argv.txt"\nexec bash -s\n')
        fake.chmod(0o755)
        remote.box_ssh = type(self).real_box_ssh
        self.assertEqual(remote.box_ssh(way, "echo hi\n"), "hi\n")
        argv = (self.world / "ssh-argv.txt").read_text().splitlines()
        for want in ("-F", "/dev/null", "StrictHostKeyChecking=yes", "UserKnownHostsFile=%s" % (way / "known_hosts"),
                     "GlobalKnownHostsFile=/dev/null", "ForwardAgent=no", "box@192.0.2.10", "bash -s"):
            self.assertIn(want, argv)
        self.assertEqual(argv[argv.index("-i") + 1], str(way / "key"))

    # ------------------------------------------------------------ stop

    def test_stop_ends_the_job_so_the_box_is_deleted(self):
        self.start()
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        pid = int((self.home / "pid").read_text())
        said = self.cli("stop", "--machine", "box", "--run", self.run_dir, "--id", "t-1", "--wait", "10")
        self.assertIn("stopped", said)
        self.assertFalse(remote.job_alive(pid))
        self.assertIn("nothing running", self.cli("stop", "--machine", "box", "--run", self.run_dir, "--id", "t-1"))

    def test_stop_is_only_for_a_box(self):
        with self.assertRaises(SystemExit) as e:
            self.cli("stop", "--machine", "studio", "--run", self.run_dir, "--id", "t-1")
        self.assertIn("box", str(e.exception))

    # ------------------------------------------------------------ the Tower

    def test_a_ticket_marked_for_a_box_shows_where_its_builder_runs_on_the_tower(self):
        state = self.root / "run-state.json"
        state.write_text((HERE / "states" / "quiet.json").read_text(encoding="utf-8"), encoding="utf-8")
        out = self.root / "page.html"
        with contextlib.redirect_stdout(io.StringIO()):
            run.main(["ticket", "--state", str(state), "--id", "a-1", "--state-value", "building", "--owner",
                      "builder-3", "--machine", "box", "--out", str(out)])
        self.assertEqual(json.loads(state.read_text())["tickets"][0]["machine"], "box")
        html = out.read_text(encoding="utf-8")
        self.assertIn('<span class="who">builder-3 on box</span>', html)
        self.assertIn(">builder-3 · box</text>", html)

    # ------------------------------------------------------------ fix round 1

    def use_job(self, text):
        fake = self.root / "fake" / "job2.py"
        fake.write_text(text, encoding="utf-8")
        real = remote.BOX_JOB
        remote.BOX_JOB = fake
        self.addCleanup(setattr, remote, "BOX_JOB", real)

    def as_windows(self, start=42):
        """The Windows path, with fakes: no signal may be sent, and a PID is alive only with its saved start time."""
        sent = []
        for name, value in (("WINDOWS", True), ("win_process_start",
                                                 lambda pid: start if self.posix_alive(pid) else None)):
            real = getattr(remote, name)
            setattr(remote, name, value)
            self.addCleanup(setattr, remote, name, real)
        real_kill = remote.os.kill
        remote.os.kill = lambda pid, sig: sent.append((pid, sig)) if sig else real_kill(pid, sig)
        self.addCleanup(setattr, remote.os, "kill", real_kill)
        return sent

    @staticmethod
    def posix_alive(pid):
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        stat = Path("/proc/%d/stat" % pid)
        return not (stat.exists() and stat.read_text().rsplit(")", 1)[1].split()[0] == "Z")

    def set_start(self, start):
        meta = json.loads((self.home / "job.json").read_text())
        meta["start"] = start
        (self.home / "job.json").write_text(json.dumps(meta))

    def stop(self, *extra):
        return self.cli("stop", "--machine", "box", "--run", self.run_dir, "--id", "t-1", *extra)

    def test_on_windows_stop_reaches_job_py_by_its_stop_file_alone_with_no_signal(self):
        # job.py there has a console of its own: no Ctrl+Break from here reaches it, so a signal must not be needed
        self.use_job(STOPPABLE_JOB)
        self.start()
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        self.set_start(42)
        sent = self.as_windows(42)
        said = self.stop("--wait", "10")
        self.assertIn("stopped", said)
        self.assertEqual(sent, [])
        self.assertIn("job: stop file seen; the box is deleted", (self.home / "logs" / "t-1-1.log").read_text())
        self.assertIn("box=none", said)

    def test_on_windows_a_pid_is_job_py_only_with_its_saved_start_time(self):
        self.as_windows(start=42)
        me = os.getpid()
        self.assertTrue(remote.job_alive(me, 42))
        self.assertFalse(remote.job_alive(me, 41))  # the PID was reused by another program
        self.assertFalse(remote.job_alive(me, None))  # no proof, so not alive: start rents, stop signals nothing

    def test_on_windows_a_reused_pid_neither_blocks_start_nor_is_waited_on_by_stop(self):
        self.start()
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        self.set_start(41)
        sent = self.as_windows(start=42)  # this PID now runs with another start time: not our job.py
        st = self.status()
        self.assertIn("alive=no", st)
        self.assertIn("nothing running", self.stop("--wait", "1"))
        self.assertEqual(sent, [])

    def test_on_windows_job_py_gets_a_console_of_its_own_with_no_window(self):
        seen = {}

        class Popen:
            def __init__(self, argv, **kw):
                seen.update(kw)
                self.pid = 4321
        for name, value in (("CREATE_NEW_PROCESS_GROUP", 0x200), ("CREATE_NO_WINDOW", 0x8000000),
                            ("DETACHED_PROCESS", 0x8)):
            if not hasattr(subprocess, name):
                setattr(subprocess, name, value)
                self.addCleanup(delattr, subprocess, name)
        real = subprocess.Popen
        subprocess.Popen = Popen
        self.addCleanup(setattr, subprocess, "Popen", real)
        self.as_windows()
        self.assertEqual(remote.spawn_job(["job.py"], self.root / "x.log", self.root), 4321)
        self.assertEqual(seen["creationflags"], subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW)
        self.assertFalse(seen["creationflags"] & subprocess.DETACHED_PROCESS)

    def test_stop_with_job_py_gone_deletes_the_box_it_left_by_its_label_and_removes_the_way_in(self):
        deleted = []
        real = remote.delete_box
        remote.delete_box = lambda label, say: deleted.append(label) or say("deleted %s" % label) or True
        self.addCleanup(setattr, remote, "delete_box", real)
        self.start()
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        pid = int((self.home / "pid").read_text())
        os.kill(pid, 9)  # killed: job.py deletes nothing, and its way in stays
        deadline = time.time() + 10
        while remote.job_alive(pid) and time.time() < deadline:
            time.sleep(0.05)
        self.assertIn("box=maybe left", self.status())
        self.assertEqual(self.ssh_calls, [])  # a dead job's way in is not used
        said = self.stop()
        self.assertIn("nothing running", said)
        self.assertEqual(deleted, ["box-20261208t153012z-a1b2c3d4e5f6"])
        self.assertIn("the box it left behind is deleted", said)
        self.assertFalse((self.home / "way").exists())
        self.assertIn("box=none", self.status())

    def test_a_left_box_not_confirmed_gone_keeps_its_label_for_the_next_stop(self):
        answers = [False, True]
        real = remote.delete_box

        def fake_delete(label, say):
            ok = answers.pop(0)
            if not ok:
                say("BOX NOT CONFIRMED GONE: %s. the account could not be listed (made up)." % label)
            return ok
        remote.delete_box = fake_delete
        self.addCleanup(setattr, remote, "delete_box", real)
        self.start()
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        pid = int((self.home / "pid").read_text())
        os.kill(pid, 9)
        deadline = time.time() + 10
        while remote.job_alive(pid) and time.time() < deadline:
            time.sleep(0.05)
        self.assertIn("NOT CONFIRMED GONE", self.stop())
        self.assertTrue((self.home / "way" / "label").exists())
        self.assertFalse((self.home / "way" / "host").exists() or (self.home / "way" / "key").exists())
        self.assertIn("box=NOT CONFIRMED GONE", self.status())
        self.assertIn("the box it left behind is deleted", self.stop())
        self.assertFalse((self.home / "way").exists())

    def test_the_real_delete_finds_the_box_by_its_label_and_confirms_it_is_gone(self):
        sys.path.insert(0, str(remote.BOX_DIR / "tests"))
        from test_box import FakeAccount, LABEL  # noqa: E402
        account = FakeAccount([{"id": "srv-9", "label": LABEL, "tags": ["box"], "status": "active"},
                               {"id": "live-1", "label": "bot-server", "tags": [], "status": "active"}])
        box = remote._box_module()
        real = box.Vultr.__init__
        box.Vultr.__init__ = lambda self, runner=None, exe="vultr-cli", timeout=90: real(self, account, exe, timeout)
        self.addCleanup(setattr, box.Vultr, "__init__", real)
        said = []
        self.assertTrue(remote.delete_box(LABEL, said.append))
        self.assertEqual(account.deleted, ["srv-9"])
        self.assertIn("live-1", account.servers)
        account.list_fails = True
        said.clear()
        self.assertFalse(remote.delete_box(LABEL, said.append))
        self.assertTrue(any("BOX NOT CONFIRMED GONE" in s for s in said))

    def test_agent_states_are_told_apart(self):
        start, stop_ = "box-job: agent starting as the user agent\n", "box-job: agent stopped (exit 0)\n"
        self.assertEqual(remote.agent_state("box: renting\n", "box: renting\n", True), "not-started")
        self.assertEqual(remote.agent_state(start, start, True), "working")
        self.assertEqual(remote.agent_state(start, start + stop_, True), "pushing")
        self.assertEqual(remote.agent_state(start, start + stop_, False), "done")
        self.assertEqual(remote.agent_state("box: renting\n", "box: failed\n", False), "not-started")
        # an agent's own lines come indented, so it cannot pass for job.py
        self.assertEqual(remote.agent_state(start, start + "    box-job: agent stopped (exit 0)\n", True), "working")

    def test_status_says_working_while_the_agent_works_and_done_after(self):
        self.start()
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        self.assertIn("agent=working", self.status())
        (self.world / "hold").unlink()
        self.assertIn("agent=done", self.wait_ended().rsplit("alive=", 1)[1])

    def test_status_reads_only_the_last_handovers_and_caps_what_it_copies(self):
        self.start()
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        there = Path(self.share_there)
        (there / "reports").mkdir(parents=True)
        (there / "handovers").mkdir()
        (there / "reports" / "t-1.md").write_text("R" * 100)
        for n in range(1, 26):
            (there / "handovers" / ("t-1-%d.md" % n)).write_text("h%d\n" % n)
        st = self.status()
        self.assertIn("only the last 20 were read", st)
        copied = sorted(p.name for p in (self.run_dir / "handovers").iterdir())
        self.assertEqual(len(copied), 20)
        self.assertIn("t-1-25.md", copied)
        self.assertNotIn("t-1-5.md", copied)
        for name, value in (("FILES_MAX", 150),):
            real = getattr(remote, name)
            setattr(remote, name, value)
            self.addCleanup(setattr, remote, name, real)
        (self.run_dir / "reports" / "t-1.md").unlink()
        for p in (self.run_dir / "handovers").iterdir():
            p.unlink()
        st = self.status()
        self.assertIn("copied reports/t-1.md", st)
        self.assertIn("would take this status past 150 bytes", st)

    def test_status_reads_only_the_start_and_end_of_a_long_log(self):
        for name, value in (("LOG_HEAD", 4096), ("LOG_TAIL", 4096), ("LINE_MAX", 50)):
            real = getattr(remote, name)
            setattr(remote, name, value)
            self.addCleanup(setattr, remote, name, real)
        self.start()
        (self.world / "hold").unlink()
        self.wait_ended()
        log = self.home / "logs" / "t-1-1.log"
        text = log.read_text()
        lines = text.splitlines()
        cut = lines.index("job: pull request: https://github.example/acme/scratch/pull/7")
        body = "\n".join(lines[:cut]) + "\n" + ("    agent says " + "x" * 300 + "\n") * 2000 + "\n".join(lines[cut:]) + "\n"
        log.write_text(body)
        st = self.status()
        self.assertIn("pr=https://github.example/acme/scratch/pull/7", st)
        self.assertIn("agent=done", st)
        self.assertTrue(all(len(ln) <= 52 for ln in st.splitlines() if ln.startswith("| ")))
        self.assertLess(len(st), 20000)

    def test_the_no_push_rule_is_in_the_box_brief_and_not_in_every_run_s_build_rules(self):
        self.start()
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        argv = (self.world / "job-argv.txt").read_text().split("\0")
        brief = Path(argv[argv.index("--job-file") + 1]).read_text()
        self.assertIn("On a box, do not push", brief)
        self.assertNotIn("Machine: box", (HERE.parent / "BUILD-RULES-template.md").read_text(encoding="utf-8"))

    # ------------------------------------------------------------ fix round 2

    def fake_delete(self, *answers):
        """delete_box played: each call takes the next answer (True: gone); the labels asked for are kept."""
        answers, asked = list(answers), []
        real = remote.delete_box

        def delete(label, say):
            asked.append(label)
            ok = answers.pop(0)
            if not ok:
                say("BOX NOT CONFIRMED GONE: %s. the account could not be listed (made up)." % label)
            return ok
        remote.delete_box = delete
        self.addCleanup(setattr, remote, "delete_box", real)
        return asked

    def kill_job(self):
        """job.py killed: it deletes nothing, writes no done marker, and its way in stays."""
        pid = int((self.home / "pid").read_text())
        os.kill(pid, 9)
        deadline = time.time() + 10
        while remote.job_alive(pid) and time.time() < deadline:
            time.sleep(0.05)
        return pid

    def started(self):
        self.start()
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")

    def test_status_reaches_box_none_once_a_later_stop_confirms_the_left_box_gone(self):
        self.fake_delete(False, True)
        self.started()
        self.kill_job()
        self.assertIn("NOT CONFIRMED GONE", self.stop())
        self.assertIn("box=NOT CONFIRMED GONE", self.status())
        self.assertIn("the box it left behind is deleted", self.stop())
        log = (self.home / "logs" / "t-1-1.log").read_text()
        self.assertRegex(log, r"\nbox: BOX CONFIRMED GONE: box-20261208t153012z-a1b2c3d4e5f6, the box job.py left\n")
        st = self.status()
        self.assertIn("box=none", st)
        self.assertNotIn("NOT CONFIRMED", st.split("--- log")[0])

    def test_a_doubtful_not_alive_never_deletes_a_live_box(self):
        asked = self.fake_delete(True)
        self.started()
        real = remote.job_alive
        remote.job_alive = lambda pid, start=None: None  # the check failed (ps gone, /proc unreadable): not known
        self.addCleanup(setattr, remote, "job_alive", real)
        self.assertIn("alive=unknown", self.status())
        said = self.stop("--wait", "0.5")
        self.assertIn("cannot be told whether job.py", said)
        self.assertEqual(asked, [])
        for name in ("label", "host", "key", "known_hosts", "user"):
            self.assertTrue((self.home / "way" / name).exists(), name)  # the live job's way in is left alone
        with self.assertRaises(SystemExit) as e:
            self.start()
        self.assertIn("cannot be told", str(e.exception))
        # job.py's own done marker is the proof: then the box it left is deleted by its label
        (self.home / "way" / "ended").write_text("ended\n")
        self.assertIn("the box it left behind is deleted", self.stop())
        self.assertEqual(asked, ["box-20261208t153012z-a1b2c3d4e5f6"])

    def test_on_windows_no_start_time_is_unknown_never_dead(self):
        asked = self.fake_delete(True)
        self.started()
        self.set_start(None)
        sent = self.as_windows(start=42)
        st = self.status()
        self.assertIn("alive=unknown", st)
        self.assertIn("box=unknown", st)
        with self.assertRaises(SystemExit) as e:
            self.start()  # no second job.py on the same ticket while the first may run
        self.assertIn("cannot be told", str(e.exception))
        said = self.stop("--wait", "0.5")
        self.assertIn("no box was deleted", said)
        self.assertEqual((asked, sent), ([], []))
        self.assertTrue((self.home / "way" / "host").exists() and (self.home / "way" / "key").exists())
        self.assertTrue((self.home / "way" / "stop").exists())  # asked by the stop file alone

    def test_on_windows_a_failed_look_at_the_pid_is_unknown(self):
        self.as_windows(start=42)

        def refused(pid):
            raise OSError("access denied (made up)")
        remote.win_process_start = refused
        self.assertIsNone(remote.job_alive(os.getpid(), 42))

    def test_start_writes_job_json_whole_before_the_pid_and_drops_the_old_pid_first(self):
        self.started()
        (self.world / "hold").unlink()
        self.wait_ended()
        (self.world / "hold").write_text("")
        seen, order = {}, []
        real_spawn, real_write = remote.spawn_job, remote.write_now

        def spawn(argv, log, cwd):
            seen["pid"], seen["job.json"] = (self.home / "pid").exists(), (self.home / "job.json").exists()
            return real_spawn(argv, log, cwd)

        def write(path, text):
            order.append(path.name)
            real_write(path, text)
        remote.spawn_job, remote.write_now = spawn, write
        self.addCleanup(setattr, remote, "spawn_job", real_spawn)
        self.addCleanup(setattr, remote, "write_now", real_write)
        self.start()
        self.assertEqual(seen, {"pid": False, "job.json": False})  # no old PID to read as this start's
        self.assertEqual(order, ["job.json", "pid"])

    def test_between_spawn_and_the_pid_stop_clears_nothing(self):
        # the way in of a job.py being started, with no PID written yet: stop must not remove it from under it
        way = self.home / "way"
        way.mkdir(parents=True)
        (way / "stop").write_text("")
        said = self.stop()
        self.assertIn("nothing running", said)
        self.assertTrue((way / "stop").exists())

    def test_on_windows_a_pid_with_no_start_written_yet_is_starting_not_dead(self):
        self.started()
        (self.home / "job.json").unlink()  # as in the moment before job.json is written
        self.as_windows(start=42)
        self.assertEqual(remote.job_state(self.home)[1], "unknown")
        self.assertIn("cannot be told", self.stop("--wait", "0.3"))
        self.assertTrue((self.home / "way" / "host").exists())

    def test_a_restart_deletes_the_box_the_last_job_left_before_it_clears_the_way_in(self):
        asked = self.fake_delete(True)
        self.started()
        old = self.kill_job()
        said = self.start()
        self.assertEqual(asked, ["box-20261208t153012z-a1b2c3d4e5f6"])
        self.assertIn("the box it left behind is deleted", said)
        self.assertNotEqual(int((self.home / "pid").read_text()), old)

    def test_a_restart_is_refused_while_the_box_the_last_job_left_is_not_confirmed_gone(self):
        asked = self.fake_delete(False)
        self.started()
        old = self.kill_job()
        with self.assertRaises(SystemExit) as e:
            self.start()
        self.assertIn("not deleted", str(e.exception))
        self.assertIn("Nothing was rented", str(e.exception))
        self.assertEqual(len(asked), 1)
        self.assertTrue((self.home / "way" / "label").exists())  # kept for the next stop
        self.assertEqual(int((self.home / "pid").read_text()), old)

    def test_the_agent_s_state_does_not_hang_on_a_window_of_the_log(self):
        for name, value in (("LOG_HEAD", 16), ("LOG_TAIL", 4096)):
            real = getattr(remote, name)
            setattr(remote, name, value)
            self.addCleanup(setattr, remote, name, real)
        self.started()
        log = self.home / "logs" / "t-1-1.log"
        with open(log, "a") as f:
            f.write(("    agent says " + "x" * 300 + "\n") * 200)
            f.write("    box-job: agent stopped (exit 0)\n")  # the agent's own line: indented, so not job.py's
            f.write(("    agent says " + "y" * 300 + "\n") * 200)
        self.assertIn("agent=working", self.status())
        with open(log, "a") as f:
            f.write("box-job: agent stopped (exit 0)\n")
            f.write(("    git says " + "z" * 300 + "\n") * 200)
        self.assertIn("agent=pushing", self.status())

    def test_the_scan_of_the_log_reads_on_and_joins_a_line_cut_between_two_looks(self):
        home = self.root / "scan"
        home.mkdir()
        log = home / "x.log"
        log.write_bytes(b"start-builder: x\nbox-job: agent st")
        self.assertFalse(remote.scan_log(home, log)["started"])
        with open(log, "ab") as f:
            f.write(b"arting as the user agent\r\n" + b"    " + b"q" * 5000 + b"\n")
        self.assertTrue(remote.scan_log(home, log)["started"])
        with open(log, "ab") as f:
            f.write(b"box: BOX NOT CONFIRMED GONE: b\n")
        self.assertEqual(remote.scan_log(home, log)["box"], "not gone")
        with open(log, "ab") as f:
            f.write(b"box: BOX CONFIRMED GONE: b, the box job.py left\n")
        self.assertEqual(remote.scan_log(home, log)["box"], "gone")
        log.write_bytes(b"short\n")  # a log cut or replaced is read again from its start
        st = remote.scan_log(home, log)
        self.assertEqual((st["started"], st["box"]), (False, ""))

    def test_status_reads_the_last_handovers_by_their_number(self):
        self.started()
        there = Path(self.share_there)
        (there / "handovers").mkdir(parents=True)
        (there / "handovers" / "t-1-0001.md").write_text("first\n")
        for n in range(2, 22):
            (there / "handovers" / ("t-1-%d.md" % n)).write_text("h%d\n" % n)
        self.status()
        copied = sorted(p.name for p in (self.run_dir / "handovers").iterdir())
        self.assertEqual(len(copied), 20)
        self.assertNotIn("t-1-0001.md", copied)  # number 1, the oldest, for all its long name
        self.assertIn("t-1-2.md", copied)

if __name__ == "__main__":
    unittest.main()
