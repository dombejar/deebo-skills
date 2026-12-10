"""What /coordinate needs to put a builder on a box (HQ #216), in box.py and job.py: files that go to the box with
the command, a way to reach the box while it lives, a shared folder the builder reads and writes, and the builder's
model and effort. Fake Vultr, fake box and fake GitHub, from test_box.py and test_job.py. No test rents a box.
"""
from __future__ import annotations

import base64
import io
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import box  # noqa: E402
import job  # noqa: E402
from test_box import FakeAccount, world  # noqa: E402,F401  (world is a fixture)
from test_job import jw, git, REPO  # noqa: E402,F401  (jw is a fixture)


# ---------------------------------------------------------------- box.py: files with the command, and the way in

def test_files_go_to_the_box_with_the_command_and_the_command_finds_them(world):
    blob = os.urandom(5000)
    (world.home / "expected").write_bytes(blob)
    res, out, err = world('cmp "$BOX_FILES" "$HOME/expected" && echo same; stat -c %a "$BOX_FILES"', FakeAccount(),
                          files=blob)
    assert res.code == 0, err
    assert out.split() == ["same", "600"]


def test_without_files_the_command_sees_no_files_variable(world):
    res, out, err = world('echo "[${BOX_FILES-unset}]"', FakeAccount())
    assert res.code == 0 and out.strip() == "[unset]"


def test_the_way_in_is_there_while_the_box_lives_and_gone_when_it_is_deleted(world, tmp_path):
    way = tmp_path / "way-in"
    res, out, err = world("echo up", FakeAccount(), expose=way)
    assert res.code == 0 and res.gone, err
    # while the command ran, FakeSsh saw nothing of it (it sits outside the run's temp folder); now it is all gone
    assert not any(way.iterdir())


def test_the_way_in_holds_the_address_key_and_host_key_while_the_command_runs(world, tmp_path):
    way = tmp_path / "way-in"
    seen = {}

    class Peek(box.Ssh):
        def run(self, data, timeout, on_line, on_err):
            for p in way.iterdir():
                seen[p.name] = (p.read_text(), p.stat().st_mode & 0o777)
            seen["dir"] = ("", way.stat().st_mode & 0o777)
            return 0

        def probe(self, timeout=30):
            return True, ""

    res = box.run_box("true", vultr=box.Vultr(runner=FakeAccount()), ssh_class=Peek,
                      make_keys=__import__("test_box").fake_keys, expose=way, out=io.StringIO(), err=io.StringIO(),
                      **__import__("test_box").FAST)
    assert res.code == 0 and res.gone
    assert seen["host"][0].strip() == "192.0.2.10" and seen["user"][0].strip() == "box"
    assert seen["key"] == ("FAKE CLIENT KEY\n", 0o600)
    assert seen["known_hosts"][0] == "192.0.2.10 ssh-ed25519 AAAAFAKEHOSTKEY\n"
    assert seen["label"][0].strip() == res.label
    assert seen["dir"][1] == 0o700
    assert list(way.iterdir()) == []


def test_the_way_in_is_removed_when_the_command_fails_or_times_out(world, tmp_path):
    way = tmp_path / "way-in"
    res, out, err = world("sleep 5", FakeAccount(), expose=way, cmd_timeout=0.5)
    assert res.code == box.TIMED_OUT and res.gone
    assert list(way.iterdir()) == []


# ---------------------------------------------------------------- job.py: the shared folder, the model and the effort

FAKE_BUILDER = r'''#!/bin/bash
# A fake builder on the fake box: it reads the rules in the shared folder, writes a report and a handover there, and
# tries to change and to point at what it must not.
printf '%s\0' "$@" > "$FAKE_LOGS/claude-args.txt"
S=@@SHARE@@
cp "$S/BUILD-RULES.md" "$FAKE_LOGS/rules-seen.txt"
printf 'Ticket: t-1\nState: done\n' > "$S/reports/t-1.md"
printf 'left\n' > "$S/handovers/t-1-1.md"
echo changed >> "$S/BUILD-RULES.md" 2>/dev/null
ln -s "$HOME/claude-env.txt" "$S/reports/link.md"
mkfifo "$S/reports/pipe.md"
printf 'x' > "$S/reports/odd name.md"
env > "$HOME/claude-env.txt"
printf 'apple\n' > fruit.txt; git add fruit.txt; git commit -q -m "Add made-up fruit"
printf 'Finished: yes\nDone.\n' > "$HOME/job-report.md"
exit 0
'''


@pytest.fixture
def share(tmp_path):
    d = tmp_path / "share-here"
    (d / "reports").mkdir(parents=True)
    (d / "handovers").mkdir()
    (d / "BUILD-RULES.md").write_text("Run folder: `/tmp/box-share`\n")
    (d / "scripts").mkdir()
    (d / "scripts" / "run.py").write_text("print('made up')\n")
    return d


def builder_world(jw, monkeypatch, share_path):
    """The fake sudo resets the environment, as the real one does, so the fake builder holds the path itself."""
    (jw.tmp / "fake-bin" / "claude").write_text(FAKE_BUILDER.replace("@@SHARE@@", shlex.quote(str(share_path))))


def test_the_shared_folder_reaches_the_agent_and_its_new_files_come_back(jw, monkeypatch, share, tmp_path):
    there = tmp_path / "on-the-box" / "box-share"
    builder_world(jw, monkeypatch, there)
    res, out, err, account = jw(share=share, share_path=str(there))
    assert res.code == job.OK, out + err
    assert (jw.logs / "rules-seen.txt").read_text() == "Run folder: `/tmp/box-share`\n"
    # what the agent wrote came back into the folder here; what was sent did not come back, and was not changed
    assert (share / "reports" / "t-1.md").read_text() == "Ticket: t-1\nState: done\n"
    assert (share / "handovers" / "t-1-1.md").read_text() == "left\n"
    assert sorted(res.shared) == ["handovers/t-1-1.md", "reports/t-1.md"]
    assert (share / "BUILD-RULES.md").read_text() == "Run folder: `/tmp/box-share`\n"
    # a link, a pipe and an odd name never come back, and the job does not hang on the pipe
    for name in ("link.md", "pipe.md", "odd name.md"):
        assert not (share / "reports" / name).exists(), name
    assert "3 thing(s) the agent left in the shared folder are not plain files with plain names, so they did not " \
           "come back" in res.notes
    assert "job: came back in the shared folder: handovers/t-1-1.md, reports/t-1.md" in out
    assert "share-file" not in out  # the files' base64 went to the folder, not the screen
    assert res.box.gone and account.ours() == []


def test_the_folders_of_the_share_are_open_to_the_agent_and_the_files_sent_are_read_only(jw, monkeypatch, share,
                                                                                        tmp_path):
    there = tmp_path / "on-the-box" / "box-share"
    builder_world(jw, monkeypatch, there)
    res, out, err, account = jw(share=share, share_path=str(there))
    assert res.code == job.OK, out + err
    assert there.stat().st_mode & 0o7777 == 0o1777
    assert (there / "reports").stat().st_mode & 0o7777 == 0o1777
    assert (there / "BUILD-RULES.md").stat().st_mode & 0o777 == 0o644


def test_a_shared_folder_too_big_is_refused_before_a_box_is_rented(jw, share, tmp_path):
    (share / "noise.bin").write_bytes(os.urandom(job.SHARE_MAX_BYTES + 1000))
    account = FakeAccount()
    with pytest.raises(job.JobRefused) as e:
        jw(share=share, account=account)
    assert "shared folder" in str(e.value)
    assert account.calls == []


def test_a_box_that_already_has_the_shared_folder_stops_before_the_agent_runs(jw, monkeypatch, share, tmp_path):
    there = tmp_path / "on-the-box" / "box-share"
    there.mkdir(parents=True)
    builder_world(jw, monkeypatch, there)
    res, out, err, account = jw(share=share, share_path=str(there))
    assert res.pr_url is None and "shared folder" in res.why
    assert not (jw.logs / "claude-args.txt").exists()
    assert res.box.gone


def test_the_model_and_effort_reach_claude_on_the_box(jw):
    res, out, err, account = jw(model="opus", effort="high")
    assert res.code == job.OK, out + err
    args = (jw.logs / "claude-args.txt").read_text().split("\0")
    assert args[args.index("--model") + 1] == "opus" and args[args.index("--effort") + 1] == "high"


def test_without_a_pick_claude_gets_the_named_model_and_effort(jw):
    # HQ #238: never Claude Code's default of the day; box.MODEL and box.EFFORT are named (opus medium on 2026-12-10)
    res, out, err, account = jw()
    assert res.code == job.OK, out + err
    args = (jw.logs / "claude-args.txt").read_text().split("\0")
    assert args[args.index("--model") + 1] == box.MODEL == "opus"
    assert args[args.index("--effort") + 1] == box.EFFORT == "medium"


def test_the_first_log_line_names_the_model_and_effort(jw):
    res, out, err, account = jw(model="sonnet", effort="low")
    assert res.code == job.OK, out + err
    assert out.splitlines()[0] == "job: model=sonnet effort=low"
    assert "box-job: agent starting as the user agent, for up to 20 s, model sonnet, effort low" in out


@pytest.mark.parametrize("kw", [{"model": "opus; rm"}, {"effort": "--x"}, {"branch": "box/../x"}])
def test_an_odd_model_effort_or_branch_is_refused_before_a_box_is_rented(jw, kw):
    account = FakeAccount()
    with pytest.raises(job.JobRefused):
        jw(account=account, **kw)
    assert account.calls == []


def test_a_branch_given_is_the_branch_pushed(jw):
    res, out, err, account = jw(branch="box/t-1-made-up")
    assert res.code == job.OK, out + err
    assert jw.gh.pulls[0]["head"] == "box/t-1-made-up"


def test_job_py_passes_the_share_the_way_in_the_branch_and_the_pick(monkeypatch, tmp_path):
    for n in ("VULTR_API_KEY",) + job.SECRETS:
        monkeypatch.setenv(n, "x")
    monkeypatch.setattr(job.box.shutil, "which", lambda t: "/bin/" + t)
    seen = {}
    monkeypatch.setattr(job, "run_job", lambda *a, **kw: seen.update(kw) or (_ for _ in ()).throw(job.JobRefused("x")))
    assert job.main(["--repo", REPO, "--commit", "main", "--job", "x", "--share", str(tmp_path), "--expose",
                     str(tmp_path / "way"), "--branch", "box/t-1-x", "--model", "opus", "--effort", "high"]) == 2
    assert seen["share"] == tmp_path and seen["branch"] == "box/t-1-x"
    assert seen["model"] == "opus" and seen["effort"] == "high"
    assert seen["box_opts"]["expose"] == tmp_path / "way"


def test_job_py_names_the_model_and_effort_when_none_is_given(monkeypatch, tmp_path):
    for n in ("VULTR_API_KEY",) + job.SECRETS:
        monkeypatch.setenv(n, "x")
    monkeypatch.setattr(job.box.shutil, "which", lambda t: "/bin/" + t)
    seen = {}
    monkeypatch.setattr(job, "run_job", lambda *a, **kw: seen.update(kw) or (_ for _ in ()).throw(job.JobRefused("x")))
    assert job.main(["--repo", REPO, "--commit", "main", "--job", "x"]) == 2
    assert (seen["model"], seen["effort"]) == (box.MODEL, box.EFFORT) == ("opus", "medium")


# ---------------------------------------------------------------- fix round 1: a stop with no signal, the key's bytes, names

def test_a_stop_file_stops_the_run_and_deletes_the_box(world, tmp_path):
    # the stop a job started with no console gets (Windows): no signal, only a file that appears mid-run
    stop = tmp_path / "way-in" / "stop"
    stop.parent.mkdir()
    account = FakeAccount()
    res, out, err = world(f"echo started; touch {shlex.quote(str(stop))}; exec sleep 30", account, stop_file=stop)
    assert res.code == box.INTERRUPTED, err
    assert res.seconds < 10
    assert res.gone and account.ours() == []
    assert "a stop was asked for (stop file)" in err


def test_a_stop_file_there_before_the_run_rents_nothing(world, tmp_path):
    stop = tmp_path / "stop"
    stop.write_text("stop\n")
    account = FakeAccount()
    res, out, err = world("echo never", account, stop_file=stop)
    assert res.code == box.INTERRUPTED
    assert account.made == 0 and "nothing to delete" in err


def test_without_a_stop_file_the_run_is_as_before(world, tmp_path):
    res, out, err = world("echo hi", FakeAccount(), stop_file=tmp_path / "never-made")
    assert res.code == 0 and out.strip() == "hi" and res.gone


def test_the_wait_on_ssh_is_a_second_at_a_time_so_a_stop_is_seen_between(monkeypatch):
    # On Windows a stop's handler runs only between Python's steps; one long wait would hold it off until ssh ended.
    asked = []

    class Slow:
        def __init__(self):
            self.left = 3

        def wait(self, timeout=None):
            asked.append(timeout)
            self.left -= 1
            if self.left:
                raise subprocess.TimeoutExpired("ssh", timeout)
            return 7

    assert box._wait(Slow(), 3600) == 7
    assert asked and all(t <= 1.0 for t in asked)

    class Never:
        def wait(self, timeout=None):
            raise subprocess.TimeoutExpired("ssh", timeout)

    with pytest.raises(subprocess.TimeoutExpired):
        box._wait(Never(), 0.05)


def test_the_way_in_key_is_written_as_bytes_so_its_line_ends_never_change(world, tmp_path):
    way = tmp_path / "way-in"
    key_bytes = b"-----BEGIN FAKE KEY-----\nAAAA\r\nBBBB\n-----END FAKE KEY-----\n"  # a \r stays a \r: no text mode
    seen = {}

    def keys(work):
        k = __import__("test_box").fake_keys(work)
        k.client_key.write_bytes(key_bytes)
        return k

    class Peek(box.Ssh):
        def run(self, data, timeout, on_line, on_err):
            seen.update({p.name: p.read_bytes() for p in way.iterdir()})
            return 0

        def probe(self, timeout=30):
            return True, ""

    res = box.run_box("true", vultr=box.Vultr(runner=FakeAccount()), ssh_class=Peek, make_keys=keys, expose=way,
                      out=io.StringIO(), err=io.StringIO(), **__import__("test_box").FAST)
    assert res.code == 0 and res.gone
    assert seen["key"] == key_bytes
    for name in ("host", "user", "label"):
        assert seen[name].endswith(b"\n") and b"\r" not in seen[name]


def test_job_py_s_stop_file_is_stop_in_the_way_in_folder_unless_named(monkeypatch, tmp_path):
    for n in ("VULTR_API_KEY",) + job.SECRETS:
        monkeypatch.setenv(n, "x")
    monkeypatch.setattr(job.box.shutil, "which", lambda t: "/bin/" + t)
    seen = {}
    monkeypatch.setattr(job, "run_job", lambda *a, **kw: seen.update(kw) or (_ for _ in ()).throw(job.JobRefused("x")))
    base = ["--repo", REPO, "--commit", "main", "--job", "x"]
    job.main(base + ["--expose", str(tmp_path / "way")])
    assert seen["box_opts"]["stop_file"] == tmp_path / "way" / "stop"
    job.main(base + ["--expose", str(tmp_path / "way"), "--stop-file", str(tmp_path / "halt")])
    assert seen["box_opts"]["stop_file"] == tmp_path / "halt"
    job.main(base)
    assert seen["box_opts"]["stop_file"] is None


@pytest.mark.parametrize("rel", ["CON", "con.md", "reports/NUL.txt", "handovers/aux", "COM1.md", "lpt9", "reports/x.",
                                 "x./y.md", "reports/prn.tar.gz", "COM0"])
def test_a_windows_device_name_or_a_trailing_dot_is_never_saved(tmp_path, rel):
    data = base64.b64encode(b"made up").decode()
    saved, notes = job.save_share([(rel, data)], tmp_path)
    assert saved == [] and notes
    assert list(tmp_path.rglob("*")) == []


@pytest.mark.parametrize("rel", ["reports/t-1.md", "console.md", "reports/com10.md", "nul_list.md", "a.b/c.md"])
def test_names_near_a_device_name_are_still_saved(tmp_path, rel):
    data = base64.b64encode(b"made up").decode()
    saved, notes = job.save_share([(rel, data)], tmp_path)
    assert saved == [rel] and notes == []
    assert (tmp_path / rel).read_bytes() == b"made up"


# ---------------------------------------------------------------- fix round 2: the net, the stop file, the done marker

def test_a_stop_that_lands_as_the_watch_ends_never_skips_the_delete(world, tmp_path, monkeypatch):
    # before Python 3.10 the stop file's Ctrl+C could come as a bare KeyboardInterrupt; one at watch.end() must not
    # skip clearing the way in or deleting the box
    def late_stop(self):
        self.done.set()
        raise KeyboardInterrupt
    monkeypatch.setattr(box._StopWatch, "end", late_stop)
    way = tmp_path / "way-in"
    account = FakeAccount()
    res, out, err = world("echo hi", account, expose=way, stop_file=way / "stop")
    assert res.gone and account.ours() == [], err
    assert not (way / "host").exists() and not (way / "label").exists()
    assert "deleting the box anyway" in err


def test_the_stop_file_goes_with_the_way_in(world, tmp_path):
    way = tmp_path / "way-in"
    stop = way / "stop"
    account = FakeAccount()
    res, out, err = world(f"echo started; touch {shlex.quote(str(stop))}; exec sleep 30", account, expose=way,
                          stop_file=stop)
    assert res.code == box.INTERRUPTED and res.gone, err
    assert not stop.exists()  # spent: a stale one would stop the next run in this folder before it rents


def test_job_py_writes_its_done_marker_in_the_way_in_as_its_last_step(monkeypatch, tmp_path):
    for n in ("VULTR_API_KEY",) + job.SECRETS:
        monkeypatch.setenv(n, "x")
    monkeypatch.setattr(job.box.shutil, "which", lambda t: "/bin/" + t)
    way = tmp_path / "way"
    seen = {}

    def fake_run_job(*a, **kw):
        seen["marker during the run"] = (way / job.ENDED).exists()
        raise job.JobRefused("x")
    monkeypatch.setattr(job, "run_job", fake_run_job)
    assert job.main(["--repo", REPO, "--commit", "main", "--job", "x", "--expose", str(way)]) == job.NOTHING_RENTED
    assert seen == {"marker during the run": False}
    assert (way / job.ENDED).read_text() == "ended\n"


def test_job_py_writes_its_done_marker_even_when_it_fails(monkeypatch, tmp_path):
    for n in ("VULTR_API_KEY",) + job.SECRETS:
        monkeypatch.setenv(n, "x")
    monkeypatch.setattr(job.box.shutil, "which", lambda t: "/bin/" + t)
    monkeypatch.setattr(job, "run_job", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("made up")))
    way = tmp_path / "way"
    with pytest.raises(RuntimeError):
        job.main(["--repo", REPO, "--commit", "main", "--job", "x", "--expose", str(way)])
    assert (way / job.ENDED).exists()


def test_the_done_marker_has_the_name_remote_py_reads():
    sys.path.insert(0, str(HERE.parents[1] / "coordinate"))
    import remote  # noqa: E402
    assert remote.ENDED == job.ENDED


def test_an_old_python_is_refused_before_anything_is_rented(monkeypatch, tmp_path, capsys):
    for n in ("VULTR_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN") + job.SECRETS:
        monkeypatch.setenv(n, "x")
    monkeypatch.setattr(box.shutil, "which", lambda t: "/bin/" + t)
    monkeypatch.setattr(job, "run_job", lambda *a, **kw: pytest.fail("rented on an old Python"))
    monkeypatch.setattr(box, "run_box", lambda *a, **kw: pytest.fail("rented on an old Python"))
    monkeypatch.setattr(box.sys, "version_info", (3, 9, 18))
    assert job.main(["--repo", REPO, "--commit", "main", "--job", "x"]) == job.NOTHING_RENTED
    assert box.main(["run", "--cmd", "true"]) == 2
    err = capsys.readouterr().err
    assert err.count("needs Python 3.10 or newer") == 2
