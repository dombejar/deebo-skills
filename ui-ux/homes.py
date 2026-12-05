"""Every line has a home (ticket 201): the lint between the list and the pieces.

Each kind of line has a home, a piece of the plugin (or of HQ) that holds it:

- Ask: a screen question in HQ's /to-spec file, docs/agents/to-spec-extra-questions.md,
  as "- A1: <question>?". It is read when an HQ checkout is found ($HQ_ROOT, or a walk up
  from the folder the lint runs in). Without one, the Ask lines are said to be not read here.
  HQ's own shared/screen_questions.py checks the same file.
- Rule: the rule block of skills/ui-ux-rules/SKILL.md, written by rules.py.
- Scan, Probe: the check the line names in its "check" field: ui-ux/checks/<check>.py, with
  `LINE = "<id>"`, a scan half (scan_file or scan_project) for Scan and a probe half (measure)
  for Probe, and a bad stand-in of each kind: tests/standins/<check>/bad*/expect.json.
- Eye: a reviewer question in ui-ux/questions.jsonl.
- Person: the part "A person checks" at the end of the same rule block.
- Report check: a script of skills/coordinate that names it, as "UI and UX line T6".

A line has a home when each of its kinds has one. The lint also fails when a piece holds
a line the list does not have, or holds a line of the wrong kind. Standard library only.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LINES = HERE / "lines.jsonl"
CHECKS = HERE / "checks"
STANDINS = HERE / "tests" / "standins"
RULES_PY = ROOT / "skills" / "ui-ux-rules" / "rules.py"
COORDINATE = ROOT / "skills" / "coordinate"
METHOD = ROOT / "skills" / "ui-ux-rules" / "method"
HQ_PATHS = ROOT / "skills" / "hq_paths.py"
HQ_QUESTIONS = (Path("docs") / "agents" / "to-spec-extra-questions.md",
                Path("docs") / "agents" / "to-tickets-extra-questions.md")

# The order the count table uses: the list's own kinds.
KINDS = ("Ask", "Rule", "Scan", "Probe", "Eye", "Person", "Report check")
HOME = {
    "Ask": "a screen question in HQ's /to-spec file",
    "Rule": "the rule file's rule block",
    "Scan": "a check's scan half and a bad scan stand-in",
    "Probe": "a check's probe half and a bad probe stand-in",
    "Eye": "a reviewer question in questions.jsonl",
    "Person": "the rule file's part \"A person checks\"",
    "Report check": "a coordinate script that names it as \"UI and UX line <id>\"",
}

HALVES = {"Scan": ("scan_file", "scan_project"), "Probe": ("measure",)}
CHECK_NAME = re.compile(r"^[a-z0-9_]+$")
# A naming check only: the script says it holds the line. A docstring may wrap between the words.
REPORT_MARK = re.compile(r"\bUI\s+and\s+UX\s+line\s+([A-Z]\d+)\b")
EXPLAINS = re.compile(r"Explains rules:\s*(.+)")
LINE_ID = re.compile(r"\b[A-Z]\d+\b")
QUESTION = re.compile(r"^\s*-\s+([A-Z]\d+):\s+(\S.*)$")
FENCE = re.compile(r"^\s*(```|~~~)[^`~]*$")


def _text(path: Path) -> str:
    """A file's text. A bad byte is read as a stand-in mark, so it cannot stop the lint."""
    return path.read_bytes().decode("utf-8", "replace")


def load(path: Path = LINES) -> list[dict]:
    """The list's records in its own order. The format lint (lint.py) runs first and names a bad row;
    here a row with no id, or kinds that are not a list of words, is skipped."""
    out = []
    for raw in _text(path).split("\n"):
        if raw.strip():
            try:
                rec = json.loads(raw)
            except (ValueError, RecursionError):
                continue
            kinds = rec.get("kinds") if isinstance(rec, dict) else None
            if (isinstance(rec, dict) and isinstance(rec.get("id"), str) and isinstance(kinds, list)
                    and all(isinstance(k, str) for k in kinds)):
                out.append(rec)
    return out


def _parts(src: str):
    """(the LINE it sets, the names of its top-level functions), read as Python; None when it does not parse."""
    try:
        tree = ast.parse(src)
    except (SyntaxError, ValueError):
        return None
    line, names = None, set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    names.add(t.id)
                    if t.id == "LINE" and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                        line = node.value.value
    return line, names


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _expect_kinds(folder: Path) -> set[str]:
    kinds = set()
    for e in folder.glob("bad*/expect.json"):
        try:
            kind = json.loads(_text(e)).get("kind")
        except (OSError, ValueError, AttributeError, RecursionError):
            continue
        if isinstance(kind, str):
            kinds.add(kind.strip().lower())
    return kinds


def check_homes(records: list[dict], checks: Path = CHECKS, standins: Path = STANDINS) -> list[str]:
    """Scan and Probe lines: a check file with the line's number, its half for each kind, and a bad stand-in of each."""
    probs = []
    by_id = {r["id"]: r for r in records}
    named = {}
    for r in records:
        halves = [k for k in ("Scan", "Probe") if k in r["kinds"]]
        if not halves:
            continue
        name = r.get("check")
        if not isinstance(name, str) or not name:
            probs.append(f"{r['id']}: a {' and '.join(halves)} line that names no check")
            continue
        if not CHECK_NAME.match(name):
            probs.append(f"{r['id']}: its check {name!r} is not a plain file name, such as \"{r['id'].lower()}\"")
            continue
        named[name] = r["id"]
        path = checks / f"{name}.py"
        if not path.is_file():
            probs.append(f"{r['id']}: a {' and '.join(halves)} line with no check file, checks/{name}.py")
            continue
        parts = _parts(_text(path))
        if parts is None:
            probs.append(f"{r['id']}: checks/{name}.py is not Python that parses")
            continue
        line, defs = parts
        if line is None:
            probs.append(f"{r['id']}: checks/{name}.py sets no LINE = \"{r['id']}\"")
        elif line != r["id"]:
            probs.append(f"{r['id']}: checks/{name}.py holds line {line}")
        have = _expect_kinds(standins / name)
        for kind in halves:
            if not defs & set(HALVES[kind]):
                probs.append(f"{r['id']}: a {kind} line, but checks/{name}.py has no {kind.lower()} half")
            elif kind.lower() not in have:
                probs.append(f"{r['id']}: a {kind} line with no bad {kind.lower()} stand-in "
                             f"(tests/standins/{name}/bad*/expect.json)")
    for path in sorted(checks.glob("*.py")):
        if path.name.startswith("_"):
            continue
        parts = _parts(_text(path))
        line = parts[0] if parts else None
        if line is not None and line not in by_id:
            probs.append(f"checks/{path.name}: holds line {line}, which the list does not have")
        elif path.stem not in named:
            probs.append(f"checks/{path.name}: no Scan or Probe line names it in its check field")
    if standins.is_dir():
        for folder in sorted(p for p in standins.iterdir() if p.is_dir()):
            if folder.name not in named:
                probs.append(f"tests/standins/{folder.name}: no Scan or Probe line names this check")
    return probs


def rule_homes(records: list[dict], rules_py: Path = RULES_PY) -> list[str]:
    """Rule and Person lines: the rule file, through its own lint."""
    mod = _module(rules_py, "ui_ux_rules_for_homes")
    return ["rule file: " + p for p in mod.lint_text(mod._read(mod.SKILL), records)]


def report_homes(records: list[dict], folder: Path = COORDINATE) -> list[str]:
    """Report check lines: a coordinate script names each one as "UI and UX line <id>"."""
    probs, found = [], {}
    by_id = {r["id"]: r for r in records}
    for path in sorted(folder.glob("*.py")):
        for lid in REPORT_MARK.findall(_text(path)):
            found.setdefault(lid, path.name)
            rec = by_id.get(lid)
            if rec is None:
                probs.append(f"{folder.name}/{path.name}: names line {lid}, which the list does not have")
            elif "Report check" not in rec["kinds"]:
                probs.append(f"{folder.name}/{path.name}: names line {lid}, which is not a Report check line")
    for r in records:
        if "Report check" in r["kinds"] and r["id"] not in found:
            probs.append(f"{r['id']}: a Report check line that no script in {folder.name}/ names "
                         f"as \"UI and UX line {r['id']}\"")
    return probs


def method_lines(records: list[dict], folder: Path = METHOD) -> list[str]:
    """The method copies: each line they say they explain is in the list."""
    ids = {r["id"] for r in records}
    probs = []
    for path in sorted(folder.rglob("*.md")):
        m = EXPLAINS.search(_text(path))
        for lid in LINE_ID.findall(m.group(1)) if m else []:
            if lid not in ids:
                probs.append(f"method/{path.relative_to(folder).as_posix()}: explains line {lid}, "
                             "which the list does not have")
    return probs


def hq_root():
    """(an HQ checkout or None, why it could not be used): $HQ_ROOT, or a walk up from the working folder.
    A $HQ_ROOT that is not a folder is an error, not a missing checkout."""
    mod = _module(HQ_PATHS, "hq_paths_for_homes")
    try:
        return mod.hq_root(required=False), ""
    except mod.HQPathError as e:
        return None, str(e)


def questions(text: str) -> dict[str, int]:
    """How many questions each tagged line has in a question file. A line inside a code block does not
    count; a block closes only on the fence that opened it. A tag with no words after it is no question."""
    out: Counter = Counter()
    fence = None
    for line in text.replace("\r\n", "\n").split("\n"):
        f = FENCE.match(line)
        if f and (fence is None or f.group(1) == fence):
            fence = None if fence else f.group(1)
            continue
        m = None if fence else QUESTION.match(line)
        if m:
            out[m.group(1)] += 1
    return dict(out)


def ask_homes(records: list[dict], hq, error: str = "") -> tuple[list[str], str]:
    """Ask lines: one question each in HQ's /to-spec file. (problems, a note when HQ was not read)."""
    asks = [r["id"] for r in records if "Ask" in r["kinds"]]
    if error:
        return [f"HQ: {error}"], ""
    if hq is None:
        return [], (f"Ask: {len(asks)} lines; their questions are in HQ, which was not read here "
                    "(set HQ_ROOT to an HQ checkout)")
    by_id = {r["id"]: r for r in records}
    probs, spec = [], {}
    for rel in HQ_QUESTIONS:
        path = Path(hq) / rel
        if not path.is_file():
            probs.append(f"HQ {rel.as_posix()}: no such file")
            continue
        got = questions(_text(path))
        if rel == HQ_QUESTIONS[0]:
            spec = got
        for lid, n in got.items():
            if n > 1:
                probs.append(f"HQ {rel.name}: asks about line {lid} {n} times")
            if lid not in by_id:
                probs.append(f"HQ {rel.name}: asks about line {lid}, which the list does not have")
            elif "Ask" not in by_id[lid]["kinds"]:
                probs.append(f"HQ {rel.name}: asks about line {lid}, which is not an Ask line")
    for lid in asks:
        if lid not in spec and (Path(hq) / HQ_QUESTIONS[0]).is_file():
            probs.append(f"{lid}: an Ask line with no question in HQ {HQ_QUESTIONS[0].name}")
    return probs, ""


def changes(records: list[dict]) -> list[str]:
    """Each line whose kind changed, with its note: "T4 (Report check): Was Probe: ..."."""
    return [f"{r['id']} ({', '.join(r['kinds'])}): {r['note']}" for r in records if isinstance(r.get("note"), str)]


def counts(records: list[dict]) -> list[tuple[str, int]]:
    """(kind, lines that hold it) in the list's kind order, then the lines in all."""
    c = Counter(k for r in records for k in set(r["kinds"]))
    return [(k, c.get(k, 0)) for k in KINDS] + [("Lines", len(records))]


def table(records: list[dict]) -> str:
    """The count of lines by kind, as a Markdown table. A line with two kinds counts under each."""
    rows = ["| Kind | Lines | Home |", "| --- | --- | --- |"]
    for kind, n in counts(records):
        rows.append(f"| {kind} | {n} | {HOME.get(kind, 'one or more kinds each')} |")
    return "\n".join(rows)


def lint(path: Path = LINES, hq="find", rules: bool = True) -> tuple[list[str], list[str]]:
    """(problems, notes) for the list at path and the plugin's pieces. rules=False leaves out the
    rule file, for a caller that runs rules.py's own lint."""
    records = load(path)
    error = ""
    if hq == "find":
        hq, error = hq_root()
    ask, note = ask_homes(records, hq, error)
    probs = (check_homes(records) + (rule_homes(records) if rules else []) + report_homes(records)
             + method_lines(records) + ask)
    return probs, [note] if note else []


# The problems that say a kind of a line has no home. A line that has a home but is wrong
# there (its words differ, its check holds another line) is not counted as unhoused.
NO_HOME = re.compile(r"^(?:rule file: |questions\.jsonl: )?([A-Z]\d+): (?:"
                     r"a [A-Za-z ]+ line that names no check"
                     r"|a [A-Za-z ]+ line with no check file\b"
                     r"|a (?:Scan|Probe) line, but checks/\S+ has no (?:scan|probe) half"
                     r"|a (?:Scan|Probe) line with no bad (?:scan|probe) stand-in"
                     r"|the skill misses this (?:Rule|Person) line"
                     r"|an Eye line with no reviewer question"
                     r"|an Ask line with no question"
                     r"|a Report check line that no script)")


def unhoused(probs: list[str]) -> list[str]:
    """The ids of the lines with a kind that has no home, in the order the problems name them."""
    out = []
    for p in probs:
        m = NO_HOME.match(p)
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out


if __name__ == "__main__":   # python ui-ux/homes.py: the same as ui-ux/lint.py
    import sys
    sys.path.insert(0, str(HERE))
    import lint as _lint   # noqa: E402
    sys.exit(_lint.main(sys.argv[1:]))
