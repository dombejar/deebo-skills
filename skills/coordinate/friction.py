"""Weekly friction report from Claude Code transcripts, hook logs, and chart staleness.

Prints counts only, by week and project, then a staleness section for registered
charts. It writes no file, keeps no command text and no content, and does not count sessions from a private project named `health`.

    python -I skills/coordinate/friction.py
    python -I skills/coordinate/friction.py --root <folder> [--root <folder>] [--hooks <file-or-folder>] [--charts <hq-tree>]

With no --root, every ~/.claude* folder on this machine is a root (for example
~/.claude and ~/.claude-personal, plus any other account config dirs). With no --charts, the
registry is read from $CHARTS_HOME, $HQ_ROOT/charts, or a cwd walk-up to an HQ checkout. Weeks start Monday, America/New_York. A field
that cannot be read is named, and that row adds no number. A week with no blocks
prints zeros.

A registered chart is listed when a covered file moved since the commit it names.
The line says updated when the chart file changed after the latest such move,
bug when a commit that moved a covered file has a line `Chart: bug` and no later
chart edit answered that move, and still open otherwise. An earlier chart edit
does not answer a later move, including one that is not committed. A chart edit
wins over a bug mark on the move it answers. A chart that is current is left
off. The section groups them by the week of the latest unanswered move, or of
the chart edit when that edit answered it. The line is the project, the chart
id, and that word. A rename stays covered, including a middle name.

Hook blocks come from session transcripts (a blocked tool result, or a hook
event) and from hook logs: <root>/hook-log.jsonl, <root>/debug/* and <root>/hooks/*.jsonl.
A log line that matches a transcript block in the same second is not counted again.
"""
import argparse
import datetime
import importlib.util
import json
import re
import sys
from collections import defaultdict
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

HOOKS = ("inline-script", "heredoc", "wait-by-name", "stop-unlogged", "other")
STEERS = ("plain-words", "too-much", "dont-ask")
ORDER = ("architecture", "types", "lint", "tests", "docs")
HELPERS = {"Agent", "Task"}
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
PATH_KEYS = ("file_path", "path", "notebook_path", "target_file")
KNOWN = (
    ("inline-script", "inline script with a backslash"),
    ("heredoc", "heredoc file write"),
    ("wait-by-name", "polling a process by name"),
    ("stop-unlogged", "no daily/ line"),
    ("stop-unlogged", "no daily line"),
)
STEER_RE = (
    ("plain-words", re.compile(r"plain words|plain english", re.I)),
    ("too-much", re.compile(r"\btoo much\b", re.I)),
    ("dont-ask", re.compile(r"don['\u2019]t ask|dont ask|do not ask|don['\u2019]t need to ask|dont need to ask", re.I)),
)
HANDOVER_ASK = re.compile(r"\bhand\s*-?\s*off\b|\bhandover\b|\bthe prompt\b", re.I)
HEALTH_ENCODED = re.compile(r"(^|-)health(-|$)", re.I)
HOOK_SHAPED = re.compile(r"blocking error|hook blocked|\bhook\b.*\bblock|\bblock\w*\b.*\bhook\b", re.I)
ISO_START = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)")
# shortcut: a typed turn longer than this is a paste, not a steer. Raise it if a real steer is longer.
STEER_LIMIT = 500


def nth_sunday(year, month, n):
    first = datetime.date(year, month, 1)
    return 1 + (6 - first.weekday()) % 7 + (n - 1) * 7


def eastern_date(utc):
    """America/New_York, with no tzdata. Windows Python under python -I has none."""
    start = datetime.datetime(utc.year, 3, nth_sunday(utc.year, 3, 2), 7, tzinfo=datetime.timezone.utc)
    end = datetime.datetime(utc.year, 11, nth_sunday(utc.year, 11, 1), 6, tzinfo=datetime.timezone.utc)
    offset = datetime.timedelta(hours=-4 if start <= utc < end else -5)
    return (utc + offset).date()


def week_of(utc):
    day = eastern_date(utc)
    monday = day - datetime.timedelta(days=day.weekday())
    return monday.isoformat()


def parse_time(value):
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    if "T" not in text and " " in text:
        text = text.replace(" ", "T", 1)
    try:
        parsed = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.timezone.utc)
    return parsed.astimezone(datetime.timezone.utc)


def split_path(path):
    if not isinstance(path, str):
        return None
    return [p for p in re.split(r"[\\/]+", path.strip()) if p and p not in (".", "..")]


def project_of(path):
    """The leaf folder, or 'health' when the path is the health workspace. None if it cannot be read."""
    parts = split_path(path)
    if not parts or parts[-1].endswith(":"):
        return None
    if any(p.casefold() == "health" for p in parts):
        return "health"
    return parts[-1].casefold()


def pattern_of(text):
    if not isinstance(text, str) or not text:
        return None
    low = text.lower()
    for name, needle in KNOWN:
        if needle in low:
            return name
    if HOOK_SHAPED.search(text):
        return "other"
    return None


def flatten(content):
    if isinstance(content, str):
        yield content
    elif isinstance(content, list):
        for block in content:
            yield from flatten(block)
    elif isinstance(content, dict):
        for key in ("text", "content", "stderr", "message", "reason"):
            if key in content:
                yield from flatten(content[key])


def classify(content):
    found = None
    for text in flatten(content):
        name = pattern_of(text)
        if name is None:
            continue
        if name != "other":
            return name
        found = found or name
    return found


def is_transcript(path, projects):
    parts = path.relative_to(projects).parts
    if path.suffix.lower() != ".jsonl":
        return False
    if len(parts) == 2:
        return True
    return len(parts) == 4 and parts[2] == "subagents"


def encoded_health(name):
    return HEALTH_ENCODED.search(name) is not None


def row_id(row, line_no):
    uid = row.get("uuid") if isinstance(row, dict) else None
    return uid if isinstance(uid, str) and uid else "line-%d" % line_no


def session_of(row, path):
    sid = row.get("sessionId") if isinstance(row, dict) else None
    if isinstance(sid, str) and sid.strip():
        return sid.strip()
    return path.stem


def user_text(row):
    """Dom's typed turn. Tool results and sidechains are not steers."""
    if not isinstance(row, dict) or row.get("type") != "user" or row.get("isSidechain"):
        return None
    kind = row.get("userType")
    if kind is not None and kind != "external":
        return None
    message = row.get("message")
    if not isinstance(message, dict):
        return None
    content = message.get("content")
    if isinstance(content, str):
        return content
    # a prompt can be a list of text blocks; a list that holds a tool result is not a prompt
    if isinstance(content, list) and content and all(
            isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str) for block in content):
        return "\n".join(block["text"] for block in content)
    return None


def tool_uses(row):
    if not isinstance(row, dict) or row.get("type") != "assistant":
        return
    message = row.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return
    for block in content:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            yield block


def tool_results(row):
    if not isinstance(row, dict) or row.get("type") != "user":
        return
    message = row.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return
    for block in content:
        if isinstance(block, dict) and block.get("type") == "tool_result":
            yield block


def blocked_result(result):
    """A tool result is a hook block only with evidence: is_error, or wording that a hook blocked."""
    if not isinstance(result, dict):
        return None
    pattern = classify(result.get("content"))
    if pattern is None:
        pattern = classify(result.get("stderr") or "")
    if pattern is None:
        return None
    shaped = any(HOOK_SHAPED.search(text) for text in flatten(result.get("content")) if isinstance(text, str))
    if result.get("is_error") is True or shaped:
        return pattern
    return None


def handover_path(value):
    parts = split_path(value)
    if not parts:
        return False
    if any(p.casefold() == "handovers" for p in parts):
        return True
    return parts[-1].casefold() == "handoff.md"


class Tally:
    def __init__(self):
        self.blocks = defaultdict(int)       # (week, project, pattern)
        self.handovers = defaultdict(int)    # (week, project)
        self.helpers = defaultdict(lambda: [0, 0])  # (week, project) -> [set, unset]
        self.steers = defaultdict(int)       # (week, project, word)
        self.proof = defaultdict(lambda: defaultdict(lambda: [0, None, None]))  # pattern -> session -> [n, week, (project, row)]
        self.seen_ids = set()
        self.seen_blocks = set()             # (second, pattern, project) from transcripts
        self.sessions = {}                   # session -> project, first readable cwd
        self.unreadable = []                 # (session, field), no text
        self.health_sessions = 0
        self.skipped_sessions = set()
        self.seen_rows = set()               # (session, row uuid) already counted from a copy
        self.activity = set()                # (week, project) of any readable row, friction or not

    def note_activity(self, row, path):
        """Remember a readable row's week and project. A quiet row still keeps its week on the report."""
        when = parse_time(row.get("timestamp") if isinstance(row, dict) else None)
        project = project_of(row.get("cwd") if isinstance(row, dict) else None)
        if when is None or not project or project == "health":
            return
        self.sessions.setdefault(session_of(row, path), project)
        self.activity.add((week_of(when), project))

    def note_unreadable(self, session, field):
        self.unreadable.append((session, field))

    def place(self, row, path, line_no):
        """(week, project, session, row id) or None when the row is health or unreadable."""
        session = session_of(row, path)
        when = parse_time(row.get("timestamp") if isinstance(row, dict) else None)
        if when is None:
            self.note_unreadable(session, "timestamp")
            return None
        project = project_of(row.get("cwd") if isinstance(row, dict) else None)
        if project is None:
            self.note_unreadable(session, "cwd")
            return None
        if project == "health":
            return None
        self.sessions.setdefault(session, project)
        self.activity.add((week_of(when), project))
        return week_of(when), project, session, row_id(row, line_no), when

    def add_block(self, pattern, placed, tool_id, source):
        week, project, session, rid, when = placed
        if tool_id:
            if tool_id in self.seen_ids:
                return
            self.seen_ids.add(tool_id)
        second = when.replace(microsecond=0)
        key = (second, pattern, project)
        # shortcut: a log line in the same second as a transcript block is the same block. Two real
        # blocks in that same second would hide the log line; split the key if a week counts short.
        if source == "log" and key in self.seen_blocks:
            return
        if source == "transcript":
            self.seen_blocks.add(key)
        self.blocks[(week, project, pattern)] += 1
        slot = self.proof[pattern][session]
        slot[0] += 1
        if slot[1] is None:
            slot[1] = week
            slot[2] = (project, rid)

    def add_handover(self, placed):
        week, project, session, rid, _when = placed
        self.handovers[(week, project)] += 1
        slot = self.proof["handovers"][session]
        slot[0] += 1
        if slot[1] is None:
            slot[1] = week
            slot[2] = (project, rid)

    def add_helper(self, placed, kind):
        week, project, session, rid, _when = placed
        self.helpers[(week, project)][0 if kind == "set" else 1] += 1
        if kind == "unset":
            slot = self.proof["helper-no-model"][session]
            slot[0] += 1
            if slot[1] is None:
                slot[1] = week
                slot[2] = (project, rid)

    def add_steer(self, placed, word):
        week, project, session, rid, _when = placed
        self.steers[(week, project, word)] += 1
        key = "steering:" + word
        slot = self.proof[key][session]
        slot[0] += 1
        if slot[1] is None:
            slot[1] = week
            slot[2] = (project, rid)

    def read_transcript(self, path, under_subagent):
        session_fallback = path.stem
        try:
            handle = path.open(encoding="utf-8", errors="replace")
        except OSError:
            self.note_unreadable(session_fallback, "file")
            return
        with handle:
            for line_no, line in enumerate(handle, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    self.note_unreadable(session_fallback, "json")
                    continue
                if not isinstance(row, dict):
                    self.note_unreadable(session_fallback, "type")
                    continue
                self._row(row, path, line_no, under_subagent)

    def _row(self, row, path, line_no, under_subagent):
        rid = row_id(row, line_no)
        session = session_of(row, path)
        # a bulk copy of one session shares row uuids. The first readable copy counts; a broken copy does not hide it.
        if isinstance(rid, str) and not rid.startswith("line-"):
            key = (session, rid)
            if key in self.seen_rows:
                return
            if parse_time(row.get("timestamp")) and project_of(row.get("cwd")) not in (None, "health"):
                self.seen_rows.add(key)
        self.note_activity(row, path)
        box = {"done": False, "value": None}

        def at():
            if not box["done"]:
                box["value"] = self.place(row, path, line_no)
                box["done"] = True
            return box["value"]

        for result in tool_results(row):
            pattern = blocked_result(result)
            if pattern is None:
                continue
            got = at()
            if got:
                self.add_block(pattern, got, result.get("tool_use_id") or result.get("toolUseId"), "transcript")
        if isinstance(row, dict) and row.get("type") == "system":
            pattern = classify(row.get("stderr") or row.get("content") or row.get("message") or "")
            exit_code = row.get("exit", row.get("exit_code"))
            if pattern is None and (exit_code == 2 or row.get("blocked") is True or "block" in str(row.get("subtype") or "").lower()):
                pattern = "other"
            if pattern:
                got = at()
                if got:
                    self.add_block(pattern, got, row.get("tool_use_id") or row.get("toolUseId"), "transcript")
        for use in tool_uses(row):
            name = use.get("name")
            inp = use.get("input")
            if name in HELPERS:
                got = at()
                if not got:
                    continue
                kind = "unread" if not isinstance(inp, dict) else (
                    "unset" if not isinstance(inp.get("model"), str) or not inp.get("model").strip() else "set")
                if kind == "unread":
                    self.note_unreadable(got[2], "model")
                else:
                    self.add_helper(got, kind)
            elif name in WRITE_TOOLS and isinstance(inp, dict):
                if any(handover_path(inp.get(key)) for key in PATH_KEYS):
                    got = at()
                    if got:
                        self.add_handover(got)
        if under_subagent:
            return
        text = user_text(row)
        if text is None or len(text) > STEER_LIMIT:
            return
        asks = HANDOVER_ASK.search(text) is not None
        words = [word for word, cre in STEER_RE if cre.search(text)]
        if not asks and not words:
            return
        got = at()
        if not got:
            return
        if asks:
            self.add_handover(got)
        for word in words:
            self.add_steer(got, word)

    def read_hook_log(self, path):
        try:
            handle = path.open(encoding="utf-8", errors="replace")
        except OSError:
            self.note_unreadable(path.stem, "file")
            return
        with handle:
            if path.suffix.lower() == ".jsonl":
                for line_no, line in enumerate(handle, 1):
                    if not line.strip():
                        continue
                    try:
                        row = json.loads(line)
                    except json.JSONDecodeError:
                        self.note_unreadable(path.stem, "json")
                        continue
                    if isinstance(row, dict):
                        self._hook_json(row, path, line_no)
                    else:
                        self.note_unreadable(path.stem, "type")
                return
            for line in handle:
                self._hook_text(line, path)

    def _hook_json(self, row, path, line_no):
        exit_code = row.get("exit", row.get("exit_code", row.get("code")))
        if row.get("blocked") is False or row.get("decision") in ("allow", "approve") or exit_code == 0:
            return
        explicit = row.get("blocked") is True or row.get("decision") in ("block", "deny") or exit_code == 2
        pattern = classify(row.get("stderr") or row.get("message") or row.get("reason") or row.get("content") or "")
        if pattern is None and explicit:
            pattern = "other"
        if pattern is None:
            return
        row = dict(row)
        row["sessionId"] = row.get("sessionId") or row.get("session_id") or row.get("session") or path.stem
        if not row.get("cwd") and isinstance(row.get("project"), str):
            row["cwd"] = row["project"]
        placed = self.place(row, path, line_no)
        if placed:
            self.add_block(pattern, placed, row.get("tool_use_id") or row.get("toolUseId"), "log")

    def _hook_text(self, line, path):
        pattern = pattern_of(line)
        if pattern is None:
            return
        found = ISO_START.match(line.strip())
        session = path.stem
        if session in self.skipped_sessions:
            return
        if found is None:
            self.note_unreadable(session, "timestamp")
            return
        when = parse_time(found.group(1))
        if when is None:
            self.note_unreadable(session, "timestamp")
            return
        project = self.sessions.get(session)
        if project is None:
            self.note_unreadable(session, "cwd")
            return
        if project == "health":
            return
        row = {"timestamp": found.group(1), "cwd": project, "sessionId": session, "uuid": "log"}
        # cwd is a bare project name; project_of returns that leaf
        placed = self.place(row, path, 0)
        if placed:
            self.add_block(pattern, placed, None, "log")


PROPOSALS = {
    "inline-script": ("lint", "A lint blocks an inline script and names the Write-tool path, so the same form is not retried."),
    "heredoc": ("lint", "A lint blocks a heredoc file write and names the Write tool."),
    "wait-by-name": ("lint", "A lint blocks a wait on a process by name and names a wait on the PID."),
    "stop-unlogged": ("architecture", "One daily line settles every unlogged change, so the stop check fires once."),
    "other": ("tests", "A test records an unknown block as other and keeps no text, until the pattern has a name."),
    "handovers": ("architecture", "The coordinator starts the next session itself, so nobody is asked for a paste prompt."),
    "helper-no-model": ("types", "A helper start without a model is refused, so an unset start cannot run."),
    "steering:plain-words": ("lint", "A lint rejects a reply that is not plain words, so that steer is not repeated."),
    "steering:too-much": ("lint", "A lint rejects a reply past the plain-words length, so that steer is not repeated."),
    "steering:dont-ask": ("architecture", "The agent decides what it can answer, and only the allowed reasons reach Dom."),
}


def zeros_for(tally):
    weeks, projects = set(), set()
    for week, project in tally.activity:
        weeks.add(week)
        projects.add(project)
    for week, project, _pattern in tally.blocks:
        weeks.add(week)
        projects.add(project)
    for week, project in list(tally.handovers) + list(tally.helpers):
        weeks.add(week)
        projects.add(project)
    for week, project, _word in tally.steers:
        weeks.add(week)
        projects.add(project)
    return sorted(weeks), sorted(projects)


def render(tally):
    weeks, projects = zeros_for(tally)
    lines = ["Friction, by week and project. Weeks start Monday, America/New_York. No command text and no content.", ""]
    if not weeks:
        weeks, projects = ["(none)"], ["(none)"]
    else:
        start = datetime.date.fromisoformat(weeks[0])
        end = datetime.date.fromisoformat(weeks[-1])
        filled = []
        day = start
        while day <= end:
            filled.append(day.isoformat())
            day += datetime.timedelta(days=7)
        weeks = filled
    for week in weeks:
        lines.append("week %s" % week)
        for project in projects:
            lines.append("  project %s" % project)
            parts = ["%s %d" % (name, tally.blocks[(week, project, name)]) for name in HOOKS]
            lines.append("    hook blocks: %s" % ", ".join(parts))
            lines.append("    handovers: %d" % tally.handovers[(week, project)])
            set_n, unset_n = tally.helpers[(week, project)]
            lines.append("    helper starts with no model: %d of %d" % (unset_n, set_n + unset_n))
            steer = ", ".join("%s %d" % (name, tally.steers[(week, project, name)]) for name in STEERS)
            lines.append("    steering: %s" % steer)
        lines.append("")
    n = tally.health_sessions
    lines.append("Skipped the health workspace: %d session%s." % (n, "" if n == 1 else "s"))
    lines.append("")
    if tally.unreadable:
        lines.append("Unreadable, no number for that row:")
        shown = tally.unreadable[:30]
        for session, field in shown:
            lines.append("  session %s field %s" % (session, field))
        extra = len(tally.unreadable) - len(shown)
        if extra:
            lines.append("  and %d more" % extra)
    else:
        lines.append("Unreadable: none")
    lines.append("")
    lines.append("Top patterns, a check in /correct order (%s):" % ", ".join(ORDER))
    ranked = []
    for pattern, sessions in tally.proof.items():
        total = sum(slot[0] for slot in sessions.values())
        if total:
            ranked.append((total, pattern, sessions))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    if not ranked:
        lines.append("  none")
    for total, pattern, sessions in ranked:
        layer, proposal = PROPOSALS.get(pattern, ("docs", "No earlier check fits, so the steer is written down only after the other four cannot catch it."))
        best = None
        for session, (count, week, meta) in sessions.items():
            project, rid = meta
            cand = (-count, week, session)
            if best is None or cand < best[0]:
                best = (cand, session, count, week, project, rid)
        _key, session, count, week, project, rid = best
        label = pattern if pattern.startswith("steering:") or pattern in ("handovers", "helper-no-model") else "hook:" + pattern
        lines.append("  %s %d" % (label, total))
        lines.append("    order: %s" % ", ".join(ORDER))
        lines.append("    check: %s" % layer)
        lines.append("    proposal: %s" % proposal)
        lines.append("    proved: session %s week %s project %s row %s count %d" % (session, week, project, rid, count))
    return "\n".join(lines) + "\n"


def copy_key(path):
    """Files that are copies of one session: the same session name, or the same subagent under it."""
    if path.parent.name == "subagents":
        return ("sub", path.parent.parent.name.casefold(), path.name.casefold())
    return ("main", path.name.casefold())


def canonical_transcripts(files):
    """One file per session. A bulk copy can leave a smaller partial, so the largest wins (as run.py size does)."""
    groups = {}
    for path in files:
        groups.setdefault(copy_key(path), []).append(path)
    chosen = [max(group, key=lambda path: (path.stat().st_size, path.as_posix())) for group in groups.values()]
    return sorted(chosen, key=lambda path: path.as_posix())


def transcript_files(root):
    projects = root / "projects"
    if not projects.is_dir():
        return []
    found = []
    for path in projects.rglob("*"):
        if path.is_file() and is_transcript(path, projects):
            found.append(path)
    # a session file sorts ahead of its subagents/ folder ('.' before '/'), so the cited row is the parent's
    return sorted(found, key=lambda path: path.as_posix())


def hook_files(root):
    found = []
    named = root / "hook-log.jsonl"
    if named.is_file():
        found.append(named)
    for folder, pattern in ((root / "debug", "*"), (root / "hooks", "*.jsonl")):
        if folder.is_dir():
            found.extend(p for p in folder.glob(pattern) if p.is_file() and p.suffix.lower() in (".jsonl", ".txt"))
    return sorted(found)


def extra_hooks(path):
    target = Path(path)
    if target.is_file():
        return [target]
    if target.is_dir():
        return sorted(p for p in target.rglob("*") if p.is_file() and p.suffix.lower() in (".jsonl", ".txt"))
    raise ValueError("--hooks %s is not a file or folder" % path)


def collect(roots, hooks):
    tally = Tally()
    files = []
    for root in roots:
        files.extend(transcript_files(root))
    files = canonical_transcripts(files)
    for path in files:
        if path.parent.name == "subagents":
            encoded, under = path.parents[2].name, True
        else:
            encoded, under = path.parent.name, False
        if encoded_health(encoded):
            tally.health_sessions += 1
            tally.skipped_sessions.add(path.stem)
            continue
        tally.read_transcript(path, under)
    logs = []
    for root in roots:
        logs.extend(hook_files(root))
    for path in hooks:
        logs.extend(extra_hooks(path))
    seen = set()
    for path in logs:
        key = str(path.resolve()) if path.exists() else str(path)
        if key in seen:
            continue
        seen.add(key)
        if encoded_health(path.parent.name):
            tally.health_sessions += 1
            continue
        tally.read_hook_log(path)
    return tally


def default_roots():
    home = Path.home()
    return sorted(p for p in home.glob(".claude*") if p.is_dir())


_CHARTS = None


def charts():
    """The chart command, loaded from this repo. It is not a package."""
    global _CHARTS
    if _CHARTS is None:
        try:
            path = hq_paths.hq_script("charts", "check.py", vendored=hq_paths.vendored_charts_check())
        except hq_paths.HQPathError as err:
            raise OSError(str(err)) from None
        spec = importlib.util.spec_from_file_location("hq_charts_check", path)
        if spec is None or spec.loader is None:
            raise OSError("charts check is not readable")
        sys.dont_write_bytecode = True
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _CHARTS = mod
    return _CHARTS


def current_week():
    return week_of(datetime.datetime.now(datetime.timezone.utc))


def health_row(row):
    if HEALTH_ENCODED.search(str(row.get("project", ""))) is not None:
        return True
    path = row.get("path") if isinstance(row.get("path"), str) else ""
    return any(HEALTH_ENCODED.search(part) is not None for part in path.split("/"))


def unreadable_finding(found):
    for item in found:
        if item.startswith(("staleness not checked", "confirmed commit ", "a draft")):
            return True
    return False


def marked_bug(text):
    return any(line.strip() == "Chart: bug" for line in text.splitlines())


def log_commits(mod, repo, confirmed, paths):
    """Commits after confirmed that touch paths, oldest first. None when git cannot say."""
    if not paths:
        return []
    code, out, _ = mod.git(repo, "log", "--reverse", "--format=%H%x09%cI", "%s..HEAD" % confirmed, "--", *paths)
    if code != 0:
        return None
    rows = []
    for line in out.splitlines():
        sha, sep, when = line.partition("\t")
        if sep and sha and when:
            rows.append((sha, when))
    return rows


def dirty(mod, repo, paths):
    """True when the work tree differs from HEAD on these paths. None when git cannot say."""
    if not paths:
        return False
    code, out, _ = mod.git(repo, "status", "--porcelain", "--", *paths)
    if code != 0:
        return None
    return bool(out.strip())


def covered_names(mod, repo, confirmed, coverage):
    """Every name a covered file has had since confirmed, including a middle rename."""
    names, seen = [], set()
    for item in coverage:
        if item not in seen:
            seen.add(item)
            names.append(item)
    code, out, _ = mod.git(
        repo, "log", "--reverse", "--find-renames", "--name-status", "--format=",
        "%s..HEAD" % confirmed,
    )
    if code != 0:
        return None
    texts = [out]
    code, work, _ = mod.git(repo, "diff", "--find-renames", "--name-status", "HEAD")
    if code != 0:
        return None
    texts.append(work)
    for text in texts:
        for line in text.splitlines():
            parts = line.split("\t")
            if len(parts) >= 3 and parts[0].startswith("R") and parts[1] in seen and parts[2] not in seen:
                seen.add(parts[2])
                names.append(parts[2])
    return names


def is_ancestor(mod, repo, older, newer):
    if older == newer:
        return True
    code, _, _ = mod.git(repo, "merge-base", "--is-ancestor", older, newer)
    if code in (0, 1):
        return code == 0
    return None


def commit_message(mod, repo, sha):
    code, out, _ = mod.git(repo, "log", "-1", "--format=%B", sha)
    if code != 0:
        return None
    return out


def week_of_stamp(stamp):
    got = parse_time(stamp)
    if got is None:
        return None
    return week_of(got)


def disposition(mod, path, data, ident):
    """(status, week, id) for a stale chart, None when it is current, or not checked."""
    word, found = mod.freshness(path, data)
    if word == "fresh":
        return None
    if word != "stale" or unreadable_finding(found):
        return ("not checked", None, ident)
    repo = mod.find_repo(path)
    if repo is None:
        return ("not checked", None, ident)
    try:
        rel = path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return ("not checked", None, ident)
    confirmed = data["confirmed"]
    paths = covered_names(mod, repo, confirmed, data["coverage"])
    if paths is None:
        return ("not checked", None, ident)
    drift_commits = log_commits(mod, repo, confirmed, paths)
    chart_commits = log_commits(mod, repo, confirmed, [rel])
    if drift_commits is None or chart_commits is None:
        return ("not checked", None, ident)
    dirty_chart = dirty(mod, repo, [rel])
    dirty_cov = dirty(mod, repo, paths)
    if dirty_chart is None or dirty_cov is None:
        return ("not checked", None, ident)
    # A chart edit answers only a move it comes after. A later move stays open.
    outstanding = []
    for sha, when in drift_commits:
        answered = False
        for chart_sha, _chart_when in chart_commits:
            flag = is_ancestor(mod, repo, sha, chart_sha)
            if flag is None:
                return ("not checked", None, ident)
            if flag:
                answered = True
                break
        if not answered:
            outstanding.append((sha, when))
    if dirty_cov:
        if dirty_chart:
            return ("updated", current_week(), ident)
        return ("still open", current_week(), ident)
    if not outstanding and drift_commits:
        latest = drift_commits[-1][0]
        qual = []
        for sha, when in chart_commits:
            flag = is_ancestor(mod, repo, latest, sha)
            if flag is None:
                return ("not checked", None, ident)
            if flag:
                qual.append(when)
        if not qual:
            return ("not checked", None, ident)
        got = week_of_stamp(qual[-1])
        if got is None:
            return ("not checked", None, ident)
        return ("updated", got, ident)
    if outstanding and dirty_chart:
        return ("updated", current_week(), ident)
    for sha, when in reversed(outstanding):
        message = commit_message(mod, repo, sha)
        if message is None:
            return ("not checked", None, ident)
        if marked_bug(message):
            got = week_of_stamp(when)
            if got is None:
                return ("not checked", None, ident)
            return ("bug", got, ident)
    if outstanding:
        got = week_of_stamp(outstanding[-1][1])
        if got is None:
            return ("not checked", None, ident)
        return ("still open", got, ident)
    if found:
        return ("still open", current_week(), ident)
    return ("not checked", None, ident)


def one_chart(mod, root, row):
    """(status, week, id). A chart whose file is not in this tree is not opened."""
    path = mod.chart_in_tree(root, row)
    if path is None:
        return ("not in this tree", None, None)
    try:
        data, got = mod.load_chart(path)
    except OSError:
        return ("not checked", None, None)
    if got or not data:
        return ("not checked", None, None)
    try:
        return disposition(mod, path, data, data["id"])
    except OSError:
        return ("not checked", None, data.get("id"))


def chart_lines(root, registry=None):
    mod = charts()
    rows, problems = mod.load_registry(Path(registry) if registry is not None else mod.registry_file(root))
    if rows is None:
        return ["Chart staleness", "  registry not read"]
    items, unchecked, outside, skipped = [], [], [], 0
    if problems:
        unchecked.append("    a registry row: not checked")
    for row in rows:
        if health_row(row):
            skipped += 1
            continue
        got = one_chart(mod, root, row)
        if got is None:
            continue
        status, week, ident = got
        project = row["project"]
        if status == "not in this tree":
            outside.append("    %s: %s" % (project, row["path"]))
        elif status == "not checked":
            unchecked.append("    %s: not checked" % project if not ident else "    %s %s: not checked" % (project, ident))
        else:
            items.append((week, project, ident, status))
    lines = ["Chart staleness"]
    if not items and not unchecked and not outside:
        lines.append("  none")
    weeks = sorted({item[0] for item in items})
    for week in weeks:
        lines.append("  week %s" % week)
        group = [item for item in items if item[0] == week]
        group.sort(key=lambda item: (item[1].casefold(), item[2].casefold()))
        for _week, project, ident, status in group:
            lines.append("    %s %s: %s" % (project, ident, status))
    if outside:
        lines.append("  not in this tree")
        for line in sorted(outside, key=str.casefold):
            lines.append(line)
    if unchecked:
        lines.append("  not checked")
        for line in sorted(unchecked, key=str.casefold):
            lines.append(line)
    if skipped:
        noun = "chart" if skipped == 1 else "charts"
        lines.append("  skipped health %s: %d" % (noun, skipped))
    return lines


def chart_staleness_text(root, registry=None):
    try:
        lines = chart_lines(root, registry=registry)
    except OSError:
        lines = ["Chart staleness", "  registry not read"]
    return "\n" + "\n".join(lines) + "\n"



def default_charts_tree():
    """The HQ tree passed to chart_in_tree when --charts is omitted.

    Follows charts_dir() (CHARTS_HOME -> $HQ_ROOT/charts -> a cwd walk-up)
    and uses that folder's parent. The registry file itself is
    default_registry_file(), which reads $CHARTS_HOME/registry.json even
    when that folder is not named charts/.
    """
    return hq_paths.charts_dir().parent


def default_registry_file():
    """Path of charts/registry.json via the charts-folder resolver (CHARTS_HOME first).

    The file is not required to exist: a missing registry must not abort
    the weekly report. chart_lines() then prints "registry not read".
    """
    return hq_paths.charts_dir() / "registry.json"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", action="append", default=[], help="a Claude config folder (repeatable). Default: every ~/.claude*")
    ap.add_argument("--hooks", action="append", default=[], help="a hook log file or folder (repeatable)")
    ap.add_argument("--charts", help="the HQ tree whose charts/registry.json is read. Default: $CHARTS_HOME, $HQ_ROOT/charts, or a cwd walk-up")
    args = ap.parse_args(argv)
    try:
        roots = [Path(p) for p in args.root] if args.root else default_roots()
        for root in roots:
            if not root.is_dir():
                raise ValueError("--root %s is not a folder" % root)
        for path in args.hooks:
            if not Path(path).exists():
                raise ValueError("--hooks %s is not a file or folder" % path)
        if args.charts:
            charts_root = Path(args.charts)
            if not charts_root.is_dir():
                raise ValueError("--charts %s is not a folder" % args.charts)
            registry = None
        else:
            try:
                charts_root = default_charts_tree()
                registry = default_registry_file()
            except hq_paths.HQPathError:
                # The weekly transcript report does not need HQ. A missing
                # checkout or charts folder must not abort it.
                charts_root = None
                registry = None
        sys.stdout.reconfigure(errors="replace")
        sys.stdout.write(render(collect(roots, args.hooks)))
        if charts_root is None:
            sys.stdout.write("\nChart staleness\n  registry not read\n")
        else:
            sys.stdout.write(chart_staleness_text(charts_root, registry=registry))
    except (OSError, ValueError) as err:
        raise SystemExit("friction.py: %s" % err)


if __name__ == "__main__":
    main()


