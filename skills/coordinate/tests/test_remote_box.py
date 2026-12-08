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
             "--timeout"):
    ap.add_argument(name)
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
        self.assertRegex(said, r"^t-1 on box: PID \d+, log .*/logs/t-1-1\.log, branch box/t-1-\d{8}t\d{6}z-[0-9a-f]{6}$")
        self.wait_for("agent starting", self.home / "logs" / "t-1-1.log")
        argv = (self.world / "job-argv.txt").read_text().split("\0")
        opt = lambda name: argv[argv.index(name) + 1]  # noqa: E731
        self.assertEqual((opt("--repo"), opt("--commit"), opt("--base")), ("acme/scratch", "run-branch", "run-branch"))
        self.assertEqual((opt("--model"), opt("--effort")), ("opus", "high"))
        self.assertEqual(opt("--timeout"), "10800")
        self.assertEqual(opt("--branch"), said.rsplit("branch ", 1)[1].strip())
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

if __name__ == "__main__":
    unittest.main()
