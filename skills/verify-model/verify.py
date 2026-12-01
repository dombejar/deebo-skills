"""One command for the ticket-lifecycle model and the succession model.

    python -I charts/verify.py
    python -I charts/verify.py replay TRACE
    python -I charts/verify.py read TRANSCRIPT

Exit 0 only when both models hold, the mutations that must fail do fail, the
mutations that cannot fail are named, and the stand-in trace matches.
A pass of the succession model checks the design #97 must meet.
It is not a proof of #97's code.
A TLC error or a state bound is not a pass. The command writes nothing.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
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

SKILL_DIR = Path(__file__).resolve().parent


def default_home():
    return hq_paths.charts_dir()
JAR_NAME = "tla2tools.jar"

BOUND = "Bound: 3 made-up tickets (t1, t2 and t3), 2 rungs. t2 waits on t1. t3 waits on t2."
LEFT_OUT = (
    "Left out: two coordinators and merge order, which the succession model checks; "
    "the helper writing a state the chart leaves out; "
    "a usage-limit probe that comes back clear; "
    "real runs. "
    "A pass covers this model, not the whole coordinator."
)
CANNOT = (
    "Mutation, drop the report guard on merge: could not fail. "
    "A ticket reaches review only by filing a report, so the guard is already true. "
    "This is not a proof."
)
RULES = (
    ("DoneNeedsReport", "A ticket is merged only when a report exists"),
    ("DoneNeedsBlockers", "A ticket is merged only when every blocker is done"),
    ("GiveUpOnDomsList", "Giving up on the top rung lands on Dom's list"),
    ("RungWithinLimit", "A ticket stays on a rung the ladder allows"),
)
S_BOUND = (
    "Bound: 2 coordinators (out and next), 2 made-up tickets (t1 and t2), 2 machines. "
    "t2's builder is on the other machine."
)
S_LEFT = (
    "Left out: ticket rungs, blockers and Dom's list, which the ticket model checks; "
    "a third coordinator; file-level conflicts; "
    "a report that never reaches the shared state; "
    "the successor's start size, the Tower and the phone ping; "
    "a recorded handover, because #97 is not built. "
    "A pass checks the design #97 must meet. It is not a proof of that code."
)
S_CANNOT = (
    "Mutation, drop the owner check on a merge: could not fail. "
    "A coordinator that does not own the ticket can begin the merge, "
    "and the three rules still hold, because only one coordinator applies it. "
    "This is not a proof of #97's code."
)
S_RULES = (
    ("OneOwner", "A ticket has at most one owning coordinator"),
    ("OneMerge", "A merge has at most one coordinator applying it, and a ticket is on the integration branch at most once"),
    ("NotDropped", "A ticket is not dropped between a handover of coordinators"),
)
TICKETS = ("t1", "t2", "t3")
ACTIONS = (
    ("start", "Start"),
    ("report", "Report"),
    ("builder_gone", "BuilderGone"),
    ("step_up", "StepUp"),
    ("retry", "Retry"),
    ("give_up", "GiveUp"),
    ("usage_limit", "UsageLimit"),
    ("merge", "Merge"),
    ("fix", "Fix"),
    ("report_stuck", "ReportStuck"),
    ("resume", "Resume"),
    ("resume_after_limit", "ResumeAfterLimit"),
)
EVENTS = {name for name, _op in ACTIONS}
BOUND_MARKS = ("too many states", "outofmemoryerror", "fingerprint set is full", "state bound")


def rules_not_checked(skip=None, rules=None):
    lines = ["Rules not checked:"]
    for name, words in (rules or RULES):
        if name != skip:
            lines.append("- %s" % words)
    return "\n".join(lines)


def find_jar():
    """The TLC jar. A relative TLA2TOOLS_JAR is resolved from the caller's directory before TLC changes directory."""
    env = os.environ.get("TLA2TOOLS_JAR")
    if env:
        path = Path(env).resolve()
        if path.is_file():
            return path
    homes = [Path.home() / ".cache" / "tla" / JAR_NAME, SKILL_DIR / JAR_NAME]
    try:
        homes.append(hq_paths.charts_dir() / JAR_NAME)
    except hq_paths.HQPathError:
        pass
    for path in homes:
        if path.is_file():
            return path
    return None


def run_tlc(home, cfg_text, module, extra=None):
    """Run TLC in a temp folder. Returns (exit code or None, combined output)."""
    jar = find_jar()
    if shutil.which("java") is None or jar is None:
        return None, ""
    tmp = Path(tempfile.mkdtemp(prefix="hq-tlc-"))
    try:
        (tmp / "model.cfg").write_text(cfg_text, encoding="utf-8")
        if extra is not None:
            shutil.copy(home / "ticket.tla", tmp / "ticket.tla")
            (tmp / module).write_text(extra, encoding="utf-8")
        else:
            shutil.copy(home / module, tmp / module)
        try:
            got = subprocess.run(
                ["java", "-XX:+UseParallelGC", "-Xmx1g", "-jar", str(jar),
                 "-workers", "1", "-nowarning", "-config", "model.cfg", module],
                cwd=str(tmp),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
            )
        except subprocess.TimeoutExpired as exc:
            out = (exc.stdout or "") + (exc.stderr or "") + "\nTLC timed out."
            return None, out
        return got.returncode, (got.stdout or "") + (got.stderr or "")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def classify(text, code):
    """ok (distinct, depth), violation name, bound, deadlock, or error."""
    low = text.lower()
    if any(mark in low for mark in BOUND_MARKS):
        return "bound", None
    broken = re.search(r"Invariant (\w+) is violated", text)
    if broken:
        return "violation", broken.group(1)
    if code == 0 and "No error has been found" in text:
        distinct = re.findall(r"(\d+) distinct states? found", text)
        depth = re.search(r"depth of the complete state graph search is (\d+)", text)
        if not distinct or not depth:
            return "error", None
        return "ok", (int(distinct[-1]), int(depth.group(1)))
    if "Deadlock reached" in text:
        return "deadlock", None
    return "error", None


def version_of(text):
    got = re.search(r"TLC2 Version (\d+\.\d+)", text)
    return got.group(1) if got else None


def trace_states(text):
    nums = [int(n) for n in re.findall(r"^State (\d+):", text, re.M)]
    return max(nums) if nums else 0


def tail(text):
    rows = [row for row in text.splitlines() if row.strip()]
    return "\n".join(rows[-12:])


def load_cfg(home):
    path = home / "ticket.cfg"
    if not (home / "ticket.tla").is_file() or not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    if "DropRungLimit = FALSE" not in text or "DropReportGuard = FALSE" not in text:
        return ""
    if not text.startswith("SPECIFICATION Spec\n"):
        return ""
    return text


def load_succession_cfg(home):
    path = home / "succession.cfg"
    if not (home / "succession.tla").is_file() or not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    if "DropSingleOwner = FALSE" not in text or "DropOwnerCheck = FALSE" not in text:
        return ""
    if not text.startswith("SPECIFICATION Spec\n"):
        return ""
    return text


def replay_module(events):
    rows = ",\n  ".join(
        '[ticket |-> "%s", event |-> "%s"]' % (ev["ticket"], ev["event"]) for ev in events
    )
    arms = "\n          \\/ ".join(
        '/\\ rec.event = "%s" /\\ %s(t)' % (name, op) for name, op in ACTIONS
    )
    return """---------------------------- MODULE replay ----------------------------
EXTENDS ticket, Sequences

Trace == <<
  %s
>>

VARIABLE i
all == <<status, rung, report, deaths, cause, dom, i>>

InitR == Init /\\ i = 1

Apply ==
  /\\ i <= Len(Trace)
  /\\ LET rec == Trace[i] IN
     LET t == rec.ticket IN
       /\\ \\/ %s
       /\\ i' = i + 1

NextR == Apply
SpecR == InitR /\\ [][NextR]_all
=============================================================================
""" % (rows, arms)


def load_trace(path):
    """(events, error). events is a list, or None when the file is not a trace to run."""
    import json
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None, "The trace cannot be read. Not a pass."
    if not isinstance(data, dict) or not isinstance(data.get("events"), list):
        return None, "The trace has no events list. Not a pass."
    events = data["events"]
    if not events:
        return [], None
    for i, ev in enumerate(events, 1):
        if not isinstance(ev, dict):
            return None, "Step %d is not a move. Not a pass." % i
        ticket, event = ev.get("ticket"), ev.get("event")
        if ticket not in TICKETS:
            return None, "Step %d names a ticket the model does not have. Not a pass." % i
        if event not in EVENTS:
            return None, "Step %d names an event the model does not have. Not a pass." % i
        if not re.fullmatch(r"[a-z][a-z0-9_]*", ticket) or not re.fullmatch(r"[a-z][a-z0-9_]*", event):
            return None, "Step %d is not a plain name. Not a pass." % i
    return events, None


def judge_replay(text, code, events):
    kind, info = classify(text, code)
    if kind == "violation":
        words = dict(RULES).get(info, info)
        return "Step broke the rule: %s. Not a pass." % words
    if kind == "bound":
        return "TLC hit a state bound. Not a pass.\n" + rules_not_checked()
    if kind == "deadlock":
        got = trace_states(text)
        if got == len(events) + 1:
            return None
        step = got if got else 1
        if 1 <= step <= len(events):
            ev = events[step - 1]
            return "Step %d, %s on %s, was not allowed. Not a pass." % (step, ev["event"], ev["ticket"])
        return "Step %d was not allowed. Not a pass." % step
    return "TLC could not check the trace. Not a pass.\n" + tail(text)


def replay(home, path):
    if not Path(path).is_file():
        print("No trace. Not a pass.")
        return 1
    events, err = load_trace(path)
    if err:
        print(err)
        return 1
    if not events:
        print("no steps")
        print("This does not count as a pass of the rules.")
        return 1
    cfg = load_cfg(home)
    if cfg is None:
        print("No model. Not a pass.")
        return 1
    if cfg == "":
        print("The model config does not keep both limits. Not a pass.")
        return 1
    if find_jar() is None or shutil.which("java") is None:
        print("Java and TLC are not available. Not a pass.")
        print(rules_not_checked())
        return 1
    code, text = run_tlc(home, cfg.replace("SPECIFICATION Spec\n", "SPECIFICATION SpecR\n", 1),
                         "replay.tla", replay_module(events))
    err = judge_replay(text, code, events)
    if err:
        print(err)
        return 1
    print("Trace: matched, %d steps." % len(events))
    return 0


def succession_bad(kind, info, text):
    if kind == "bound":
        return "TLC hit a state bound. Not a pass.\n" + rules_not_checked(rules=S_RULES)
    if kind == "violation":
        words = dict(S_RULES).get(info, info)
        return "TLC stopped on this rule: %s. Not a pass.\n%s" % (words, rules_not_checked(info, S_RULES))
    if kind == "deadlock":
        return "TLC reached a state with no move before both tickets were on the branch. Not a pass.\n" + rules_not_checked(rules=S_RULES)
    extra = tail(text) if text else "Java and TLC are not available."
    return "TLC could not check the succession model. Not a pass.\n%s\n%s" % (rules_not_checked(rules=S_RULES), extra)


def check_succession(home, lines):
    """The design #97 must meet. A pass here is not a proof of #97's code."""
    cfg = load_succession_cfg(home)
    if cfg is None:
        print("No succession model. Not a pass.")
        return 1
    if cfg == "":
        print("The succession config does not keep both checks. Not a pass.")
        return 1
    code, text = run_tlc(home, cfg, "succession.tla")
    kind, info = classify(text, code)
    if kind != "ok":
        print(succession_bad(kind, info, text))
        return 1
    distinct, depth = info
    ver = version_of(text) or "unknown"
    lines.append("Succession model: two coordinators, and merge order into the integration branch.")
    lines.append("A pass checks the design #97 must meet. It is not a proof of #97's code.")
    lines.append(S_BOUND)
    lines.append(S_LEFT)
    lines.append("TLC %s. Distinct states: %d. Depth: %d." % (ver, distinct, depth))
    for _name, words in S_RULES:
        lines.append("- %s. Held." % words)

    copy_cfg = cfg.replace("DropSingleOwner = FALSE", "DropSingleOwner = TRUE", 1)
    code, text = run_tlc(home, copy_cfg, "succession.tla")
    kind, info = classify(text, code)
    if kind != "violation" or info != "OneOwner":
        if kind == "violation":
            print("The ownership mutation broke %s, not the one-owner rule. Not a pass." % info)
        elif kind == "ok":
            print("The ownership mutation did not fail. Not a pass.")
        else:
            print("The ownership mutation was not checked. Not a pass.")
            print(rules_not_checked(rules=S_RULES))
        return 1
    steps = trace_states(text) - 1
    lines.append("Mutation, copy ownership on handover: failed in %d steps, as it must." % steps)

    drop_cfg = cfg.replace("DropOwnerCheck = FALSE", "DropOwnerCheck = TRUE", 1)
    code, text = run_tlc(home, drop_cfg, "succession.tla")
    kind, info = classify(text, code)
    if kind != "ok":
        print("The owner-check mutation failed. It is not the one that cannot fail. Not a pass.")
        return 1
    lines.append(S_CANNOT)
    return 0


def explain_base(kind, info, text):
    if kind == "ok":
        return None
    if kind == "bound":
        return "TLC hit a state bound. Not a pass.\n" + rules_not_checked()
    if kind == "violation":
        words = dict(RULES).get(info, info)
        return "TLC stopped on this rule: %s. Not a pass.\n%s" % (words, rules_not_checked(info))
    if kind == "deadlock":
        return "TLC reached a state with no move before every ticket was merged. Not a pass.\n" + rules_not_checked()
    extra = tail(text) if text else "Java and TLC are not available."
    if not text:
        return "Java and TLC are not available. Not a pass.\n" + rules_not_checked()
    return "TLC could not check the model. Not a pass.\n%s\n%s" % (rules_not_checked(), extra)


def verify(home):
    cfg = load_cfg(home)
    if cfg is None:
        print("No model. Not a pass.")
        return 1
    if cfg == "":
        print("The model config does not keep both limits. Not a pass.")
        return 1
    trace_path = home / "ticket.trace.json"
    if not trace_path.is_file():
        print("No stand-in trace. Not a pass.")
        return 1
    if find_jar() is None or shutil.which("java") is None:
        print("Java and TLC are not available. Not a pass.")
        print(rules_not_checked())
        return 1
    code, text = run_tlc(home, cfg, "ticket.tla")
    kind, info = classify(text, code)
    bad = explain_base(kind, info, text)
    if bad:
        print(bad)
        return 1
    distinct, depth = info
    ver = version_of(text) or "unknown"
    lines = [
        "Ticket lifecycle model, next to chart ticket.",
        BOUND,
        LEFT_OUT,
        "TLC %s. Distinct states: %d. Depth: %d." % (ver, distinct, depth),
    ]
    for _name, words in RULES:
        lines.append("- %s. Held." % words)

    rung_cfg = cfg.replace("DropRungLimit = FALSE", "DropRungLimit = TRUE", 1)
    code, text = run_tlc(home, rung_cfg, "ticket.tla")
    kind, info = classify(text, code)
    if kind != "violation" or info != "RungWithinLimit":
        if kind == "violation":
            print("The higher-rung mutation broke %s, not the rung limit. Not a pass." % info)
        elif kind == "ok":
            print("The higher-rung mutation did not fail. Not a pass.")
        else:
            print("The higher-rung mutation was not checked. Not a pass.")
            print(rules_not_checked())
        return 1
    steps = trace_states(text) - 1
    lines.append("Mutation, drop the higher-rung limit: failed in %d steps, as it must." % steps)

    report_cfg = cfg.replace("DropReportGuard = FALSE", "DropReportGuard = TRUE", 1)
    code, text = run_tlc(home, report_cfg, "ticket.tla")
    kind, info = classify(text, code)
    if kind != "ok":
        print("The report-guard mutation failed. It is not the one that cannot fail. Not a pass.")
        return 1
    lines.append(CANNOT)

    events, err = load_trace(trace_path)
    if err or not events:
        print(err or "no steps\nThis does not count as a pass of the rules.")
        return 1
    code, text = run_tlc(
        home,
        cfg.replace("SPECIFICATION Spec\n", "SPECIFICATION SpecR\n", 1),
        "replay.tla",
        replay_module(events),
    )
    err = judge_replay(text, code, events)
    if err:
        print(err)
        return 1
    lines.append("Trace stand-in: matched, %d steps." % len(events))
    if check_succession(home, lines):
        return 1
    lines.append("verify: pass")
    print("\n".join(lines))
    return 0


def read_transcript(path):
    if not Path(path).is_file():
        print("No transcript. Not a pass.")
        return 1
    raw = Path(path).read_text(encoding="utf-8")
    if raw.startswith("exit:") and "\n---\n" in raw:
        head, text = raw.split("\n---\n", 1)
        try:
            code = int(head.split(":", 1)[1].strip())
        except ValueError:
            print("The transcript has no exit code. Not a pass.")
            return 1
    else:
        print("The transcript has no exit code. Not a pass.")
        return 1
    kind, info = classify(text, code)
    bad = explain_base(kind, info, text)
    if bad:
        print(bad)
        return 1
    distinct, depth = info
    print("Transcript: TLC finished. Distinct states: %d. Depth: %d." % (distinct, depth))
    print("A saved transcript is not a run of the model. Not a pass.")
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", nargs="?", default="verify", choices=("verify", "replay", "read"))
    ap.add_argument("path", nargs="?")
    ap.add_argument("--home", help="folder that holds ticket.tla (default: $CHARTS_HOME, $HQ_ROOT/charts, or a cwd walk-up to an HQ checkout)")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "verify":
            if args.path:
                ap.error("verify takes no trace")
            home = Path(args.home).resolve() if args.home else default_home()
            return verify(home)
        if not args.path:
            ap.error("%s needs a file" % args.cmd)
        if args.cmd == "replay":
            home = Path(args.home).resolve() if args.home else default_home()
            return replay(home, args.path)
        return read_transcript(args.path)
    except hq_paths.HQPathError as err:
        raise SystemExit("verify.py: %s" % err)


if __name__ == "__main__":
    sys.exit(main())


