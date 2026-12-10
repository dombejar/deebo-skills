#!/usr/bin/env python3
"""A box (HQ #212): a rented Vultr server that lives for one job and is then deleted.

    python box.py run   --cmd "uname -a" [--secret NAME ...] [--region lax] [--plan vc2-2c-4gb] [--os 2284]
                        [--timeout 1800] [--up-timeout 900] [--package NAME ...] [--packages-file FILE]
    python box.py agent --prompt "..."   [the same options]

One command does the whole loop: rent, wait until SSH answers, run the command as the non-root user `box`, print its
output, delete the box, and confirm with Vultr that it is gone. It exits with the command's own exit code, or:
2 a missing tool, key or secret (nothing rented), 1 a Vultr error, 124 a step timed out, 130 interrupted,
97 the command would have run as root, 96 a system package asked for did not install (HQ #222), 90 the box could NOT be confirmed gone (this beats every other code). The
command's own code can be any of these numbers too: the `box:` lines on stderr say which it was.

Doors to the outside, each one a seam a test swaps for a fake:
- Vultr: every call is `vultr-cli ... -o json` through Vultr.runner. The key is VULTR_API_KEY in the environment.
- SSH: Ssh.spawn starts every ssh process.
- Keys: keygen() makes this run's host key and client key with ssh-keygen.

System packages (--package, --packages-file, HQ #222) are installed as root by the box's first boot, before the
command starts. A name that is not a plain package name is refused before anything is rented; a package that does not
install stops the run with exit 96 and a line that names it, and the box is deleted.

A secret (--secret NAME, read from this machine's environment) travels only on ssh's input. It is never on a command
line, never written to a file here, and any line of output that holds it is printed with `[secret NAME]` in its place.
"""
from __future__ import annotations

import _thread
import argparse
import base64
import json
import os
import re
import secrets as _random
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

# What the 2026-12-04 prototype settled: 2 cores, 4 GB, $0.03 an hour, Los Angeles, Ubuntu 24.04.
PLAN, REGION, OS_ID = "vc2-2c-4gb", "lax", 2284
USER = "box"
AGENT_USER = "agent"
AGENT_RUNNER = "/usr/local/bin/box-agent"
# The model and effort every agent on a box runs at, unless its caller names others (HQ #238). Named, so a Claude Code
# update cannot move them: on 2026-12-10 an unnamed one ran at the default, Opus 5.5 at medium. HQ #49 is why.
MODEL, EFFORT = "opus", "medium"
PICK_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\[\]-]{0,63}")  # a model or an effort, as claude takes it

GONE_NOT_CONFIRMED = 90
PACKAGES_FAILED = 96
ROOT_REFUSED = 97
TIMED_OUT = 124
INTERRUPTED = 130

STAMP = "%Y%m%dt%H%M%Sz"
LABEL = re.compile(r"box-(\d{8}t\d{6}z)-[0-9a-f]{12}")
# How long a box may live before the sweep (sweep.py, HQ #213) deletes it, in minutes. A box that needs longer
# carries its own limit as the tag `box-limit-<minutes>m`. No limit may pass MAX_LIMIT_MIN, so no box is forgotten.
DEFAULT_LIMIT_MIN = 120
MAX_LIMIT_MIN = 24 * 60
LIMIT_TAG = re.compile(r"box-limit-(\d{1,6})m")
LIMIT_MARGIN_MIN = 15
# System packages (HQ #222): plain Debian package names only, no version, no architecture, no option.
PACKAGE_NAME = re.compile(r"[a-z0-9][a-z0-9+.-]{0,99}")
PACKAGES_MAX = 300
PACKAGES_RUNNER = "/usr/local/sbin/box-packages"
PACKAGES_STATUS = "/var/lib/box-packages"  # what first boot's install said: ok, update, or bad NAME...
PACKAGES_LOG = "/var/log/box-packages.log"
# The most first boot's install may add to the command's time: apt's lock wait (an image's own updates may hold it
# for minutes at first boot) and the install itself.
PACKAGES_SECS = 900
SECRET_NAME = re.compile(r"[A-Z_][A-Z0-9_]*")
# Names that would change how the shell on the box runs, rather than hand the command a value.
SECRET_REFUSED = re.compile(r"PATH|HOME|SHELL|IFS|ENV|BASH_ENV|PS4|LD_.*|BASH_.*|BOX_.*")


class BoxError(Exception):
    """A step failed. The box is still deleted."""


class BoxTimeout(BoxError):
    """A step ran past its time. The box is still deleted."""


class VultrError(BoxError):
    """vultr-cli failed."""


class VultrTimeout(BoxTimeout, VultrError):
    """A vultr-cli call ran past its time. It is a timeout to the caller and a Vultr error to every handler that
    retries Vultr calls, so a slow call never ends a wait early or stops the cleanup."""


class VultrRefused(VultrError):
    """The Vultr key refused this machine's IP address, so nothing was made."""


# ---------------------------------------------------------------- the mark (#213's sweep reads it)

def mark(now: datetime, token: str, limit: int | None = None) -> tuple[str, list[str]]:
    """This run's label and tags. The label is unique (time plus 12 random hex digits), so cleanup that matches it
    exactly can only hit this run's box. The tags say it is a box and when it was made, for the sweep (#213), and,
    when the box has a limit of its own, how many minutes it may live."""
    stamp = now.astimezone(timezone.utc).strftime(STAMP)
    return f"box-{stamp}-{token}", ["box", f"box-made-{stamp}"] + ([f"box-limit-{limit}m"] if limit else [])


def marked_stamp(instance: dict) -> str | None:
    """The time text of a server's whole mark, unread, or None when it does not carry the whole mark. The whole
    mark is the tag `box`, the tag `box-made-<time>`, and a label `box-<the same time>-<12 hex digits>`. A live
    server has a plain label and none of these tags, so it never carries the mark. Raises only on a server that
    is not shaped like Vultr's (tags not a list, a label not text)."""
    tags = instance.get("tags") or []
    if not isinstance(tags, list):  # a string would make `"box" in tags` a substring test
        raise TypeError("tags is not a list")
    m = LABEL.fullmatch(instance.get("label") or "")
    if "box" not in tags or not m or f"box-made-{m.group(1)}" not in tags:
        return None
    return m.group(1)


def made_at(instance: dict) -> datetime | None:
    """When a box was made, read from its mark, or None when the server does not carry the whole mark or its time
    is not a real date (such as month 13). Never raises: the sweep (#213) reads every server in the account."""
    try:
        stamp = marked_stamp(instance)
        return datetime.strptime(stamp, STAMP).replace(tzinfo=timezone.utc) if stamp else None
    except (TypeError, ValueError, AttributeError):
        return None


def limit_of(instance: dict) -> int | None:
    """A box's own limit in minutes, from its tag `box-limit-<minutes>m`, or None when it has none (the sweep's
    default applies). Several such tags: the shortest wins. Past MAX_LIMIT_MIN reads as MAX_LIMIT_MIN."""
    found = [int(m.group(1)) for t in instance.get("tags") or [] if (m := LIMIT_TAG.fullmatch(t))]
    found = [n for n in found if n > 0]
    return min(min(found), MAX_LIMIT_MIN) if found else None


def box_limit(limit: int | None, *, up_timeout: float, cmd_timeout: float, gone_timeout: float = 180,
              unseen_wait: float = 15, unseen_tries: int = 3) -> int | None:
    """The limit to write on a box, in minutes, or None for the sweep's default. A box must outlive its own job, or
    the sweep could delete it mid-run: so a job whose timeouts need longer than the default gets a limit tag by
    itself, and a limit the caller sets that is shorter than the job's timeouts is refused before anything is
    rented. Raises BoxError."""
    need = -(-int(up_timeout + cmd_timeout + gone_timeout + unseen_wait * max(1, unseen_tries)) // 60) + LIMIT_MARGIN_MIN
    if limit is None:
        limit = need if need > DEFAULT_LIMIT_MIN else None
    elif limit < need:
        raise BoxError(f"a limit of {limit} min is shorter than this job's timeouts need ({need} min): the sweep "
                       "could delete the box mid-run. Raise the limit or lower --timeout and --up-timeout")
    if limit is not None and limit > MAX_LIMIT_MIN:
        raise BoxError(f"a box may live at most {MAX_LIMIT_MIN} min, and this one would need {limit}")
    return limit


# ---------------------------------------------------------------- Vultr

def _run_cli(argv: list[str], timeout: float) -> tuple[int, str, str]:
    r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout, r.stderr


class Vultr:
    """The one door to Vultr. Every call goes through self.runner(argv, timeout) -> (exit code, stdout, stderr).
    Tests pass a fake runner that plays the account."""

    def __init__(self, runner=None, exe: str = "vultr-cli", timeout: float = 90):
        self.runner = runner or _run_cli
        self.exe = exe
        self.timeout = timeout

    def _call(self, *args: str, parse: bool = True):
        argv = [self.exe, *args, "-o", "json"]
        try:
            code, out, err = self.runner(argv, self.timeout)
        except subprocess.TimeoutExpired:
            raise VultrTimeout(f"vultr-cli {' '.join(args[:2])} took over {self.timeout:g} s") from None
        except FileNotFoundError:
            raise VultrError(f"{self.exe} is not installed") from None
        if code:
            said = (err or out or f"exit {code}").strip()
            if "Unauthorized IP" in said:
                raise VultrRefused("the Vultr key refuses this machine's IP address. Add the IP to the key's "
                                   "allowed list (Vultr dashboard, Account, API) and try again")
            raise VultrError(f"vultr-cli {' '.join(args[:2])}: {said.splitlines()[-1] if said else ''}")
        if not parse:
            return None
        try:
            return json.loads(out)
        except ValueError:
            raise VultrError(f"vultr-cli {' '.join(args[:2])} did not print JSON") from None

    def create(self, *, label: str, tags: list[str], region: str, plan: str, os_id: int, userdata: str) -> dict:
        # vultr-cli 3.4.0 takes --userdata as plain text and base64-encodes it itself (cmd/instance/instance.go,
        # instance create), so the cloud-config goes in as it is. Encoding it here too would send it twice encoded.
        data = self._call("instance", "create", "--region", region, "--plan", plan, "--os", str(os_id),
                          "--label", label, "--tags", ",".join(tags), "--userdata", userdata)
        return data["instance"]

    def get(self, iid: str) -> dict:
        return self._call("instance", "get", iid)["instance"]

    def list(self) -> list[dict]:
        """Every server in the account, all pages."""
        found, cursor = [], ""
        for _ in range(100):
            args = ["instance", "list", "--per-page", "500"] + (["--cursor", cursor] if cursor else [])
            data = self._call(*args)
            found += data.get("instances") or []
            cursor = (((data.get("meta") or {}).get("links") or {}).get("next")) or ""
            if not cursor:
                return found
        raise VultrError("vultr-cli instance list: more than 100 pages")

    def delete(self, iid: str) -> None:
        self._call("instance", "delete", iid, parse=False)


# ---------------------------------------------------------------- keys and the box's first boot

@dataclass
class Keys:
    host_private: str  # goes to the box in its cloud-init user data, so its host key is one we made
    host_public: str
    client_key: Path   # private key file, in this run's own temp folder, removed at the end
    client_public: str


def keygen(work: Path) -> Keys:
    """Make a fresh host key and client key for this run, in its temp folder."""
    paths = {}
    for name in ("host", "client"):
        p = work / f"{name}_ed25519"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "box", "-f", str(p)],
                       check=True, capture_output=True, timeout=60)
        paths[name] = p
    return Keys(host_private=paths["host"].read_text(encoding="utf-8"),
                host_public=Path(str(paths["host"]) + ".pub").read_text(encoding="utf-8").strip(),
                client_key=paths["client"],
                client_public=Path(str(paths["client"]) + ".pub").read_text(encoding="utf-8").strip())


def cloud_config(keys: Keys, user: str = USER, agent_runner: str | None = None,
                 packages: list[str] | None = None) -> str:
    """User data for the box's first boot: our host key in place of the image's own, root and passwords off, and one
    non-root user who logs in with this run's client key only. No secret is in here.

    With agent_runner (a program's text, HQ #215), the box also gets a second user, AGENT_USER, with no login, and the
    program at AGENT_RUNNER, owned by root. A sudoers rule lets `user` run that one program as AGENT_USER, and nothing
    else: so an agent can run as a user that cannot read `user`'s processes, home or secrets.

    With packages (plain package names, HQ #222), first boot installs them as root with apt, from PACKAGES_RUNNER, and
    writes what happened to PACKAGES_STATUS, which REMOTE reads before the command starts."""
    priv = "\n".join("    " + ln for ln in keys.host_private.strip().splitlines())
    if packages:
        check_packages(packages)
    users, files, runcmd = "", "", ""
    if agent_runner is not None:
        runner = base64.b64encode(agent_runner.encode("utf-8")).decode("ascii")
        users = (
            f"  - name: {AGENT_USER}\n"
            "    shell: /bin/bash\n"
            "    lock_passwd: true\n"
        )
        files += (
            f"  - path: {AGENT_RUNNER}\n"
            "    owner: root:root\n"
            "    permissions: '0755'\n"
            "    encoding: b64\n"
            f"    content: {runner}\n"
            f"  - path: /etc/sudoers.d/{Path(AGENT_RUNNER).name}\n"
            "    owner: root:root\n"
            "    permissions: '0440'\n"
            "    content: |\n"
            f"      Defaults:{user} env_reset\n"
            f"      {user} ALL=({AGENT_USER}) NOPASSWD: {AGENT_RUNNER}\n"
        )
    if packages:
        files += (
            f"  - path: {PACKAGES_RUNNER}\n"
            "    owner: root:root\n"
            "    permissions: '0755'\n"
            "    encoding: b64\n"
            f"    content: {base64.b64encode(PACKAGES_SCRIPT.encode('utf-8')).decode('ascii')}\n"
        )
        # each name was checked against PACKAGE_NAME, so single quotes hold it whole; quoted, YAML never reads a
        # name such as `yes` or `1` as anything but text
        runcmd = "runcmd:\n" + f"  - [{', '.join(repr(n) for n in [PACKAGES_RUNNER] + list(packages))}]\n"
    extra = users + (f"write_files:\n{files}" if files else "") + runcmd
    return (
        "#cloud-config\n"
        "ssh_deletekeys: true\n"
        "ssh_genkeytypes: []\n"
        "ssh_keys:\n"
        "  ed25519_private: |\n"
        f"{priv}\n"
        f"  ed25519_public: {keys.host_public}\n"
        "disable_root: true\n"
        "ssh_pwauth: false\n"
        "users:\n"
        f"  - name: {user}\n"
        "    shell: /bin/bash\n"
        "    lock_passwd: true\n"
        "    ssh_authorized_keys:\n"
        f"      - {keys.client_public}\n"
        f"{extra}"
    )


def check_packages(packages: list[str]) -> None:
    """Raise BoxError unless every name is a plain package name (HQ #222)."""
    if len(packages) > PACKAGES_MAX:
        raise BoxError(f"{len(packages)} packages were asked for; the most a box takes is {PACKAGES_MAX}")
    for name in packages:
        if not isinstance(name, str) or not PACKAGE_NAME.fullmatch(name):
            raise BoxError(f"{name!r} is not a plain package name (small letters, digits, and + . - after the "
                           "first, with no version or option)")


def read_packages(path: Path) -> list[str]:
    """Package names from a file: any spacing or lines, and # starts a note to the end of its line. Not checked here."""
    names = []
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        names += line.split("#", 1)[0].split()
    return names


def _count(n: int, thing: str) -> str:
    return f"{n} {thing}" + ("" if n == 1 else "s")


def packages_time(packages: list[str] | None) -> int:
    """Seconds first boot's install may add to the command's time (HQ #222)."""
    return PACKAGES_SECS if packages else 0


# Run as root by the box's first boot (cloud-init runcmd), with the package names as its arguments. It fetches apt's
# lists (tried for up to 5 minutes: the image's own daily apt job may hold their lock at first boot), then installs
# every name in one go. If that fails, it asks apt, one name at a time and without installing (-s), which ones would
# not install, so the run can name them quickly. Its word goes to PACKAGES_STATUS, written whole: ok, update (apt's
# lists could not be fetched), or bad NAME...
PACKAGES_SCRIPT = f'''#!/bin/bash
set -u
status={PACKAGES_STATUS}
log={PACKAGES_LOG}
say() {{ printf '%s\\n' "$1" > "$status.new" && mv -f "$status.new" "$status"; }}
rm -f "$status"
export DEBIAN_FRONTEND=noninteractive
run_apt() {{ apt-get -q -o DPkg::Lock::Timeout=600 "$@" >>"$log" 2>&1 </dev/null; }}
tries=0
until run_apt update; do
  tries=$((tries + 1))
  if [ "$tries" -ge 20 ]; then say update; exit 1; fi
  sleep 15
done
if run_apt install -y --no-install-recommends "$@"; then say ok; exit 0; fi
bad=
for p in "$@"; do
  run_apt install -s --no-install-recommends "$p" || bad="$bad $p"
done
say "bad${{bad:- (apt could not install them together; see its log)}}"
exit 1
'''


# ---------------------------------------------------------------- SSH

# What the box runs. It is fixed and holds no secret: the secrets and the command come on ssh's input, one line each,
# base64, then END. It refuses root, waits for first boot to end, and runs the command with its input closed (an agent
# that reads its input would otherwise read nothing it should). Files sent with the command (HQ #216) come as one more
# line, F, and wait for the command in $HOME/box-files (mode 600), named by $BOX_FILES. When system packages were asked
# for (HQ #222), a line P says so, and the command starts only if first boot's install said ok.
REMOTE = r'''set -u
if [ "$(id -u)" = 0 ]; then echo "box: refusing to run the command as root" >&2; exit 97; fi
box_cmd=
box_pkgs=
while IFS= read -r box_line; do
  case "$box_line" in
    END) break ;;
    "S "*) box_rest=${box_line#S }; box_name=${box_rest%% *}
           export "$box_name=$(printf %s "${box_rest#* }" | base64 -d)" ;;
    "C "*) box_cmd=$(printf %s "${box_line#C }" | base64 -d) ;;
    "F "*) ( umask 077; printf %s "${box_line#F }" | base64 -d > "$HOME/box-files" ) \
             || { echo "box: could not write the files sent with the command" >&2; exit 1; }
           export BOX_FILES="$HOME/box-files" ;;
    P) box_pkgs=1 ;;
  esac
done
unset box_line box_rest box_name
if command -v cloud-init >/dev/null 2>&1; then cloud-init status --wait >/dev/null 2>&1 || true; fi
if [ -n "$box_pkgs" ]; then
  box_st=$(head -c 2000 @@STATUS@@ 2>/dev/null || true)
  case "$box_st" in
    ok) ;;
    "bad "*) echo "box: these system packages did not install:${box_st#bad}" >&2 ;;
    update) echo "box: the system packages did not install: apt could not fetch its package lists" >&2 ;;
    *) echo "box: the system packages did not install: first boot left no word of the install" >&2 ;;
  esac
  if [ "$box_st" != ok ]; then
    tail -n 8 @@LOG@@ 2>/dev/null | sed 's/^/box: apt: /' >&2
    exit 96
  fi
fi
unset box_pkgs box_st
cd "$HOME" 2>/dev/null || true
exec bash -c "$box_cmd" </dev/null 2>&1
'''


REMOTE = REMOTE.replace("@@STATUS@@", PACKAGES_STATUS).replace("@@LOG@@", PACKAGES_LOG)


def payload(command: str, secrets: dict[str, str], files: bytes | None = None, packages: bool = False) -> bytes:
    """What goes on ssh's input."""
    def b64(s):
        return base64.b64encode(s.encode("utf-8")).decode("ascii")
    lines = [f"S {name} {b64(value)}" for name, value in secrets.items()]
    if files is not None:
        lines.append("F " + base64.b64encode(files).decode("ascii"))
    if packages:
        lines.append("P")
    lines += [f"C {b64(command)}", "END"]
    return ("\n".join(lines) + "\n").encode("ascii")


class Ssh:
    """ssh to one box as the non-root user, checking the box's host key against the one this run made.
    Every ssh process starts in spawn(); tests override it."""

    def __init__(self, keys: Keys, known_hosts: Path, ip: str, user: str = USER, exe: str = "ssh"):
        self.keys, self.known_hosts, self.ip, self.user, self.exe = keys, known_hosts, ip, user, exe

    def argv(self, remote: str, connect_timeout: int = 15) -> list[str]:
        opts = {
            "IdentitiesOnly": "yes", "BatchMode": "yes", "PasswordAuthentication": "no",
            "StrictHostKeyChecking": "yes", "UserKnownHostsFile": str(self.known_hosts),
            "GlobalKnownHostsFile": "/dev/null",  # never `nul`: Git's ssh writes a file of that name
            "HostKeyAlgorithms": "ssh-ed25519", "UpdateHostKeys": "no", "ControlPath": "none",
            "ConnectTimeout": str(connect_timeout), "ServerAliveInterval": "15", "ServerAliveCountMax": "4",
            "LogLevel": "ERROR",
            # Nothing of this machine's goes to the box: no agent, no X display, no port forwards, no environment.
            "ForwardAgent": "no", "ForwardX11": "no", "ClearAllForwardings": "yes",
        }
        # -F /dev/null: the caller's ~/.ssh/config (a `Host *` block with ForwardAgent or a ProxyCommand) never applies.
        argv = [self.exe, "-F", "/dev/null", "-T", "-i", str(self.keys.client_key)]
        for k, v in opts.items():
            argv += ["-o", f"{k}={v}"]
        return argv + [f"{self.user}@{self.ip}", remote]

    def spawn(self, argv: list[str]) -> subprocess.Popen:
        return subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def probe(self, timeout: float = 30) -> tuple[bool, str]:
        """Does the box answer on SSH, with our host key, for our user?"""
        p = self.spawn(self.argv("true", connect_timeout=10))
        try:
            _, err = p.communicate(b"", timeout=timeout)
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            return False, "ssh did not answer"
        except BaseException:  # Ctrl+C or a kill: this ssh must not outlive the run
            _stop(p)
            raise
        return p.returncode == 0, err.decode("utf-8", "replace").strip()

    def run(self, data: bytes, timeout: float, on_line, on_err) -> int:
        """Run REMOTE with data on its input. Each output line goes to on_line as it comes."""
        p = self.spawn(self.argv(REMOTE))
        pumps = [threading.Thread(target=_pump, args=(p.stdout, on_line), daemon=True),
                 threading.Thread(target=_pump, args=(p.stderr, on_err), daemon=True)]
        for t in pumps:
            t.start()
        try:
            try:
                p.stdin.write(data)
                p.stdin.close()
            except OSError:
                pass  # ssh already gone: its exit code says why
            code = _wait(p, timeout)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
            raise BoxTimeout(f"the command ran past {timeout:g} s") from None
        except BaseException:
            _stop(p)
            raise
        finally:
            for t in pumps:
                t.join(timeout=5)
        return code


def _wait(p: subprocess.Popen, timeout: float) -> int:
    """p.wait(timeout), a second at a time: on Windows one long wait holds off a stop until ssh ends, because Python
    runs a stop's handler only between steps (HQ #216). Raises subprocess.TimeoutExpired as p.wait does."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            return p.wait(timeout=max(0.0, min(1.0, deadline - time.monotonic())))
        except subprocess.TimeoutExpired:
            if time.monotonic() >= deadline:
                raise


def _stop(p: subprocess.Popen) -> None:
    """Kill an ssh process and wait for it, so none is left running."""
    try:
        p.kill()
    except OSError:
        pass
    p.wait()


def _pump(stream, sink):
    for raw in iter(stream.readline, b""):
        sink(raw.decode("utf-8", "replace"))
    stream.close()


# ---------------------------------------------------------------- the loop

@dataclass
class Result:
    code: int            # the command's exit code, or one of the box codes above
    output: str          # the command's output, secrets replaced
    gone: bool           # Vultr confirmed the box is gone (or it was never made)
    label: str
    box_id: str | None
    error: str = ""      # what went wrong, secrets replaced
    seconds: float = 0.0
    log: list[str] = field(default_factory=list)


def redactor(secrets: dict[str, str]):
    """Replace each secret, and each long line of a secret that has several, with [secret NAME]."""
    pairs = []
    for name, value in secrets.items():
        pieces = {value} | {ln for ln in value.splitlines() if len(ln.strip()) >= 6}
        pairs += [(p, f"[secret {name}]") for p in pieces if p]
    pairs.sort(key=lambda kv: -len(kv[0]))

    def redact(text: str) -> str:
        for value, mask in pairs:
            text = text.replace(value, mask)
        return text
    return redact


class _Guard:
    """Ctrl+C, a closed terminal and a kill become one KeyboardInterrupt, and only while the job's own steps run (the
    function whose code is `body` is on the stack). Anywhere else (the handlers after a step failed, the delete) a
    signal is noted and ignored, so no signal can skip the delete. A signal before the steps start is kept in
    stop_asked, and the steps check it before they rent anything."""

    def __init__(self, say, body):
        self.say, self.body, self.old = say, body, {}
        self.cleaning = self.fired = self.stop_asked = False

    def __enter__(self):
        for name in ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK"):
            sig = getattr(signal, name, None)
            if sig is None:
                continue
            try:
                self.old[sig] = signal.signal(sig, self._on)
            except (ValueError, OSError):
                pass  # not the main thread: Ctrl+C still raises KeyboardInterrupt there
        return self

    def _on(self, signum, frame):
        self.stop_asked = True
        if not self.fired and not self.cleaning and _on_stack(frame, self.body):
            self.fired = True
            raise KeyboardInterrupt
        self.say("still deleting the box: let it finish" if self.cleaning else "stopping: the box will be deleted")

    def __exit__(self, *exc):
        for sig, old in self.old.items():
            try:
                signal.signal(sig, old)
            except (ValueError, OSError, TypeError):
                pass
        return False


class _StopWatch:
    """Looks for a stop file while the run's steps go (HQ #216). When it appears, the main thread gets a Ctrl+C, so
    the guard stops the run the way a signal would. A file already there stops the run before anything is rented."""

    def __init__(self, stop_file: Path | None, guard: _Guard, every: float):
        self.path, self.guard, self.every = (Path(stop_file) if stop_file else None), guard, every
        self.done = threading.Event()
        self.thread = None

    def start(self) -> None:
        if self.path is None:
            return
        if self.path.exists():
            self.guard.stop_asked = True
            return
        if signal.SIGINT not in self.guard.old:
            return  # the guard holds no Ctrl+C here (not the main thread), so a Ctrl+C would end the job unguarded
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self) -> None:
        while not self.done.wait(self.every):
            if self.path.exists():
                self.guard.say("a stop was asked for (stop file): the box will be deleted")
                _thread.interrupt_main()  # the guard's Ctrl+C handler runs in the main thread
                return

    def end(self) -> None:
        """Called once the steps are over: a stop that comes during the delete is only noted, as a signal is."""
        self.done.set()
        if self.thread is not None:
            self.thread.join()


def _on_stack(frame, code) -> bool:
    while frame is not None:
        if frame.f_code is code:
            return True
        frame = frame.f_back
    return False


def check_secrets(secrets: dict[str, str]) -> None:
    for name in secrets:
        if not SECRET_NAME.fullmatch(name) or SECRET_REFUSED.fullmatch(name):
            raise BoxError(f"{name!r} cannot be a secret name: use capitals, digits and _, and not a shell setting")


def run_box(command: str, *, secrets: dict[str, str] | None = None, vultr: Vultr | None = None, ssh_class=Ssh,
            make_keys=keygen, region: str = REGION, plan: str = PLAN, os_id: int = OS_ID, user: str = USER,
            up_timeout: float = 900, cmd_timeout: float = 1800, gone_timeout: float = 180, poll: float = 5,
            unseen_wait: float = 15, unseen_tries: int = 3, out=None, err=None, now: datetime | None = None, token: str | None = None,
            agent_runner: str | None = None, limit: int | None = None, files: bytes | None = None,
            expose: Path | None = None, stop_file: Path | None = None, packages: list[str] | None = None) -> Result:
    """Rent a box, run command on it as `user`, delete it, confirm it is gone. Never raises for a failed step: the
    result says what happened. The delete runs whatever happens before it. agent_runner: see cloud_config. Raises
    BoxError only before anything is rented: a bad secret name, or a limit (minutes the sweep lets the box live)
    shorter than the timeouts need.

    files (HQ #216): bytes that reach the box with the command, in $HOME/box-files, named by $BOX_FILES.
    expose (HQ #216): a folder on this machine that holds the way in while the command runs: `host`, `user`, `key`
    (a copy of this run's client key, mode 600), `known_hosts` and `label`. They are written once ssh answers with this
    run's host key, and removed before the box is deleted, whatever happens.
    stop_file (HQ #216): a file whose appearing asks the run to stop, as Ctrl+C does: the box is deleted. It is
    looked for at most a second apart. It is the stop for a run started with no console, which no signal can reach
    on Windows.
    packages (HQ #222): plain package names first boot installs as root before the command starts. The command gets
    packages_time() more seconds for it. One that does not install ends the run with PACKAGES_FAILED; the box is
    deleted."""
    secrets = dict(secrets or {})
    check_secrets(secrets)
    packages = list(packages or [])
    check_packages(packages)
    cmd_timeout = cmd_timeout + packages_time(packages)
    limit = box_limit(limit, up_timeout=up_timeout, cmd_timeout=cmd_timeout, gone_timeout=gone_timeout,
                      unseen_wait=unseen_wait, unseen_tries=unseen_tries)
    redact = redactor(secrets)
    vultr = vultr or Vultr()
    out = out or sys.stdout
    err = err or sys.stderr
    started = time.monotonic()
    label, tags = mark(now or datetime.now(timezone.utc), token or _random.token_hex(6), limit)
    res = Result(code=1, output="", gone=False, label=label, box_id=None)
    chunks: list[str] = []

    def say(msg: str) -> None:
        line = redact(f"box: {msg}")
        res.log.append(line)
        try:
            print(line, file=err, flush=True)
        except (OSError, ValueError, RuntimeError):
            pass  # the terminal closed, or a signal's message cut into this one: go on deleting

    def on_line(text: str) -> None:
        text = redact(text)
        chunks.append(text)
        try:
            out.write(text)
            out.flush()
        except (OSError, ValueError):
            pass

    def on_err(text: str) -> None:
        if text.strip():
            say("ssh: " + text.rstrip())

    work: Path | None = None
    asked = False  # a create was sent, so a box may exist

    def body() -> None:
        """The job's own steps. Only while this runs does a signal become KeyboardInterrupt (see _Guard)."""
        nonlocal work, asked
        if guard.stop_asked:
            raise KeyboardInterrupt
        work = Path(tempfile.mkdtemp(prefix="box-"))
        keys = make_keys(work)
        say(f"renting {plan} in {region} as {label}"
            + (f", with {_count(len(packages), 'system package')} at first boot" if packages else ""))
        asked = True
        inst = vultr.create(label=label, tags=tags, region=region, plan=plan, os_id=os_id,
                            userdata=cloud_config(keys, user, agent_runner, packages))
        res.box_id = inst.get("id") or None
        if not res.box_id:
            raise VultrError("vultr-cli instance create gave no instance id")
        deadline = time.monotonic() + up_timeout
        ip = _wait_active(vultr, res.box_id, deadline, poll)
        say(f"up at {ip} after {time.monotonic() - started:.0f} s; waiting for ssh")
        known = work / "known_hosts"
        known.write_text(f"{ip} {' '.join(keys.host_public.split()[:2])}\n", encoding="utf-8")
        ssh = ssh_class(keys, known, ip, user)
        _wait_ssh(ssh, deadline, poll)
        say(f"ssh answered with this run's host key after {time.monotonic() - started:.0f} s; running as {user}")
        if expose is not None:
            _expose(Path(expose), ip=ip, user=user, keys=keys, known=known, label=label)
        res.code = ssh.run(payload(command, secrets, files, bool(packages)), cmd_timeout, on_line, on_err)
        if res.code == ROOT_REFUSED:
            res.error = "the command would have run as root"
        elif res.code == PACKAGES_FAILED and packages:
            said = [ln for ln in res.log if "did not install" in ln]
            if said:
                res.error = said[-1].split("box: ", 2)[-1]
        say(f"command exited {res.code}")

    with _Guard(say, body.__code__) as guard:
        watch = _StopWatch(stop_file, guard, min(poll, 1.0))
        try:
            watch.start()
            body()
        except BoxTimeout as e:
            res.code, res.error = TIMED_OUT, redact(str(e))
            say(f"timed out: {res.error}")
        except KeyboardInterrupt:
            res.code, res.error = INTERRUPTED, "interrupted"
            say("interrupted")
        except VultrRefused as e:
            asked = asked and res.box_id is not None
            res.code, res.error = 1, str(e)
            say(f"failed: {res.error}")
        except Exception as e:  # noqa: BLE001 - any failure still deletes the box
            res.code, res.error = 1, redact(f"{type(e).__name__}: {e}" if not isinstance(e, BoxError) else str(e))
            say(f"failed: {res.error}")
        finally:
            guard.cleaning = True
            try:
                # inside the net (HQ #216): a stop that lands here, or a failure clearing the way in, never skips the
                # delete below
                try:
                    watch.end()
                finally:
                    if expose is not None:
                        _unexpose(Path(expose), say)
            except BaseException as e:  # noqa: BLE001 - note it and go on to the delete
                say(f"the stop watch or the way in could not be cleared ({type(e).__name__}: {e}); "
                    "deleting the box anyway")
            try:
                if asked:
                    res.gone = cleanup(vultr, label, res.box_id, timeout=gone_timeout, poll=poll, say=say,
                                       unseen_wait=unseen_wait, unseen_tries=unseen_tries)
                else:
                    res.gone = True
                    say("no box was asked for, so there is nothing to delete")
            except BaseException as e:  # noqa: BLE001 - cleanup catches its own errors; this is the last net
                res.gone = False
                _not_gone(say, label, [res.box_id] if res.box_id else [],
                          f"the cleanup stopped ({type(e).__name__}: {e})")
            finally:
                if work is not None:
                    shutil.rmtree(work, ignore_errors=True)
    res.output = "".join(chunks)
    res.seconds = time.monotonic() - started
    say(f"done in {res.seconds / 60:.1f} min")
    return res


EXPOSED = ("host", "user", "key", "known_hosts", "label")
# Python here: 3.10 or newer. Before 3.10 the stop file's Ctrl+C (_thread.interrupt_main) could come as a bare
# KeyboardInterrupt past the guard. main() refuses an older one before anything is rented (HQ #216).
PY_MIN = (3, 10)


def _expose(folder: Path, *, ip: str, user: str, keys: Keys, known: Path, label: str) -> None:
    """Write the way in to a live box (HQ #216): only this machine's user may read it."""
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    # bytes, never text: on Windows text mode would turn each line end of the key into CRLF, which ssh refuses
    texts = {"host": (ip + "\n").encode("ascii"), "user": (user + "\n").encode("ascii"),
             "key": keys.client_key.read_bytes(), "known_hosts": known.read_bytes(),
             "label": (label + "\n").encode("ascii")}
    for name in ("key", "known_hosts", "user", "label", "host"):  # host last: a reader that sees it sees the rest
        tmp = folder / (name + ".new")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(texts[name])
        os.replace(tmp, folder / name)


def _unexpose(folder: Path, say) -> None:
    """Remove the way in, and the stop file in its folder (spent: a stale one would stop the next run there)."""
    # host first: no reader starts on a dying box
    for name in ("host",) + tuple(n for n in EXPOSED if n != "host") + ("stop",):
        for p in (folder / name, folder / (name + ".new")):
            try:
                p.unlink()
            except FileNotFoundError:
                pass
            except OSError as e:
                say(f"could not remove {p} ({e})")


def _wait_active(vultr: Vultr, iid: str, deadline: float, poll: float) -> str:
    last = ""
    while True:
        try:
            inst = vultr.get(iid)
            ip = inst.get("main_ip") or ""
            if inst.get("status") == "active" and ip and ip != "0.0.0.0":
                return ip
            last = f"status {inst.get('status')}, ip {ip or 'none'}"
        except VultrError as e:
            last = str(e)
        if time.monotonic() >= deadline:
            raise BoxTimeout(f"the box was not up in time ({last})")
        time.sleep(poll)


def _wait_ssh(ssh: Ssh, deadline: float, poll: float) -> None:
    last = ""
    while True:
        ok, said = ssh.probe()
        if ok:
            return
        last = said or last
        if time.monotonic() >= deadline:
            hint = " The host key never matched the one this run made." if "host key" in last.lower() else ""
            raise BoxTimeout(f"ssh did not answer in time ({last or 'no answer'}).{hint}")
        time.sleep(poll)


def cleanup(vultr: Vultr, label: str, box_id: str | None, *, timeout: float, poll: float, say,
            unseen_wait: float = 15, unseen_tries: int = 3) -> bool:
    """Delete this run's box and confirm with Vultr that it is gone. A server is this run's only when its id is the
    one create returned, or its label is this run's unique label. Nothing else in the account is touched.

    When create gave no id (it failed or timed out after the request went out), the box may show up in the list
    late, so it is called gone only after `unseen_tries` empty lists, `unseen_wait` seconds apart. No error from any
    call stops this: a failure only means the box is not confirmed gone, and the banner says so."""
    def ours(s):
        return (box_id is not None and s.get("id") == box_id) or s.get("label") == label

    def listed() -> list[dict]:
        return [s for s in vultr.list() if ours(s) and s.get("id")]

    def delete(iid: str, loud: bool) -> None:
        try:
            vultr.delete(iid)
            if loud:
                say(f"deleted {iid}")
        except Exception as e:  # noqa: BLE001 - a failed delete is retried, then the list decides
            if loud:
                say(f"delete {iid}: {e or type(e).__name__}")

    tried: set[str] = set()
    targets = {box_id} if box_id else set()
    try:
        targets |= {s["id"] for s in listed()}
    except Exception as e:  # noqa: BLE001
        say(f"could not list the account before deleting: {e or type(e).__name__}")
    for iid in sorted(targets):
        tried.add(iid)
        delete(iid, loud=True)
    need = 1 if box_id else max(1, unseen_tries)
    empties, last, left = 0, "", None
    deadline = time.monotonic() + timeout
    while True:
        try:
            left = listed()
        except Exception as e:  # noqa: BLE001
            left, last = None, str(e) or type(e).__name__
        if left == []:
            empties += 1
            if empties >= need:
                say(f"confirmed with Vultr: no server labelled {label} is left" + (f" (id {box_id})" if box_id else ""))
                return True
            say(f"Vultr lists no server labelled {label}, but create gave no id, so it may still appear: "
                f"looking again in {unseen_wait:g} s ({empties} of {need})")
            time.sleep(unseen_wait)
            continue
        if left:
            empties = 0
        for s in left or []:
            if s["id"] not in tried:  # it showed up late: delete it now, and give it the full time to go
                tried.add(s["id"])
                delete(s["id"], loud=True)
                deadline = max(deadline, time.monotonic() + timeout)
        if time.monotonic() >= deadline:
            break
        time.sleep(poll)
        for s in left or []:
            delete(s["id"], loud=False)
    ids = sorted({s["id"] for s in (left or [])} | tried)
    why = f"Vultr still lists it ({', '.join(ids)})" if left else f"the account could not be listed ({last})"
    _not_gone(say, label, ids, why)
    return False


def _not_gone(say, label: str, ids: list[str], why: str) -> None:
    banner = "!" * 72
    for line in (banner, f"BOX NOT CONFIRMED GONE: {label}. {why}.",
                 "It costs money until it is deleted. Delete it by hand now:",
                 *(f"    vultr-cli instance delete {i}" for i in ids),
                 *(() if ids else (f"    find the server labelled {label} in `vultr-cli instance list` and delete it",)),
                 "and check that `vultr-cli instance list` no longer shows the label.", banner):
        say(line)


# ---------------------------------------------------------------- the agent step

def check_pick(model: str, effort: str) -> None:
    """A model and an effort as claude takes them, so neither can carry an option or a shell word. Raises BoxError."""
    for what, value in (("model", model), ("effort", effort)):
        if not PICK_NAME.fullmatch(value or ""):
            raise BoxError(f"{value!r} is not a {what} name")


def agent_command(prompt: str, model: str = MODEL, effort: str = EFFORT) -> str:
    """Install Claude Code with its official script and run it headless with only the Bash tool, at the model and
    effort named (HQ #238). Its input is closed by REMOTE. The token comes as the secret CLAUDE_CODE_OAUTH_TOKEN."""
    check_pick(model, effort)
    return (
        "set -e\n"
        "curl -fsSL https://claude.ai/install.sh -o \"$HOME/claude-install.sh\"\n"
        "bash \"$HOME/claude-install.sh\" >\"$HOME/claude-install.log\" 2>&1 || { tail -n 20 \"$HOME/claude-install.log\"; exit 1; }\n"
        "export PATH=\"$HOME/.local/bin:$PATH\"\n"
        f"claude -p {shlex.quote(prompt)} --allowedTools Bash --model {shlex.quote(model)} --effort {shlex.quote(effort)}\n"
    )


# ---------------------------------------------------------------- the command line

def add_package_options(p: argparse.ArgumentParser) -> None:
    """--package and --packages-file (HQ #222), for box.py and job.py alike."""
    p.add_argument("--package", action="append", default=[], metavar="NAME",
                   help="a system package (apt) the box's first boot installs as root before the command (repeat)")
    p.add_argument("--packages-file", type=Path, metavar="FILE",
                   help="a file of system package names, by spaces or lines; # starts a note")


def packages_from(a) -> list[str]:
    """The packages a command line asks for, checked, in order, each once. Raises BoxError."""
    names = list(a.package)
    if a.packages_file is not None:
        try:
            names += read_packages(a.packages_file)
        except (OSError, UnicodeDecodeError) as e:
            raise BoxError(f"cannot read the packages file ({e})") from None
    names = list(dict.fromkeys(names))
    check_packages(names)
    return names


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="box.py", description="Rent a Vultr box, run one command on it, delete it.")
    sub = ap.add_subparsers(dest="mode", required=True)
    for mode in ("run", "agent"):
        p = sub.add_parser(mode)
        if mode == "run":
            p.add_argument("--cmd", required=True, help="the shell command to run on the box")
        else:
            p.add_argument("--prompt", required=True, help="what to ask the agent on the box")
            p.add_argument("--model", default=MODEL, help=f"claude's model on the box (default {MODEL})")
            p.add_argument("--effort", default=EFFORT, help=f"claude's effort on the box (default {EFFORT})")
        p.add_argument("--secret", action="append", default=[], metavar="NAME",
                       help="pass this environment variable to the command, on ssh's input (repeat)")
        p.add_argument("--region", default=REGION)
        p.add_argument("--plan", default=PLAN)
        p.add_argument("--os", type=int, default=OS_ID, dest="os_id")
        p.add_argument("--timeout", type=float, default=1800, help="seconds the command may run")
        p.add_argument("--up-timeout", type=float, default=900, help="seconds to rent the box and reach ssh")
        p.add_argument("--limit", type=int, default=None, metavar="MINUTES",
                       help=f"minutes the sweep lets this box live (default {DEFAULT_LIMIT_MIN}, "
                            f"or longer when the timeouts need it; at most {MAX_LIMIT_MIN})")
        add_package_options(p)
    a = ap.parse_args(argv)

    if sys.version_info < PY_MIN:
        print(f"box: needs Python {PY_MIN[0]}.{PY_MIN[1]} or newer; this is {sys.version.split()[0]}. "
              "Nothing was rented.", file=sys.stderr)
        return 2
    names = list(dict.fromkeys(a.secret + (["CLAUDE_CODE_OAUTH_TOKEN"] if a.mode == "agent" else [])))
    missing = [t for t in ("vultr-cli", "ssh", "ssh-keygen") if not shutil.which(t)]
    if missing:
        print(f"box: not installed here: {', '.join(missing)}. Nothing was rented.", file=sys.stderr)
        return 2
    unset = [n for n in ["VULTR_API_KEY"] + names if not os.environ.get(n)]
    if unset:
        print(f"box: not set in the environment: {', '.join(unset)}. Nothing was rented.", file=sys.stderr)
        return 2
    secrets = {n: os.environ[n] for n in names}
    try:
        packages = packages_from(a)
        check_secrets(secrets)
        box_limit(a.limit, up_timeout=a.up_timeout, cmd_timeout=a.timeout + packages_time(packages))
        if a.mode == "agent":
            check_pick(a.model, a.effort)
    except BoxError as e:
        print(f"box: {e}. Nothing was rented.", file=sys.stderr)
        return 2
    if a.mode == "run":
        # A command typed or built on Windows can carry CR line ends, which bash on the box refuses
        # (`set: -: invalid option`). No shell command needs a CR, so they go.
        command = a.cmd.replace("\r\n", "\n").replace("\r", "\n")
        if command != a.cmd:
            print("box: the command's CR line ends were made plain line ends", file=sys.stderr)
    else:
        command = agent_command(a.prompt, a.model, a.effort)
        print(f"box: agent model={a.model} effort={a.effort}", file=sys.stderr, flush=True)
    res = run_box(command, secrets=secrets, region=a.region, plan=a.plan, os_id=a.os_id,
                  up_timeout=a.up_timeout, cmd_timeout=a.timeout, limit=a.limit, packages=packages)
    return res.code if res.gone else GONE_NOT_CONFIRMED


if __name__ == "__main__":
    sys.exit(main())
