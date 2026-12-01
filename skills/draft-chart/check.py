"""Lint a chart, render its picture, and report coverage and staleness.

Run (from the project that holds the chart, or pass --root / $CHARTS_HOME):
    python -I check.py lint [charts...]                       # shape only; no charts is clean
    python -I check.py lint --root DIR                  # every chart under DIR, except tests/
    python -I check.py render CHART                     # lint, then write the Mermaid beside it
    python -I check.py report CHART [--repo DIR]        # coverage and staleness; writes nothing
    python -I check.py touched --diff FILE [--root DIR] # charts whose coverage the diff touches
    python -I check.py handoff CHART [--area FILE ...] [--repo DIR]
        # the picture in a reader's words; a draft asks Dom to rule
    python -I check.py registry [--root DIR]
        # the registry, every chart whose file is in this tree, and each workspace's written none
        # a chart kept outside this tree is named and does not fail the check

A bad chart or a bad argument changes nothing and exits non-zero.
The picture is the chart's name with .json changed to .md. The format is FORMAT.md in this skill folder.
handoff writes nothing. A draft stays out of the registry, the tests, and CI.
registry writes nothing. A draft stays out of the registry. A chart whose file is not in this tree is not opened.
"""
import argparse
import os
import json
import re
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

SKILL_DIR = Path(__file__).resolve().parent


def default_charts_root():
    return hq_paths.charts_dir()


def default_target_root():
    """The HQ checkout used as the registry --root tree (workspaces, chart_in_tree).

    Follows charts_dir() (CHARTS_HOME -> $HQ_ROOT/charts -> a cwd walk-up)
    and uses that folder's parent. The registry file itself is
    default_registry_file(), which reads $CHARTS_HOME/registry.json even
    when that folder is not named charts/.
    """
    return hq_paths.charts_dir().parent


def default_registry_file():
    """Path of charts/registry.json via the charts-folder resolver (CHARTS_HOME first).

    The file is not required to exist: load_registry() reports
    "no registry at …" when it is missing.
    """
    return hq_paths.charts_dir() / "registry.json"
ID = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
SHA = re.compile(r"^[0-9a-fA-F]{7,40}$")
SEG = re.compile(r"^[A-Za-z0-9_.-]+$")
TOP = {"id", "initial", "states", "coverage", "confirmed", "rules", "stub", "description"}
STATE = {"description", "on", "type", "gate", "ruling"}
MOVE = {"target", "description", "guard", "gate", "ruling"}
RULE = {"id", "description"}
SKIP = {".git", "__pycache__", "tests"}


def words(value):
    """A one-line label a person can read."""
    return isinstance(value, str) and value == value.strip() and "\n" not in value and any(c.isalpha() for c in value)


def label_ok(value, key):
    """The words label, which is not the state's or the move's own name."""
    return words(value) and value.casefold() != str(key).casefold()


def coverage_ok(path):
    if not isinstance(path, str) or not path or "\\" in path or path.startswith("/") or ":" in path:
        return False
    parts = path.split("/")
    return all(SEG.match(part) and part not in (".", "..") for part in parts)


def single_final(data):
    states = data.get("states")
    if not isinstance(states, dict) or len(states) != 1:
        return False
    state = next(iter(states.values()))
    return isinstance(state, dict) and state.get("type") == "final" and not state.get("on")


def lint_gate(node, where, problems):
    # 1 == True in Python, so a number must not pass as a gate. The picture only draws a real boolean.
    if "gate" in node and not isinstance(node["gate"], bool):
        problems.append("gate on %s must be true or false" % where)
    if "ruling" in node and not words(node["ruling"]):
        problems.append("ruling on %s must be words" % where)


def lint_chart(data):
    """Shape problems for one chart object, as plain sentences. Empty means the chart is valid."""
    problems = []
    for key in data:
        if key not in TOP:
            problems.append("unknown field '%s'" % key)
    if not isinstance(data.get("id"), str) or not ID.match(data.get("id") or ""):
        problems.append("chart has no id")
    if "description" in data and not words(data["description"]):
        problems.append("chart description must be words")

    # bare_stub: one final state, no moves, coverage may be empty.
    # open_draft: a machine Dom has not ruled on. It has moves, names its files, and has no last-confirmed commit.
    bare_stub = False
    open_draft = False
    if "stub" in data:
        if not words(data["stub"]):
            problems.append("stub must be words")
        elif single_final(data):
            bare_stub = True
        elif "confirmed" not in data:
            open_draft = True
        else:
            problems.append("a stub with a last-confirmed commit is a single final state with no moves")

    if "coverage" not in data or not isinstance(data.get("coverage"), list):
        problems.append("chart has no coverage list")
    else:
        for i, item in enumerate(data["coverage"], 1):
            if not coverage_ok(item):
                problems.append("coverage %d is not a file path in the repo" % i)
        if not data["coverage"] and not bare_stub:
            problems.append("chart names no covered files")

    confirmed = data.get("confirmed")
    if bare_stub or open_draft:
        if "confirmed" in data and (not isinstance(confirmed, str) or not SHA.match(confirmed)):
            problems.append("confirmed must be the last-confirmed commit")
    elif "confirmed" not in data:
        problems.append("chart has no last-confirmed commit")
    elif not isinstance(confirmed, str) or not SHA.match(confirmed):
        problems.append("confirmed must be the last-confirmed commit")

    if "rules" in data:
        rules = data["rules"]
        if not isinstance(rules, list):
            problems.append("rules must be a list")
        else:
            for i, rule in enumerate(rules, 1):
                if not isinstance(rule, dict):
                    problems.append("rule %d is not an object" % i)
                    continue
                for key in rule:
                    if key not in RULE:
                        problems.append("unknown field '%s' on rule %d" % (key, i))
                if not isinstance(rule.get("id"), str) or not ID.match(rule.get("id") or ""):
                    problems.append("rule %d has no id" % i)
                elif not label_ok(rule.get("description"), rule["id"]):
                    problems.append("rule %d has no words label" % i)

    states = data.get("states")
    if not isinstance(states, dict) or not states:
        problems.append("chart has no states")
        return problems

    initial = data.get("initial")
    if not isinstance(initial, str) or not initial:
        problems.append("chart has no initial state")
    elif initial not in states:
        problems.append("initial state '%s' is not a state" % initial)

    edges = {}
    move_count = 0
    for name, state in states.items():
        if not isinstance(name, str) or not ID.match(name):
            problems.append("state name '%s' must be a short name" % name)
        if not isinstance(state, dict):
            problems.append("state '%s' is not an object" % name)
            continue
        edges[name] = []
        for key in state:
            if key not in STATE:
                problems.append("unknown field '%s' on state '%s'" % (key, name))
        if not label_ok(state.get("description"), name):
            problems.append("state '%s' has no words label" % name)
        if "type" in state and state["type"] != "final":
            problems.append("state '%s' has type '%s'; the only type is final" % (name, state["type"]))
        lint_gate(state, "state '%s'" % name, problems)
        ons = state.get("on", {})
        if "on" in state and not isinstance(ons, dict):
            problems.append("moves of state '%s' are not an object" % name)
            ons = {}
        if state.get("type") != "final" and not ons:
            problems.append("state '%s' is a dead end and is not a final state" % name)
        if not isinstance(ons, dict):
            continue
        for event, move in ons.items():
            if not isinstance(event, str) or not ID.match(event):
                problems.append("move name '%s' on state '%s' must be a short name" % (event, name))
            if not isinstance(move, dict):
                problems.append("move '%s' of state '%s' has no words label" % (event, name))
                continue
            move_count += 1
            for key in move:
                if key not in MOVE:
                    problems.append("unknown field '%s' on move '%s' of state '%s'" % (key, event, name))
            if not label_ok(move.get("description"), event):
                problems.append("move '%s' of state '%s' has no words label" % (event, name))
            lint_gate(move, "move '%s' of state '%s'" % (event, name), problems)
            if "guard" in move and not words(move["guard"]):
                problems.append("guard on move '%s' of state '%s' must be words" % (event, name))
            target = move.get("target")
            if not isinstance(target, str) or not ID.match(target):
                problems.append("move '%s' of state '%s' has no target" % (event, name))
            elif target not in states:
                problems.append("move '%s' of state '%s' goes to '%s', which is not a state" % (event, name, target))
            else:
                edges[name].append(target)

    if isinstance(initial, str) and initial in edges:
        seen = set()
        stack = [initial]
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(nxt for nxt in edges.get(cur, []) if nxt not in seen)
        for name in edges:
            if name not in seen:
                problems.append("state '%s' is not reachable from '%s'" % (name, initial))
    if move_count == 0 and not bare_stub:
        problems.append("chart has no moves")
    return problems


def load_chart(path):
    """(data, problems). data is set only when the file is a valid chart."""
    path = Path(path)
    if not path.is_file():
        return None, ["%s: no chart at that path" % path]
    try:
        raw = path.read_bytes()
    except OSError as err:
        return None, ["%s: cannot read chart (%s)" % (path, err.strerror or err)]
    if not raw.strip():
        return None, ["%s: chart is empty" % path]
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, ["%s: chart is not valid UTF-8" % path]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as err:
        return None, ["%s: chart is not valid JSON (%s)" % (path, err.msg)]
    if not isinstance(data, dict):
        return None, ["%s: chart must be a JSON object" % path]
    problems = lint_chart(data)
    if problems:
        return None, ["%s: %s" % (path, item) for item in problems]
    return data, []


def iter_charts(root):
    root = Path(root)
    if not root.is_dir():
        return []
    found = []
    for path in sorted(root.rglob("*.chart.json")):
        if SKIP.intersection(path.relative_to(root).parts):
            continue
        found.append(path)
    return found


def esc(text):
    return text.replace("\\", "/").replace('"', "'").replace("`", "'")


def move_label(move):
    bits = [move["description"]]
    if move.get("guard"):
        bits.append(move["guard"])
    label = " - ".join(bits)
    if move.get("gate") is True:
        label += ". Gate."
    return esc(label)


def picture(data, source_name):
    """The Mermaid picture. Generated from the chart; the .md file is not edited by hand."""
    lines = ["stateDiagram-v2"]
    for name, state in data["states"].items():
        shown = esc(state["description"])
        if state.get("gate") is True:
            shown += ". Gate."
        lines.append('  state "%s" as %s' % (shown, name))
    lines.append("  [*] --> %s" % data["initial"])
    for name, state in data["states"].items():
        for move in state.get("on", {}).values():
            lines.append("  %s --> %s : %s" % (name, move["target"], move_label(move)))
        if state.get("type") == "final":
            lines.append("  %s --> [*]" % name)
    body = "\n".join(lines) + "\n"
    return "# %s\n\nGenerated from `%s`. Change the chart, then render again.\n\n```mermaid\n%s```\n" % (
        data["id"], source_name, body)


def picture_path(path):
    path = Path(path)
    if path.suffix == ".json":
        return path.with_suffix(".md")
    return path.with_name(path.name + ".md")


def gate_words(node):
    """The gate sentence for a state or a move. A false gate is not a gate."""
    if node.get("gate") is not True:
        return ""
    line = ". Gate."
    if node.get("ruling"):
        line += " Ruling: %s." % node["ruling"]
    return line


def sentence(text):
    text = text.rstrip()
    if text.endswith((".", "?", "!")):
        return text
    return text + "."


def in_words(data):
    """The chart as a reader would say it. State ids stay out of these lines."""
    lines = []
    states = data["states"]
    for state in states.values():
        lines.append(sentence(state["description"] + gate_words(state)))
        for move in state.get("on", {}).values():
            line = move["description"]
            if move.get("guard"):
                line += ", when %s" % move["guard"]
            line += ". " + states[move["target"]]["description"]
            line += gate_words(move)
            lines.append(sentence(line))
    return lines


def touches_gate(data):
    for state in data["states"].values():
        if state.get("gate") is True:
            return True
        for move in state.get("on", {}).values():
            if move.get("gate") is True:
                return True
    return False


def area_name(token):
    path = token.replace("\\", "/").strip()
    while path.startswith("./"):
        path = path[2:]
    return path


def git(repo, *args):
    run = subprocess.run(
        ["git", "-C", str(repo), "-c", "core.quotepath=false", *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return run.returncode, run.stdout or "", run.stderr or ""


def find_repo(path):
    start = Path(path).resolve()
    if start.is_file():
        start = start.parent
    for cand in [start, *start.parents]:
        code, out, _ = git(cand, "rev-parse", "--is-inside-work-tree")
        if code == 0 and out.strip() == "true":
            code, root, _ = git(cand, "rev-parse", "--show-toplevel")
            if code == 0 and root.strip():
                return Path(root.strip())
    return None


def drift(repo, commit, confirmed, coverage):
    """How covered files moved since the last-confirmed commit. A rename stays covered."""
    code, out, _ = git(repo, "diff", "--name-status", "--find-renames", commit)
    if code != 0:
        return ["staleness not checked; git diff failed"]
    renames = {}
    changed = set()
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        status = parts[0]
        if status.startswith("R") and len(parts) >= 3:
            renames[parts[1]] = parts[2]
        elif status.startswith("C") and len(parts) >= 3:
            changed.add(parts[2])
        else:
            changed.add(parts[1])
    code, untracked, _ = git(repo, "ls-files", "--others", "--exclude-standard")
    extras = set(untracked.splitlines()) if code == 0 else set()
    findings = []
    for path in coverage:
        if path in renames:
            findings.append("%s renamed to %s since %s" % (path, renames[path], confirmed))
        elif path in changed or path in extras:
            findings.append("%s changed since %s" % (path, confirmed))
        else:
            existed = git(repo, "cat-file", "-e", "%s:%s" % (commit, path))[0] == 0
            if existed and (Path(repo) / path).is_file():
                continue
            if not existed and not (Path(repo) / path).is_file():
                findings.append("%s is not in this repo" % path)
            else:
                findings.append("%s changed since %s" % (path, confirmed))
    return findings


def renames_since(repo, confirmed):
    """old path -> current path, from the last-confirmed commit to the work tree."""
    code, full, _ = git(repo, "rev-parse", "--verify", "--quiet", confirmed + "^{commit}")
    if code != 0:
        return {}
    code, out, _ = git(repo, "diff", "--name-status", "--find-renames", full.strip())
    if code != 0:
        return {}
    renames = {}
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[0].startswith("R"):
            renames[parts[1]] = parts[2]
    return renames


def current_path(renames, path):
    seen = set()
    while path in renames and path not in seen:
        seen.add(path)
        path = renames[path]
    return path


def git_path(token):
    token = token.strip().split("\t", 1)[0].strip()
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        token = token[1:-1]
    if token in ("/dev/null", "dev/null"):
        return None
    if token.startswith("a/") or token.startswith("b/"):
        token = token[2:]
    if token in ("/dev/null", "dev/null"):
        return None
    return token or None


def parse_diff(text):
    """(renames, paths) from a unified diff. renames maps the old path to the new one."""
    renames = {}
    paths = set()
    pending = None
    for line in text.splitlines():
        if line.startswith("diff --git "):
            pending = None
            parts = line.split()
            if len(parts) >= 4:
                old, new = git_path(parts[2]), git_path(parts[3])
                if old:
                    paths.add(old)
                if new:
                    paths.add(new)
                if old and new and old != new:
                    renames[old] = new
        elif line.startswith("rename from "):
            pending = git_path(line[len("rename from "):])
            if pending:
                paths.add(pending)
        elif line.startswith("rename to "):
            new = git_path(line[len("rename to "):])
            if new:
                paths.add(new)
            if pending and new:
                renames[pending] = new
            pending = None
        elif line.startswith("--- ") or line.startswith("+++ "):
            path = git_path(line[4:])
            if path:
                paths.add(path)
    return renames, paths


REG_KEYS = {"project", "path", "tier", "owner", "model"}


def registry_file(root):
    return Path(root) / "charts" / "registry.json"


def workspaces(root):
    root = Path(root)
    if not root.is_dir():
        return []
    return [p for p in sorted(root.iterdir()) if p.is_dir() and (p / "WORKSPACE.yaml").is_file()]


def strip_yaml_comment(line):
    """Drop a # comment. A # inside quotes stays, so a written none can cite an issue."""
    out = []
    quote = ""
    for ch in line:
        if quote:
            out.append(ch)
            if ch == quote:
                quote = ""
            continue
        if ch in "\"'":
            quote = ch
            out.append(ch)
            continue
        if ch == "#":
            break
        out.append(ch)
    return "".join(out).strip()


def written_none(folder):
    """('none', text), ('missing', None), or ('error', sentence). A written none starts with none."""
    path = folder / "WORKSPACE.yaml"
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as err:
        return "error", "cannot read %s (%s)" % (folder.name, err.strerror or err)
    value = None
    for line in text.splitlines():
        body = strip_yaml_comment(line)
        if not body.lower().startswith("charts:"):
            continue
        value = body.split(":", 1)[1].strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1].strip()
        break
    if value is not None and value.casefold().startswith("none"):
        return "none", value
    return "missing", None


def row_problems(row, n):
    """Shape problems for one registry row. Empty means the row can be checked."""
    problems = []
    if not isinstance(row, dict):
        return ["registry row %d is not an object" % n]
    for key in row:
        if key not in REG_KEYS:
            problems.append("unknown field '%s' on registry row %d" % (key, n))
    if not words(row.get("project")):
        problems.append("registry row %d has no project" % n)
    if not coverage_ok(row.get("path") if isinstance(row.get("path"), str) else ""):
        problems.append("registry row %d has no path in the repo" % n)
    tier = row.get("tier")
    if isinstance(tier, bool) or tier not in (0, 1, 2):
        problems.append("registry row %d tier must be 0, 1 or 2" % n)
    if not words(row.get("owner")):
        problems.append("registry row %d has no owner" % n)
    if not isinstance(row.get("model"), bool):
        problems.append("registry row %d must say whether a model exists" % n)
    return problems


def load_registry(path):
    """(rows, problems). rows is None when the file itself cannot be read."""
    if not path.is_file():
        return None, ["no registry at %s" % path]
    try:
        raw = path.read_bytes()
    except OSError as err:
        return None, ["cannot read registry (%s)" % (err.strerror or err)]
    if not raw.strip():
        return None, ["registry is empty"]
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, ["registry is not valid UTF-8"]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as err:
        return None, ["registry is not valid JSON (%s)" % err.msg]
    if not isinstance(data, dict) or set(data) != {"charts"} or not isinstance(data.get("charts"), list):
        return None, ["registry must be an object with a charts list"]
    rows, problems = [], []
    for n, row in enumerate(data["charts"], 1):
        got = row_problems(row, n)
        problems.extend(got)
        if not got:
            rows.append(row)
    return rows, problems


def glossary_text(root, project):
    """The project's glossary, or None when it has no glossary file. Absence is not a failure."""
    folder = Path(root) / project
    path = folder / "GLOSSARY.md" if folder.is_dir() else Path(root) / "GLOSSARY.md"
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8-sig")
    except OSError:
        return None


def term_in(glossary, name):
    return re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(name), glossary) is not None


def new_terms(data, glossary):
    """State and event names that are not in the glossary. No synonym is offered."""
    if glossary is None:
        return []
    problems = []
    seen = set()
    for name, state in data["states"].items():
        names = [name, *state.get("on", {})]
        for term in names:
            if term in seen or term_in(glossary, term):
                continue
            seen.add(term)
            problems.append("new term '%s'" % term)
    return problems


def gate_rulings(data):
    """A gate with no ruling. The lint allows the ruling to be left out; this check does not."""
    problems = []
    for name, state in data["states"].items():
        if state.get("gate") is True and not state.get("ruling"):
            problems.append("state '%s' is a gate with no ruling" % name)
        for event, move in state.get("on", {}).items():
            if move.get("gate") is True and not move.get("ruling"):
                problems.append("move '%s' of state '%s' is a gate with no ruling" % (event, name))
    return problems


def freshness(path, data):
    """(word, findings). word is fresh, stale, or draft. A draft is not a last-confirmed commit."""
    if "confirmed" not in data:
        return "draft", ["a draft stays out of the registry"]
    repo = find_repo(path)
    code, inside, _ = git(repo, "rev-parse", "--is-inside-work-tree") if repo else (1, "", "")
    if repo is None or code != 0 or inside.strip() != "true":
        return "stale", ["staleness not checked; not a git repo"]
    code, full, _ = git(repo, "rev-parse", "--verify", "--quiet", data["confirmed"] + "^{commit}")
    if code != 0:
        return "stale", ["confirmed commit %s is not in this repo" % data["confirmed"]]
    found = drift(repo, full.strip(), data["confirmed"], data["coverage"])
    if found:
        return "stale", found
    return "fresh", []


def file_in_tree(root, path):
    """True when path is a file inside root. A link that leaves the tree is not."""
    path = Path(path)
    if not path.is_file():
        return False
    try:
        path.resolve().relative_to(Path(root).resolve())
    except (ValueError, OSError):
        return False
    return True


def chart_in_tree(root, row):
    """The chart file in this tree, or None when the project keeps it elsewhere.

    A house chart is the registered path from the tree root. A project checkout
    is that same path inside the project folder. Anything else is left unopened.
    """
    root = Path(root)
    direct = root / row["path"]
    if file_in_tree(root, direct):
        return direct
    nested = root / row["project"] / row["path"]
    if file_in_tree(root, nested):
        return nested
    return None


def cmd_registry(root, registry=None):
    """Check the registry and every workspace. Writes nothing.

    A registered chart whose file is not in this tree is named and not opened.
    It is not a failure. A chart whose file is here is parsed, including staleness.
    """
    root = Path(root)
    rows, problems = load_registry(Path(registry) if registry is not None else registry_file(root))
    lines = []
    loaded = rows is not None
    if rows is None:
        rows = []
    seen = set()
    tier12 = False
    for row in rows:
        project = row["project"]
        seen.add(project)
        if row["tier"] in (1, 2):
            tier12 = True
        model = "yes" if row["model"] else "no"
        head = "%s: path %s, tier %d, owner %s, model %s" % (project, row["path"], row["tier"], row["owner"], model)
        folder = root / project
        if folder.is_dir() and (folder / "WORKSPACE.yaml").is_file():
            kind, value = written_none(folder)
            if kind == "error":
                problems.append(value)
            elif kind == "none":
                # The manifest said none. Do not open the chart file.
                problems.append("%s says none, and the registry lists a chart" % project)
                lines.append(head)
                continue
        path = chart_in_tree(root, row)
        if path is None:
            # The file lives in the project's repo. Do not parse a missing path.
            lines.append("%s, not in this tree" % head)
            continue
        data, got = load_chart(path)
        if got:
            lines.append(head)
            prefix = str(path)
            problems.extend(
                (row["path"] + item[len(prefix):]) if item.startswith(prefix) else item
                for item in got
            )
            continue
        extra = []
        extra.extend(gate_rulings(data))
        extra.extend(new_terms(data, glossary_text(root, project)))
        word, found = freshness(path, data)
        if word == "fresh":
            lines.append("%s, fresh, verified %s" % (head, data["confirmed"]))
        elif word == "draft":
            lines.append("%s, draft" % head)
            extra.extend(found)
        else:
            lines.append("%s, stale, verified %s" % (head, data["confirmed"]))
            extra.extend(found)
        lines.append("  picture: %s" % picture_path(row["path"]).as_posix())
        problems.extend("%s: %s" % (project, item) for item in extra)
    for folder in workspaces(root):
        if folder.name in seen:
            continue
        kind, value = written_none(folder)
        if kind == "error":
            problems.append(value)
        elif kind == "none":
            lines.append("%s: %s" % (folder.name, value))
        else:
            problems.append("%s: no chart and no written none" % folder.name)
    if loaded and not tier12:
        lines.append("no tier 1 or tier 2 charts")
    if lines:
        print("\n".join(lines))
    if problems:
        print("\n".join(problems))
        print("registry: %d problem(s)" % len(problems))
        return 1
    print("registry: clean")
    return 0


def finish(problems):
    print("\n".join(problems))
    print("lint: %d problem(s)" % len(problems))
    return 1


def cmd_lint(root, paths):
    if paths:
        files = [Path(p) for p in paths]
    else:
        files = iter_charts(root)
        if not files:
            print("no charts")
            return 0
    problems = []
    count = 0
    for path in files:
        count += 1
        _data, got = load_chart(path)
        if got:
            problems.extend(got)
        else:
            print("%s: ok" % path)
    if problems:
        return finish(problems)
    noun = "chart" if count == 1 else "charts"
    print("lint: clean (%d %s)" % (count, noun))
    return 0


def cmd_render(path):
    data, problems = load_chart(path)
    if problems:
        return finish(problems)
    dest = picture_path(path)
    dest.write_text(picture(data, Path(path).name), encoding="utf-8", newline="\n")
    print("wrote %s" % dest)
    return 0


def cmd_report(path, repo):
    data, problems = load_chart(path)
    if problems:
        return finish(problems)
    print(path)
    # A stub may name files and still omit the commit. Empty coverage is not what makes it a stub.
    if "confirmed" not in data:
        if data["coverage"]:
            for item in data["coverage"]:
                print("coverage: %s" % item)
        else:
            print("coverage: none")
        print("stub")
        return 0
    if not data["coverage"]:
        print("coverage: none")
        print("stub")
        return 0
    for item in data["coverage"]:
        print("coverage: %s" % item)
    print("confirmed: %s" % data["confirmed"])
    repo = Path(repo) if repo else find_repo(path)
    code, inside, _ = git(repo, "rev-parse", "--is-inside-work-tree") if repo else (1, "", "")
    if repo is None or code != 0 or inside.strip() != "true":
        print("staleness not checked; not a git repo")
        return 1
    code, full, _ = git(repo, "rev-parse", "--verify", "--quiet", data["confirmed"] + "^{commit}")
    if code != 0:
        print("confirmed commit %s is not in this repo" % data["confirmed"])
        print("stale")
        return 1
    findings = drift(repo, full.strip(), data["confirmed"], data["coverage"])
    if findings:
        print("stale")
        print("\n".join(findings))
        return 1
    print("fresh")
    return 0


def cmd_handoff(path, areas, repo):
    """Print the picture in a reader's words. Writes nothing."""
    data, problems = load_chart(path)
    if problems:
        return finish(problems)
    if areas:
        named = []
        bad = []
        for token in areas:
            item = area_name(token)
            if not coverage_ok(item):
                bad.append("%s is not a file path in the repo" % token)
            else:
                named.append(item)
        if bad:
            print("\n".join(bad))
            return 1
        root = Path(repo) if repo else find_repo(path)
        if root is None or not root.is_dir():
            print("named area not checked; not a git repo")
            return 1
        missing = [item for item in named if not (root / item).is_file()]
        if missing:
            print("\n".join("%s is not a file in this repo" % item for item in missing))
            return 1
        if set(named) != set(data["coverage"]):
            print("coverage is %s; the named area is %s" % (
                ", ".join(data["coverage"]) or "empty",
                ", ".join(named) or "empty",
            ))
            return 1
    lines = [data["id"]]
    if "confirmed" not in data:
        lines.append("draft")
    lines.append("")
    if data["coverage"]:
        lines.extend("coverage: %s" % item for item in data["coverage"])
    else:
        lines.append("coverage: none")
    lines.append("")
    lines.extend(in_words(data))
    lines.append("")
    lines.append(picture(data, Path(path).name).rstrip("\n"))
    lines.append("")
    lines.append("Rule on the meaning.")
    if "confirmed" not in data:
        lines.append("Leave this draft out of the registry, the tests, and CI.")
    if touches_gate(data):
        lines.append("This is a ruling for Dom.")
    print("\n".join(lines))
    return 0


def cmd_touched(diff_path, root):
    diff_path = Path(diff_path)
    root = Path(root)
    if not diff_path.is_file():
        print("no diff at %s" % diff_path)
        return 1
    if not root.is_dir():
        print("no folder at %s" % root)
        return 1
    renames, paths = parse_diff(diff_path.read_text(encoding="utf-8", errors="replace"))
    charts = iter_charts(root)
    repo = find_repo(root)
    problems = []
    hits = []
    for chart in charts:
        data, got = load_chart(chart)
        if got:
            problems.extend(got)
            continue
        history = renames_since(repo, data["confirmed"]) if repo and data.get("confirmed") else {}
        rel = chart.relative_to(root).as_posix()
        for covered in data["coverage"]:
            if covered in renames:
                hits.append("%s: %s renamed to %s" % (rel, covered, renames[covered]))
                continue
            if covered in paths:
                hits.append("%s: %s" % (rel, covered))
                continue
            # A rename that already landed still covers the new path until the chart names it.
            current = current_path(history, covered)
            if current != covered and (current in paths or current in renames):
                hits.append("%s: %s renamed to %s" % (rel, covered, renames.get(current, current)))
    if problems:
        return finish(problems)
    if not hits:
        print("no charts touched")
        return 0
    print("\n".join(hits))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    lint = sub.add_parser("lint", help="check the shape of a chart")
    lint.add_argument("--root", default=None, help="charts folder; default: $CHARTS_HOME or $HQ_ROOT/charts")
    lint.add_argument("paths", nargs="*")
    render = sub.add_parser("render", help="write the Mermaid picture beside a chart")
    render.add_argument("path")
    report = sub.add_parser("report", help="print coverage and staleness")
    report.add_argument("path")
    report.add_argument("--repo", help="the project repo; default is the chart's repo")
    touched = sub.add_parser("touched", help="list charts a diff touches")
    touched.add_argument("--diff", required=True)
    touched.add_argument("--root", default=".")
    handoff = sub.add_parser("handoff", help="print a chart in a reader's words")
    handoff.add_argument("path")
    handoff.add_argument("--area", action="append", help="a file in the named area")
    handoff.add_argument("--repo", help="the project repo; default is the chart's repo")
    reg = sub.add_parser("registry", help="check the registry, the charts, and written nones")
    reg.add_argument("--root", default=None, help="HQ checkout; default: $CHARTS_HOME, $HQ_ROOT/charts, or a cwd walk-up")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "lint":
            if args.root:
                root = Path(args.root)
            elif args.paths:
                root = Path.cwd()  # unused when paths are given
            else:
                root = default_charts_root()
            return cmd_lint(root, args.paths)
        if args.cmd == "render":
            return cmd_render(args.path)
        if args.cmd == "report":
            return cmd_report(args.path, args.repo)
        if args.cmd == "handoff":
            return cmd_handoff(args.path, args.area, args.repo)
        if args.cmd == "registry":
            if args.root:
                return cmd_registry(Path(args.root))
            return cmd_registry(default_target_root(), registry=default_registry_file())
        return cmd_touched(args.diff, args.root)
    except hq_paths.HQPathError as err:
        raise SystemExit("check.py: %s" % err)


if __name__ == "__main__":
    sys.exit(main())


