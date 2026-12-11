"""Remote builders (HQ #40): start a builder on another machine over SSH, and watch it from here.

    python remote.py start  --machine studio --run <run folder> --id t-24 --worktree <folder on the machine> --brief <brief file>
                            --launcher claude-me --model opus --effort high [--role builder] [--model-reason z] [--doms-word]
    python remote.py status --machine studio --run <run folder> --id t-24

The machine's SSH alias comes from its HQ profile (machines/<name>.md, the "SSH alias" row). This file holds no machine details.
start checks the pick against the routing table in <run folder>/BUILD-RULES.md, as start-builder.ps1 does. It then copies
BUILD-RULES.md, coordinator.txt, run-state.json and the coordinate scripts into a mirror run folder on the machine,
~/.coordinate/<run folder name>, with every path of the run folder (and of the scripts) in them and in the brief turned into the
mirror's. It starts `<launcher> -p` in the worktree with the brief on stdin, logs to logs/<id>-<n>.log there, and prints the PID.
It refuses while a builder for that id still runs there. The launcher must start claude by exec, as the account launchers
do, because the alive check looks for "claude" in the PID's command line. To restart a builder (a usage limit, a death), run start again.
status prints whether that PID is alive, the last lines of its log and its .err file, and copies reports/<id>.md and
handovers/<id>-*.md back into the run folder here when they are new or changed. It also sends coordinator.txt over again.

A box (HQ #216): --machine box starts the builder on a fresh rented box, through skills/box/job.py, run here in the
background. The box clones the repo itself, so it takes --repo and --commit (and --base, default --commit) in place of
--worktree and --launcher, and the keys job.py needs come from this machine's environment:

    python remote.py start  --machine box --run <run folder> --id t-24 --brief <brief file> --repo OWNER/NAME
                            --commit <integration branch> [--base BRANCH] [--timeout 10800] --model opus --effort high
                            [--plan vc2-4c-8gb] [--package NAME ...] [--packages-file FILE] ...
    python remote.py status --machine box --run <run folder> --id t-24
    python remote.py stop   --machine box --run <run folder> --id t-24 [--wait 300]

The mirror run folder is the job's shared folder, at /tmp/box-share on the box; its files sent from here are kept in
~/.coordinate/<run folder name>/box/<id>/ with the log and the way in to the live box. status reads the builder's
report and handovers over SSH while the box lives, and from the files that came back once it is gone, and names the
pull request. stop asks job.py to end (a stop file it looks for, and SIGTERM where there are signals), and job.py
deletes the box; when job.py is proved gone (its done marker, or the system's word on the PID) and left its way in
behind, stop, or the next start, deletes that box by its label. On no proof nothing is deleted or started. The box
is also deleted when the pull request is up or the job fails; the sweep (HQ #213) deletes one a crash left behind.
--plan (the box's Vultr size) and the system packages (HQ #222) go to job.py as they are; a run takes them from the
project's machine file. status shows the plan.
"""
import argparse
import base64
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

def _load_hq_paths():
    import importlib.util
    here = Path(__file__).resolve().parent
    for folder in (here, *here.parents):
        cand = folder / "hq_paths.py"
        if cand.is_file():
            spec = importlib.util.spec_from_file_location("hq_paths", cand)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise ImportError("hq_paths.py is missing; keep it in the plugin skills/ folder, or copy it beside this script")


hq_paths = _load_hq_paths()

sys.path.insert(0, str(Path(__file__).parent))
import run  # noqa: E402

HERE = Path(__file__).resolve().parent
WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
SCRIPTS = ("run.py", "page.py", "kit.py", "style.css", "featuremap.py", "older.py", "prose.py", "chartline.py", "tier.py")  # tier.py: the report's Test line (HQ #225); what run.py needs at import and for pick/report; page.py reads style.css; a builder runs it on itself (HQ #23)
UIUX_PROJECT = HERE.parent.parent / "ui-ux" / "project.py"  # tier.py imports it; it goes beside tier.py (HQ #225)
HQ_PATHS = HERE.parent / "hq_paths.py"  # needed by page.py and run.py to find charts and machines
COPIED = ("BUILD-RULES.md", "coordinator.txt", "run-state.json")
# alive: the saved PID runs and is a claude process, so a PID reused after a reboot is not taken for the builder.
# Where `ps -o` is missing (Git Bash, in the tests), kill -0 alone decides.
HEAD = r'''set -u
alive() {
  P=$(cat "$R/pids/$ID" 2>/dev/null)
  [ -n "$P" ] && kill -0 "$P" 2>/dev/null || return 1
  c=$(ps -o command= -p "$P" 2>/dev/null) || return 0
  case "$c" in *claude*) return 0 ;; *) return 1 ;; esac
}
'''


def ssh(alias, script, bash=None):
    """Run a bash script on the machine. Bytes, so Windows does not turn its line ends into CRLF. Tests replace this.
    bash: the Windows path of Git Bash on a Windows machine (its profile's "Bash for builders" row), whose SSH shell is
    PowerShell; None runs plain `bash -s`."""
    there = "& '%s' -s" % bash if bash else "bash -s"
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", alias, there],
                       input=script.encode("utf-8"), capture_output=True, timeout=120)
    out, err = r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")
    if r.returncode:
        said = [ln for ln in (out + "\n" + err).splitlines() if ln.strip()]
        refused = [ln[len("REFUSED: "):] for ln in said if ln.startswith("REFUSED: ")]
        raise ValueError((refused or said or ["ssh exit %d" % r.returncode])[-1])
    return out


def alias(machine, hq=None):
    """The SSH alias in the machine's HQ profile, from its "SSH alias" table row."""
    if hq is None:
        hq = hq_paths.hq_root()
    if not WORD.fullmatch(machine):
        raise ValueError("machine %r is not a profile name" % machine)
    prof = Path(hq) / "machines" / (machine + ".md")
    if not prof.exists():
        raise ValueError("no machine profile %s: a builder machine needs one" % prof)
    for line in prof.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) > 1 and cells[0].lower() == "ssh alias":
            m = re.search(r"`([^`\s]+)`", cells[1])
            if m:
                return m.group(1)
    raise ValueError("%s has no SSH alias row in its How to reach it table" % prof)


WIN_BASH = re.compile(r"[A-Za-z]:\\[^`'\"|&;$]*\\bash\.exe")


def windows_bash(machine, hq=None):
    """The Windows path of Git Bash from the profile's "Bash for builders" row (HQ #226), or None for a machine whose SSH
    shell is bash. On Windows, OpenSSH kills everything a session started when it ends, so `nohup ... &` dies there."""
    prof = Path(hq if hq is not None else hq_paths.hq_root()) / "machines" / (word(machine, "machine") + ".md")
    for line in prof.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) > 1 and cells[0].lower() == "bash for builders":
            m = re.search(r"`([^`]+)`", cells[1])
            if not m or not WIN_BASH.fullmatch(m.group(1)):
                raise ValueError("%s: the Bash for builders row must hold a Windows path to bash.exe in backticks" % prof)
            return m.group(1)
    return None


# On Windows the builder is started through WMI, so it is not in the SSH session's job and outlives it. WMI starts it
# with no environment from us, so every value goes on its command line; each is a word or a C:/ path, never a quote.
WIN_RUN = r"""#!/bin/bash
R=$1; ID=$2; L=$3; WT=$4; LAUNCHER=$5; MODEL=$6; EFFORT=$7
export PATH="$HOME/.local/bin:$PATH"
cd "$WT" || { echo "no folder $WT" >> "$L.err"; exit 3; }
echo $$ > "$R/pids/$ID"
exec "$LAUNCHER" -p --permission-mode auto --model "$MODEL" --effort "$EFFORT" < "$L.brief" >> "$L" 2>> "$L.err"
"""
WIN_WMI = r"""$q = [char]34
$c = $q + $env:CB_BASH + $q
foreach ($a in $env:CB_ARGS.Split('|')) { $c += ' ' + $q + $a + $q }
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine = $c}
'WMI ' + $r.ReturnValue
"""
WIN_WMI_B64 = base64.b64encode(WIN_WMI.encode("utf-16-le")).decode()


def home_of(where, bash):
    """The home folder there. On Windows as C:/Users/..., which both Git Bash and Windows programs read."""
    return ssh(where, ('cygpath -m "$HOME"\n' if bash else 'printf %s "$HOME"\n'), bash=bash).strip()


def word(value, what):
    if not WORD.fullmatch(value or ""):
        raise ValueError("%s %r must be one word of letters, digits, dots, dashes and underscores" % (what, value))
    return value


def head(mirror, tid):
    return HEAD + "R=%s\nID=%s\n" % (shlex.quote(mirror), shlex.quote(tid))


def mirror_of(home, run_dir):
    return "%s/.coordinate/%s" % (home, word(Path(run_dir).resolve().name, "run folder name"))


def swap(text, pairs):
    """Each local path, written with / or \\ and in any case (Windows paths ignore case), turned into its mirror path.
    The rest of the path after it gets / too: C:\\run\\reports\\t-1.md becomes <mirror>/reports/t-1.md."""
    for local, there in pairs:
        for spelling in {str(local).replace("\\", "/"), str(local).replace("/", "\\")}:
            text = re.sub(re.escape(spelling) + r"(?![A-Za-z0-9._-])((?:[\\/][^\s`'\"<>|\\/]*)*)", lambda m: there + m.group(1).replace("\\", "/"), text, flags=re.I)
    return text


def put(text, dest):
    return "printf %%s %s | base64 -d > %s || { echo \"REFUSED: could not write %s there\"; exit 3; }\n" % (
        base64.b64encode(text.encode("utf-8")).decode(), dest, dest.replace('"', ""))


def start(a):
    rules = Path(a.run) / "BUILD-RULES.md"
    run.check_pick(run.routing(rules), a.role, a.model, a.effort, (a.model_reason or "").strip(), a.doms_word)
    word(a.id, "--id")
    word(a.launcher, "--launcher")
    if not a.worktree.strip():
        raise ValueError("--worktree is empty")
    brief = run.check_brief(Path(a.brief).read_text(encoding="utf-8-sig"))
    where, bash = alias(a.machine), windows_bash(a.machine)
    home = home_of(where, bash)
    mirror = mirror_of(home, a.run)
    pairs = [(Path(a.run).resolve(), mirror), (HERE, mirror + "/scripts")]
    wt = '"$HOME"/' + shlex.quote(a.worktree[2:]) if a.worktree.startswith("~/") else shlex.quote(a.worktree)
    s = head(mirror, a.id) + "WT=%s\n" % wt
    s += 'cd "$WT" 2>/dev/null || { echo "REFUSED: no folder $WT on the machine"; exit 3; }\n'
    s += 'if alive; then echo "REFUSED: a builder for $ID is still running there (PID $P)"; exit 3; fi\n'
    s += 'mkdir -p "$R/logs" "$R/pids" "$R/reports" "$R/handovers" "$R/scripts"\n'
    # an old report there would come back at the next status and end the wait for the fresh builder; the copy here is kept
    s += 'rm -f "$R/reports/$ID.md"\n'
    for name in COPIED:
        if (Path(a.run) / name).exists():
            s += put(swap((Path(a.run) / name).read_text(encoding="utf-8-sig"), pairs), '"$R/%s"' % name)
    for name in SCRIPTS:
        s += put((HERE / name).read_text(encoding="utf-8"), '"$R/scripts/%s"' % name)
    if UIUX_PROJECT.is_file():
        s += put(UIUX_PROJECT.read_text(encoding="utf-8"), '"$R/scripts/project.py"')
    if HQ_PATHS.is_file():
        s += put(HQ_PATHS.read_text(encoding="utf-8"), '"$R/scripts/hq_paths.py"')
    s += 'n=1; while [ -e "$R/logs/$ID-$n.log" ]; do n=$((n+1)); done\nL="$R/logs/$ID-$n.log"\n'
    s += put(swap(brief, pairs), '"$L.brief"')
    line = "start-builder: model=%s effort=%s machine=%s" % (a.model, a.effort, a.machine)
    if (a.model_reason or "").strip():
        line += " reason=" + " ".join(a.model_reason.split())
    s += "printf '%%s\\n' %s > \"$L\"\n" % shlex.quote(line)
    if bash:
        word(a.model, "--model")
        word(a.effort, "--effort")
        s += put(WIN_RUN, '"$R/scripts/start-builder.sh"')
        s += 'rm -f "$R/pids/$ID"; : > "$L.err"\n'
        s += 'W=$(CB_BASH=%s CB_ARGS="$(cygpath -m "$R/scripts/start-builder.sh")|$R|$ID|$L|$(cygpath -m "$WT")|%s|%s|%s" ' % (
            shlex.quote(bash), a.launcher, a.model, a.effort)
        s += 'powershell.exe -NoProfile -NonInteractive -EncodedCommand %s </dev/null)\n' % WIN_WMI_B64
        s += 'for i in $(seq 1 60); do [ -s "$R/pids/$ID" ] && break; sleep 0.25; done\n'
        s += '[ -s "$R/pids/$ID" ] || { echo "REFUSED: the builder did not start ($W); see $L.err"; exit 3; }\n'
        s += 'P=$(cat "$R/pids/$ID")\necho "$L" > "$R/pids/$ID.log"\necho "STARTED $P $L"\n'
    else:
        # nohup and every stream redirected, so the builder outlives this SSH session
        s += 'nohup %s -p --permission-mode auto --model %s --effort %s < "$L.brief" >> "$L" 2> "$L.err" &\n' % (
            shlex.quote(a.launcher), shlex.quote(a.model), shlex.quote(a.effort))
        s += 'echo $! > "$R/pids/$ID"\necho "$L" > "$R/pids/$ID.log"\necho "STARTED $! $L"\n'
    out = [ln for ln in ssh(where, s, bash=bash).splitlines() if ln.startswith("STARTED ")]
    if not out:
        raise ValueError("the machine did not say the builder started")
    pid, log = out[-1].split(" ", 2)[1:]
    print("%s on %s: PID %s, log %s" % (a.id, a.machine, pid, log))


def status(a):
    word(a.id, "--id")
    where, bash = alias(a.machine), windows_bash(a.machine)
    home = home_of(where, bash)
    mirror = mirror_of(home, a.run)
    s = head(mirror, a.id)
    s += '[ -f "$R/pids/$ID" ] || { echo "REFUSED: no builder for $ID was started there"; exit 3; }\n'
    coord = Path(a.run) / "coordinator.txt"
    if coord.exists():  # a take-over changes the name, and the builder reads it again for each message
        s += put(coord.read_text(encoding="utf-8-sig"), '"$R/coordinator.txt"')
    s += 'if alive; then echo "alive=yes pid=$P"; else echo "alive=no pid=$P"; fi\n'
    s += 'L=$(cat "$R/pids/$ID.log"); echo "log=$L"\n'
    # each log line gets "| " first, so a builder's line can never pass for a FILE line below
    s += 'echo "--- log, last lines"; tail -n 5 "$L" 2>/dev/null | sed "s/^/| /"; echo "--- err, last lines"; tail -n 5 "$L.err" 2>/dev/null | sed "s/^/| /"\n'
    s += 'for f in "$R/reports/$ID.md" "$R/handovers/$ID"-[0-9]*.md; do [ -f "$f" ] && printf "FILE %s %s\\n" "${f#$R/}" "$(base64 < "$f" | tr -d "\\n")"; done; true\n'
    for ln in ssh(where, s, bash=bash).splitlines():
        if not ln.startswith("FILE "):
            print(ln)
            continue
        _, rel, data = (ln.split(" ", 2) + [""])[:3]
        take(a.run, a.id, rel, base64.b64decode(data))


def take(run_dir, tid, rel, body):
    """Copy one of the ticket's files into the run folder here, when it is new or changed."""
    # exactly this ticket's files: the glob there also catches t-1-2-1.md (ticket t-1-2) for t-1, and nothing may climb out
    if not re.fullmatch(r"reports/%s\.md|handovers/%s-[0-9]+\.md" % (re.escape(tid), re.escape(tid)), rel):
        return
    dest = Path(run_dir) / rel
    if not dest.exists() or dest.read_bytes() != body:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        print("copied " + rel)


# ---------------------------------------------------------------- a builder on a box (HQ #216)

BOX = "box"
BOX_DIR = HERE.parent / "box"  # the box skill: box.py (the SSH options) and job.py
BOX_JOB = BOX_DIR / "job.py"
BOX_SHARE = "/tmp/box-share"  # job.SHARE_PATH: where the shared folder (the mirror run folder) is on the box
BOX_TIMEOUT = 10800  # seconds the builder may work on the box; job.py adds its own time for the clone, push and PR
BOX_KEYS = ("VULTR_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "GITHUB_TOKEN_BOX")
BOX_TOOLS = ("vultr-cli", "ssh", "ssh-keygen")
FILE_MAX = 1_000_000  # the most one report or handover may be, in bytes, to be copied here
FILES_MAX = 4_000_000  # the most a status copies in all, in bytes, the report first
HANDOVERS_MAX = 20  # a status reads only this many of the ticket's handovers, the highest numbers
LOG_HEAD, LOG_TAIL = 65_536, 1_000_000  # status reads only the start and the end of job.py's log, in bytes
LINE_MAX = 500  # characters of each log line status prints
WINDOWS = os.name == "nt"  # tests set it to try the Windows path with fakes
ENDED = "ended"  # job.ENDED: the done marker job.py writes in its way in (--expose) as its last step
GONE = "BOX CONFIRMED GONE"  # stop's log line once the box job.py left is deleted: box._not_gone's opposite
SCAN_PREFIX = 200  # bytes of each log line the scan looks at: job.py's own markers are at a line's start
# The no-push rule for a builder on a box. It goes in the box brief's notes, so the build rules stay the same for
# every run (a run with no box ticket reads the same rules as before).
BOX_NOTE = ("\n\nBox notes (remote.py adds these):\n"
            "- On a box, do not push, whatever the build rules say for another machine: commit as you go on the branch "
            "you start on, and when you stop, the box pushes it and opens its pull request.\n")
# Run on the box as `box`, while the builder (the user `agent`) may still be writing: every folder and file is opened
# through the one before it, never through a link, and a pipe is never waited on. The shared folder and its reports/
# and handovers/ are box's, so the agent cannot swap them.
READ_PY = r'''
import base64, os, re, stat, sys
root, tid, most, total_max, keep = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
total = 0
try:
    top = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
except OSError:
    sys.exit(0)
for sub, pat in (("reports", re.escape(tid) + r"\.md"), ("handovers", re.escape(tid) + r"-[0-9]{1,9}\.md")):
    try:
        d = os.open(sub, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=top)
    except OSError:
        continue
    # by number: id-0009.md is 9, before id-10.md
    names = sorted((n for n in os.listdir(d) if re.fullmatch(pat, n)),
                   key=lambda n: (int(n[len(tid) + 1:-3]) if sub == "handovers" else 0, n))
    if len(names) > keep:
        print("note: %s holds %d of the ticket's files; only the last %d were read" % (sub, len(names), keep))
        names = names[-keep:]
    for name in names:
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=d)
        except OSError:
            continue
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                continue
            data, chunk = b"", b"x"
            while chunk and len(data) <= most:
                chunk = os.read(fd, 65536)
                data += chunk
        finally:
            os.close(fd)
        if len(data) > most:
            print("note: %s/%s is over %d bytes, so it was not copied" % (sub, name, most))
            continue
        if total + len(data) > total_max:
            print("note: %s/%s would take this status past %d bytes, so it was not copied" % (sub, name, total_max))
            continue
        total += len(data)
        print("FILE %s/%s %s" % (sub, name, base64.b64encode(data).decode("ascii")))
'''


def box_home(run_dir, tid):
    """This machine's folder for one box ticket: the shared folder sent, the logs, the PID and the way in."""
    return Path.home() / ".coordinate" / word(Path(run_dir).resolve().name, "run folder name") / BOX / tid


def box_profile(hq=None):
    prof = Path(hq or hq_paths.hq_root()) / "machines" / (BOX + ".md")
    if not prof.is_file():
        raise ValueError("no machine profile %s: a builder machine needs one" % prof)
    return prof


def spawn_job(argv, log, cwd):
    """Start job.py in the background, so it outlives this command; its output goes to the log, and a bundle of work
    that could not be pushed lands in cwd. Returns the PID."""
    # Windows: a console of its own with no window, so the ssh it starts opens no window either, and it outlives this
    # terminal. No signal reaches it from another console; stop asks it to end with a stop file (end_job).
    kw = {"start_new_session": True} if not WINDOWS else {
        "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    with open(log, "ab") as f:
        return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, cwd=str(cwd),
                                **kw).pid


def win_process_start(pid):
    """Windows: when the process with this PID was made (a FILETIME, as a number), or None when Windows says no
    process with this PID runs (none has it, or it has exited). Raises OSError when Windows will not say (access
    denied, a call that failed): that is not knowing, never a death. A PID reused by another program has another start
    time. Tests replace this."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    k.GetProcessTimes.argtypes = (wintypes.HANDLE,) + (ctypes.POINTER(wintypes.FILETIME),) * 4
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        err = ctypes.get_last_error()
        if err == 87:  # ERROR_INVALID_PARAMETER: no process has this PID
            return None
        raise OSError("Windows would not open PID %d (error %d)" % (pid, err))
    try:
        code = wintypes.DWORD()
        if not k.GetExitCodeProcess(h, ctypes.byref(code)):
            raise OSError("Windows would not give PID %d's exit code (error %d)" % (pid, ctypes.get_last_error()))
        if code.value != 259:  # STILL_ACTIVE
            return None
        made, ended, kernel, user = (wintypes.FILETIME() for _ in range(4))
        if not k.GetProcessTimes(h, ctypes.byref(made), ctypes.byref(ended), ctypes.byref(kernel), ctypes.byref(user)):
            raise OSError("Windows would not give PID %d's start time (error %d)" % (pid, ctypes.get_last_error()))
        return (made.dwHighDateTime << 32) | made.dwLowDateTime
    finally:
        k.CloseHandle(h)


def job_alive(pid, start=None):
    """Is the PID a running job.py? True, False, or None for not known. False only on proof that it is not: no process
    has the PID, or the one that has it is another program (another command line; on Windows another start time; or
    another user's, since job.py runs as this user and a process this user may not signal is not it). A check that
    fails is None. On Windows the proof is start, the time the process was made, saved when it was started: with no
    start (job.py is still being started, or its start time could not be read) the answer is None, never dead."""
    if WINDOWS:
        if start is None:
            return None
        try:
            return win_process_start(pid) == start
        except OSError:
            return None
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    except OSError:
        return None
    if Path("/proc/self/cmdline").exists():
        try:
            return b"job.py" in Path("/proc/%d/cmdline" % pid).read_bytes()
        except (FileNotFoundError, ProcessLookupError):
            return False  # it ended between the two looks
        except OSError:
            return None
    try:
        r = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode:
        return None  # ps found nothing, or failed: the next look tells, by os.kill
    return "job.py" in r.stdout


def ask_stop(home):
    """Write the stop file job.py looks for (stop in its --expose folder). It sends no signal, so it is safe on a
    doubt: a job.py that is gone never reads it, and the next start removes the folder."""
    way = home / "way"
    way.mkdir(mode=0o700, exist_ok=True)
    (way / "stop").write_bytes(b"stop\n")


def end_job(pid, home):
    """Ask job.py to stop. It deletes the box before it exits. The stop file (job.py's default, stop in its --expose
    folder) works everywhere, with no console: job.py looks for it at most a second apart. Where there are signals,
    SIGTERM goes too; box.py turns either into a clean stop. On Windows no signal is sent: none reaches a process
    with a console of its own, and a PID is never signalled on the strength of a check."""
    ask_stop(home)
    if not WINDOWS:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass  # it ended since the check


def job_state(home):
    """(the PID of the ticket's job.py or None, and one of none, alive, ended, unknown). ended needs proof: job.py's
    done marker in its way in (ENDED: it writes it as its last step, once its box is deleted or reported not gone),
    or job_alive's proof that the PID is not job.py. Anything else that is not alive is unknown, and nothing here
    deletes a box or starts a job on an unknown."""
    pid = read_pid(home)
    if not pid:
        return None, "none"
    try:
        start = json.loads((home / "job.json").read_text(encoding="utf-8")).get("start")
    except (OSError, ValueError, AttributeError):
        start = None
    alive = job_alive(pid, start)
    if alive:
        return pid, "alive"
    if alive is False or (home / "way" / ENDED).exists():
        return pid, "ended"
    return pid, "unknown"


def running(home):
    """(the PID of the ticket's job.py, or None; and whether it still runs)."""
    pid, state = job_state(home)
    return pid, state == "alive"


def write_now(path, text):
    """Write a file whole or not at all: a reader sees the old file or the new one, never half."""
    tmp = path.with_name(path.name + ".new")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _box_module():
    if str(BOX_DIR) not in sys.path:
        sys.path.insert(0, str(BOX_DIR))
    import box  # noqa: E402
    return box


def delete_box(label, say):
    """Delete the box with this label and confirm with Vultr that it is gone, as box.py's own cleanup does. True
    when it is gone. Tests replace this."""
    box = _box_module()
    vultr = box.Vultr()
    try:
        ids = sorted(s["id"] for s in vultr.list() if s.get("label") == label and s.get("id"))
    except Exception as e:  # noqa: BLE001 - any failure leaves the box not confirmed gone, and says so
        box._not_gone(say, label, [], "the account could not be listed (%s)" % (e or type(e).__name__))
        return False
    if not ids:
        say("confirmed with Vultr: no server labelled %s is left" % label)
        return True
    # the box was made (it answered on SSH), so it had an id: one empty list is enough to call it gone
    return box.cleanup(vultr, label, ids[0], timeout=180, poll=5, say=say)


def delete_left_box(home):
    """job.py has ended, by proof (job_state). If its way in is still there, job.py never deleted its box (it was
    killed, or crashed): delete that box by its label now, then remove the way in, and write GONE in the log. A box
    not confirmed gone keeps its label for the next stop, and the log says BOX NOT CONFIRMED GONE, so status says so.
    On no proof (the job is alive or unknown) nothing is deleted, and the line says so. Returns what to add to stop's
    line."""
    way = home / "way"
    label_file = way / "label"
    pid, state = job_state(home)
    if state == "none":
        return ""  # no job.py was started here (or one is being started): its way in is not ours to clear
    if state != "ended":
        left = ""
        if label_file.exists():
            left = ", and its way in to box %s is still there" % label_file.read_text(
                encoding="utf-8", errors="replace").strip()[:80]
        return ("; it cannot be told whether job.py (PID %d) still runs%s, so no box was deleted by its label. "
                "Run stop again; if job.py is gone for sure, delete the box by hand by its label" % (pid, left))
    if not label_file.exists():
        shutil.rmtree(way, ignore_errors=True)
        return ""
    label = label_file.read_text(encoding="utf-8", errors="replace").strip()
    if not _box_module().LABEL.fullmatch(label):
        return "; its way in names no box label (%r), so nothing was deleted: the sweep deletes a box left behind" % label[:80]
    for name in ("host", "key", "known_hosts", "user", "stop"):  # host first: no status reaches into a dying box
        (way / name).unlink(missing_ok=True)
    try:
        log = Path(json.loads((home / "job.json").read_text(encoding="utf-8"))["log"])
    except (OSError, ValueError, KeyError, TypeError):
        log = None

    def say(msg):
        line = "box: " + msg
        print(line)
        if log is not None:
            try:
                with open(log, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
            except OSError:
                pass
    say("job.py ended and left its way in to %s behind, so the box may still run: deleting it by its label" % label)
    if delete_box(label, say):
        say("%s: %s, the box job.py left" % (GONE, label))  # status takes the last of this and BOX NOT CONFIRMED GONE
        shutil.rmtree(way, ignore_errors=True)
        return "; the box it left behind is deleted"
    return "; the box it left behind is NOT CONFIRMED GONE: run stop again, or delete it by hand by its label %s" % label


def box_ssh(way, script):
    """Run a bash script on the live box as `box`, through the way in job.py exposes. Tests replace this."""
    box = _box_module()
    way = Path(way)
    keys = box.Keys(host_private="", host_public="", client_key=way / "key", client_public="")
    ssh = box.Ssh(keys, way / "known_hosts", (way / "host").read_text().strip(), (way / "user").read_text().strip())
    r = subprocess.run(ssh.argv("bash -s"), input=script.encode("utf-8"), capture_output=True, timeout=60)
    if r.returncode:
        raise ValueError(r.stderr.decode("utf-8", "replace").strip() or "ssh exit %d" % r.returncode)
    return r.stdout.decode("utf-8", "replace")


def read_pid(home):
    try:
        return int((home / "pid").read_text().strip())
    except (OSError, ValueError):
        return None


def start_box(a):
    rules = Path(a.run) / "BUILD-RULES.md"
    run.check_pick(run.routing(rules), a.role, a.model, a.effort, (a.model_reason or "").strip(), a.doms_word)
    word(a.id, "--id")
    word(a.model, "--model")
    word(a.effort, "--effort")
    if a.worktree is not None or a.launcher is not None:
        raise ValueError("a box clones the repo itself and runs Claude Code with its own token: leave out --worktree and --launcher")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+", a.repo or "") or a.repo.endswith(".git"):
        raise ValueError("--repo %r is not OWNER/NAME" % a.repo)
    for what, ref in (("--commit", a.commit), ("--base", a.base)):
        if ref is not None and (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}", ref) or ".." in ref):
            raise ValueError("%s %r is not a commit or branch name" % (what, ref))
    box_profile()
    missing = [t for t in BOX_TOOLS if not shutil.which(t)]
    if missing:
        raise ValueError("not installed here: %s. Nothing was rented" % ", ".join(missing))
    unset = [k for k in BOX_KEYS if not os.environ.get(k)]
    if unset:
        raise ValueError("not set in the environment: %s. Nothing was rented" % ", ".join(unset))
    box = _box_module()
    if a.plan is not None and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", a.plan):
        raise ValueError("--plan %r is not a Vultr plan name. Nothing was rented" % a.plan)
    try:
        packages = box.packages_from(a)
    except box.BoxError as e:
        raise ValueError("%s. Nothing was rented" % e) from None
    plan = a.plan or box.PLAN
    brief = run.check_brief(Path(a.brief).read_text(encoding="utf-8-sig"))
    home = box_home(a.run, a.id)
    pid, state = job_state(home)
    if state == "alive":
        raise ValueError("a builder for %s is still running on a box (job.py PID %d)" % (a.id, pid))
    if state == "unknown":
        raise ValueError("it cannot be told whether the builder for %s still runs on a box (job.py PID %d), so nothing "
                         "was rented. Run stop: it asks job.py to end by its stop file and waits for its done marker"
                         % (a.id, pid))
    way = home / "way"
    if (way / "label").exists():  # the last job.py left its box: delete it first, never just drop its label
        if state == "none":
            raise ValueError("an earlier way in, %s, still names a box, and no job.py for it is known here: delete the "
                             "box by hand by that label, then remove the folder. Nothing was rented" % way)
        more = delete_left_box(home)
        if (way / "label").exists():
            raise ValueError("the box the last job.py for %s left is not deleted%s. Nothing was rented" % (a.id, more))
        print("%s on box: %s" % (a.id, more.lstrip("; ")))
    for name in ("pid", "job.json"):  # this start's are written whole, job.json first, once job.py runs
        (home / name).unlink(missing_ok=True)
    # a fresh shared folder each start: an old report in it would come back at the next status and end the wait
    share = home / "share"
    shutil.rmtree(share, ignore_errors=True)
    for d in ("reports", "handovers", "scripts"):
        (share / d).mkdir(parents=True)
    (home / "logs").mkdir(exist_ok=True)
    shutil.rmtree(way, ignore_errors=True)
    way.mkdir(mode=0o700)
    os.chmod(way, 0o700)
    # the plugin's ui-ux checker goes too, so the builder runs its Feel check on the box (HQ #225); its path in the
    # brief and the rules, <plugin folder>/ui-ux/check.py, becomes the share's
    pairs = [(Path(a.run).resolve(), BOX_SHARE), (HERE, BOX_SHARE + "/scripts"), (HERE.parent.parent, BOX_SHARE + "/plugin")]
    for name in COPIED:
        if (Path(a.run) / name).exists():
            (share / name).write_text(swap((Path(a.run) / name).read_text(encoding="utf-8-sig"), pairs), encoding="utf-8")
    for name in SCRIPTS:
        shutil.copyfile(HERE / name, share / "scripts" / name)
    if UIUX_PROJECT.is_file():
        shutil.copyfile(UIUX_PROJECT, share / "scripts" / "project.py")
    if UIUX_PROJECT.parent.is_dir():
        shutil.copytree(UIUX_PROJECT.parent, share / "plugin" / "ui-ux",
                        ignore=shutil.ignore_patterns("__pycache__", "tests", "*.pyc"))
    if HQ_PATHS.is_file():
        shutil.copyfile(HQ_PATHS, share / "scripts" / "hq_paths.py")
    n = 1
    while (home / "logs" / ("%s-%d.log" % (a.id, n))).exists():
        n += 1
    log = home / "logs" / ("%s-%d.log" % (a.id, n))
    job_file = Path(str(log) + ".brief")
    job_file.write_text(swap(brief, pairs).rstrip("\n") + BOX_NOTE, encoding="utf-8")
    line = "start-builder: model=%s effort=%s machine=%s" % (a.model, a.effort, a.machine)
    if (a.model_reason or "").strip():
        line += " reason=" + " ".join(a.model_reason.split())
    log.write_text(line + "\n", encoding="utf-8")
    stamp = time.strftime("%Y%m%dt%H%M%Sz", time.gmtime())
    branch = "box/%s-%s-%s" % (a.id, stamp, os.urandom(3).hex())
    base = a.base or a.commit
    argv = [sys.executable, "-u", str(BOX_JOB), "--repo", a.repo, "--commit", a.commit, "--base", base,
            "--job-file", str(job_file), "--share", str(share), "--expose", str(way), "--branch", branch,
            "--model", a.model, "--effort", a.effort, "--timeout", str(int(a.timeout))]
    if a.plan is not None:  # with neither option, job.py is started exactly as before (HQ #222)
        argv += ["--plan", a.plan]
    if a.issue is not None:  # HQ #225: the box reads the ticket and its comments and keeps them fresh for the builder
        argv += ["--issue", str(a.issue)]
    for name in packages:
        argv += ["--package", name]
    pid = spawn_job(argv, log, home)
    meta = {"log": str(log), "branch": branch, "repo": a.repo, "base": base, "plan": plan, "packages": packages}
    note = ""
    if WINDOWS:
        try:
            meta["start"] = win_process_start(pid)  # the proof, later, that the PID is still this job.py
        except OSError:
            meta["start"] = None
        if meta["start"] is None:
            note = ("\nnote: Windows gave no start time for job.py, so status says alive=unknown until job.py "
                    "writes its done marker; stop still reaches it by its stop file")
    # job.json before pid, each whole: a reader that finds the PID finds its start time with it
    write_now(home / "job.json", json.dumps(meta))
    write_now(home / "pid", "%d\n" % pid)
    print("%s on box: PID %d, log %s, branch %s, plan %s%s%s" % (
        a.id, pid, log, branch, plan, ", " + box._count(len(packages), "system package") if packages else "", note))


def read_log(log):
    """The start and the end of job.py's log, as text: an agent can print without end, so never all of it."""
    try:
        with open(log, "rb") as f:
            size = os.fstat(f.fileno()).st_size
            head = f.read(min(size, LOG_HEAD))
            f.seek(max(size - LOG_TAIL, 0))
            tail = f.read(LOG_TAIL)
    except OSError:
        return "", ""
    if size > LOG_TAIL:
        tail = tail.split(b"\n", 1)[-1]  # the first line read may be cut
    return head.decode("utf-8", "replace"), tail.decode("utf-8", "replace")


def scan_log(home, log):
    """What job.py's own lines in the whole log say, read once. Each status reads on from where the last one stopped
    (kept in log-scan.json beside the PID), so no line can fall outside a window, however much the agent prints. Only
    the start of each line is looked at, and only job.py's own lines start at the line's start: the agent's come
    indented, so it cannot write these. Returns started and stopped (the agent's), and box: "gone" or "not gone" by
    the last BOX CONFIRMED GONE or BOX NOT CONFIRMED GONE line, or "" for neither."""
    keep = home / "log-scan.json"
    fresh = {"log": str(log), "offset": 0, "line": "", "started": False, "stopped": False, "box": ""}
    try:
        st = json.loads(keep.read_text(encoding="utf-8"))
        if not isinstance(st, dict) or st.get("log") != str(log) or not isinstance(st.get("offset"), int) \
                or not isinstance(st.get("line"), str):
            st = dict(fresh)
    except (OSError, ValueError):
        st = dict(fresh)
    try:
        f = open(log, "rb")
    except OSError:
        return fresh
    with f:
        if st["offset"] > os.fstat(f.fileno()).st_size:
            st = dict(fresh)  # the log was cut or replaced: read it again from the start
        f.seek(st["offset"])
        line = st["line"].encode("latin-1")

        def look(start):
            start = start.rstrip(b"\r")
            if start.startswith(b"box-job: agent starting"):
                st["started"] = True
            elif start.startswith(b"box-job: agent stopped"):
                st["stopped"] = True
            m = re.match(rb"box: BOX (NOT )?CONFIRMED GONE", start)
            if m:
                st["box"] = "not gone" if m.group(1) else "gone"
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            parts = chunk.split(b"\n")
            for part in parts[:-1]:
                look((line + part[:SCAN_PREFIX])[:SCAN_PREFIX])
                line = b""
            line = (line + parts[-1][:SCAN_PREFIX])[:SCAN_PREFIX]  # a line not ended yet: its start waits for its end
            st["offset"] += len(chunk)
        st["line"] = line.decode("latin-1")
    try:
        write_now(keep, json.dumps(st))
    except OSError:
        pass  # the next status reads the log again from where this one began
    return st


def agent_state(head, tail, alive, seen=None):
    """not-started, working, pushing (the agent stopped; job.py pushes, opens the pull request and deletes the box)
    or done (job.py ended after the agent started); unknown when job.py's own state is (alive None). seen: what
    scan_log found in the whole log; without it, the start and the end of the log are read. job.py's own lines start
    at the line's start; the agent's lines come indented, so it cannot write these."""
    if seen is not None:
        started, stopped = seen["started"], seen["stopped"]
    else:
        started = any(re.search(r"^box-job: agent starting", t, flags=re.M) for t in (head, tail))
        stopped = re.search(r"^box-job: agent stopped", tail, flags=re.M)
    if not started:
        return "not-started"
    if alive is None:
        return "unknown"
    if not alive:
        return "done"
    return "pushing" if stopped else "working"


def pick_names(names, tid):
    """The ticket's report, and its last HANDOVERS_MAX handovers by number: what a status copies, in order."""
    reports = [n for n in names if n == "reports/%s.md" % tid]
    pat = re.compile(r"handovers/%s-([0-9]{1,9})\.md" % re.escape(tid))
    hand = sorted((n for n in names if pat.fullmatch(n)), key=lambda n: int(pat.fullmatch(n).group(1)))
    return reports + hand[-HANDOVERS_MAX:], max(0, len(hand) - HANDOVERS_MAX)


def status_box(a):
    word(a.id, "--id")
    home = box_home(a.run, a.id)
    try:
        meta = json.loads((home / "job.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        meta = None
    pid, state = job_state(home)
    if pid is None or meta is None:
        raise ValueError("no builder for %s was started on a box" % a.id)
    alive = state == "alive"
    print("alive=%s pid=%d" % ({"alive": "yes", "ended": "no"}.get(state, "unknown"), pid))
    if state == "unknown":
        print("note: it cannot be told whether job.py still runs (no proof either way), so nothing is deleted on it")
    log = Path(meta["log"])
    head, tail = read_log(log)
    seen = scan_log(home, log)
    print("agent=" + agent_state(head, tail, {"alive": True, "ended": False}.get(state), seen))
    way = home / "way"
    if alive and (way / "host").exists():
        host = (way / "host").read_text().strip()
        print("box=up %s" % host)
        s = "set -u\npython3 -c %s %s %s %d %d %d\n" % (shlex.quote(READ_PY), shlex.quote(BOX_SHARE), shlex.quote(a.id),
                                                       FILE_MAX, FILES_MAX, HANDOVERS_MAX)
        try:
            for ln in box_ssh(way, s).splitlines():
                if ln.startswith("FILE "):
                    _, rel, data = (ln.split(" ", 2) + [""])[:3]
                    take(a.run, a.id, rel, base64.b64decode(data))
                elif re.fullmatch(r"note: .*", ln):
                    print(ln[:LINE_MAX])
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            print("box=unreachable (%s)" % " ".join(str(e).split())[:300])
    elif seen["box"] == "not gone":  # the last of BOX NOT CONFIRMED GONE and BOX CONFIRMED GONE in the whole log
        print("box=NOT CONFIRMED GONE: see the log; delete it by the label there")
    elif state == "ended" and (way / "label").exists():
        print("box=maybe left: job.py ended without deleting it. Run stop: it deletes the box by its label")
    elif state == "unknown":
        left = ", and its way in still names a box" if (way / "label").exists() else ""
        print("box=unknown: job.py's state cannot be told%s" % left)
    elif alive:
        print("box=pending (being rented, or being deleted)")
    else:
        print("box=none")
    prs = re.findall(r"^job: pull request: (\S+)\r?$", tail, flags=re.M)
    if prs:
        print("pr=" + prs[-1])
    print("log=%s" % log)
    print("branch=%s" % meta.get("branch", ""))
    if meta.get("plan"):
        print("plan=%s" % meta["plan"])
    if meta.get("packages"):
        print("packages=%s" % " ".join(meta["packages"]))
    print("--- log, last lines")
    for ln in tail.splitlines()[-8:]:
        print("| " + ln[:LINE_MAX])
    # the files the builder wrote, as they came back from the box when the job ended
    share = home / "share"
    found = ["%s/%s" % (sub, f.name) for sub in ("reports", "handovers") if (share / sub).is_dir()
             for f in (share / sub).iterdir()]
    names, skipped = pick_names(found, a.id)
    if skipped:
        print("note: %d older handovers came back; only the last %d were read" % (skipped, HANDOVERS_MAX))
    total = 0
    for rel in names:
        f = share / rel
        if not f.is_file() or f.is_symlink() or f.stat().st_size > FILE_MAX or total + f.stat().st_size > FILES_MAX:
            continue
        body = f.read_bytes()
        total += len(body)
        take(a.run, a.id, rel, body)


def stop(a):
    if a.machine != BOX:
        raise ValueError("stop is for a builder on a box; on %s, end the builder by the PID status shows" % a.machine)
    word(a.id, "--id")
    home = box_home(a.run, a.id)
    pid, state = job_state(home)
    if state == "none":
        print("%s on box: nothing running (no job.py for it is known here)" % a.id)
        return
    if state == "ended":
        print("%s on box: nothing running" % a.id)
        more = delete_left_box(home)
        if more:
            print("%s on box: %s" % (a.id, more.lstrip("; ")))
        return
    if state == "unknown":
        # no signal on a doubt: only the stop file, which a live job.py reads and a dead one never does. Its done
        # marker, written once its box is deleted, is the proof that ends the wait
        ask_stop(home)
        deadline = time.time() + a.wait
        while job_state(home)[1] in ("alive", "unknown") and time.time() < deadline:
            time.sleep(0.2)
        if job_state(home)[1] != "ended":
            print("%s on box: it cannot be told whether job.py (PID %d) still runs. Asked it to stop by its stop file; "
                  "no done marker came in %d s, so no box was deleted by its label. Run stop again; if job.py is gone "
                  "for sure, delete the box by hand by its label (status shows the log)" % (a.id, pid, a.wait))
            return
        print("%s on box: stopped (job.py PID %d wrote its done marker)" % (a.id, pid))
        more = delete_left_box(home)
        if more:
            print("%s on box: %s" % (a.id, more.lstrip("; ")))
        status_box(a)
        return
    end_job(pid, home)
    deadline = time.time() + a.wait
    while running(home)[1] and time.time() < deadline:
        time.sleep(0.2)
    after = job_state(home)[1]
    if after == "alive":
        print("%s on box: asked job.py (PID %d) to stop; it is still deleting the box. Run status until alive=no" % (a.id, pid))
        return
    if after == "unknown":
        print("%s on box: asked job.py (PID %d) to stop; now it cannot be told whether it still runs, so no box was "
              "deleted by its label. Run stop again" % (a.id, pid))
        return
    print("%s on box: stopped (job.py PID %d ended)" % (a.id, pid))
    more = delete_left_box(home)
    if more:
        print("%s on box: %s" % (a.id, more.lstrip("; ")))
    status_box(a)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--machine")
    on_box = pre.parse_known_args(argv)[0].machine == BOX  # HQ #216: a box takes its own options; any other machine is as before
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("start", "status", "stop"):
        p = sub.add_parser(name)
        p.add_argument("--machine", required=True)
        p.add_argument("--run", required=True)
        p.add_argument("--id", required=True)
    p = sub.choices["start"]
    for name in ("--worktree", "--brief", "--launcher", "--model", "--effort"):
        p.add_argument(name, required=not on_box or name not in ("--worktree", "--launcher"))
    p.add_argument("--role", default="builder")
    p.add_argument("--model-reason")
    p.add_argument("--doms-word", action="store_true")
    if on_box:
        p.add_argument("--repo", required=True)
        p.add_argument("--commit", required=True)
        p.add_argument("--base")
        p.add_argument("--timeout", type=float, default=BOX_TIMEOUT)
        p.add_argument("--plan", help="the box's Vultr plan (default box.py's: vc2-2c-4gb), from the machine file")
        p.add_argument("--issue", type=int, help="the ticket's GitHub issue number in --repo; the box keeps it and its "
                       "comments fresh for the builder (HQ #225)")
        _box_module().add_package_options(p)
    sub.choices["stop"].add_argument("--wait", type=float, default=300)
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a log line can hold any character
    if on_box:
        act = {"start": start_box, "status": status_box, "stop": stop}[a.cmd]
    else:
        act = {"start": start, "status": status, "stop": stop}[a.cmd]
    try:
        act(a)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        raise SystemExit("remote.py: %s" % e)


if __name__ == "__main__":
    main()
