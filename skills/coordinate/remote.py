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
                            --commit <integration branch> [--base BRANCH] [--timeout 10800] --model opus --effort high ...
    python remote.py status --machine box --run <run folder> --id t-24
    python remote.py stop   --machine box --run <run folder> --id t-24 [--wait 300]

The mirror run folder is the job's shared folder, at /tmp/box-share on the box; its files sent from here are kept in
~/.coordinate/<run folder name>/box/<id>/ with the log and the way in to the live box. status reads the builder's
report and handovers over SSH while the box lives, and from the files that came back once it is gone, and names the
pull request. stop ends job.py, which deletes the box. The box is also deleted when the pull request is up or the job
fails; the sweep (HQ #213) deletes one a crash left behind.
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
SCRIPTS = ("run.py", "page.py", "kit.py", "style.css", "featuremap.py", "older.py", "prose.py", "chartline.py")  # what run.py needs at import and for pick/report; page.py reads style.css; a builder runs it on itself (HQ #23)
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


def ssh(alias, script):
    """Run a bash script on the machine. Bytes, so Windows does not turn its line ends into CRLF. Tests replace this."""
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", alias, "bash -s"],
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
    brief = Path(a.brief).read_text(encoding="utf-8-sig")
    where = alias(a.machine)
    home = ssh(where, 'printf %s "$HOME"\n').strip()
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
    if HQ_PATHS.is_file():
        s += put(HQ_PATHS.read_text(encoding="utf-8"), '"$R/scripts/hq_paths.py"')
    s += 'n=1; while [ -e "$R/logs/$ID-$n.log" ]; do n=$((n+1)); done\nL="$R/logs/$ID-$n.log"\n'
    s += put(swap(brief, pairs), '"$L.brief"')
    line = "start-builder: model=%s effort=%s machine=%s" % (a.model, a.effort, a.machine)
    if (a.model_reason or "").strip():
        line += " reason=" + " ".join(a.model_reason.split())
    s += "printf '%%s\\n' %s > \"$L\"\n" % shlex.quote(line)
    # nohup and every stream redirected, so the builder outlives this SSH session
    s += 'nohup %s -p --permission-mode auto --model %s --effort %s < "$L.brief" >> "$L" 2> "$L.err" &\n' % (
        shlex.quote(a.launcher), shlex.quote(a.model), shlex.quote(a.effort))
    s += 'echo $! > "$R/pids/$ID"\necho "$L" > "$R/pids/$ID.log"\necho "STARTED $! $L"\n'
    out = [ln for ln in ssh(where, s).splitlines() if ln.startswith("STARTED ")]
    if not out:
        raise ValueError("the machine did not say the builder started")
    pid, log = out[-1].split(" ", 2)[1:]
    print("%s on %s: PID %s, log %s" % (a.id, a.machine, pid, log))


def status(a):
    word(a.id, "--id")
    where = alias(a.machine)
    home = ssh(where, 'printf %s "$HOME"\n').strip()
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
    for ln in ssh(where, s).splitlines():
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
FILE_MAX = 1_000_000
# Run on the box as `box`, while the builder (the user `agent`) may still be writing: every folder and file is opened
# through the one before it, never through a link, and a pipe is never waited on. The shared folder and its reports/
# and handovers/ are box's, so the agent cannot swap them.
READ_PY = r'''
import base64, os, re, stat, sys
root, tid, most = sys.argv[1], sys.argv[2], int(sys.argv[3])
try:
    top = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
except OSError:
    sys.exit(0)
for sub, pat in (("reports", re.escape(tid) + r"\.md"), ("handovers", re.escape(tid) + r"-[0-9]+\.md")):
    try:
        d = os.open(sub, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=top)
    except OSError:
        continue
    for name in sorted(os.listdir(d)):
        if not re.fullmatch(pat, name):
            continue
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
    kw = {"start_new_session": True} if os.name != "nt" else {
        "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS}
    with open(log, "ab") as f:
        return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, cwd=str(cwd),
                                **kw).pid


def job_alive(pid):
    """Is the PID a running job.py? A PID reused by another program, or a finished one, is not."""
    if os.name == "nt":
        r = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/FO", "CSV", "/NH", "/V"], capture_output=True,
                           text=True)
        return '"%d"' % pid in r.stdout
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    cmd = Path("/proc/%d/cmdline" % pid)
    if cmd.exists():
        return b"job.py" in cmd.read_bytes()
    r = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True)
    return "job.py" in r.stdout


def end_job(pid):
    """Ask job.py to stop. It deletes the box before it exits (box.py turns the signal into a clean stop)."""
    os.kill(pid, signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGTERM)


def box_ssh(way, script):
    """Run a bash script on the live box as `box`, through the way in job.py exposes. Tests replace this."""
    if str(BOX_DIR) not in sys.path:
        sys.path.insert(0, str(BOX_DIR))
    import box  # noqa: E402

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
    brief = Path(a.brief).read_text(encoding="utf-8-sig")
    home = box_home(a.run, a.id)
    pid = read_pid(home)
    if pid and job_alive(pid):
        raise ValueError("a builder for %s is still running on a box (job.py PID %d)" % (a.id, pid))
    # a fresh shared folder each start: an old report in it would come back at the next status and end the wait
    share = home / "share"
    shutil.rmtree(share, ignore_errors=True)
    for d in ("reports", "handovers", "scripts"):
        (share / d).mkdir(parents=True)
    (home / "logs").mkdir(exist_ok=True)
    way = home / "way"
    shutil.rmtree(way, ignore_errors=True)
    way.mkdir(mode=0o700)
    os.chmod(way, 0o700)
    pairs = [(Path(a.run).resolve(), BOX_SHARE), (HERE, BOX_SHARE + "/scripts")]
    for name in COPIED:
        if (Path(a.run) / name).exists():
            (share / name).write_text(swap((Path(a.run) / name).read_text(encoding="utf-8-sig"), pairs), encoding="utf-8")
    for name in SCRIPTS:
        shutil.copyfile(HERE / name, share / "scripts" / name)
    if HQ_PATHS.is_file():
        shutil.copyfile(HQ_PATHS, share / "scripts" / "hq_paths.py")
    n = 1
    while (home / "logs" / ("%s-%d.log" % (a.id, n))).exists():
        n += 1
    log = home / "logs" / ("%s-%d.log" % (a.id, n))
    job_file = Path(str(log) + ".brief")
    job_file.write_text(swap(brief, pairs), encoding="utf-8")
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
    pid = spawn_job(argv, log, home)
    (home / "pid").write_text("%d\n" % pid, encoding="utf-8")
    (home / "job.json").write_text(json.dumps({"log": str(log), "branch": branch, "repo": a.repo, "base": base}),
                                   encoding="utf-8")
    print("%s on box: PID %d, log %s, branch %s" % (a.id, pid, log, branch))


def status_box(a):
    word(a.id, "--id")
    home = box_home(a.run, a.id)
    pid = read_pid(home)
    try:
        meta = json.loads((home / "job.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        meta = None
    if pid is None or meta is None:
        raise ValueError("no builder for %s was started on a box" % a.id)
    print("alive=%s pid=%d" % ("yes" if job_alive(pid) else "no", pid))
    log = Path(meta["log"])
    text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    way = home / "way"
    if (way / "host").exists():
        host = (way / "host").read_text().strip()
        print("box=up %s" % host)
        s = "set -u\nif pgrep -u agent >/dev/null 2>&1; then echo agent=working; else echo agent=idle; fi\n"
        s += "python3 -c %s %s %s %d\n" % (shlex.quote(READ_PY), shlex.quote(BOX_SHARE), shlex.quote(a.id), FILE_MAX)
        try:
            for ln in box_ssh(way, s).splitlines():
                if ln.startswith("FILE "):
                    _, rel, data = (ln.split(" ", 2) + [""])[:3]
                    take(a.run, a.id, rel, base64.b64decode(data))
                elif re.fullmatch(r"agent=\w+|note: .*", ln):
                    print(ln)
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            print("box=unreachable (%s)" % " ".join(str(e).split())[:300])
    elif "BOX NOT CONFIRMED GONE" in text:
        print("box=NOT CONFIRMED GONE: see the log; delete it by the label there")
    else:
        print("box=none")
    prs = re.findall(r"^job: pull request: (\S+)$", text, flags=re.M)
    if prs:
        print("pr=" + prs[-1])
    print("log=%s" % log)
    print("branch=%s" % meta.get("branch", ""))
    print("--- log, last lines")
    for ln in text.splitlines()[-8:]:
        print("| " + ln)
    # the files the builder wrote, as they came back from the box when the job ended
    for sub, pat in (("reports", re.escape(a.id) + r"\.md"), ("handovers", re.escape(a.id) + r"-[0-9]+\.md")):
        folder = home / "share" / sub
        if folder.is_dir():
            for f in sorted(folder.iterdir()):
                if re.fullmatch(pat, f.name) and f.is_file() and not f.is_symlink():
                    take(a.run, a.id, "%s/%s" % (sub, f.name), f.read_bytes())


def stop(a):
    if a.machine != BOX:
        raise ValueError("stop is for a builder on a box; on %s, end the builder by the PID status shows" % a.machine)
    word(a.id, "--id")
    home = box_home(a.run, a.id)
    pid = read_pid(home)
    if not pid or not job_alive(pid):
        print("%s on box: nothing running%s" % (a.id, "; its way in is still there, so the box may be left: the sweep deletes it, or delete it by its label in %s" % (home / "way" / "label") if (home / "way" / "host").exists() else ""))
        return
    end_job(pid)
    deadline = time.time() + a.wait
    while job_alive(pid) and time.time() < deadline:
        time.sleep(0.2)
    if job_alive(pid):
        print("%s on box: asked job.py (PID %d) to stop; it is still deleting the box. Run status until alive=no" % (a.id, pid))
        return
    print("%s on box: stopped (job.py PID %d ended)" % (a.id, pid))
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
