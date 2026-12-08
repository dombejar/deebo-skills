"""box.py (HQ #212) against a fake Vultr account and a fake box. No test rents a real box or calls Vultr.

The fake account plays vultr-cli behind Vultr.runner, the one door to Vultr. The fake box is a local bash: FakeSsh
keeps box.py's real ssh command line, then runs the same remote script on this machine with a fake `id` that says
the user is not root, and a HOME that stands for the box's own disk.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import signal
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import box  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("bash") or not shutil.which("base64"), reason="needs bash")

NOW = datetime(2026, 12, 8, 15, 30, 12, tzinfo=timezone.utc)
TOKEN = "a1b2c3d4e5f6"
LABEL = "box-20261208t153012z-a1b2c3d4e5f6"
IP = "192.0.2.10"  # a documentation address
FAST = dict(poll=0.01, up_timeout=2, cmd_timeout=10, gone_timeout=0.5)


class FakeAccount:
    """A Vultr account behind vultr-cli. Lists two servers a page, so paging is used."""

    def __init__(self, servers=(), *, active_after=2, never_active=False, deletes=True, list_fails=False,
                 refuse_ip=False, create_fails_after_making=False):
        self.servers = {s["id"]: dict(s) for s in servers}
        self.calls: list[list[str]] = []
        self.deleted: list[str] = []
        self.active_after, self.never_active, self.deletes = active_after, never_active, deletes
        self.list_fails, self.refuse_ip, self.create_fails = list_fails, refuse_ip, create_fails_after_making
        self.gets = 0
        self.made = 0

    def __call__(self, argv, timeout):
        self.calls.append(list(argv))
        assert argv[0] == "vultr-cli" and argv[1] == "instance" and argv[-2:] == ["-o", "json"]
        if self.refuse_ip:
            return 1, "", 'Error: error creating instance : {"error":"Unauthorized IP address: 203.0.113.5","status":401}'
        verb, args = argv[2], argv[3:-2]
        if verb == "create":
            opts = dict(zip(args[0::2], args[1::2]))
            self.made += 1
            iid = f"made-{self.made}"
            self.servers[iid] = {"id": iid, "label": opts["--label"], "tags": opts["--tags"].split(","),
                                 "status": "pending", "main_ip": "0.0.0.0", "userdata": opts["--userdata"],
                                 "plan": opts["--plan"], "region": opts["--region"], "os_id": int(opts["--os"])}
            if self.create_fails:
                return 1, "", "Error: error creating instance : gateway timeout"
            return 0, json.dumps({"instance": self.servers[iid]}), ""
        if verb == "get":
            s = self.servers.get(args[0])
            if not s:
                return 1, "", 'Error: error getting instance : {"error":"Invalid instance-id.","status":404}'
            self.gets += 1
            if not self.never_active and self.gets >= self.active_after:
                s.update(status="active", main_ip=IP)
            return 0, json.dumps({"instance": s}), ""
        if verb == "list":
            if self.list_fails:
                return 1, "", "Error: error getting instance list : 503"
            opts = dict(zip(args[0::2], args[1::2]))
            start = int(opts.get("--cursor") or 0)
            ids = sorted(self.servers)
            page = [self.servers[i] for i in ids[start:start + 2]]
            nxt = str(start + 2) if start + 2 < len(ids) else ""
            return 0, json.dumps({"instances": page, "meta": {"total": len(ids), "links": {"next": nxt, "prev": ""}}}), ""
        if verb == "delete":
            if args[0] not in self.servers:
                return 1, "", 'Error: error deleting instance : {"error":"Invalid instance-id.","status":404}'
            self.deleted.append(args[0])
            if self.deletes:
                del self.servers[args[0]]
            return 0, json.dumps({"message": "Instance has been deleted"}), ""
        raise AssertionError(f"unexpected call {argv}")

    def ours(self):
        return [s for s in self.servers.values() if s["label"] == LABEL]


def fake_keys(work: Path) -> box.Keys:
    ck = work / "client_ed25519"
    ck.write_text("FAKE CLIENT KEY\n", encoding="utf-8")
    return box.Keys(host_private="FAKE HOST KEY LINE ONE\nFAKE HOST KEY LINE TWO\n",
                    host_public="ssh-ed25519 AAAAFAKEHOSTKEY box", client_key=ck,
                    client_public="ssh-ed25519 AAAAFAKECLIENTKEY box")


class FakeSsh(box.Ssh):
    """The real ssh command line is recorded; the remote script then runs in a local bash."""
    argvs: list[list[str]] = []
    probe_ok = True
    as_root = False
    seen_files: dict[str, str] = {}
    interrupt = False

    def __init__(self, *a, home: Path, bin_dir: Path, **kw):
        super().__init__(*a, **kw)
        self.home, self.bin_dir = home, bin_dir

    def spawn(self, argv):
        type(self).argvs.append(list(argv))
        if type(self).interrupt and argv[-1] == box.REMOTE:
            raise KeyboardInterrupt
        remote = argv[-1] if type(self).probe_ok or argv[-1] != "true" else "exit 255"
        env = dict(os.environ, HOME=str(self.home), PATH=f"{self.bin_dir}{os.pathsep}{os.environ['PATH']}",
                   FAKE_UID="0" if type(self).as_root else "1000")
        import subprocess
        return subprocess.Popen(["bash", "-c", remote], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, env=env, cwd=str(self.home))

    def run(self, data, timeout, on_line, on_err):
        try:
            return super().run(data, timeout, on_line, on_err)
        finally:
            # Every file in this run's temp folder, while it still exists.
            for p in self.known_hosts.parent.rglob("*"):
                if p.is_file():
                    type(self).seen_files[str(p)] = p.read_text(encoding="utf-8", errors="replace")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A fake box home, a fake `id`, and this run's temp folders kept under tmp_path."""
    home = tmp_path / "the-box-disk"
    home.mkdir()
    bin_dir = tmp_path / "fake-bin"
    bin_dir.mkdir()
    fake_id = bin_dir / "id"
    fake_id.write_text('#!/bin/bash\nif [ "$1" = "-u" ]; then echo "$FAKE_UID"; else echo "uid=$FAKE_UID"; fi\n')
    fake_id.chmod(0o755)
    here = tmp_path / "starting-machine"
    (here / "tmp").mkdir(parents=True)
    monkeypatch.setattr(tempfile, "tempdir", str(here / "tmp"))
    monkeypatch.chdir(here)
    FakeSsh.argvs, FakeSsh.seen_files = [], {}
    FakeSsh.probe_ok, FakeSsh.as_root, FakeSsh.interrupt = True, False, False

    def go(command, account, **kw):
        out, err = io.StringIO(), io.StringIO()
        opts = dict(FAST)
        opts.update(kw)
        res = box.run_box(command, vultr=box.Vultr(runner=account),
                          ssh_class=lambda *a: FakeSsh(*a, home=home, bin_dir=bin_dir),
                          make_keys=fake_keys, out=out, err=err, now=NOW, token=TOKEN, **opts)
        return res, out.getvalue(), err.getvalue()
    go.home, go.here = home, here
    return go


def others():
    """Servers this run did not make: a live server, other boxes, and near-miss labels."""
    return [
        {"id": "live-1", "label": "bot-server", "tags": [], "status": "active", "main_ip": "198.51.100.1"},
        {"id": "live-2", "label": "box", "tags": ["box"], "status": "active", "main_ip": "198.51.100.2"},
        {"id": "box-other", "label": "box-20261208t150000z-ffffffffffff",
         "tags": ["box", "box-made-20261208t150000z"], "status": "active", "main_ip": "198.51.100.3"},
        {"id": "near-1", "label": LABEL + "-copy", "tags": ["box", "box-made-20261208t153012z"],
         "status": "active", "main_ip": "198.51.100.4"},
        {"id": "near-2", "label": "x" + LABEL, "tags": [], "status": "active", "main_ip": "198.51.100.5"},
    ]


def assert_gone(account, res):
    assert res.gone is True
    assert account.ours() == []
    assert res.box_id is None or res.box_id not in account.servers


# ---------------------------------------------------------------- the loop

def test_one_command_rents_runs_as_non_root_returns_output_and_deletes(world):
    account = FakeAccount()
    res, out, err = world('echo "hello from $(id -u) in $PWD"', account)
    assert res.code == 0, err
    assert out == f"hello from 1000 in {world.home}\n" == res.output
    assert_gone(account, res)
    assert account.deleted == ["made-1"]
    # the box was asked for with the settled size and place, and the mark
    create = next(c for c in account.calls if c[2] == "create")
    assert create[create.index("--plan") + 1] == "vc2-2c-4gb"
    assert create[create.index("--region") + 1] == "lax"
    assert create[create.index("--os") + 1] == "2284"
    assert create[create.index("--label") + 1] == LABEL
    assert create[create.index("--tags") + 1] == "box,box-made-20261208t153012z"
    # the command ran over ssh as the non-root user, with the host key checked against the one this run made
    run_argv = FakeSsh.argvs[-1]
    assert run_argv[-2] == f"box@{IP}" and run_argv[-1] == box.REMOTE
    assert "StrictHostKeyChecking=yes" in run_argv and "GlobalKnownHostsFile=/dev/null" in run_argv
    kh = next(a for a in run_argv if a.startswith("UserKnownHostsFile="))
    assert FakeSsh.seen_files[kh.split("=", 1)[1]] == f"{IP} ssh-ed25519 AAAAFAKEHOSTKEY\n"
    # the user data puts that host key on the box and makes the non-root user
    ud = next(c for c in account.calls if c[2] == "create")
    ud = ud[ud.index("--userdata") + 1]
    assert ud.startswith("#cloud-config\n")
    assert "    FAKE HOST KEY LINE ONE\n    FAKE HOST KEY LINE TWO\n" in ud
    assert "  - name: box\n" in ud and "      - ssh-ed25519 AAAAFAKECLIENTKEY box\n" in ud
    assert "disable_root: true" in ud and "ssh_pwauth: false" in ud
    assert "confirmed with Vultr" in err
    assert not list(Path(tempfile.tempdir).iterdir()), "this run's temp folder is removed"
    assert not (world.here / "nul").exists()


def test_the_command_failing_still_deletes_the_box(world):
    account = FakeAccount()
    res, out, err = world("echo before; exit 7", account)
    assert res.code == 7 and out == "before\n"
    assert_gone(account, res)


def test_a_box_that_never_comes_up_times_out_and_is_deleted(world):
    account = FakeAccount(never_active=True)
    res, out, err = world("echo never", account, up_timeout=0.2)
    assert res.code == box.TIMED_OUT and "not up in time" in res.error
    assert_gone(account, res)
    assert account.deleted == ["made-1"]


def test_ssh_that_never_answers_times_out_and_the_box_is_deleted(world):
    FakeSsh.probe_ok = False
    account = FakeAccount()
    res, out, err = world("echo never", account, up_timeout=0.3)
    assert res.code == box.TIMED_OUT and "ssh did not answer" in res.error
    assert not any(a[-1] == box.REMOTE for a in FakeSsh.argvs), "the command never ran"
    assert_gone(account, res)


def test_a_command_past_its_time_is_stopped_and_the_box_is_deleted(world):
    account = FakeAccount()
    res, out, err = world("echo started; sleep 30", account, cmd_timeout=0.5)
    assert res.code == box.TIMED_OUT and "ran past" in res.error
    assert out == "started\n"
    assert res.seconds < 10
    assert_gone(account, res)


def test_ctrl_c_during_the_run_deletes_the_box(world):
    FakeSsh.interrupt = True
    account = FakeAccount()
    res, out, err = world("echo never", account)
    assert res.code == box.INTERRUPTED
    assert_gone(account, res)


@pytest.mark.skipif(os.name == "nt", reason="needs POSIX signals")
def test_a_kill_signal_during_the_run_deletes_the_box(world):
    # The command signals this test process itself, as `kill` from another terminal would.
    account = FakeAccount()
    old = signal.getsignal(signal.SIGTERM)
    res, out, err = world('echo started; kill -TERM $PPID; sleep 30', account)
    assert res.code == box.INTERRUPTED, err
    assert res.seconds < 10
    assert_gone(account, res)
    assert signal.getsignal(signal.SIGTERM) == old, "the signal handler is put back"


def test_a_create_that_errors_after_making_the_box_is_cleaned_up_by_label(world):
    account = FakeAccount(create_fails_after_making=True)
    res, out, err = world("echo never", account)
    assert res.code == 1 and res.box_id is None and "gateway timeout" in res.error
    assert account.deleted == ["made-1"]
    assert_gone(account, res)


# ---------------------------------------------------------------- cleanup matches only this run's box

@pytest.mark.parametrize("case", ["ok", "fails", "never_up", "label_only"])
def test_cleanup_leaves_every_other_server_alone(world, case):
    kw = {"fails": {}, "ok": {}, "never_up": {"never_active": True}, "label_only": {"create_fails_after_making": True}}[case]
    account = FakeAccount(servers=others(), **kw)
    before = {s["id"]: dict(s) for s in others()}
    res, out, err = world("exit 3" if case == "fails" else "true", account, up_timeout=0.2)
    assert account.deleted == ["made-1"]
    assert_gone(account, res)
    assert {i: account.servers[i] for i in before} == before
    assert set(account.servers) == set(before)


def test_not_confirmed_gone_is_loud(world):
    account = FakeAccount(deletes=False)
    res, out, err = world("true", account)
    assert res.gone is False
    assert "BOX NOT CONFIRMED GONE" in err and "vultr-cli instance delete made-1" in err
    assert account.deleted.count("made-1") >= 2, "it tried again before giving up"


def test_an_account_that_cannot_be_listed_is_not_called_gone(world):
    account = FakeAccount()
    real = account.__call__

    def runner(argv, timeout):
        if argv[2] == "list" and any(c[2] == "delete" for c in account.calls):
            account.calls.append(list(argv))
            return 1, "", "Error: error getting instance list : 503"
        return real(argv, timeout)
    res, out, err = world("true", runner)
    assert res.gone is False
    assert "BOX NOT CONFIRMED GONE" in err and "could not be listed" in err


def test_main_exits_90_when_the_box_is_not_confirmed_gone(monkeypatch):
    monkeypatch.setattr(box.shutil, "which", lambda t: "/usr/bin/" + t)
    monkeypatch.setenv("VULTR_API_KEY", "fake-key-not-real")
    monkeypatch.setattr(box, "run_box", lambda *a, **k: box.Result(code=0, output="", gone=False, label=LABEL, box_id="x"))
    assert box.main(["run", "--cmd", "true"]) == box.GONE_NOT_CONFIRMED
    monkeypatch.setattr(box, "run_box", lambda *a, **k: box.Result(code=5, output="", gone=True, label=LABEL, box_id="x"))
    assert box.main(["run", "--cmd", "true"]) == 5


# ---------------------------------------------------------------- secrets

def test_a_secret_reaches_the_box_and_nowhere_on_the_starting_machine(world, capsys):
    value = "fake-secret-212-" + "q7w8e9r0t1y2"
    account = FakeAccount()
    res, out, err = world(
        'echo "token is $MY_TOKEN"; printf %s "$MY_TOKEN" | sha256sum; echo "$MY_TOKEN" > "$HOME/on-the-box.txt"',
        account, secrets={"MY_TOKEN": value})
    assert res.code == 0, err
    # it arrived whole: the box printed its hash
    assert hashlib.sha256(value.encode()).hexdigest() in out
    assert "token is [secret MY_TOKEN]" in out
    # not on any command line: every vultr-cli call and every ssh call
    for argv in account.calls + FakeSsh.argvs:
        assert all(value not in a for a in argv)
    # not in the output, the messages, or what this process printed
    printed = capsys.readouterr()
    for text in (out, err, res.output, res.error, "\n".join(res.log), printed.out, printed.err):
        assert value not in text
    # not in any file of this run's temp folder while it ran, nor anywhere under the starting machine's folders
    assert FakeSsh.seen_files, "the temp folder was read while it existed"
    assert all(value not in text for text in FakeSsh.seen_files.values())
    for p in world.here.rglob("*"):
        if p.is_file():
            assert value not in p.read_text(encoding="utf-8", errors="replace"), p
    # the only copy is on the box's own disk
    assert (world.home / "on-the-box.txt").read_text().strip() == value


def test_a_secret_on_the_ssh_error_stream_is_hidden_too(world):
    account = FakeAccount()
    res, out, err = world('echo "$K" >&2', account, secrets={"K": "fake-secret-on-stderr-77"})
    assert "fake-secret-on-stderr-77" not in out + err
    assert "[secret K]" in out  # the box merges its error stream into the output


def test_the_payload_holds_secrets_only_as_ssh_input():
    data = box.payload("echo hi", {"A_KEY": "v1"}).decode()
    assert data.splitlines() == ["S A_KEY djE=", "C ZWNobyBoaQ==", "END"]
    assert "v1" not in box.REMOTE


@pytest.mark.parametrize("name", ["PATH", "LD_PRELOAD", "lower", "1X", "BASH_ENV", "A B"])
def test_a_secret_name_that_would_change_the_shell_is_refused_before_renting(name):
    account = FakeAccount()
    with pytest.raises(box.BoxError):
        box.run_box("true", secrets={name: "v"}, vultr=box.Vultr(runner=account))
    assert account.calls == []


def test_main_refuses_to_rent_without_the_keys(monkeypatch, capsys):
    monkeypatch.setattr(box.shutil, "which", lambda t: "/usr/bin/" + t)
    monkeypatch.delenv("VULTR_API_KEY", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    monkeypatch.setattr(box, "run_box", lambda *a, **k: pytest.fail("rented without keys"))
    assert box.main(["agent", "--prompt", "hi"]) == 2
    said = capsys.readouterr().err
    assert "VULTR_API_KEY" in said and "CLAUDE_CODE_OAUTH_TOKEN" in said and "Nothing was rented" in said


def test_the_agent_mode_passes_its_token_as_a_secret(monkeypatch):
    seen = {}
    monkeypatch.setattr(box.shutil, "which", lambda t: "/usr/bin/" + t)
    monkeypatch.setenv("VULTR_API_KEY", "fake-key-not-real")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "fake-oauth-not-real")

    def fake_run(command, **kw):
        seen.update(kw, command=command)
        return box.Result(code=0, output="", gone=True, label=LABEL, box_id="x")
    monkeypatch.setattr(box, "run_box", fake_run)
    assert box.main(["agent", "--prompt", "say 'hi'"]) == 0
    assert seen["secrets"] == {"CLAUDE_CODE_OAUTH_TOKEN": "fake-oauth-not-real"}
    assert "fake-oauth-not-real" not in seen["command"]
    assert "claude -p 'say '\"'\"'hi'\"'\"'' --allowedTools Bash" in seen["command"]
    assert "https://claude.ai/install.sh" in seen["command"]


def test_the_box_refuses_to_run_the_command_as_root(world):
    FakeSsh.as_root = True
    account = FakeAccount()
    res, out, err = world("echo ran", account)
    assert res.code == box.ROOT_REFUSED and "ran" not in out
    assert "refusing to run the command as root" in err
    assert_gone(account, res)


# ---------------------------------------------------------------- the mark and the Vultr door

def test_the_mark_says_box_and_when_it_was_made():
    label, tags = box.mark(NOW, TOKEN)
    assert (label, tags) == (LABEL, ["box", "box-made-20261208t153012z"])
    assert box.made_at({"label": label, "tags": tags}) == NOW
    for s in others():
        if s["id"] != "box-other":
            assert box.made_at(s) is None, s
    assert box.made_at(others()[2]) == datetime(2026, 12, 8, 15, 0, 0, tzinfo=timezone.utc)
    assert box.made_at({"label": LABEL, "tags": ["box"]}) is None
    assert box.made_at({"label": LABEL, "tags": ["box", "box-made-20261208t150000z"]}) is None
    assert box.made_at({"label": "bot-server", "tags": tags}) is None


def test_list_reads_every_page():
    account = FakeAccount(servers=others())
    assert sorted(s["id"] for s in box.Vultr(runner=account).list()) == sorted(s["id"] for s in others())
    assert sum(1 for c in account.calls if c[2] == "list") == 3


def test_an_unauthorized_ip_is_said_plainly(world):
    account = FakeAccount(refuse_ip=True)
    res, out, err = world("true", account)
    assert res.code == 1 and "refuses this machine's IP address" in res.error
    assert res.gone is True and "nothing to delete" in err
    assert [c[2] for c in account.calls] == ["create"]
