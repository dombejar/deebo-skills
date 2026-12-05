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
"""
import argparse
import base64
import re
import shlex
import subprocess
import sys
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
        # exactly this ticket's files: the glob there also catches t-1-2-1.md (ticket t-1-2) for t-1, and nothing may climb out
        if not re.fullmatch(r"reports/%s\.md|handovers/%s-[0-9]+\.md" % (re.escape(a.id), re.escape(a.id)), rel):
            continue
        dest = Path(a.run) / rel
        body = base64.b64decode(data)
        if not dest.exists() or dest.read_bytes() != body:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
            print("copied " + rel)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("start", "status"):
        p = sub.add_parser(name)
        p.add_argument("--machine", required=True)
        p.add_argument("--run", required=True)
        p.add_argument("--id", required=True)
    p = sub.choices["start"]
    for name in ("--worktree", "--brief", "--launcher", "--model", "--effort"):
        p.add_argument(name, required=True)
    p.add_argument("--role", default="builder")
    p.add_argument("--model-reason")
    p.add_argument("--doms-word", action="store_true")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a log line can hold any character
    try:
        (start if a.cmd == "start" else status)(a)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        raise SystemExit("remote.py: %s" % e)


if __name__ == "__main__":
    main()
