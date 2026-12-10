"""box.py (HQ #212) against a fake Vultr account and a fake box. No test rents a real box or calls Vultr.

The fake account plays vultr-cli behind Vultr.runner, the one door to Vultr. The fake box is a local bash: FakeSsh
keeps box.py's real ssh command line, then runs the same remote script on this machine with a fake `id` that says
the user is not root, and a HOME that stands for the box's own disk.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import shutil
import signal
import subprocess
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
FAST = dict(poll=0.01, up_timeout=2, cmd_timeout=10, gone_timeout=0.5, unseen_wait=0.01)


class FakeAccount:
    """A Vultr account behind vultr-cli. Lists two servers a page, so paging is used."""

    def __init__(self, servers=(), *, active_after=2, never_active=False, deletes=True, list_fails=False,
                 refuse_ip=False, create_fails_after_making=False, create_times_out=False, create_no_id=False,
                 hidden_for=0):
        self.servers = {s["id"]: dict(s) for s in servers}
        self.calls: list[list[str]] = []
        self.deleted: list[str] = []
        self.active_after, self.never_active, self.deletes = active_after, never_active, deletes
        self.list_fails, self.refuse_ip, self.create_fails = list_fails, refuse_ip, create_fails_after_making
        self.create_times_out, self.create_no_id = create_times_out, create_no_id
        self.hidden_for = hidden_for  # the made server is missing from this many lists after create, as if late
        self.lists_since_create = 0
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
            if self.create_times_out:
                raise subprocess.TimeoutExpired(argv, timeout)
            if self.create_no_id:
                return 0, json.dumps({"instance": {k: v for k, v in self.servers[iid].items() if k != "id"}}), ""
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
            if not opts.get("--cursor"):
                self.lists_since_create += 1 if self.made else 0
            hide = self.lists_since_create <= self.hidden_for
            ids = sorted(i for i in self.servers if not (hide and i.startswith("made-")))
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
        # first boot's word on the system packages (HQ #222) lives on the fake box's disk
        remote = remote.replace(box.PACKAGES_STATUS, str(self.home / "box-packages")).replace(
            box.PACKAGES_LOG, str(self.home / "box-packages.log"))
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

    def go(command, account, err_stream=None, **kw):
        out, err = io.StringIO(), err_stream or io.StringIO()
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
    # every ssh call, probe and run, ignores the caller's ssh config and forwards nothing (no agent)
    for argv in FakeSsh.argvs:
        assert argv[1:3] == ["-F", "/dev/null"], argv
        assert "ForwardAgent=no" in argv and "ForwardX11=no" in argv and "ClearAllForwardings=yes" in argv
    assert "StrictHostKeyChecking=yes" in run_argv and "GlobalKnownHostsFile=/dev/null" in run_argv
    kh = next(a for a in run_argv if a.startswith("UserKnownHostsFile="))
    assert FakeSsh.seen_files[kh.split("=", 1)[1]] == f"{IP} ssh-ed25519 AAAAFAKEHOSTKEY\n"
    # the user data puts that host key on the box and makes the non-root user
    ud = next(c for c in account.calls if c[2] == "create")
    ud = ud[ud.index("--userdata") + 1]
    # plain text: vultr-cli 3.4.0 base64-encodes --userdata itself, so box.py must not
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
    assert ("claude -p 'say '\"'\"'hi'\"'\"'' --allowedTools Bash --model opus --effort medium"
            in seen["command"])
    assert "https://claude.ai/install.sh" in seen["command"]


def _agent_world(monkeypatch):
    seen = {}
    monkeypatch.setattr(box.shutil, "which", lambda t: "/usr/bin/" + t)
    monkeypatch.setenv("VULTR_API_KEY", "fake-key-not-real")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "fake-oauth-not-real")

    def fake_run(command, **kw):
        seen.update(kw, command=command)
        return box.Result(code=0, output="", gone=True, label=LABEL, box_id="x")
    monkeypatch.setattr(box, "run_box", fake_run)
    return seen


def test_the_agent_mode_names_its_model_and_effort_on_its_first_log_line(monkeypatch, capsys):
    # HQ #238: the agent mode never runs at Claude Code's default of the day
    seen = _agent_world(monkeypatch)
    assert box.main(["agent", "--prompt", "hi"]) == 0
    assert capsys.readouterr().err.splitlines()[0] == "box: agent model=opus effort=medium"
    assert seen["command"].rstrip().endswith("--model opus --effort medium")
    assert box.main(["agent", "--prompt", "hi", "--model", "sonnet", "--effort", "low"]) == 0
    assert capsys.readouterr().err.splitlines()[0] == "box: agent model=sonnet effort=low"
    assert seen["command"].rstrip().endswith("--model sonnet --effort low")


@pytest.mark.parametrize("pick", [["--model", "opus; rm -rf /"], ["--effort=--x"], ["--model", ""]])
def test_the_agent_mode_refuses_an_odd_model_or_effort_before_renting(monkeypatch, capsys, pick):
    seen = _agent_world(monkeypatch)
    assert box.main(["agent", "--prompt", "hi", *pick]) == 2
    assert "command" not in seen and "Nothing was rented" in capsys.readouterr().err


def test_the_box_refuses_to_run_the_command_as_root(world):
    FakeSsh.as_root = True
    account = FakeAccount()
    res, out, err = world("echo ran", account)
    assert res.code == box.ROOT_REFUSED and "ran" not in out
    assert "refusing to run the command as root" in err
    assert_gone(account, res)


# ---------------------------------------------------------------- the mark and the Vultr door

def test_a_box_without_an_agent_program_has_one_user_and_no_sudo_rule(tmp_path):
    ud = box.cloud_config(fake_keys(tmp_path))
    assert "agent" not in ud and "sudoers" not in ud and "write_files" not in ud


def test_the_agent_user_can_be_run_only_through_one_program_owned_by_root(tmp_path):
    runner = "#!/bin/bash\necho 'made-up runner'\n"
    ud = box.cloud_config(fake_keys(tmp_path), agent_runner=runner)
    yaml = pytest.importorskip("yaml")
    conf = yaml.safe_load(ud)
    users = {u["name"]: u for u in conf["users"]}
    assert set(users) == {"box", "agent"}
    assert users["agent"]["lock_passwd"] is True and "ssh_authorized_keys" not in users["agent"]
    assert not any("sudo" in u for u in users.values())  # neither user gets cloud-init's own sudo rights
    files = {f["path"]: f for f in conf["write_files"]}
    prog = files[box.AGENT_RUNNER]
    assert prog["owner"] == "root:root" and prog["permissions"] == "0755" and prog["encoding"] == "b64"
    assert base64.b64decode(prog["content"]).decode() == runner
    rule = files["/etc/sudoers.d/box-agent"]
    assert rule["owner"] == "root:root" and rule["permissions"] == "0440"
    assert rule["content"].splitlines() == ["Defaults:box env_reset",
                                            f"box ALL=(agent) NOPASSWD: {box.AGENT_RUNNER}"]
    if shutil.which("visudo"):  # the rule is one sudo itself accepts
        f = tmp_path / "box-agent.sudoers"
        f.write_text(rule["content"])
        check = subprocess.run(["visudo", "-c", "-f", str(f)], capture_output=True, text=True)
        assert check.returncode == 0, check.stdout + check.stderr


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


# ---------------------------------------------------------------- fix round 1: nothing stops the delete

def _slow_after_create(account, exc):
    """A runner whose list and delete calls fail with exc once the box is made, as a stuck Vultr API would."""
    def runner(argv, timeout):
        if account.made and argv[2] in ("list", "delete"):
            account.calls.append(list(argv))
            raise exc(argv, timeout) if exc is subprocess.TimeoutExpired else exc("socket closed")
        return account(argv, timeout)
    return runner


@pytest.mark.parametrize("exc", [subprocess.TimeoutExpired, RuntimeError])
def test_a_vultr_call_that_hangs_or_breaks_in_cleanup_still_ends_in_the_banner(world, exc):
    account = FakeAccount()
    res, out, err = world("true", _slow_after_create(account, exc))
    assert res.code == 0 and res.gone is False
    assert "BOX NOT CONFIRMED GONE" in err and "vultr-cli instance delete made-1" in err
    assert not list(Path(tempfile.tempdir).iterdir()), "this run's temp folder, with its keys, is removed"


def test_main_exits_90_when_every_vultr_call_in_cleanup_times_out(world, monkeypatch, capsys):
    account = FakeAccount(create_times_out=True)
    monkeypatch.setattr(box, "_run_cli", _slow_after_create(account, subprocess.TimeoutExpired))
    monkeypatch.setattr(box.shutil, "which", lambda t: "/usr/bin/" + t)
    monkeypatch.setenv("VULTR_API_KEY", "fake-key-not-real")
    real = box.run_box
    fast = dict(FAST, make_keys=fake_keys, now=NOW, token=TOKEN)
    monkeypatch.setattr(box, "run_box", lambda c, **k: real(c, **{**k, **fast}))
    assert box.main(["run", "--cmd", "true"]) == box.GONE_NOT_CONFIRMED
    said = capsys.readouterr().err
    assert "timed out: vultr-cli instance create took over 90 s" in said
    assert "BOX NOT CONFIRMED GONE" in said and "find the server labelled " + LABEL in said
    assert not list(Path(tempfile.tempdir).iterdir())


def test_one_slow_get_does_not_end_the_wait_for_the_box(world):
    account = FakeAccount()
    slow = {"left": 1}

    def runner(argv, timeout):
        if argv[2] == "get" and slow["left"]:
            slow["left"] -= 1
            raise subprocess.TimeoutExpired(argv, timeout)
        return account(argv, timeout)
    res, out, err = world("echo ran", runner)
    assert res.code == 0 and out == "ran\n", err
    assert_gone(account, res)


@pytest.mark.parametrize("how", ["times_out", "no_id"])
def test_a_create_with_no_id_looks_again_before_calling_the_box_gone(world, how):
    # The box shows in the list only on the third look, as when Vultr made it after the create call gave up.
    account = FakeAccount(servers=others(), hidden_for=2, **{f"create_{how}": True})
    res, out, err = world("echo never", account)
    assert res.box_id is None and res.code == (box.TIMED_OUT if how == "times_out" else 1)
    assert account.deleted == ["made-1"], err
    assert_gone(account, res)
    assert "may still appear" in err
    assert set(account.servers) == {s["id"] for s in others()}


def test_a_create_with_no_id_and_no_box_is_gone_after_a_few_looks(world):
    account = FakeAccount(create_times_out=True, hidden_for=99)
    res, out, err = world("echo never", account, unseen_tries=3)
    assert res.gone is True and account.deleted == []
    first_pages = [c for c in account.calls if c[2] == "list" and "--cursor" not in c]
    assert len(first_pages) == 4, "one list before deleting, then three looks"


class _SignalOn(io.StringIO):
    """The box's message stream. When a message holding `trigger` is written, it signals this process, as a second
    Ctrl+C or a kill landing just then would. Like a real stderr, a write that cuts into another write fails."""

    def __init__(self, trigger, sig):
        super().__init__()
        self.trigger, self.sig, self.sent, self.writing = trigger, sig, False, False

    def write(self, text):
        if self.writing:
            raise RuntimeError("reentrant call inside <_io.BufferedWriter name='<stderr>'>")
        self.writing = True
        try:
            n = super().write(text)
            if self.trigger in text and not self.sent:
                self.sent = True
                os.kill(os.getpid(), self.sig)
        finally:
            self.writing = False
        return n


@pytest.mark.skipif(os.name == "nt", reason="needs POSIX signals")
@pytest.mark.parametrize("trigger,sig,code", [
    ("box: interrupted", signal.SIGINT, box.INTERRUPTED),     # a second Ctrl+C, before the delete starts
    ("box: timed out", signal.SIGTERM, box.TIMED_OUT),       # a kill while a failed step is being reported
    ("box: deleted made-1", signal.SIGINT, 0),                # a Ctrl+C during the delete
])
def test_a_signal_after_the_steps_never_skips_the_delete(world, trigger, sig, code):
    FakeSsh.interrupt = code == box.INTERRUPTED
    account = FakeAccount(never_active=code == box.TIMED_OUT)
    stream = _SignalOn(trigger, sig)
    res, out, err = world("true", account, err_stream=stream, up_timeout=0.2)
    assert stream.sent
    assert res.code == code, err
    assert_gone(account, res)
    log = "\n".join(res.log)
    assert "stopping: the box will be deleted" in log or "still deleting the box" in log


def test_the_guard_raises_once_and_only_inside_the_steps():
    said = []

    def steps():
        return guard._on(signal.SIGINT, sys._getframe())
    guard = box._Guard(said.append, steps.__code__)
    guard._on(signal.SIGINT, sys._getframe())  # outside the steps: noted, not raised
    assert guard.stop_asked and said == ["stopping: the box will be deleted"]
    with pytest.raises(KeyboardInterrupt):
        steps()
    steps()  # a second signal inside the steps: noted, not raised
    assert len(said) == 2


def test_a_signal_before_the_steps_start_rents_nothing(world):
    account = FakeAccount()
    real_enter = box._Guard.__enter__

    def enter(self):
        real_enter(self)
        self.stop_asked = True  # a Ctrl+C landed between installing the guard and the first step
        return self
    try:
        box._Guard.__enter__ = enter
        res, out, err = world("true", account)
    finally:
        box._Guard.__enter__ = real_enter
    assert res.code == box.INTERRUPTED and res.gone is True and account.calls == []


def test_an_interrupted_probe_kills_its_ssh(tmp_path):
    procs = []

    class Interrupted(subprocess.Popen):
        hit = False

        def communicate(self, input=None, timeout=None):
            if not self.hit:
                self.hit = True
                raise KeyboardInterrupt
            return super().communicate(input, timeout)

    class S(box.Ssh):
        def spawn(self, argv):
            procs.append(Interrupted(["sleep", "30"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE))
            return procs[-1]
    ssh = S(fake_keys(tmp_path), tmp_path / "known_hosts", IP)
    with pytest.raises(KeyboardInterrupt):
        ssh.probe()
    assert procs[0].poll() is not None, "the probe's ssh is not left running"


# ---------------------------------------------------------------- system packages at first boot (HQ #222)

CHROMIUM = ["libasound2t64", "libatk1.0-0t64", "libatk-bridge2.0-0t64", "libcups2t64", "libxcomposite1"]


def userdata(account) -> str:
    create = next(c for c in account.calls if c[2] == "create")
    return create[create.index("--userdata") + 1]


def test_packages_are_installed_as_root_at_first_boot_before_the_command(world):
    (world.home / "box-packages").write_text("ok\n")  # what first boot's install wrote
    account = FakeAccount()
    res, out, err = world("echo ran", account, packages=CHROMIUM, plan="vc2-4c-8gb")
    assert res.code == 0 and out == "ran\n", err
    assert_gone(account, res)
    create = next(c for c in account.calls if c[2] == "create")
    assert create[create.index("--plan") + 1] == "vc2-4c-8gb"
    ud = userdata(account)
    # the install runs from cloud-init's runcmd, as root, with each name as its own argument
    assert "runcmd:\n  - ['" + "', '".join([box.PACKAGES_RUNNER] + CHROMIUM) + "']\n" in ud
    assert f"  - path: {box.PACKAGES_RUNNER}\n    owner: root:root\n" in ud
    assert base64.b64encode(box.PACKAGES_SCRIPT.encode()).decode() in ud
    assert "with 5 system packages at first boot" in err


def test_packages_and_the_agent_program_share_one_write_files_list(tmp_path):
    ud = box.cloud_config(fake_keys(tmp_path), agent_runner="#!/bin/sh\n", packages=["libnss3"])
    assert ud.count("write_files:") == 1 and ud.count("runcmd:") == 1
    assert box.AGENT_RUNNER in ud and box.PACKAGES_RUNNER in ud and "  - name: agent\n" in ud


def test_a_package_that_does_not_install_stops_the_run_names_it_and_the_box_is_deleted(world):
    (world.home / "box-packages").write_text("bad libnosuch\n")
    (world.home / "box-packages.log").write_text("E: Unable to locate package libnosuch\n")
    account = FakeAccount()
    res, out, err = world("echo ran", account, packages=["libnss3", "libnosuch"])
    assert res.code == box.PACKAGES_FAILED
    assert "ran" not in out, "the command never started"
    assert res.error == "these system packages did not install: libnosuch"
    assert "Unable to locate package libnosuch" in err
    assert_gone(account, res)


def test_first_boot_with_no_word_of_the_install_stops_the_run(world):
    account = FakeAccount()
    res, out, err = world("echo ran", account, packages=["libnss3"])
    assert res.code == box.PACKAGES_FAILED and "ran" not in out
    assert "first boot left no word" in res.error
    assert_gone(account, res)


def test_with_no_packages_the_box_is_made_as_before(world):
    (world.home / "box-packages").write_text("bad leftover\n")  # never read: no package was asked for
    account = FakeAccount()
    res, out, err = world("echo ran", account)
    assert res.code == 0 and out == "ran\n"
    ud = userdata(account)
    assert "runcmd" not in ud and box.PACKAGES_RUNNER not in ud and "write_files" not in ud
    assert "system package" not in err
    assert b"\nP\n" not in box.payload("true", {}) and box.payload("true", {}, packages=True).endswith(b"P\nC dHJ1ZQ==\nEND\n")


@pytest.mark.parametrize("name", ["libnss3;reboot", "-y", "--allow-unauthenticated", "Libnss3", "libnss3=1.0",
                                  "libnss3:amd64", "lib nss", "", "a" * 101, "$(id)"])
def test_a_bad_package_name_is_refused_before_anything_is_rented(world, name):
    account = FakeAccount()
    with pytest.raises(box.BoxError, match="not a plain package name"):
        world("true", account, packages=["libnss3", name])
    assert account.calls == []


def test_main_refuses_a_bad_package_and_rents_nothing(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(box.shutil, "which", lambda t: "/usr/bin/" + t)
    monkeypatch.setenv("VULTR_API_KEY", "fake-key-not-real")
    monkeypatch.setattr(box, "run_box", lambda *a, **k: pytest.fail("rented with a bad package"))
    f = tmp_path / "pkgs"
    f.write_text("libnss3\nrm -rf\n")
    assert box.main(["run", "--cmd", "true", "--packages-file", str(f)]) == 2
    said = capsys.readouterr().err
    assert "'-rf' is not a plain package name" in said and "Nothing was rented" in said
    assert box.main(["run", "--cmd", "true", "--packages-file", str(tmp_path / "missing")]) == 2
    assert "cannot read the packages file" in capsys.readouterr().err


def test_main_hands_on_the_packages_from_both_options_once_each_and_strips_cr(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(box.shutil, "which", lambda t: "/usr/bin/" + t)
    monkeypatch.setenv("VULTR_API_KEY", "fake-key-not-real")

    def fake_run(command, **kw):
        seen.update(kw, command=command)
        return box.Result(code=0, output="", gone=True, label=LABEL, box_id="x")
    monkeypatch.setattr(box, "run_box", fake_run)
    f = tmp_path / "pkgs"
    f.write_text("﻿libnss3 libgbm1  # for Chromium\n\n# a note\nlibcairo2\n", encoding="utf-8")
    assert box.main(["run", "--cmd", "set -e\r\necho hi\r\n", "--package", "libgbm1", "--package", "libxfixes3",
                     "--packages-file", str(f), "--plan", "vc2-4c-8gb"]) == 0
    assert seen["packages"] == ["libgbm1", "libxfixes3", "libnss3", "libcairo2"]
    assert seen["plan"] == "vc2-4c-8gb"
    assert seen["command"] == "set -e\necho hi\n"
    assert box.main(["run", "--cmd", "true"]) == 0
    assert seen["packages"] == [] and seen["plan"] == box.PLAN


def test_packages_give_the_command_more_time_and_the_box_a_limit_to_match(world):
    account = FakeAccount()
    (world.home / "box-packages").write_text("ok\n")
    res, out, err = world("true", account, packages=["libnss3"], cmd_timeout=6000, up_timeout=900)
    tags = next(c for c in account.calls if c[2] == "create")
    tags = tags[tags.index("--tags") + 1].split(",")
    need = box.box_limit(None, up_timeout=900, cmd_timeout=6000 + box.PACKAGES_SECS, gone_timeout=FAST["gone_timeout"],
                         unseen_wait=FAST["unseen_wait"])
    assert f"box-limit-{need}m" in tags


def _install(tmp_path, names, fail=()):
    """Run first boot's install script here, with a fake apt-get that fails for the names in `fail`."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "apt-calls"
    (bin_dir / "apt-get").write_text(
        "#!/bin/bash\n"
        f'echo "$*" >> {calls}\n'
        'for a in "$@"; do case " $FAIL " in *" $a "*) echo "E: Unable to locate package $a"; exit 100;; esac; done\n'
        "exit 0\n")
    (bin_dir / "apt-get").chmod(0o755)
    script = box.PACKAGES_SCRIPT.replace(box.PACKAGES_STATUS, str(tmp_path / "status")).replace(
        box.PACKAGES_LOG, str(tmp_path / "log"))
    r = subprocess.run(["bash", "-c", script, "box-packages", *names], capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", FAIL=" ".join(fail)))
    return r.returncode, (tmp_path / "status").read_text(), calls.read_text().splitlines()


def test_the_install_script_says_ok_when_every_package_installs(tmp_path):
    code, status, calls = _install(tmp_path, ["libnss3", "libgbm1"])
    assert (code, status) == (0, "ok\n")
    assert calls[0].endswith("update")
    assert calls[1].endswith("install -y --no-install-recommends libnss3 libgbm1")
    assert all("DPkg::Lock::Timeout=600" in c for c in calls)


def test_the_install_script_names_each_package_that_would_not_install(tmp_path):
    code, status, calls = _install(tmp_path, ["libnss3", "libnosuch", "libgbm1", "libtypo"], fail=("libnosuch", "libtypo"))
    assert code == 1 and status == "bad libnosuch libtypo\n"
    # the names are found by asking apt (-s), never by installing one at a time, so a long list fails fast
    assert [c.split()[-1] for c in calls if " -s " in c] == ["libnss3", "libnosuch", "libgbm1", "libtypo"]
    assert "Unable to locate package libnosuch" in (tmp_path / "log").read_text()


def test_the_install_script_says_so_when_apt_cannot_fetch_its_lists(tmp_path, monkeypatch):
    monkeypatch.setattr(box, "PACKAGES_SCRIPT", box.PACKAGES_SCRIPT.replace("sleep 15", "sleep 0"))
    code, status, calls = _install(tmp_path, ["libnss3"], fail=("update",))
    assert code == 1 and status == "update\n"
    assert len([c for c in calls if c.endswith("update")]) == 20, "it tried for a while (the lock may be held)"


def test_the_box_reads_the_install_word_where_the_install_writes_it():
    assert f"head -c 2000 {box.PACKAGES_STATUS}" in box.REMOTE and f"tail -n 8 {box.PACKAGES_LOG}" in box.REMOTE
    assert f"status={box.PACKAGES_STATUS}\n" in box.PACKAGES_SCRIPT and f"log={box.PACKAGES_LOG}\n" in box.PACKAGES_SCRIPT
    assert "@@" not in box.REMOTE
